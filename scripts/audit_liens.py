#!/usr/bin/env python3
"""audit_liens.py — chaque lien interne des pages du site, et chaque fichier de
données que le JavaScript charge, doit exister. Né du 06/12 (scission : trois pages
et deux JSON écrits à la main ont disparu sans que audit_site.py le voie).

Lit site/ dans l'arbre de travail (CI, après rebuild_site.py), sinon le site publié
(biblio-actitude-org via site_ref.py). Sortie 0 si tout existe, 1 sinon.
Appelé par rebuild_site.py ; rejouable seul : python3 scripts/audit_liens.py
"""
from __future__ import annotations
import os, re, subprocess, sys
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
sys.path.insert(0, str(ROOT / "scripts"))

# Fichiers chargés par le JS avec un chemin construit (`${basePath}data/...`) :
# la lecture des pages ne les voit pas, on les déclare ici.
JS_DATA = ["data/catalog.json", "data/dossiers.json", "data/dossiers_rature.json", "data/featured.json",
           "data/concepts.json", "data/corpus_stats.json", "data/fulltext_index.json", "fiches/fiche.html"]
PAGES_RE = re.compile(r"\.html$")
FICHE_RE = re.compile(r"^fiches/[0-9a-f]{8}\.html$")


def _tree_worktree() -> tuple[set[str], callable]:
    files = {p.relative_to(SITE).as_posix() for p in SITE.rglob("*") if p.is_file()}
    return files, lambda rel: (SITE / rel).read_text(encoding="utf-8", errors="replace")


def _tree_live():
    import site_ref
    gd = site_ref.git_dir()
    if gd is None:
        return None
    r = subprocess.run(["git", "-C", str(gd), "ls-tree", "-r", "--name-only", site_ref.ref()], capture_output=True, text=True)
    files = set(r.stdout.split())
    def read(rel):
        return subprocess.run(["git", "-C", str(gd), "show", site_ref.path(rel)], capture_output=True).stdout.decode("utf-8", "replace")
    return files, read


def main() -> int:
    if (SITE / "index.html").exists() and (SITE / "fiches").is_dir() and any((SITE / "fiches").glob("[0-9a-f]*.html")):
        files, read = _tree_worktree(); label = "arbre de travail"
    else:
        t = _tree_live()
        if t is None:
            print("audit_liens — ni site/ construit ni dépôt publié joignable : ignoré"); return 0
        files, read = t; label = "biblio-actitude-org"
    pages = [f for f in files if PAGES_RE.search(f)]
    nav = [f for f in pages if not FICHE_RE.match(f)]
    fiches = sorted(f for f in pages if FICHE_RE.match(f))
    sample = nav + fiches[::max(1, len(fiches) // 40)]   # toutes les pages de navigation + ~40 fiches
    broken: dict[str, set[str]] = {}
    n = 0
    for f in sample:
        text = read(f)
        for m in re.findall(r"""(?:href|src)=["']([^"'#]+)""", text):
            if m.startswith(("http", "mailto:", "//", "data:", "javascript:", "${", "{")):
                continue
            target = urljoin("/" + f, m.split("?")[0]).lstrip("/")
            if target == "" or target.endswith("/"):
                target += "index.html"
            n += 1
            if target not in files:
                broken.setdefault(target, set()).add(f)
    for d in JS_DATA:
        if d not in files:
            broken.setdefault(d, set()).add("(chargé par le JavaScript)")
    print(f"audit_liens — {label} : {len(sample)} pages lues, {n} liens internes, {len(JS_DATA)} fichiers JS déclarés")
    if broken:
        for t, srcs in sorted(broken.items()):
            print(f"  ✗ {t}  ← {', '.join(sorted(srcs)[:3])}")
        print(f"ÉCHEC — {len(broken)} cible(s) absente(s).")
        return 1
    print("  ✓ tous les liens internes et fichiers de données existent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
