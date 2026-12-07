"""Statistiques de carrière : choix des joueurs, lecture de la section « Career statistics » de leur page anglaise, écriture en base.

Joueurs retenus : ceux listés dans l'effectif d'un club de l'un des pays choisis la saison où ce club a disputé la Ligue des champions
(phase de groupes ou de ligue), depuis `since`. Seule la section « Career statistics » est gardée en cache (une page entière pèse jusqu'à 330 Ko).
"""
from __future__ import annotations

import dataclasses
from typing import Callable

import duckdb

from openfootball.parse.stats import _section, parse_club_stats, parse_national_stats
from openfootball.sources.wikipedia import Page, WikipediaClient

COUNTRIES = ("FRA", "ENG", "ITA", "ESP", "NLD", "PRT", "DEU")


class StatsClient(WikipediaClient):
    """Client dont les pages en cache ne contiennent que la section « Career statistics » (vide si la page n'en a pas)."""

    def _fetch_batch(self, titles: list[str]) -> list[Page]:
        out = []
        for p in super()._fetch_batch(titles):
            if p.exists:
                sec = _section(p.wikitext or "")
                p = dataclasses.replace(p, wikitext=f"==Career statistics==\n{sec}" if sec.strip() else "")
            out.append(p)
        return out


def select_players(con: duckdb.DuckDBPyConnection, *, since: int = 2010, countries: tuple[str, ...] = COUNTRIES) -> list[tuple[int, str]]:
    """[(id joueur, titre de sa page anglaise)] des joueurs d'un club de `countries` une saison de Ligue des champions depuis `since`."""
    marks = ",".join("?" for _ in countries)
    return con.execute(f"""
        SELECT DISTINCT p.id, p.link_title
        FROM player_club_season pcs
        JOIN club_season cs ON cs.id = pcs.club_season_id
        JOIN season s ON s.id = cs.season_id AND s.start_year >= ?
        JOIN competition_entry e ON e.club_id = cs.club_id AND e.season_id = cs.season_id
        JOIN competition co ON co.id = e.competition_id AND co.code = 'UEFA-CL'
        JOIN club cb ON cb.id = cs.club_id AND cb.country_code IN ({marks})
        JOIN player p ON p.id = pcs.player_id AND p.link_lang = 'en' AND p.link_title IS NOT NULL
        ORDER BY p.id""", [since, *countries]).fetchall()


def select_all_players(con: duckdb.DuckDBPyConnection) -> list[tuple[int, str]]:
    """[(id joueur, titre de sa page anglaise)] de tous les joueurs qui ont une page Wikipedia anglaise."""
    return con.execute("SELECT id, link_title FROM player WHERE link_lang = 'en' AND link_title IS NOT NULL ORDER BY id").fetchall()


def select_active_players(con: duckdb.DuckDBPyConnection) -> list[tuple[int, str]]:
    """[(id joueur, titre)] des joueurs encore en activité (mêmes critères que `careers --active`) : à relire chaque semaine."""
    from openfootball.careers import _ACTIVE
    return con.execute(f"SELECT p.id, p.link_title FROM player p WHERE p.link_lang = 'en' AND p.link_title IS NOT NULL {_ACTIVE} ORDER BY p.id").fetchall()


def select_without_stats(con: duckdb.DuckDBPyConnection) -> list[tuple[int, str]]:
    """[(id joueur, titre)] des joueurs déjà lus mais sans aucune ligne de statistiques (à relire après un élargissement du lecteur)."""
    return con.execute("""SELECT p.id, p.link_title FROM player p JOIN player_stat_source s ON s.player_id = p.id
                          WHERE s.club_rows = 0 AND s.national_rows = 0 AND p.link_lang = 'en' AND p.link_title IS NOT NULL ORDER BY p.id""").fetchall()


MIN_IMPLAUSIBLE_GOALS = 10      # sous ce seuil, beaucoup de buts pour peu de matches reste possible (un triplé, un quadruplé)
MAX_GOALS_PER_APP = 3


def implausible_goals(apps: int | None, goals: int | None) -> bool:
    """Plus de 3 buts de moyenne par match (et au moins 10 buts) : une faute de frappe de la source (« 11 matches, 100 buts »), pas un fait."""
    return bool(apps and apps > 0 and goals is not None and goals >= MIN_IMPLAUSIBLE_GOALS and goals > MAX_GOALS_PER_APP * apps)


def clean_implausible_goals(con: duckdb.DuckDBPyConnection) -> int:
    """Vide les buts impossibles déjà en base (un nombre inconnu vaut mieux qu'un nombre faux) ; rend le nombre de lignes corrigées."""
    return len(con.execute(f"""UPDATE player_stat_club SET goals = NULL WHERE apps > 0 AND goals >= {MIN_IMPLAUSIBLE_GOALS}
                            AND goals > {MAX_GOALS_PER_APP} * apps RETURNING 1""").fetchall())


MAX_LEAGUE_APPS = 80      # plus de matches de championnat dans une saison d'une seule année : lecture erronée (même seuil que l'audit)


def clean_implausible_apps(con: duckdb.DuckDBPyConnection) -> int:
    """Vide les nombres de matches impossibles : l'année de la saison lue comme un nombre de matches (« 2010 matches »), ou plus de matches de championnat
    qu'une saison n'en compte. Les lignes sur plusieurs années (« 1998–04 ») gardent leur total. Rend le nombre de lignes corrigées."""
    return len(con.execute(f"""UPDATE player_stat_club SET apps = NULL WHERE apps IS NOT NULL AND (apps BETWEEN 1900 AND 2100
        OR (competition_group = 'League' AND apps > {MAX_LEAGUE_APPS}
            AND NOT (season LIKE '%–%' AND (try_cast(right(season, 2) AS INTEGER) - try_cast(substr(season, 3, 2) AS INTEGER) + 100) % 100 > 1))) RETURNING 1""").fetchall())


def link_later_mentions(con: duckdb.DuckDBPyConnection) -> int:
    """Wikipedia ne lie souvent un club qu'à sa première mention : les lignes suivantes du même nom (prêt ou non) chez le même joueur prennent ce lien,
    sauf si le nom y porte deux liens différents. Rend le nombre de lignes reliées."""
    name = "regexp_replace({}.club, '\\s*\\(loan\\)$', '')"
    return len(con.execute(f"""UPDATE player_stat_club SET club_link = l.link FROM (
            SELECT t.player_id, {name.format('t')} AS name, min(t.club_link) AS link FROM player_stat_club t
            WHERE t.club_link IS NOT NULL GROUP BY 1, 2 HAVING count(DISTINCT t.club_link) = 1) l
        WHERE player_stat_club.club_link IS NULL AND l.player_id = player_stat_club.player_id AND l.name = {name.format('player_stat_club')}
        RETURNING 1""").fetchall())


def import_stats(con: duckdb.DuckDBPyConnection, client: WikipediaClient, players: list[tuple[int, str]], *,
                 log: Callable[[str], None] = print) -> tuple[int, int, int]:
    """Lit et écrit les statistiques de `players`. Idempotent (remplace les lignes du joueur).
    Rend (joueurs lus, joueurs avec tableau club, lignes écrites)."""
    read = with_table = rows = 0
    for i in range(0, len(players), 200):
        chunk = players[i:i + 200]
        try:
            pages = client.get_pages([t for _, t in chunk])
        except Exception:                                    # un titre défectueux (« Rodr%C3%ADguez ») ne doit pas arrêter les autres
            pages = []
            for _, t in chunk:
                try:
                    pages.append(client.get_pages([t])[0])
                except Exception as e:
                    log(f"  ignoré : {t} ({str(e)[:60]})")
                    pages.append(Page(title=t, exists=False))
        con.execute("BEGIN")
        try:
            for (pid, title), page in zip(chunk, pages):
                if not page.exists:
                    continue
                text = page.wikitext or ""
                club, nat = parse_club_stats(text), parse_national_stats(text)
                for t in ("player_stat_club", "player_stat_national", "player_stat_source"):
                    con.execute(f"DELETE FROM {t} WHERE player_id = ?", [pid])
                if club:
                    con.executemany("INSERT INTO player_stat_club VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                    [(pid, k, s.club, s.club_link, s.season, s.division, s.group, s.apps, None if implausible_goals(s.apps, s.goals) else s.goals, s.assists)
                                     for k, s in enumerate(club, 1)])
                if nat:
                    con.executemany("INSERT INTO player_stat_national VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                    [(pid, k, s.team, s.team_link, s.year, s.group, s.apps, s.goals) for k, s in enumerate(nat, 1)])
                con.execute("INSERT INTO player_stat_source VALUES (?, ?, ?, ?, ?)",
                            [pid, page.resolved_title or title, page.revid, len(club), len(nat)])
                read += 1
                with_table += bool(club)
                rows += len(club) + len(nat)
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        log(f"  {min(i + 200, len(players))}/{len(players)} joueurs : {with_table} avec tableau, {rows} lignes")
    return read, with_table, rows
