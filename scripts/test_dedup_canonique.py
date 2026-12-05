#!/usr/bin/env python3
"""Contrôle L72 — deux PDF au texte identique, aucun lu : le second enregistré
ne doit PAS être déclaré « doublon de » le premier (sinon abandon mutuel, aucun
des deux n'est jamais lu). Dès que le premier est lu (score_final), le second
redevient un doublon. Dépôt jetable, sans réseau. Sortie 0 si tout passe."""
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dedup  # noqa: E402
import fitz  # noqa: E402

TEXT = ("La libération des terres et les communs fonciers : propriété d'usage, "
        "paysannerie, commune rurale, usufruit collectif, biens communs. ") * 40

def make_pdf(path: Path, extra: str) -> None:
    doc = fitz.open(); page = doc.new_page()
    page.insert_text((50, 72), (TEXT + extra)[:3000], fontsize=8)
    doc.save(path); doc.close()

def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); syn = tmp / "synopsis"; syn.mkdir(); cat = syn / "catalog.json"
        cat.write_text(json.dumps({"docs": {"aaaa0001": {"id": "aaaa0001", "score_final": None},
                                             "aaaa0002": {"id": "aaaa0002", "score_final": None}}}))
        p1, p2 = tmp / "a.pdf", tmp / "b.pdf"
        make_pdf(p1, " version A"); make_pdf(p2, " version B")  # octets différents, texte quasi identique
        r1 = dedup.register_pdf(p1, "aaaa0001", catalog_path=cat)
        r2 = dedup.register_pdf(p2, "aaaa0002", catalog_path=cat)
        ok = True
        if r1["duplicate_of"] is not None:
            print("✗ le premier doc ne devrait pas être doublon"); ok = False
        if r2["duplicate_of"] is not None:
            print(f"✗ second doc déclaré doublon de {r2['duplicate_of']} alors que le premier n'est pas lu"); ok = False
        elif r2.get("related_unread") != "aaaa0001":
            print(f"✗ related_unread attendu aaaa0001, obtenu {r2.get('related_unread')}"); ok = False
        # Une fois le premier lu, le second est bien un doublon
        d = json.loads(cat.read_text()); d["docs"]["aaaa0001"]["score_final"] = 8; cat.write_text(json.dumps(d))
        r3 = dedup.register_pdf(p2, "aaaa0003", catalog_path=cat)
        if r3["duplicate_of"] != "aaaa0001":
            print(f"✗ après lecture du premier, doublon attendu de aaaa0001, obtenu {r3['duplicate_of']}"); ok = False
        print("✓ dedup : pas d'abandon mutuel entre docs non lus" if ok else "ÉCHEC")
        return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
