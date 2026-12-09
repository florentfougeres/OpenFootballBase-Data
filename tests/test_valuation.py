from datetime import date

from openfootball.db import connect, migrate
from openfootball.ratings import compute_ratings
from openfootball.valuation import compute_values, parse_uefa_ranking

PAGE = """===Current ranking===
As of 8 December 2026, the coefficients are as follows:
{| class="wikitable"
! Ranking
|-
! 2027
|-
|1 ||1
|{{flagicon|ENG}} [[England]] <ref>x</ref>
|23.000
|17.375
|'''109.241'''<!--comment 99.999-->
|-
|2 ||2
|{{flagicon|ITA}} [[Italy]]
|20.000
|93.874
|}
"""


def test_classement_uefa_lit_le_total_de_chaque_association():
    assert parse_uefa_ranking(PAGE) == [("ENG", 109.241), ("ITA", 93.874)]


def _base():
    con = connect(":memory:")
    migrate(con)
    con.execute("INSERT INTO uefa_country_coefficient VALUES ('ENG', 1, 100.0, 'x'), ('MLT', 2, 4.0, 'x')")
    con.execute("INSERT INTO country (code, name_en, name_fr) VALUES ('ENG', 'England', 'Angleterre'), ('MLT', 'Malta', 'Malte')")
    con.execute("INSERT INTO club (id, name_en, wikipedia_title, country_code) VALUES (1, 'Grand', 'Grand FC', 'ENG'), (2, 'Petit', 'Petit FC', 'MLT')")
    for pid, club, born in ((1, "Grand FC", "2000-01-01"), (2, "Petit FC", "2000-01-01"), (3, "Grand FC", "1988-01-01")):
        con.execute("INSERT INTO player (id, name) VALUES (?, ?)", [pid, f"Joueur {pid}"])
        con.execute("INSERT INTO player_birth (player_id, birth_date, precision) VALUES (?, ?, 3)", [pid, born])
        con.execute("INSERT INTO player_stat_club (player_id, seq, club, club_link, season, competition_group, apps, goals) VALUES (?, 1, 'X', ?, '2026–27', 'League', 20, 5)", [pid, club])
    return con


def test_meme_profil_vaut_plus_dans_un_grand_championnat_et_quand_on_est_jeune():
    con = _base()
    compute_ratings(con, log=lambda m: None)
    assert compute_values(con, today=date(2026, 12, 9), log=lambda m: None) == 3
    assert {r[0] for r in con.execute("SELECT season FROM player_value").fetchall()} == {'2026–27'}
    v = dict(con.execute("SELECT player_id, score FROM player_value").fetchall())
    assert v[1] > v[2]                      # même âge et mêmes stats : le championnat fort pèse
    assert v[1] > v[3]                      # même club et mêmes stats : le plus jeune vaut plus
    assert all(0 <= i <= 100 for (i,) in con.execute("SELECT value_index FROM player_value").fetchall())
