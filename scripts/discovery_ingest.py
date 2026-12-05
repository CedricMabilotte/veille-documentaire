#!/usr/bin/env python3
"""discovery_ingest.py — Pas « promus → qualification → téléchargement → catalogue ».

Ferme l'entonnoir de découverte (décision Ced 2026-12-05, COD12.016) : les candidats
de discovery/candidates.yml résolus en PDF libre d'accès par discovery_promote
(`promoted_pdf_url`) n'étaient jamais téléchargés ni catalogués.

Pour chaque promu absent du catalogue (URL, URL promue, DOI) :
  1. qualification sur titre + contexte avec watch.score_batch (même prompt, même
     modèle, mêmes lots que la veille) ; score et verdict écrits dans le candidat
     (`ingest_score`, `ingest_status`, `ingest_at`) — jamais renoté ;
  2. si score ≥ seuil : watch.download_and_validate (variantes, contournement),
     dédup (dedup.register_pdf), création de la fiche au catalogue avec
     score_initial / latest_score / runs[] et une source « discovery (<type>) » ;
     la fiche est alors « à traiter » (watch._fiche_skip_reason) : la lecture
     passe par le chemin existant (cleanup_backlog.py ou lot Cowork) ;
  3. sinon : `ingest_status: rejected` (ou `download_failed`), trace dans le YAML.

Usage : python3 scripts/discovery_ingest.py [--limit N] [--threshold S] [--dry-run]
        --limit : nombre de téléchargements tentés (défaut 20 ; 0 = sans limite)
        --threshold : défaut SCORE_THRESHOLD env, sinon 6
Idempotent ; ne modifie que discovery/candidates.yml, synopsis/catalog.json,
synopsis/duplicates.json et docs/. Un seul process à la fois (verrou fichier).
"""
from __future__ import annotations
import argparse, datetime as dt, fcntl, json, os, re, sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT); sys.path.insert(0, str(ROOT / "scripts"))
os.environ.setdefault("PUBLISH_THRESHOLD", "4")
import watch, dedup, claude_guard  # noqa: E402
from discovery_promote import _load_yaml, _save_yaml, _norm_doi  # noqa: E402

CANDIDATES = ROOT / "discovery" / "candidates.yml"
CATALOG = watch.SYNOPSIS_PATH / "catalog.json"
LOCK = ROOT / "discovery" / ".ingest.lock"


def _meta(cand: dict) -> dict:
    m = cand.get("promoted_metadata") or {}
    if isinstance(m, str):  # vieux candidats sérialisés en repr()
        try:
            import ast; m = ast.literal_eval(m)
        except Exception:
            m = {}
    return m if isinstance(m, dict) else {}


def _known_keys(catalog: dict) -> tuple[set, set]:
    urls, dois = set(), set()
    for d in catalog["docs"].values():
        for k in ("url", "promoted_from"):
            if d.get(k): urls.add(d[k])
        if d.get("doi"):
            n = _norm_doi(d["doi"])
            if n: dois.add(n)
    return urls, dois


def _pdf_from_landing(url: str) -> str | None:
    """Lit <meta name="citation_pdf_url"> (ou un lien .pdf évident) sur la page HTML
    d'un article ; retourne l'URL du PDF, ou None."""
    try:
        import requests
        from pdf_processor import BROWSER_HEADERS
        r = requests.get(url, headers=BROWSER_HEADERS, timeout=25, allow_redirects=True)
        if r.status_code != 200 or "html" not in (r.headers.get("content-type") or ""):
            return None
        html = r.text[:400_000]
        m = re.search(r'<meta[^>]+name=["\']citation_pdf_url["\'][^>]+content=["\']([^"\']+)', html, re.I) \
            or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']citation_pdf_url["\']', html, re.I)
        if m:
            from urllib.parse import urljoin
            return urljoin(r.url, m.group(1))
        base = urlparse(r.url)
        if base.netloc.endswith("openedition.org"):
            mm = re.match(r"^(/[^/]+)/(\d+)$", base.path)
            if mm:
                return f"{base.scheme}://{base.netloc}{mm.group(1)}/pdf/{mm.group(2)}"
    except Exception:
        return None
    return None


def select(data: dict, catalog: dict) -> list[dict]:
    urls, dois = _known_keys(catalog)
    out = []
    for c in data.get("candidates", []):
        if not c.get("promoted_pdf_url") or c.get("ingest_status"):
            continue
        if c["promoted_pdf_url"] in urls or c.get("url") in urls:
            c["ingest_status"] = "already_in_catalog"; continue
        doi = _norm_doi(_meta(c).get("doi") or c.get("url") or "")
        if doi and doi in dois:
            c["ingest_status"] = "already_in_catalog"; continue
        out.append(c)
    return out


def qualify(cands: list[dict], keywords: list[str], today: str) -> None:
    """Note sur titre + contexte, lots de watch.BATCH_SIZE ; écrit dans chaque candidat."""
    docs = []
    for c in cands:
        m = _meta(c)
        ctx = " · ".join(x for x in (m.get("journal"), m.get("published_date"), m.get("genre")) if x)
        found = c.get("found_from")
        if isinstance(found, list) and found:
            ctx += f" · cité par {found[0].get('doc_id', '')}"
        docs.append({"source": f"discovery ({c.get('type', '?')})", "link_text": m.get("title") or c.get("url", ""),
                     "filename": "", "extension": "pdf", "context": ctx, "url": c["promoted_pdf_url"]})
    for i in range(0, len(docs), watch.BATCH_SIZE):
        batch = docs[i:i + watch.BATCH_SIZE]
        print(f"  → qualification lot {i // watch.BATCH_SIZE + 1} ({len(batch)} titres)")
        for it in watch.score_batch(batch, keywords):
            idx = it.get("doc", 0) - 1 + i
            if 0 <= idx < len(cands):
                c = cands[idx]
                c["ingest_score"] = int(it.get("score", 0)); c["ingest_raison"] = it.get("raison", "")
                c["ingest_doc_type"] = it.get("doc_type", "autre"); c["ingest_prompt_version"] = it.get("prompt_version", "")
                c["ingest_at"] = today
        if claude_guard.session_limit_active():
            print("⏸ limite de session Claude : qualification interrompue (reprise au prochain run)"); break


def ingest(cands: list[dict], catalog: dict, threshold: int, limit: int, run_date: str, dry: bool) -> dict:
    stats = {"retenus": 0, "rejetés": 0, "téléchargés": 0, "échecs": 0, "doublons": 0}
    tried = 0
    for c in cands:
        if "ingest_score" not in c:
            continue  # non noté (limite de session)
        if c["ingest_score"] < threshold:
            c["ingest_status"] = "rejected"; stats["rejetés"] += 1; continue
        stats["retenus"] += 1
        if limit and tried >= limit:
            continue  # reste « retenu, non noté comme ingéré » : prochain run
        tried += 1
        url = c["promoted_pdf_url"]; uid = watch.file_uid(url)
        if uid in catalog["docs"]:
            c["ingest_status"] = "already_in_catalog"; continue
        tail = urlparse(url).path.rsplit("/", 1)[-1] or "paper.pdf"
        fn = re.sub(r"[^A-Za-z0-9._-]", "_", tail)[:80]
        if not fn.lower().endswith(".pdf"): fn += ".pdf"
        dest = watch.DOCS_PATH / f"{uid}_{fn}"
        if dry:
            print(f"  [dry] {c['ingest_score']}/10 {_meta(c).get('title','')[:70]} → {url}"); continue
        ok, status = watch.download_and_validate(url, dest)
        if not ok:
            # Unpaywall donne souvent la page HTML de l'article (OpenEdition, Érudit,
            # MDPI…) : on y lit la balise citation_pdf_url avant de renoncer.
            alt = _pdf_from_landing(url)
            if alt and alt != url:
                ok, status = watch.download_and_validate(alt, dest)
                if ok:
                    c["ingest_pdf_url"] = alt
        if not ok:
            c["ingest_status"] = f"download_failed:{status}"; stats["échecs"] += 1; continue
        dup = None
        try:
            r = dedup.register_pdf(dest, uid, catalog_path=CATALOG); dup = r.get("duplicate_of")
        except Exception as e:
            print(f"  ⚠ dedup : {e}")
        if dup:
            c["ingest_status"] = f"duplicate_of:{dup}"; stats["doublons"] += 1
            dest.unlink(missing_ok=True); continue
        m = _meta(c); title = m.get("title", "")
        catalog["docs"][uid] = {
            "id": uid, "url": watch.safe_url(url), "promoted_from": c.get("url", ""), "filename": fn, "format": "pdf",
            "source": f"discovery ({c.get('type', '?')})", "first_seen": run_date, "latest_run": run_date,
            "collected_date": run_date, "score_initial": c["ingest_score"], "score_final": None,
            "latest_score": c["ingest_score"], "doc_type": c.get("ingest_doc_type", "autre"), "recit_de_lutte": False,
            "doc_date": (m.get("published_date") or "")[:10], "lang": "", "editeur": m.get("journal", ""),
            "doi": m.get("doi", ""), "isbn": "", "hal_id": "", "versions": [], "downloaded": True,
            "saved_as": str(dest if not dest.is_absolute() else dest.relative_to(ROOT)), "download_status": status, "title": title,
            "runs": [{"date": run_date, "score": c["ingest_score"], "raison": c.get("ingest_raison", ""),
                      "context_seen": "discovery_ingest", "link_text": title, "downloaded": True,
                      "model": watch.SCORING_MODEL, "prompt_version": c.get("ingest_prompt_version", "")}],
        }
        c["ingest_status"] = f"ingested:{uid}"; stats["téléchargés"] += 1
        print(f"  ✓ {uid} {c['ingest_score']}/10 {title[:70]}")
    return stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=20); ap.add_argument("--threshold", type=int, default=int(os.getenv("SCORE_THRESHOLD", "6")))
    ap.add_argument("--dry-run", action="store_true"); a = ap.parse_args()
    LOCK.parent.mkdir(exist_ok=True)
    with LOCK.open("w") as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("discovery_ingest déjà en cours"); return 1
        data = _load_yaml(CANDIDATES); catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        today = dt.date.today().isoformat(); run_date = dt.datetime.now().strftime("%Y-%m-%d_%H-%M")
        cands = select(data, catalog)
        todo = [c for c in cands if "ingest_score" not in c]
        print(f"promus absents du catalogue : {len(cands)} (à qualifier : {len(todo)})")
        if todo:
            qualify(todo, watch.load_config().get("keywords", []), today)
            if not a.dry_run: _save_yaml(CANDIDATES, data)  # checkpoint des scores
        stats = ingest(cands, catalog, a.threshold, a.limit, run_date, a.dry_run)
        if not a.dry_run:
            tmp = CATALOG.with_suffix(".json.tmp"); tmp.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8"); os.replace(tmp, CATALOG)
            _save_yaml(CANDIDATES, data)
        print("bilan :", ", ".join(f"{k} {v}" for k, v in stats.items()), f"(seuil {a.threshold}, limite {a.limit or '∞'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
