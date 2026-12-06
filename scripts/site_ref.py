#!/usr/bin/env python3
"""site_ref.py — où lire le site publié, depuis la scission du 2026-12-06 (L76).

`site/` n'est plus versionné dans veille-documentaire : la référence du site publié
est le dépôt biblio-actitude-org, cloné sans blobs dans .cache/site-live/ (quelques
Mo : les arbres seulement ; un `git show` va chercher le fichier demandé à la demande).
`git_dir()` rafraîchit (fetch) une fois par appel de script, puis `ref()` = `origin/main`.
Hors ligne : on garde le dernier état connu. Sans git : None (les contrôles retombent
sur l'arbre de travail).
"""
from __future__ import annotations
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIVE_REPO = "https://github.com/CedricMabilotte/biblio-actitude-org.git"
CACHE = ROOT / ".cache" / "site-live"
_refreshed = False


def git_dir() -> Path | None:
    global _refreshed
    try:
        if not (CACHE / ".git").exists():
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            r = subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout", LIVE_REPO, str(CACHE)],
                               capture_output=True, timeout=300)
            if r.returncode != 0:
                return None
            _refreshed = True
        elif not _refreshed:
            subprocess.run(["git", "-C", str(CACHE), "fetch", "-q", "origin", "main"], capture_output=True, timeout=120)
            _refreshed = True
        return CACHE
    except Exception:
        return CACHE if (CACHE / ".git").exists() else None


def ref() -> str:
    return "origin/main"


def path(rel: str) -> str:
    """`origin/main:<rel>` — le site publié est à la racine de biblio-actitude-org."""
    return f"{ref()}:{rel}"
