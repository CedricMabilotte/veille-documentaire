# Déploiement de biblio.actitude.org

> Ce document décrit comment activer le sous-domaine `biblio.actitude.org`
> pour qu'il serve le site publié à chaque veille.

## État actuel

- **Repo public** : https://github.com/CedricMabilotte/biblio-actitude-org
- **GitHub Pages** : activé, branche `main`, racine `/`
- **CNAME** : `biblio.actitude.org` (déjà configuré côté GitHub)
- **URL temporaire (active immédiatement)** : https://cedricmabilotte.github.io/biblio-actitude-org/
- **URL** : https://biblio.actitude.org

## Étape DNS — à faire côté registrar (Gandi/OVH/…)

Connecte-toi à l'interface de gestion DNS de **`actitude.org`** et ajoute un enregistrement **CNAME** :

| Type  | Nom (sous-domaine) | Cible                              | TTL  |
|-------|--------------------|------------------------------------|------|
| CNAME | `biblio`           | `cedricmabilotte.github.io.`        | 3600 |

⚠️ Notes :
- La cible **n'est pas** `cedricmabilotte.github.io/biblio-actitude-org` — c'est juste `cedricmabilotte.github.io.` (point final inclus).
- Le `nom` est juste `biblio`, pas `biblio.actitude.org` (le suffixe `.actitude.org` est implicite).
- Si ton registrar ne permet pas le `.` final, mettre `cedricmabilotte.github.io` sans point.

## Propagation et HTTPS

Une fois le CNAME publié :

1. La propagation prend **15 min à 24 h** (selon TTL et resolver).
2. Vérifier la propagation : `dig biblio.actitude.org +short` doit afficher `cedricmabilotte.github.io.` puis une IP GitHub Pages.
3. Une fois propagé, GitHub provisionne automatiquement un **certificat Let's Encrypt** (1-24 h supplémentaires).
4. Forcer HTTPS depuis l'interface GitHub Pages du repo (`Settings → Pages → Enforce HTTPS`).

## Pipeline de publication automatique

## Organisation depuis la scission du 2026-12-06 (décision Ced 2026-12-05, L76)
Trois dépôts, trois rôles :
- `veille-documentaire` (public, AGPL) : le code, la configuration, les fichiers statiques de `site/` (pages, CSS, JS, polices). Historique réécrit le 06/12 : 8,3 Go → 2,4 Mo ; l'ancien historique complet est sous le tag `archive/avant-scission-2026-12-05` (à supprimer par Ced quand tout a tourné ; GitHub ne libère l'espace qu'après) et dans le miroir local `Projects/biblio-archive/`.
- `biblio-catalogue` (public, ODbL) : les données — `synopsis/catalog.json`, `duplicates.json`, `catalog_archive.json`, `throttle_state.json`, `bulles/`, `interface/covers/`, `discovery/`, `reports/`, `feedback.json`. Cloné dans `data/` du dépôt de code (`bash scripts/data_checkout.sh`) ; le code y accède par des liens symboliques suivis par git (`synopsis → data/synopsis`, etc.), donc aucun chemin n'a changé dans les scripts.
- `biblio-actitude-org` (public) : le site publié, régénéré à chaque publication. C'est la référence de `check_deploy.py` et `audit_site.py` (`scripts/site_ref.py`, clone sans blobs dans `.cache/site-live/`).
Rien de régénérable n'est versionné : `site/` généré (fiches, cartes, couvertures, data, flux), `interface/index.html`, `exports/`, les index de `synopsis/` (plein texte, stats, dossiers, featured, sitemap_lastmod) sont reconstruits par `rebuild_site.py` à chaque publication.
Workflows (`veille-documentaire`) :
```
watch.yml         (cron 03:00 UTC un jour sur deux, ou manuel)
   ↓ data_checkout.sh (clé de déploiement BIBLIO_CATALOGUE_DEPLOY_KEY, posée le 06/12)
   ↓ python scripts/watch.py : sources → score → PDF → synopsis/bulles → catalog
   ↓ data_commit.sh : commit + push dans biblio-catalogue → gh workflow run publish-only.yml
publish-only.yml  (push touchant site/**, scripts/** ou config/** sur main ; manuel ; appelé par les autres)
   ↓ checkout code + data_checkout.sh → rebuild_site.py → audit_site → cache-bust du service worker
   ↓ rsync site/ vers biblio-actitude-org (BIBLIO_PUBLISH_TOKEN)
rebuild-site.yml  (manuel) : délègue à publish-only.yml
```
Depuis la machine de Ced : `cleanup_backlog.py` et `relais_local.sh` committent dans `data/` (biblio-catalogue) puis déclenchent `publish-only.yml` ; `publish_direct.sh` publie `site/` local sans passer par la CI (secours).
## Vérifier le statut côté GitHub

```bash
# Status Pages
gh api /repos/CedricMabilotte/biblio-actitude-org/pages

# Status des derniers déploiements
gh api /repos/CedricMabilotte/biblio-actitude-org/pages/builds --jq '.[0]'

# Forcer un rebuild si besoin
gh api -X POST /repos/CedricMabilotte/biblio-actitude-org/pages/builds
```

## Maintenance

- **Changer le sous-domaine** : éditer `site/CNAME` et adapter le DNS
- **Désactiver Pages** : `gh api -X DELETE /repos/CedricMabilotte/biblio-actitude-org/pages`
- **Rotater le PAT de publication** : générer un nouveau token GitHub avec scope `repo`, puis :
  ```bash
  echo "NEW_TOKEN" | gh secret set BIBLIO_PUBLISH_TOKEN --repo CedricMabilotte/veille-documentaire
  ```

## Sécurité

- Le repo public **ne contient que** : le site HTML/CSS/JS, le catalog public (titres, URLs, scores, synopsis), les couvertures (page 1 des PDFs), et les bulles éditoriales pour les docs 9+.
- Les PDFs eux-mêmes restent sur Google Drive privé (pas exposés publiquement).
- Les liens des fiches pointent vers (a) la source originale (publique par nature) et (b) une URL de recherche Drive (privée, accessible uniquement à l'utilisateur connecté à son compte Google).
