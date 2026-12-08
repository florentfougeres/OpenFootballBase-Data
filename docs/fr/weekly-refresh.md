# Mise à jour hebdomadaire des joueurs en activité (cron sur serveur)

[English](../en/weekly-refresh.md)

`scripts/weekly_refresh.sh` tient à jour les joueurs **encore en activité** (dans un effectif en cours, ou avec une ligne de carrière ouverte) :

0. **met d'abord son code à jour** (`git pull --ff-only`, puis relance si besoin ; `NO_PULL=1` pour s'en passer). Si la mise à jour est impossible (modifications locales, réseau), le journal le dit et le passage continue avec le code en place ;
1. **reconstruit la base de travail depuis la dernière release publiée** à chaque passage (`restore-db`) : on repart toujours de ce que montre le site ; l'ancienne base est déplacée dans `data/work/openfootball.avant.duckdb` (une seule copie, écrasée à chaque passage ; **depuis la Data 1.22.0 la reconstruction est complète** : la release porte les mouvements, prêts, libellés, alias et corrections dans sa clé `work`, voir [restoring-a-database.md](restoring-a-database.md)) ;
2. `careers --active --fresh` : relit l'infobox de carrière et le profil, en ignorant le cache ;
3. `stats --active --fresh` : relit les tableaux « Career statistics ». **Le passage hebdomadaire ne touche jamais aux effectifs** (ni `reconcile`, ni nettoyage) : ils ne bougent qu'à la mise à jour du mercato, à la main (`openfootball clean-squads` retire les départs restés listés). Le script le vérifie : il prend l'empreinte des effectifs juste après la restauration et **refuse d'exporter** s'ils ont changé (`ALLOW_SQUAD_CHANGES=1` pour passer outre en connaissance de cause) ;
4. `enrich --what players careerclubs labels imagecheck clubfacts playerids` (retire les photos de joueurs supprimées de Wikimedia depuis leur lecture et remet l'image actuelle ; ne touche jamais aux clubs : logo, couleurs et nom sont figés ; un quart des fichiers par semaine), `coaches` (un échec de Wikidata est toléré : la table précédente est conservée), `matches --fresh-seasons 2` (résultats et buteurs d'OpenFootball, puis scores de la saison en cours complétés depuis Wikipedia pour les 9 premières divisions ; un échec réseau est toléré), `topscorers --current-only` (classement des buteurs de la saison en cours ; un échec est toléré), `clubstats --current-only` (statistiques des pages club de la saison, cinq grands ; un échec est toléré), `deductions --current-only` (retraits de points de la saison ; un échec est toléré), `selection --fresh` (équipe de France et ses sélectionneurs ; un échec est toléré), `teams --fresh` (fiches des sélections : classement FIFA, palmarès, dernier effectif ; un échec est toléré), `enrich --what leaguelogos` (logos et pages Wikipedia des compétitions, y compris celles de `matches`), `players-data` (taille et lieu de naissance d'OpenFootball), `progress`, `audit` (un problème bloquant arrête le script avant l'export) ;
5. exporte avec `--previous` (refusé si une saison figée a changé) et **publie** une release GitHub `data-X.Y.(Z+1)` (version corrective suivant la dernière), puis le site se redéploie tout seul (`notify-site.yml`, jeton `SITE_DEPLOY_TOKEN` : voir [publishing-a-release.md](publishing-a-release.md)).

Un verrou (`data/work/weekly.lock`) empêche deux passages simultanés (DuckDB n'a qu'un écrivain). Journal : `data/work/logs/weekly_AAAAMMJJ.log`.

## Installation sur le serveur (Ubuntu)

```bash
git clone https://github.com/florentfougeres/OpenFootballBase-Data && cd OpenFootballBase-Data
python3 -m venv .venv && .venv/bin/pip install -e .
gh auth login        # jeton aux droits minimaux pour créer des releases ; à garder hors du dépôt
crontab -e           # puis ajouter la ligne ci-dessous : lundi 03:00
```

```cron
0 3 * * 1 /home/USER/OpenFootballBase-Data/scripts/weekly_refresh.sh
```

## Publication

Par défaut la release est **publiée** et le site redéployé (le contrôle `--previous` refuse d'abord un mauvais export). `PUBLISH=draft` crée un brouillon à publier à la main (`gh release edit data-X.Y.Z --draft=false`), `PUBLISH=none` s'arrête après l'export. Les notes sont génériques ; ajoutez l'entrée du journal à la main quand quelque chose de notable change. Le premier passage est long (des milliers de pages) ; les suivants ne relisent que les joueurs en activité.
