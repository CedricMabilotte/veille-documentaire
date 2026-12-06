#!/bin/bash
# Données de biblio (catalogue, dédup, bulles, couvertures, découvertes, rapports) :
# dépôt séparé CedricMabilotte/biblio-catalogue, cloné dans data/ ; le code y accède
# par les liens symboliques suivis par git (synopsis → data/synopsis, etc.).
# Scission code/données du 2026-12-06 (décision Ced 2026-12-05, L76).
# Usage : bash scripts/data_checkout.sh            # clone (ou pull --ff-only) de data/
#         DATA_URL=git@github.com:... bash scripts/data_checkout.sh   (CI : clé de déploiement)
set -euo pipefail
cd "$(dirname "$0")/.."
URL="${DATA_URL:-https://github.com/CedricMabilotte/biblio-catalogue.git}"
if [ -d data/.git ]; then
  git -C data pull -q --ff-only origin main
else
  git clone -q "$URL" data
fi
for l in synopsis bulles discovery reports feedback.json; do
  [ -e "$l" ] || { echo "✗ lien $l absent (git checkout ?)" >&2; exit 1; }
done
[ -e interface/covers ] || { echo "✗ lien interface/covers absent" >&2; exit 1; }
echo "✓ data/ à $(git -C data rev-parse --short HEAD)"
