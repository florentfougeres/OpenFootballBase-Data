"""Encadrés de match des pages « saison du club » (openfootball/footballbox.py)."""
from datetime import date

import duckdb
import pytest

from openfootball.db import migrate
from openfootball.footballbox import BoxReport, apply_boxes, parse_boxes

PAGE = """{{Football box collapsible
| date       = 31 August 2026
| team1      = [[Aston Villa F.C.|Aston Villa]]
| score      = 1–2
| team2      = Arsenal
| goals1     =
*[[John McGinn|McGinn]] {{goal|12|pen.}} {{yel|81}}
| goals2     =
*[[Bukayo Saka|Saka]] {{goal|59||90+1}}
*[[Christos Tzolis|Tzolis]] {{sent off|0|88}}
| attendance = 36,804<ref>x</ref>
| referee    = [[Jarred Gillett]]
}}
{{football box collapsible|date={{Start date|2027|1|5|df=y}}|team1=Arsenal|score=|team2=[[AFC Ajax|Ajax]]}}"""


def test_encadre_buteurs_cartons_affluence():
    first, friendly = parse_boxes(PAGE)
    assert (first.team1, first.team2, first.ft, first.day) == (("Aston Villa F.C.", "Aston Villa"), (None, "Arsenal"), (1, 2), date(2026, 8, 31))
    assert (first.attendance, first.referee) == (36804, "Jarred Gillett")
    assert [(g.side, g.player, g.minute, g.kind) for g in first.goals] == [
        ("home", "John McGinn", "12", "penalty"), ("away", "Bukayo Saka", "59", "goal"), ("away", "Bukayo Saka", "90+1", "goal")]
    assert first.cards == [("home", "John McGinn", "81", "yellow"), ("away", "Christos Tzolis", "88", "red")]
    assert (friendly.ft, friendly.day) == (None, date(2027, 1, 5))


@pytest.fixture
def con():
    c = duckdb.connect(":memory:")
    migrate(c)
    c.execute("INSERT INTO country VALUES ('ENG', 'England', 'Angleterre')")
    c.execute("INSERT INTO competition (id, code, name_en, name_fr, country_code, level) VALUES (1, 'ENG-PL', 'Premier League', 'Premier League', 'ENG', 1)")
    c.execute("INSERT INTO season (id, start_year, label) VALUES (1, 2026, '2026/27')")
    for cid, title in ((1, "Arsenal F.C."), (2, "Aston Villa F.C.")):
        c.execute("INSERT INTO club (id, name_en, wikipedia_title, country_code) VALUES (?, ?, ?, 'ENG')", [cid, title, title])
        c.execute("INSERT INTO club_season (id, club_id, season_id, competition_id) VALUES (?, ?, 1, 1)", [cid, cid])
    return c


def _match(c, day, ft=(1, 2)):
    c.execute("INSERT INTO match (id, competition_code, season_label, home_name, away_name, home_club_id, away_club_id, ft_home, ft_away, match_date, source_ref) "
              "VALUES (1, 'ENG-PL', '2026/27', 'Aston Villa', 'Arsenal', 2, 1, ?, ?, ?, 'x')", [*ft, day])


def test_le_match_recoit_son_detail_une_seule_fois(con):
    _match(con, None)
    report = BoxReport()
    for _ in range(2):                                   # les deux pages de club donnent le même match
        apply_boxes(con, "ENG-PL", "2026/27", 1, parse_boxes(PAGE), report)
    assert (report.scorers, report.cards, report.dated) == (1, 1, 1)
    assert con.execute("SELECT count(*) FROM match_goal").fetchone() == (3,)
    assert con.execute("SELECT match_date, attendance FROM match").fetchone() == (date(2026, 8, 31), 36804)


@pytest.mark.parametrize("day, ft", [(date(2026, 10, 1), (1, 2)), (date(2026, 8, 31), (0, 2))])
def test_une_autre_date_ou_un_autre_score_n_est_pas_le_meme_match(con, day, ft):
    _match(con, day, ft)
    report = BoxReport()
    apply_boxes(con, "ENG-PL", "2026/27", 1, parse_boxes(PAGE), report)
    assert report.matched == 0 and con.execute("SELECT count(*) FROM match_goal").fetchone() == (0,)


def test_buteurs_incomplets_ecartes(con):
    _match(con, date(2026, 8, 31))
    report = BoxReport()
    apply_boxes(con, "ENG-PL", "2026/27", 1, parse_boxes(PAGE.replace("{{goal|59||90+1}}", "{{goal|59}}")), report)
    assert (report.incomplete, report.scorers) == (1, 0)


def test_score_ecrit_avec_une_entite():
    box, = parse_boxes("{{football box collapsible|team1=A|score=0 &ndash; 3|team2=B}}")
    assert box.ft == (0, 3)
