# Calibration de la valeur en euros (local)

Recale les coefficients de `openfootball/valuation.py` sur les valeurs de marché de Transfermarkt. Les données Transfermarkt ne sont ni versionnées ni
redistribuées : elles servent uniquement à ajuster quelques dizaines de coefficients, jamais copiées dans la base.

1. Télécharger `players.csv` et `player_valuations.csv` du jeu « player-scores » (dcaribou) dans `$VALUE_CALIBRATION_DIR/tm/`.
2. `VALUE_CALIBRATION_DIR=... python scripts/calibrate_value/1_build.py` : rapproche les joueurs (nom + date de naissance) et prend la valeur Transfermarkt la plus proche de la fin de saison.
3. `VALUE_CALIBRATION_DIR=... python scripts/calibrate_value/2_fit.py` : régression (équations normales, sans numpy), test sur 20 % des joueurs, écrit `beta.json`.
4. Reporter `beta` (VALUE_COEF, YEAR_EFFECT) et `stage2` (STAGE2) dans `valuation.py`, relancer `values`.

Dernière calibration (132 846 couples joueur-saison, 17 703 joueurs, 2003 à 2025) : sur le test, R² 0,69 sur le log, erreur médiane x1,7.
La queue haute n'est pas étirée : les joueurs que le modèle place le plus haut valent en médiane 70 M€ dans les données (115 M€ prédits avant recalage).
