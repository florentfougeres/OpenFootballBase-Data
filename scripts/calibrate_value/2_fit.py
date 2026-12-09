"""Régression du log de la valeur Transfermarkt sur les variables de la base (équations normales en SQL, sans numpy).

Entrée : $VALUE_CALIBRATION_DIR/cal.parquet (écrit par 1_build.py). Sortie : beta_<jeu>_<alpha>.json.
Usage : python 2_fit.py [ALPHA [JEU]] : ALPHA = exposant du poids exp(ALPHA * log valeur) (0 = moindres carrés ordinaires ; plus grand = plus d'attention aux hautes valeurs),
JEU = base | prestige (prestige du club et distinctions récentes) | fame (notoriété : nombre d'éditions linguistiques de Wikipédia de la page du joueur ; retenu).
"""
import json
import os
import sys

import duckdb

S = os.environ["VALUE_CALIBRATION_DIR"]
ALPHA = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0
SET = sys.argv[2] if len(sys.argv) > 2 else "prestige"
con = duckdb.connect()

FEATS = {
    "level_r": "level_r", "level_p": "level_p", "lapps_r": "ln(1+apps_r)", "lapps_p": "ln(1+apps_p)",
    "rate_fw_r": "rate_r*CAST(coalesce(position='FW', false) AS INTEGER)", "rate_o_r": "rate_r*CAST(coalesce(position<>'FW', true) AS INTEGER)", "rate_p": "rate_p",
    "inter": "CAST(international AS INTEGER)", "europe": "europe_r",
    "gk": "CAST(coalesce(position='GK', false) AS INTEGER)", "df": "CAST(coalesce(position='DF', false) AS INTEGER)", "mf": "CAST(coalesce(position='MF', false) AS INTEGER)",
    "age_y": "least(0, age-23)", "age_y2": "least(0, age-23)*least(0, age-23)", "age_h1": "greatest(0, age-27)", "age_h2": "greatest(0, age-31)",
    "ast_r": "ast_r", "ast_p": "ast_p", "lcaps": "ln(1+coalesce(caps,0))", "lawards": "ln(1+coalesce(awards_pts,0))", "ltitles": "ln(1+coalesce(titles,0))",
    "y_lvl": "least(0, age-23)*level_r", "y_apps": "least(0, age-23)*ln(1+apps_r)", "lvl_apps": "level_r*ln(1+apps_r)",
}
if SET == "prestige":
    FEATS.update({
        "ucl": "ucl_r", "uclwin": "uclwin_r", "bd": "bd", "xi": "xi",
        "ucl_rate": "ucl_r*rate_r", "ucl_apps": "ucl_r*ln(1+apps_r)", "lvl_rate": "level_r*rate_r", "bd_ucl": "bd*ucl_r", "ucl_age_h1": "ucl_r*greatest(0, age-27)",
    })
if SET == "fame":
    FEATS.update({"fame": "lfame", "fame_rate": "lfame*rate_r", "fame_lvl": "lfame*level_r", "fame_age": "lfame*least(0, age-23)"})
names = list(FEATS)
years = list(range(2003, 2026))
cols = ", ".join(f"{e} AS {n}" for n, e in FEATS.items())
ycols = ", ".join(f"CAST(t={y} AS INTEGER) AS y{y}" for y in years)
con.execute(f"""CREATE TABLE X AS SELECT player_id, t, ln(tm_value) AS y, exp({ALPHA} * (ln(tm_value) - 12)) AS w, hash(player_id)%5=0 AS test, {cols}, {ycols}
                FROM read_parquet('{S}/cal_fame.parquet') WHERE tm_value>0""")
con.execute("ALTER TABLE X ADD COLUMN age DOUBLE")
con.execute(f"UPDATE X SET age = c.age FROM read_parquet('{S}/cal.parquet') c WHERE c.player_id = X.player_id AND c.t = X.t")
allx = names + [f"y{y}" for y in years]


def solve(A, b):
    k = len(b)
    M = [A[i] + [b[i]] for i in range(k)]
    for c in range(k):
        piv = max(range(c, k), key=lambda i: abs(M[i][c]))
        M[c], M[piv] = M[piv], M[c]
        d = M[c][c]
        M[c] = [v / d for v in M[c]]
        for i in range(k):
            if i != c and M[i][c] != 0:
                f = M[i][c]
                M[i] = [a - f * bb for a, bb in zip(M[i], M[c])]
    return [M[i][k] for i in range(k)]


def wols(feats, cond, tbl="X", y="y"):
    k = len(feats)
    sel = [f"sum(w*{feats[i]}*{feats[j]})" for i in range(k) for j in range(i, k)] + [f"sum(w*{feats[i]}*{y})" for i in range(k)]
    r = con.execute(f"select {', '.join(sel)} from {tbl} where {cond}").fetchone()
    A = [[0.0] * k for _ in range(k)]
    p = 0
    for i in range(k):
        for j in range(i, k):
            A[i][j] = A[j][i] = float(r[p])
            p += 1
    for i in range(k):
        A[i][i] += 1e-6
    return solve(A, [float(v) for v in r[p:]])


beta = dict(zip(allx, wols(allx, "NOT test")))
pred = " + ".join(f"({beta[n]})*{n}" for n in allx)
con.execute(f"CREATE TABLE P AS SELECT player_id, t, y, w, test, ({pred}) AS p FROM X")
con.execute("CREATE TABLE P2 AS SELECT *, CAST(1 AS DOUBLE) AS one, p-12 AS pc, (p-12)*(p-12) AS p2, (p-12)*(p-12)*(p-12) AS p3 FROM P")
c2 = wols(["one", "pc", "p2", "p3"], "NOT test", "P2")
e2 = f"({c2[0]}+({c2[1]})*pc+({c2[2]})*p2+({c2[3]})*p3)"
print(f"alpha={ALPHA} jeu={SET} variables={len(names)}")
print("test : n, rmse, erreur log médiane, R2 :", con.execute(f"select count(*), sqrt(avg(({e2}-y)*({e2}-y))), median(abs({e2}-y)), 1-var_pop({e2}-y)/var_pop(y) from P2 where test").fetchone())
print("test, résidu médian (prédit - réel, en log) par âge :", [(a, round(float(con.execute(f"select median({e2}-y) from P2 join (select player_id, t, age from X) a using (player_id, t) where test and age >= {a} and age < {a+2}").fetchone()[0]), 2)) for a in range(17, 37, 2)])
print("test, par valeur réelle : n, valeur réelle médiane M, prédite médiane M, erreur log médiane")
for lo, hi in ((0, 5e6), (5e6, 20e6), (20e6, 50e6), (50e6, 80e6), (80e6, 120e6), (120e6, 1e12)):
    r = con.execute(f"select count(*), round(median(exp(y))/1e6,1), round(median(exp({e2}))/1e6,1), round(median(abs({e2}-y)),2) from P2 where test and exp(y) >= {lo} and exp(y) < {hi}").fetchone()
    print(f"  {lo/1e6:>5.0f}-{min(hi,1e4)/1e6:<6.0f}", r)
json.dump({"beta": beta, "stage2": c2, "alpha": ALPHA, "set": SET}, open(f"{S}/beta_{SET}_{ALPHA}.json", "w"), indent=1)

# Calibration par valeur PRÉDITE (et non réelle) : si la valeur réelle médiane des joueurs que le modèle place tout en haut est bien au-dessus de leur valeur prédite, le haut est sous-estimé.
print("test, par centile de la valeur prédite : n, prédite médiane M, réelle médiane M, réelle moyenne en log -> M")
for lo, hi in ((0, 50), (50, 90), (90, 99), (99, 99.9), (99.9, 100.1)):
    r = con.execute(f"""select count(*), round(median(exp({e2}))/1e6,1), round(median(exp(y))/1e6,1), round(exp(avg(y))/1e6,1)
        from (select *, 100*percent_rank() over (order by p) AS pr from P2 where test) where pr >= {lo} and pr < {hi}""").fetchone()
    print(f"  {lo:>5}-{hi:<5}", r)

# Somme des valeurs : le modèle prédit la médiane (log), la somme d'un effectif est une moyenne. Rapport somme réelle / somme prédite sur le test, par tranche de valeur prédite.
print("test, somme réelle / somme prédite (effectif = somme) :")
for lo, hi in ((0, 1e6), (1e6, 5e6), (5e6, 20e6), (20e6, 60e6), (60e6, 1e12)):
    r = con.execute(f"select count(*), round(sum(exp(y))/sum(exp({e2})),2) from P2 where test and exp({e2}) >= {lo} and exp({e2}) < {hi}").fetchone()
    print(f"  prédit {lo/1e6:>4.0f}-{min(hi,1e4)/1e6:<6.0f}", r)
print("  tout :", con.execute(f"select round(sum(exp(y))/sum(exp({e2})),3) from P2 where test").fetchone())
