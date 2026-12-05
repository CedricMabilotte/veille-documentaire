#!/usr/bin/env python3
"""Contrôle (décision Ced 2026-12-05, dossiers trop redondants) : une mention de
passage dans le résumé ne range pas un doc dans un dossier ; le mot-clé dans le
titre, si ; en tête de dossier les sources alternent. Sortie 0 si tout passe."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import editorial  # noqa: E402

def doc(title, summary, kws=(), source="S"):
    return {"title": title, "source": source, "runs": [], "enrichment": {"summary": summary, "matched_keywords": list(kws)}}

def main() -> int:
    ok = True
    kw = ["réforme agraire"]
    _, w1 = editorial._dossier_weight(doc("Un texte", "on y parle une fois de réforme agraire."), kw)
    _, w2 = editorial._dossier_weight(doc("Réforme agraire au Brésil", "…"), kw)
    _, w3 = editorial._dossier_weight(doc("Un texte", "réforme agraire, réforme agraire, réforme agraire, réforme agraire"), kw)
    if w1 >= editorial.DOSSIER_MIN_WEIGHT: print(f"✗ mention de passage retenue (poids {w1})"); ok = False
    if w2 < editorial.DOSSIER_MIN_WEIGHT: print(f"✗ mot-clé dans le titre écarté (poids {w2})"); ok = False
    if w3 != 3: print(f"✗ plafond des mentions attendu 3, obtenu {w3}"); ok = False
    m = [{"id": str(i), "source": "A" if i < 5 else "B", "weight": 9 - i, "score": 9} for i in range(7)]
    srcs = [x["source"] for x in editorial._interleave_sources(m)[:4]]
    if srcs != ["A", "B", "A", "B"]: print(f"✗ alternance attendue A B A B, obtenue {srcs}"); ok = False
    print("✓ dossiers : poids minimal et alternance des sources" if ok else "ÉCHEC")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
