#!/bin/bash
# Commit + push des données (data/ = biblio-catalogue). Message en argument.
# Rebase avant push, trois essais (la CI et la machine écrivent en alternance).
# Rien n'est committé ici pour le dépôt de code : le site et les index régénérables
# ne sont plus versionnés nulle part (L76).
set -euo pipefail
cd "$(dirname "$0")/../data"
MSG="${1:-données: $(date '+%Y-%m-%d %H:%M')}"
git add -A
git diff --staged --quiet && { echo "→ rien à committer (données)"; exit 0; }
git commit -q -m "$MSG"
for i in 1 2 3; do
  git pull -q --rebase origin main && git push -q origin main && { echo "✓ données poussées : $(git rev-parse --short HEAD)"; exit 0; }
  git rebase --abort 2>/dev/null || true; sleep 10
done
echo "✗ push des données impossible après 3 essais" >&2; exit 1
