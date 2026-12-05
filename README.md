# Tu n'aurais pas dû — studio automatique

Thriller psychologique TikTok (FR), 100 % gratuit et open source :
script JSON → voix Chatterbox (MIT, locale) → bande-son procédurale → animation 2D pycairo
(caméra toujours en mouvement, plan toutes les 1,5–2 s) → sous-titres mot par mot → contrôle qualité.

- `python -m tnad.build exemples/001_le_4b.json --out out` (ajouter `--voix muet` pour tester l'image sans voix)
- Scripts et vidéos réels : dépôt privé (file_attente/ → en_attente/ → a_publier/).
- Ancien contenu de ce dépôt : branche `archive-2026-12`.
- Polices : Anton (OFL), DejaVu Sans Mono (licence libre).
