"""Section « Career statistics » : cellules fusionnées, en-têtes sur deux niveaux, notes {{efn}}, tirets."""
from openfootball.parse.stats import parse_club_stats, parse_national_stats

CLUB = """==Career statistics==
===Club===
{| class="wikitable"
|+ Appearances and goals by club, season and competition
!rowspan=2|Club
!rowspan=2|Season
!colspan=3|League
!colspan=2|National cup
!colspan=2|Continental
!colspan=2|Total
|-
!Division||Apps||Goals||Apps||Goals||Apps||Goals||Apps||Goals
|-
|[[Sporting CP]]
|[[2002–03 Sporting CP season|2002–03]]
|[[Primeira Liga]]
|25||3||3||2||3{{efn|One in [[UEFA Champions League]]}}||0||31||5
|-
|rowspan=2|[[Real Madrid CF|Real Madrid]]
|[[2010–11 Real Madrid CF season|2010–11]]
|La Liga
|34||40{{efn|Does not include one goal.|name=goal}}
||8||7||colspan="2"|—||54||53
|-
|2011–12
|La Liga
|38||46||5||3||colspan=2|—||43||49
|-
!colspan="3"|Career total
!97!!86!!16!!12!!3!!0!!128!!107
|}
===International===
{| class="wikitable"
|+ Appearances and goals by national team and year
|-
! National team !! Year !! Apps !! Goals
|-
|rowspan="2"|[[France national football team|France]]
| 2008 || 1 || 0
|-
| 2009 || 7 || 2
|-
! colspan=2 | Total !! 8 !! 2
|}
==Honours==
"""


def test_club_stats():
    s = parse_club_stats(CLUB)
    assert [(x.club, x.season, x.group, x.apps, x.goals) for x in s] == [
        ("Sporting CP", "2002–03", "League", 25, 3), ("Sporting CP", "2002–03", "National cup", 3, 2), ("Sporting CP", "2002–03", "Continental", 3, 0),
        ("Real Madrid", "2010–11", "League", 34, 40), ("Real Madrid", "2010–11", "National cup", 8, 7),
        ("Real Madrid", "2011–12", "League", 38, 46), ("Real Madrid", "2011–12", "National cup", 5, 3)]
    assert s[3].club_link == "Real Madrid CF" and s[0].division == "Primeira Liga"


def test_national_stats():
    s = parse_national_stats(CLUB)
    assert [(x.team, x.year, x.group, x.apps, x.goals) for x in s] == [("France", "2008", "Total", 1, 0), ("France", "2009", "Total", 7, 2)]


def test_import_stats_is_idempotent():
    import duckdb
    from openfootball.db import migrate
    from openfootball.sources.wikipedia import Page
    from openfootball.stats import import_stats

    class Fake:
        def get_pages(self, titles):
            return [Page(title=t, exists=True, resolved_title=t, revid=7, wikitext=CLUB if t == "A" else "") for t in titles]

    con = duckdb.connect(":memory:")
    migrate(con)
    con.execute("INSERT INTO player (id, name, link_lang, link_title) VALUES (1, 'A', 'en', 'A'), (2, 'B', 'en', 'B')")
    for _ in range(2):                                           # relancer remplace les lignes, n'en ajoute pas
        assert import_stats(con, Fake(), [(1, "A"), (2, "B")], log=lambda _: None) == (2, 1, 9)
    assert con.execute("SELECT count(*) FROM player_stat_club WHERE player_id = 1").fetchone()[0] == 7
    assert con.execute("SELECT count(*) FROM player_stat_national WHERE player_id = 1").fetchone()[0] == 2
    assert con.execute("SELECT club_rows, national_rows FROM player_stat_source WHERE player_id = 2").fetchone() == (0, 0)


def test_les_mentions_suivantes_prennent_le_lien_du_club():
    import duckdb
    from openfootball.db import migrate
    from openfootball.stats import link_later_mentions

    con = duckdb.connect(":memory:")
    migrate(con)
    con.execute("INSERT INTO player (id, name, link_lang, link_title) VALUES (1, 'A', 'en', 'A'), (2, 'B', 'en', 'B')")
    con.executemany("INSERT INTO player_stat_club (player_id, seq, club, club_link, season, competition_group) VALUES (?, ?, ?, ?, '2020', 'League')",
                    [(1, 1, "Girona (loan)", "Girona FC"), (1, 2, "Girona", None), (2, 1, "Girona", None),          # un autre joueur ne prête pas son lien
                     (1, 3, "Nacional", "Club Nacional"), (1, 4, "Nacional", "C.D. Nacional"), (1, 5, "Nacional", None)])  # deux liens : on ne choisit pas
    assert link_later_mentions(con) == 1
    assert con.execute("SELECT club_link FROM player_stat_club WHERE seq = 2").fetchone()[0] == "Girona FC"
    assert link_later_mentions(con) == 0


def test_section_sous_un_autre_titre():
    from openfootball.parse.stats import _section
    page = "==Club career==\ntext\n==Statistics==\n===Club===\n{|\n|a\n|}\n==References==\nx"
    assert "===Club===" in _section(page) and "References" not in _section(page)
    both = "==Statistics==\nautre\n==Career statistics==\nbon\n==Honours==\nz"
    assert _section(both).strip() == "bon"                                # « Career statistics » l'emporte


def test_balise_ref_avec_barre_dans_le_nom():
    from openfootball.parse.squad import clean
    text = 'a<ref name="14/15"/>b\n{|\n|x\n|}\nc<ref>note</ref>d<ref name=y>z</ref>'
    assert clean(text) == "ab\n{|\n|x\n|}\ncd"


def test_annee_de_saison_du_palmares():
    from openfootball.honours import season_start
    assert season_start("2003–04 Ligue 1") == 2003 and season_start("2019 Campeonato Brasileiro Série A") == 2019
    assert season_start("1970–71 European Cup") == 1970 and season_start("Ligue 1") is None


def test_vainqueur_dans_l_infobox_de_la_saison():
    from openfootball.honours import infobox_winner
    page = "{{Infobox football league season\n|season = 2024–25\n|champions = [[Paris Saint-Germain FC|Paris Saint-Germain]]<br>13th title\n|relegated = x\n}}"
    assert infobox_winner(page) == ("Paris Saint-Germain FC", "Paris Saint-Germain")
    assert infobox_winner("{{Infobox\n|winners = {{fbaicon|ESP}} [[Real Madrid CF|Real Madrid]]\n}}") == ("Real Madrid CF", "Real Madrid")
    assert infobox_winner("{{Infobox\n|season = 2025–26\n}}") is None


def test_classement_du_ballon_d_or():
    from openfootball.awards import parse_ranking
    page = ("{| class=\"wikitable\"\n! Rank !! Player !! Club(s) !! Points\n|-\n| 1 || {{flagicon|ARG}} [[Lionel Messi]] || {{fbaicon|ESP}} [[FC Barcelona|Barcelona]] || 686\n"
            "|-\n| 2 || {{sortname|Virgil|van Dijk}} || {{fbaicon|ENG}} [[Liverpool F.C.|Liverpool]] || 679\n|-\n| 3rd || [[Cristiano Ronaldo]] || [[Juventus FC|Juventus]]<br>[[X]] || 476\n|}")
    got = parse_ranking(page)
    assert [(r["rank"], r["player"], r["club_link"], r["points"]) for r in got] == [
        (1, "Lionel Messi", "FC Barcelona", 686), (2, "Virgil van Dijk", "Liverpool F.C.", 679), (3, "Cristiano Ronaldo", "Juventus FC", 476)]
    assert parse_ranking("{|\n! A !! B\n|-\n| x || y\n|}") == []


def test_titres_en_selection():
    from openfootball.nationals import champion, players, team_section
    assert champion("{{Infobox\n|champion = France|champion-flagvar=1974\n}}") == "France"
    assert champion("{{Infobox\n|champion = FRA\n}}") == "France"
    assert champion("{{Infobox\n|champions = [[Argentina national football team|Argentina]]\n}}") == "Argentina"
    page = ("==Group A==\n===Brazil===\n{{nat fs start}}\n{{nat fs player|no=1|pos=GK|name=[[Taffarel]]}}\n{{nat fs end}}\n"
            "===France===\n{{nat fs start}}\n{{nat fs player|no=6|pos=MF|name=[[Patrick Vieira]]|age=22}}\n{{nat fs g player|no=10|pos=MF|name=[[Zinedine Zidane]]}}\n{{nat fs end}}\n"
            "===Italy===\n{{nat fs player|no=1|name=[[Buffon]]}}\n")
    got = players(team_section(page, "France"))
    assert [(g["name"], g["no"], g["pos"]) for g in got] == [("Patrick Vieira", 6, "MF"), ("Zinedine Zidane", 10, "MF")]


def test_equipe_victorieuse_sous_son_nom():
    from openfootball.nationals import champion
    for code, name in (("FRG", "West Germany"), ("TCH", "Czechoslovakia"), ("NED", "Netherlands"), ("US", "United States")):
        assert champion("{{Infobox\n|champion = %s\n}}" % code) == name


def test_titre_vacant_retire_du_palmares():
    import duckdb
    from openfootball.honours import drop_vacant
    con = duckdb.connect(":memory:")
    con.execute("CREATE TABLE competition (id INTEGER, code VARCHAR)")
    con.execute("CREATE TABLE competition_winner (competition_id INTEGER, season_start INTEGER, winner_qid VARCHAR)")
    con.execute("INSERT INTO competition VALUES (1, 'FRA-L1'), (2, 'ITA-SA')")
    con.execute("INSERT INTO competition_winner VALUES (1, 1992, 'Q132885'), (1, 1993, 'Q1'), (2, 2004, 'Q1'), (2, 2005, 'Q2')")
    assert drop_vacant(con, log=lambda _: None) == 2
    assert con.execute("SELECT competition_id, season_start FROM competition_winner ORDER BY 1, 2").fetchall() == [(1, 1993), (2, 2005)]


def test_cellule_saison_avec_entete_colle_ne_decale_pas_les_colonnes():
    """`|!colspan="2"|[[2010 …|2010]]` (source de Nukri Revishvili) : la saison ne doit pas être lue comme un nombre de matches."""
    wikitext = """==Career statistics==
{| class="wikitable"
!rowspan=2|Club!!rowspan=2|Season!!colspan=2|League!!colspan=2|Cup!!colspan=2|Total
|-
!Apps!!Goals!!Apps!!Goals!!Apps!!Goals
|-
| rowspan="2" |[[FC Anzhi Makhachkala|Anzhi Makhachkala]]
|!colspan="2"|[[2010 Russian Premier League|2010]]
|14||0||0||0||14||0
|-
|!colspan="2"|[[2011–12 Russian Premier League|2011–12]]
|26||2||3||0||29||2
|}"""
    rows = parse_club_stats(wikitext)
    league = [(r.season, r.apps, r.goals) for r in rows if r.group == "League"]
    assert league == [("2010", 14, 0), ("2011–12", 26, 2)]


def test_buts_impossibles_vides():
    from openfootball.stats import implausible_goals
    assert implausible_goals(11, 100) and implausible_goals(1, 44)
    assert not implausible_goals(10, 30) and not implausible_goals(2, 6) and not implausible_goals(None, 40) and not implausible_goals(5, None)
