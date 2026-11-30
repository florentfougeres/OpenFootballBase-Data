"""Entraîneurs des clubs : les mandats de la propriété Wikidata « entraîneur » (P286), avec leurs dates de début (P580) et de fin (P582).

Un mandat sans date de début n'est pas gardé (on ne saurait pas le placer dans le temps) ; deux déclarations identiques (même club, même
entraîneur, même début) n'en font qu'un. Les libellés sont ceux de Wikidata, en anglais puis en français.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Callable

import duckdb

from openfootball.countries import flag_code
from openfootball.enrich import _chunks, _file_title, parse_imageinfo
from openfootball.parse.infobox import parse_managerial, parse_profile
from openfootball.parse.league import article_title

BATCH = 80


def _date(raw: str | None) -> date | None:
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", raw or "")
    if not m:
        return None                                    # absent, année négative ou format inattendu
    try:
        return date(int(m.group(1)), max(int(m.group(2)), 1), max(int(m.group(3)), 1))
    except ValueError:
        return None


def parse_coaches(rows: list[dict]) -> dict[tuple[str, str, date], tuple[str, date | None]]:
    """Lignes SPARQL (?club ?coach ?coachLabel ?start ?end) -> {(club_qid, coach_qid, début): (nom, fin)}."""
    out: dict[tuple[str, str, date], tuple[str, date | None]] = {}
    for r in rows:
        start = _date(r.get("start"))
        label = r.get("coachLabel", "")
        if start is None or not label or re.fullmatch(r"Q\d+", label):          # sans libellé, le service renvoie le QID lui-même
            continue
        end = _date(r.get("end"))
        if end is not None and end < start:
            end = None                                  # fin antérieure au début : fin ignorée, le mandat reste daté
        key = (r["club"].rsplit("/", 1)[-1], r["coach"].rsplit("/", 1)[-1], start)
        if key in out:
            old = out[key][1]
            end = None if old is None or end is None else max(old, end)             # deux déclarations : on ne ferme le mandat que si les deux le font
        out[key] = (label, end)
    return out


def parse_flags(rows: list[dict]) -> dict[str, str]:
    """Lignes SPARQL (?coach ?sportLabel ?citLabel) -> {coach_qid: code de drapeau} : le pays pour le sport (P1532, « England ») d'abord, la citoyenneté (P27) à défaut."""
    sport: dict[str, str] = {}
    citizen: dict[str, str] = {}
    for r in rows:
        qid = r["coach"].rsplit("/", 1)[-1]
        for label, into in ((r.get("sportLabel"), sport), (r.get("citLabel"), citizen)):
            code = flag_code(label) if label and not re.fullmatch(r"Q\d+", label) else None
            if code and qid not in into:
                into[qid] = code
    return {**citizen, **sport}


def parse_profiles(rows: list[dict]) -> dict[str, tuple]:
    """Lignes SPARQL (?c ?birth ?prec ?placeLabel ?en ?fr) -> {coach_qid: (jour, année, lieu, titre en, titre fr)} ; une valeur déjà lue n'est pas remplacée."""
    out: dict[str, list] = {}
    for r in rows:
        qid = r["c"].rsplit("/", 1)[-1]
        cur = out.setdefault(qid, [None, None, None, None, None])
        d = _date(r.get("birth"))
        try:
            prec = int(float(r.get("prec") or 0))
        except ValueError:
            prec = 0
        if d is not None and cur[0] is None and cur[1] is None:
            if prec >= 11:
                cur[0] = d
            elif prec >= 9:
                cur[1] = d.year
        place = r.get("placeLabel")
        if place and not re.fullmatch(r"Q\d+", place) and cur[2] is None:
            cur[2] = place
        for i, k in ((3, "en"), (4, "fr")):
            if r.get(k) and cur[i] is None:
                cur[i] = r[k]
    return {q: tuple(v) for q, v in out.items()}


def import_coaches(con: duckdb.DuckDBPyConnection, wd, *, log: Callable[[str], None] = print) -> int:
    """Remplace `club_coach` : les mandats de tous les clubs ayant des effectifs et un QID."""
    clubs = {q: cid for cid, q in con.execute("""SELECT c.id, c.wikidata_qid FROM club c WHERE c.wikidata_qid IS NOT NULL
                                                  AND EXISTS (SELECT 1 FROM club_season cs WHERE cs.club_id = c.id) ORDER BY c.id""").fetchall()}
    qids = list(clubs)
    found: dict[tuple[str, str, date], tuple[str, date | None]] = {}
    flags: dict[str, str] = {}
    for i in range(0, len(qids), BATCH):
        chunk = qids[i:i + BATCH]
        sparql = ("SELECT ?club ?coach ?coachLabel ?start ?end ?sportLabel ?citLabel WHERE { VALUES ?club { " + " ".join(f"wd:{q}" for q in chunk) + " } "
                  "?club p:P286 ?st . ?st ps:P286 ?coach . OPTIONAL { ?st pq:P580 ?start } OPTIONAL { ?st pq:P582 ?end } "
                  "OPTIONAL { ?coach wdt:P1532 ?sport } OPTIONAL { ?coach wdt:P27 ?cit } "
                  'SERVICE wikibase:label { bd:serviceParam wikibase:language "en,fr". } }')
        rows = wd.query(sparql)
        found.update(parse_coaches(rows))
        flags.update({q: f for q, f in parse_flags(rows).items() if q not in flags})
    if not found:
        log("  entraîneurs : aucun mandat reçu, table inchangée")
        return 0
    coach_qids = sorted({coach for (_, coach, _) in found})
    profiles: dict[str, tuple] = {}
    for i in range(0, len(coach_qids), BATCH):
        chunk = coach_qids[i:i + BATCH]
        sparql = ("SELECT ?c ?birth ?prec ?placeLabel ?en ?fr WHERE { VALUES ?c { " + " ".join(f"wd:{q}" for q in chunk) + " } "
                  "OPTIONAL { ?c p:P569/psv:P569 ?bv . ?bv wikibase:timeValue ?birth ; wikibase:timePrecision ?prec } OPTIONAL { ?c wdt:P19 ?place } "
                  "OPTIONAL { ?ea schema:about ?c ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?en } "
                  "OPTIONAL { ?fa schema:about ?c ; schema:isPartOf <https://fr.wikipedia.org/> ; schema:name ?fr } "
                  'SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }')
        try:
            profiles.update(parse_profiles(wd.query(sparql)))
        except Exception as exc:                        # la fiche est un plus : un échec Wikidata ne doit pas faire perdre les mandats
            log(f"  fiches d'entraîneurs : lot ignoré ({exc})")
    con.execute("BEGIN")
    try:
        con.execute("DELETE FROM club_coach")
        con.executemany("INSERT INTO club_coach (club_id, coach_qid, coach_name, start_date, end_date, flag) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                        [(clubs[club], coach, name, start, end, flags.get(coach)) for (club, coach, start), (name, end) in found.items() if club in clubs])
        if profiles:
            con.execute("DELETE FROM coach_profile")
            con.executemany("INSERT INTO coach_profile (coach_qid, birth_date, birth_year, birth_place, wikipedia_en, wikipedia_fr) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                            [(q, *v) for q, v in profiles.items() if q in {c for (_, c, _) in found}])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    n = con.execute("SELECT count(*) FROM club_coach").fetchone()[0]
    log(f"  entraîneurs : {n} mandats, {con.execute('SELECT count(DISTINCT club_id) FROM club_coach').fetchone()[0]} clubs sur {len(clubs)}")
    return n


def import_coach_careers(con: duckdb.DuckDBPyConnection, wp, *, log: Callable[[str], None] = print) -> int:
    """Remplace `coach_career` : l'infobox (« Teams managed ») de la page anglaise de chaque entraîneur qui en a une (`coach_profile.wikipedia_en`).
    Une page qui n'a pas d'infobox de carrière d'entraîneur ne donne aucune ligne ; un échec de lecture laisse la table inchangée."""
    titles = {t: q for q, t in con.execute("SELECT coach_qid, wikipedia_en FROM coach_profile WHERE wikipedia_en IS NOT NULL").fetchall()}
    if not titles:
        log("  carrières d'entraîneurs : aucune page à lire")
        return 0
    rows: list[tuple] = []
    images: dict[str, list[str]] = {}                 # nom du fichier d'infobox -> entraîneurs
    todo = list(titles)
    for i in range(0, len(todo), 200):
        for page in wp.get_pages(todo[i:i + 200]):
            if not page.exists or not page.wikitext:
                continue
            profile = parse_profile(page.wikitext)
            if profile and profile.image_file:
                images.setdefault(profile.image_file, []).append(titles[page.title])
            for sp in parse_managerial(page.wikitext):
                rows.append((titles[page.title], sp.seq, sp.start_year, sp.end_year, sp.years_raw, sp.team_name, sp.team_link, sp.assistant))
        log(f"  {min(i + 200, len(todo))}/{len(todo)} pages d'entraîneurs lues")
    if not rows:
        log("  carrières d'entraîneurs : aucune ligne lue, table inchangée")
        return 0
    con.execute("BEGIN")
    try:
        con.execute("DELETE FROM coach_career")
        con.executemany("INSERT INTO coach_career VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING", rows)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    log(f"  carrières d'entraîneurs : {len(rows)} lignes pour {len({r[0] for r in rows})} entraîneurs")
    log(f"  mandats terminés d'après la fiche de l'entraîneur : {close_ended_mandates(con)}")
    if images:
        log(f"  photos d'entraîneurs : {_coach_photos(con, wp, images)}")
    return len(rows)


def _coach_photos(con: duckdb.DuckDBPyConnection, wp, images: dict[str, list[str]]) -> int:
    """Miniature, page, licence et auteur des photos d'infobox ; une licence non libre n'est pas gardée."""
    done = 0
    for chunk in _chunks(sorted(images), 50):
        data = wp._call({"action": "query", "titles": "|".join(_file_title(n) for n in chunk), "prop": "imageinfo", "iiurlwidth": 300,
                         "iiextmetadatafilter": "LicenseShortName|Artist|NonFree", "iiprop": "url|extmetadata", "redirects": 1})
        for name, r in parse_imageinfo(data.get("query", {}), chunk).items():
            if r["free"] and r["url"]:
                for qid in images[name]:
                    con.execute("UPDATE coach_profile SET image_url = ?, image_page = ?, image_license = ?, image_author = ? WHERE coach_qid = ?",
                                [r["url"], r["page"], r["license"], r["author"], qid])
                    done += 1
    return done


def close_ended_mandates(con: duckdb.DuckDBPyConnection, today: date | None = None) -> int:
    """Wikidata oublie souvent la date de fin (Arbeloa restait « entraîneur du Real Madrid »). Un mandat sans fin est fermé quand la carrière de l'infobox
    montre que l'entraîneur a quitté ce club : au moins un passage d'entraîneur principal finissant l'année du début du mandat ou après, et aucun passage en cours.
    Le jour n'est pas connu : 30 juin de l'année de fin, borné entre le début du mandat et aujourd'hui (le site n'affiche que l'année)."""
    today = today or date.today()
    titles: dict[int, set[str]] = {}
    for cid, title, url in con.execute("SELECT id, wikipedia_title, wikipedia_en_url FROM club").fetchall():
        if title:
            titles[cid] = {title, article_title(title, url)}
    career: dict[str, list[tuple[str, int | None]]] = {}
    for qid, link, end in con.execute("SELECT coach_qid, team_link, end_year FROM coach_career WHERE team_link IS NOT NULL AND coalesce(assistant, FALSE) = FALSE").fetchall():
        career.setdefault(qid, []).append((link, end))
    closed = 0
    for cid, qid, start in con.execute("SELECT club_id, coach_qid, start_date FROM club_coach WHERE end_date IS NULL").fetchall():
        spells = [end for link, end in career.get(qid, []) if link in titles.get(cid, ())]
        if not spells or any(end is None for end in spells) or max(spells) < start.year:
            continue
        end = max(start, min(date(max(spells), 6, 30), today))
        con.execute("UPDATE club_coach SET end_date = ? WHERE club_id = ? AND coach_qid = ? AND start_date = ?", [end, cid, qid, start])
        closed += 1
    return closed
