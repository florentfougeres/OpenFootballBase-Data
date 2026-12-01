# Command reference

[Français](../fr/commands.md)

Every command is written `openfootball <command> [options]` (after `source .venv/bin/activate`, or
`.venv/bin/openfootball …`). Unless stated otherwise, they work on the local database `data/work/openfootball.duckdb`
(`--db` to choose another one). **Only one writing command at a time** on a database.
Reminder: `export OPENFOOTBALL_CONTACT="your-contact"` before any command that queries Wikipedia/Wikidata.

## Build and validate squads

| Command | What it does | Useful options |
|---|---|---|
| `backfill --season Y` | Builds (or re-reads) the squads of season Y/Y+1 for every league declared in `openfootball/scopes/`. Refused if the season is frozen. | `--league FRA ITA` (restrict), `--open` (mark the season "open"), `--fresh` (ignore the cache: transfer-window update) |
| `uefa --cup UCL --season Y …` | Participants in the **group / league stage** of a European cup (`UCL` Champions League, `UEL` Europa League, `UECL` Conference League, `UC` UEFA Cup 2000–2008: 32 clubs of the round of 32 before 2004, the 40-club group stage after): records the entry (`competition_entry`), creates foreign clubs, their national league and their squad, then lists **all** the clubs of those national leagues (with or without a squad). Several seasons in one command, most recent first. Run **after** `backfill`. See [european-cups.md](european-cups.md). | `--cup UCL|UEL|UECL` (default `UCL`) |
| `continental --cup LIB CAF AFC --season Y …` | Participants (group or league stage) of the **Copa Libertadores** (`LIB`), the **CAF** Champions League (`CAF`) and the **AFC** Champions League (`AFC`): records the entry (`competition_entry`) and creates unknown clubs with their country. With **`--squads`**: reads the **squad** of the participating clubs instead (attached to the league of their country, created if needed); clubs without a season page stay empty and are shown as gaps. See [continental-cups.md](continental-cups.md). | `--cup` (default: all three), `--squads` |
| `complete-clubs --season Y …` | Reads the squad of **every top-flight season** of foreign clubs already seen in a European cup (at least one squad somewhere), plus the "list only" leagues. Run after `uefa`. See [european-cups.md](european-cups.md). | `--refresh` (also re-reads those that already have a squad), `--fresh` (ignore the cache), `--unseen` (also tries clubs with no squad at all: Poland, Serbia…) |
| `recover-work --from <old.duckdb>` | Takes back what a rebuild from an older release had lost (movements with date and origin club, players loaned out, Wikidata labels, aliases, correction log) from an older working database, matching by club, season and player QID or name, never by internal number. Idempotent. Back the database up first. |
| `restore-db --release data-X.Y.Z` | Recreates a working DuckDB database from a release (downloaded, local archive or extracted folder), after checking every file's SHA-256. Refuses to overwrite an existing database. See [restoring-a-database.md](restoring-a-database.md). | `--archive`, `--data`, `--db`, `--verify` |
| `fix-player "name" --lang fr --page "Title"` | Patch: links a name written on a club page (without a link) to the player's Wikipedia page (table `player_alias`). See [adding-clubs-and-seasons.md](adding-clubs-and-seasons.md) §6. | |
| `transfers` | Reads the transfer tables of "club season" pages: records dated movements (`squad_movement`), sets `loan_in` / `loan_out`, cross-checks loans between clubs and settles players present in two clubs in the same season. Never adds a player. **Run after every `backfill`** (it re-reads the cache, fast). | `--season Y` (one season) `transfers --from-careers` only marks, for players seen in two clubs the same season without a recorded move, which club came first, from the chronological order of their infobox career (`left_mid` / `arrived_mid`); nothing is guessed when the order is not adjacent or a spell is a loan. |
| `reconstruct` | Rebuilds the squad of a club-season that has none: previous season's squad − departures + arrivals from the transfer tables of its page. Rows are `inferred`, never `attested`; the gap stays documented. Not for frozen seasons. | `--season Y --club "Title" …` `--from-careers --season Y … --league CODE …` instead builds a **partial** squad from the players' careers (statistics tables, infobox) for club-seasons whose page does not exist; at least 10 players are required, without `--league` it targets continental-cup clubs. |
| `stats` | Reads the **"Career statistics"** section of the English Wikipedia page of every player of a club of France, England, Italy, Spain, the Netherlands, Portugal or Germany in a Champions League season since 2010: appearances and goals by club, season and competition, then by national team and year. Only that section is cached (`cache/wikipedia_stats`). Values as published, unverified. | `--since Y`, `--country FRA ENG …`, `--all` (every player with an English page), `--active` (players still active), `--fresh` (ignore the cache), `--limit N` |
| `honours` | **Honours**: the winner of each season of each competition, from Wikidata (winner P1346 of the season item, linked to the competition by P3450). Writes `competition_winner`, published as the `winner` table. Seasons whose winner Wikidata does not record are absent. Since 1.16.0 it also reads the winner of every season of the database missing on Wikidata from the infobox of the Wikipedia season page, and drops a Wikidata winner that is not among the participants of the season. It also creates the 23 cup and supercup competitions of `CUPS` (national cups, league cups, August supercups, UEFA Super Cup, Cup Winners' Cup, Club World Cup) and gives them their winners; from 2000/01 the Wikipedia season page replaces a different Wikidata winner. |
| `topscorers` | **Top scorers** of every league and every season (`--since`, default 2010; `--current-only` to re-read only the current season), from the "Top scorers" table of the season's Wikipedia page. | `top_scorer` |
| `enrich --what playerids` | **Transfermarkt** (P2446) and **FBref** (P5750) identifiers of players that have a QID (Wikidata); a player already read is not read again. | `player_external_id` |
| `awards` | **Ballon d'Or**: the ranking of every edition since 2000 (`--since`, `--until`), from the Wikipedia page "<year> Ballon d'Or". Writes `award_ranking`, published as the `award` table. |
| `coaches` | **Coaches**: the head-coach tenures of every club with squads (Wikidata "head coach" property with start and end dates), about 8,000 tenures for half of the clubs. Replaces `club_coach`, published as `coach`. Then rereads every coach's English Wikipedia page: coaching career, photo (free licences only), and closes the tenures Wikidata left open when the page shows the coach has left. Finally reads the `manager` field of the big five clubs' season pages since 2000 and adds the coaches Wikidata does not list for the club (dates are approximate). | `--wd-cache`, `--cache` |
| `players-data` | **Height and birthplace** from OpenFootball (`players` repository, public domain) where Wikipedia has none: linked by name + exact birth date (never by name alone), never overwriting Wikipedia. Table `player_openfootball`. | `--cache` |
| `matches` | **Matches**: results, half-times, extra time, penalty shoot-outs, grounds and fixtures of 26 championships (from `--since`, 2010 by default), the Champions League, World Cups and Euros; then the detail (goalscorers, line-ups, cards, attendance, referee) of the 6 big championships from the `*-full.txt` files, the Club World Cup, the Copa Libertadores and Sudamericana, the championships of the `world` repository and national-team matches (`internationals`, since 1872). OpenFootball open data (CC0). Goalscorer, line-up and card names are matched to the club's squad (unique name only); clubs with very different names go through `CLUB_ALIASES`. For the current and previous seasons of 23 championships (the 9 first divisions Premier League, Liga, Serie A, Bundesliga, Ligue 1, Pro League, Primeira Liga, Eredivisie and Süper Lig, plus the 14 listed in `LEAGUES` in `wikiresults.py`: second divisions, Austria, Greece, Saudi Arabia, Algeria, Egypt, South Africa, China, Japan, Kazakhstan), scores missing from OpenFootball (whose updates may stop) are filled in from the results matrix of the season's Wikipedia page (`match_result_source`, published `result_source` column); on disagreement, OpenFootball is kept and the disagreement is printed. Replaces the matches of each competition-season read; past seasons come from the cache. Wikipedia's results matrix also serves as a second source for the past seasons of the five first divisions (scores compared, seasons missing from OpenFootball created without date or scorers, disagreements printed), and the `champions-league` repository fills in the Champions League editions that `football.json` lacks. For the five big championships, `matches` also reads goalscorers, cards, attendance and referee from the match boxes of the club season pages (`footballbox.py`): a box is used only when clubs, score and date agree, scorers only when their number gives the score. Published as `match`, `match_goal` and `match_card`. | `--cache`, `--since`, `--only en.1,fr.1`, `--fresh-seasons` |
| `nationals` | **National-team titles**: for every edition of the World Cup, the European Championship, the Copa América, the Africa Cup of Nations, the Asian Cup, the Gold Cup and the Confederations Cup, the players of the winning team (infobox of the edition page for the winner, "<edition> squads" page for the list). Writes `national_title`, published under the same name. |
| `status --season Y` | State of a season: established squads, gaps, invariants, warnings. | |
| `known-gap --season Y --reason "…"` | **Explicitly** validates club-seasons without a squad (the source does not exist). | `--club "Name"` (one club), `--all-unresolved` (every unvalidated gap) |
| `freeze --season Y` | Freezes a season: it becomes immutable (fingerprint recorded). Refused if an invariant fails or a gap is not validated. **Irreversible** without an amendment procedure. | |

## Identity, careers, enrichment

| Command | What it does | Useful options |
|---|---|---|
| `reconcile` | One player = one Wikidata QID; merges duplicates across languages. Also cleans names (wikicode leftovers), removes fake players (clubs, country codes, dates), merges a player cited twice in one squad or split between two seasons of a club, and erases impossible birth dates and empty pages. | |
| `reconcile --names` | Attaches players **without a link** to an identified player of the same name, only if his career contains the same club-seasons. **Run after every `backfill`.** | |
| `reconcile --wikidata` | For a player without a link: looks in Wikidata for a footballer of the same name whose clubs (P54) contain all our club-seasons; kept only if unique. Fast (a few minutes). | |
| `reconcile --infobox` | Looks for the English page of players without a link and validates it with its infobox: the name as a title, then `(footballer)` / `(soccer)`, then the footballers listed on a disambiguation page, then a search (one request per player: **slow**). A stay not covered is accepted if it precedes a covered stay at the same club by at most 3 seasons (youth years). | |
| `reconcile --infobox --infobox-direct-only` | The same without the search: titles are read in batches (about 15 minutes for 13,000 players). It is what the weekly refresh runs. | |
| `reconcile --infobox --infobox-since 2020` | Only players in a squad since that season start (the search is slow, start with the most useful). | |
| `careers` | Imports career **and caps** (English infobox) of players who do not have them yet. | `--refresh` (re-reads everything, from the cache: see [update-players.md](update-players.md)), `--active` (non-retired players), `--fresh` (ignore the cache), `--limit N` (trial) |
| `enrich --what players` | Wikipedia links per language and birth dates (hence ages). | |
| `enrich --what clubs` | Wikipedia links and French names of clubs with squads. | |
| `enrich --what careerclubs` | Links the clubs cited in careers to their record (QID). | |
| `enrich --what clubfacts` | Completes the clubs that have squads from Wikidata: colours (P6364 + the colour's sRGB code), Transfermarkt / FBref / Soccerway / worldfootball identifiers, nickname. **Fills empty cells only**: never replaces anything (imported value, manual fix), nor the name or the logo. | |
| `enrich --what imagecheck` | Removes player photos whose file was deleted from Wikimedia (they would show up broken); clubs (logo, colours, name) are never modified: a vanished logo is only reported; a photo is replaced by the current image of the player's Wikipedia page, failing that Wikidata's. A quarter of the files per run (by week). | |
| `enrich --what labels` | English labels of stadiums, leagues and cities in non-Latin scripts. | |
| `enrich --what logos` | Club logos (Wikipedia infobox): clubs with squads by default. | `--all-clubs`, `--logo-limit N`, `--refresh-logos` (also overwrites hand-set logos) — see [bulk-logos.md](bulk-logos.md) |
| `enrich` (no `--what`) | Everything: clubs, players, logos, labels, careerclubs. | |
| `import-world-clubs` | Merges the CSV of the ≈ 43,000 world clubs into the `club` table (idempotent). | `--csv path` |

## Tracking, export, publishing

| Command | What it does | Useful options |
|---|---|---|
| `progress` | Writes `PROGRESS.md`: progress by season and league, gaps, to-do. | `--out` |
| `audit` | Consistency checks over the whole database before publishing: vacated titles that came back, winners without any squad, statistics or careers before the age of 13 (merged namesakes), impossible goal counts, national-team squads of odd size. Exit code 1 on a blocking problem. | `--strict` (also fail on warnings) |
| `export --out DIR` | Writes the Parquet files, `manifest.json` and the data dictionary (`SCHEMA.md` in English, `SCHEMA.fr.md` in French). | `--archive FILE.tar.gz` (release archive), `--previous manifest.json` (continuity guard: refuses the export if a frozen season changed) |
| `verify-release --new A --previous B` | Compares two manifests: a frozen season must not change. | |
| `schema --data DIR --out FILE` | Regenerates [data-model.md](data-model.md) (both languages: `docs/fr/` and `docs/en/`) from an export. | |

## Measurement tools (rarely useful)

`probe`, `probe-wikidata`, `probe-langs`: coverage surveys used to design the project
(existing "club season" pages, Wikidata fallback, other languages). They do not write to the database.

## Typical sequences

- **Full update**: `tools/refresh.sh --open-season 2026 2026` (see [adding-clubs-and-seasons.md](adding-clubs-and-seasons.md)).
- **Add a country**: one file `openfootball/scopes/<country>.toml`, then `backfill` season by season.
- **Publish**: [publishing-a-release.md](publishing-a-release.md).
