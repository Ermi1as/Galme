#!/usr/bin/env python3
"""Downloads football fixtures, standings and team logos and saves them as JSON files in data/football/.
Runs on GitHub Actions every 15 minutes (see .github/workflows/football-data.yml), so the app reads
same-site files and never depends on the phone being able to reach ESPN / TheSportsDB directly.
Only the Python standard library is used."""
import datetime as dt
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

LEAGUES = {"eth.1": 4959, "eng.1": 4328, "uefa.champions": 4480, "ger.1": 4331, "esp.1": 4335, "ita.1": 4332}
NO_ESPN = {"eth.1"}
ESPN = "https://site.api.espn.com/apis"
SDB = "https://www.thesportsdb.com/api/v1/json"
SDB_KEYS = ["123", "3"]
AHEAD_DAYS = 92
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "football")
NOW = time.time()


def get(url, timeout=20, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 galmee-football-bot"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            last = e
            if "HTTP Error 4" in str(e):
                break
            time.sleep(1 + i)
    raise last


def sdb(path):
    last = None
    for k in SDB_KEYS:
        try:
            return get(f"{SDB}/{k}/{path}")
        except Exception as e:  # noqa: BLE001
            last = e
    raise last


def to_ms(iso):
    iso = str(iso).strip().replace(" ", "T")
    if iso.endswith("Z"):
        iso = iso[:-1] + "+00:00"
    d = dt.datetime.fromisoformat(iso)
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return int(d.timestamp() * 1000)


# ---------- team-name helpers (same rules as the app) ----------
STOP = set("fc afc cf ud sc ssc us ac as calcio club cd rcd rc sd sv vfb vfl tsg fsv bsc the and united city town albion rovers county wanderers hotspur".split())


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFD", str(s or "").lower()) if not unicodedata.combining(c))


def norm(n):
    n = strip_accents(n).replace("&", " and ")
    n = re.sub(r"[^a-z0-9]+", " ", n)
    n = re.sub(r"\b(fc|afc|cf|sc|fsv|tsg|vfb|vfl|sv|1)\b", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def tokens(n):
    w = [x for x in re.sub(r"[^a-z0-9]+", " ", strip_accents(n)).split() if x]
    t = [x for x in w if len(x) >= 3 and x not in STOP]
    return t or w


U, C = re.compile("united|utd", re.I), re.compile("city", re.I)


def same_team(a, b):
    if (U.search(a) and C.search(b) and not U.search(b)) or (C.search(a) and U.search(b) and not C.search(b)):
        return False
    A, B = tokens(a), tokens(b)
    return any(x == y or (min(len(x), len(y)) >= 3 and (x.startswith(y) or y.startswith(x))) for x in A for y in B)


def merge(lists):
    out = []
    for lst in lists:
        for m in lst:
            f = next((x for x in out if abs(x["t"] - m["t"]) <= 10 * 864e5 and same_team(x["home"], m["home"]) and same_team(x["away"], m["away"])), None)
            if not f:
                out.append(dict(m))
                continue
            if m.get("rel") and not f.get("rel"):
                f.update(t=m["t"], noTime=False, rel=True, state=m["state"], hs=m["hs"], **{"as": m["as"]}, detail=m["detail"], clock=m["clock"], home=m["home"], away=m["away"])
            elif f.get("noTime") and not m.get("noTime") and not f.get("rel"):
                f["t"], f["noTime"] = m["t"], False
            if not f.get("hl") and m.get("hl"):
                f["hl"] = m["hl"]
            if not f.get("al") and m.get("al"):
                f["al"] = m["al"]
    if any(x.get("rel") for x in out):  # exact-time source present: other sources only have guessed kickoff times
        for x in out:
            if not x.get("rel") and x["state"] != "post":
                x["noTime"] = True
    return out


# ---------- ESPN ----------
def espn_logo(t):
    if not t:
        return ""
    return t.get("logo") or ((t.get("logos") or [{}])[0].get("href")) or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{t['id']}.png" if t.get("id") else "")


def espn_map(e):
    comp = (e.get("competitions") or [{}])[0]
    cp = comp.get("competitors") or []
    home = next((c for c in cp if c.get("homeAway") == "home"), cp[0] if cp else {})
    away = next((c for c in cp if c.get("homeAway") == "away"), cp[1] if len(cp) > 1 else {})
    st = (e.get("status") or {}).get("type") or {}
    h, a = home.get("team") or {}, away.get("team") or {}
    if not h.get("displayName") or not a.get("displayName"):
        return None
    try:
        t = to_ms(e["date"])
    except Exception:  # noqa: BLE001
        return None
    return {"t": t, "home": h["displayName"], "away": a["displayName"], "hl": espn_logo(h), "al": espn_logo(a),
            "hs": home.get("score"), "as": away.get("score"), "state": st.get("state", "pre"),
            "detail": st.get("shortDetail") or st.get("description") or "", "clock": (e.get("status") or {}).get("displayClock", ""), "rel": True}


def espn_schedule(slug):
    today = dt.datetime.utcnow().date()
    days = [today + dt.timedelta(days=i) for i in range(-1, AHEAD_DAYS + 1)]

    def one(d):
        try:
            data = get(f"{ESPN}/site/v2/sports/soccer/{slug}/scoreboard?dates={d:%Y%m%d}", timeout=15, tries=2)
            return [m for m in (espn_map(e) for e in data.get("events", [])) if m]
        except Exception:  # noqa: BLE001
            return None

    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(one, days))
    if all(r is None for r in res):
        raise RuntimeError("ESPN unreachable")
    seen, out = set(), []
    for r in res:
        for m in r or []:
            k = (m["home"], m["away"], m["t"])
            if k not in seen:
                seen.add(k)
                out.append(m)
    return out


def espn_standings(slug):
    data = get(f"{ESPN}/v2/sports/soccer/{slug}/standings")
    entries = []

    def walk(n):
        if not isinstance(n, dict):
            return
        entries.extend((n.get("standings") or {}).get("entries") or [])
        for c in n.get("children") or []:
            walk(c)

    walk(data)
    rows = []
    for en in entries:
        st = {s.get("name"): s.get("value") for s in en.get("stats") or []}
        team = en.get("team") or {}
        rows.append({"team": team.get("displayName", ""), "logo": espn_logo(team), "rank": st.get("rank"), "p": st.get("gamesPlayed"),
                     "w": st.get("wins"), "d": st.get("ties"), "l": st.get("losses"), "gd": st.get("pointDifferential"), "pts": st.get("points")})
    rows.sort(key=lambda r: ((r["rank"] or 99), -(r["pts"] or 0)))
    return rows


# ---------- TheSportsDB ----------
def seasons():
    y = dt.date.today().year
    return [f"{y}-{y + 1}", f"{y - 1}-{y}", f"{y}"]


def sdb_map(e):
    if not e.get("strHomeTeam") or not e.get("strAwayTeam"):
        return None
    t, has_time = None, False
    ts = e.get("strTimestamp")
    if ts:
        try:
            t = to_ms(ts if re.search(r"(Z|[+-]\d\d:?\d\d)$", str(ts)) else str(ts) + "Z")
            has_time = " 00:00:00" not in str(ts) and "T00:00:00" not in str(ts)
        except Exception:  # noqa: BLE001
            t = None
    if t is None and e.get("dateEvent"):
        has_time = bool(e.get("strTime")) and e["strTime"] != "00:00:00"
        try:
            t = to_ms(f'{e["dateEvent"]}T{e["strTime"][:8] if has_time else "12:00:00"}+00:00')
        except Exception:  # noqa: BLE001
            return None
    if t is None:
        return None
    done = e.get("intHomeScore") not in (None, "")
    return {"t": t, "home": e["strHomeTeam"], "away": e["strAwayTeam"], "hl": e.get("strHomeTeamBadge") or "", "al": e.get("strAwayTeamBadge") or "",
            "hs": e.get("intHomeScore") if done else "", "as": e.get("intAwayScore") if done else "", "state": "post" if done else "pre",
            "detail": e.get("strStatus") or "", "clock": "", "noTime": not has_time}


def sdb_schedule(lid):
    events, errs = [], 0
    nxt = []
    for path in [f"eventsnextleague.php?id={lid}"] + [f"eventsseason.php?id={lid}&s={s}" for s in seasons()]:
        try:
            ev = sdb(path).get("events") or []
            events += ev
            if path.startswith("eventsnext"):
                nxt = ev
        except Exception:  # noqa: BLE001
            errs += 1
    try:
        up = [e for e in nxt if str(e.get("intRound", "")).isdigit()]
        if up:
            r0, se = min(int(e["intRound"]) for e in up), up[0].get("strSeason")
            for i in range(12):
                try:
                    events += sdb(f"eventsround.php?id={lid}&r={r0 + i}&s={urllib.parse.quote(str(se))}").get("events") or []
                except Exception:  # noqa: BLE001
                    pass
    except Exception:  # noqa: BLE001
        pass
    if errs >= 4 and not events:
        raise RuntimeError("TheSportsDB unreachable")
    return [m for m in (sdb_map(e) for e in events) if m]


def sdb_standings(lid):
    for se in seasons():
        try:
            table = sdb(f"lookuptable.php?l={lid}&s={se}").get("table") or []
        except Exception:  # noqa: BLE001
            continue
        if table:
            return [{"team": r.get("strTeam"), "logo": r.get("strBadge") or r.get("strTeamBadge") or "", "rank": int(r.get("intRank") or 0), "p": r.get("intPlayed"),
                     "w": r.get("intWin"), "d": r.get("intDraw"), "l": r.get("intLoss"), "gd": r.get("intGoalDifference"), "pts": r.get("intPoints")} for r in table]
    return []


# ---------- OpenLigaDB (Bundesliga: exact UTC kickoff times) ----------
def openliga():
    d0 = dt.date.today()
    start = d0.year if d0.month >= 7 else d0.year - 1
    out = []
    for x in get(f"https://api.openligadb.de/getmatchdata/bl1/{start}"):
        fin = bool(x.get("matchIsFinished"))
        rs = x.get("matchResults") or []
        r = next((q for q in rs if q.get("resultTypeID") == 2), rs[-1] if rs else None)
        ts = x.get("matchDateTimeUTC")
        if not ts:
            continue
        t1, t2 = x.get("team1") or {}, x.get("team2") or {}
        out.append({"t": to_ms(ts if re.search(r"(Z|[+-]\d\d:?\d\d)$", ts) else ts + "Z"), "home": t1.get("teamName"), "away": t2.get("teamName"),
                    "hl": t1.get("teamIconUrl") or "", "al": t2.get("teamIconUrl") or "", "hs": str(r["pointsTeam1"]) if fin and r else "",
                    "as": str(r["pointsTeam2"]) if fin and r else "", "state": "post" if fin else "pre", "detail": "", "clock": "", "noTime": False, "rel": True})
    return [m for m in out if m["home"] and m["away"]]


# ---------- logos ----------
def team_logos(slug, lid):
    data = []

    def add(names, url):
        n = sorted({norm(x) for x in names if x} - {""})
        if url and n:
            data.append({"names": n, "url": url})

    if slug not in NO_ESPN:
        try:
            d = get(f"{ESPN}/site/v2/sports/soccer/{slug}/teams?limit=200")
            for x in (((d.get("sports") or [{}])[0].get("leagues") or [{}])[0].get("teams")) or []:
                t = x.get("team") or x
                add([t.get("displayName"), t.get("shortDisplayName"), t.get("name"), t.get("location")], espn_logo(t))
        except Exception:  # noqa: BLE001
            pass
    try:
        for x in sdb(f"lookup_all_teams.php?id={lid}").get("teams") or []:
            add([x.get("strTeam"), x.get("strTeamShort")] + str(x.get("strKeywords") or "").split(",") + str(x.get("strAlternate") or "").split(","), x.get("strBadge") or x.get("strTeamBadge"))
    except Exception:  # noqa: BLE001
        pass
    return data


def run(slug, lid):
    path = os.path.join(OUT, f"{slug}.json")
    old = {}
    try:
        old = json.load(open(path, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        pass
    lists, notes = [], []
    if slug not in NO_ESPN:
        try:
            lists.append(espn_schedule(slug))
            notes.append("espn ok")
        except Exception as e:  # noqa: BLE001
            notes.append(f"espn failed: {e}")
    if slug == "ger.1":
        try:
            lists.append(openliga())
            notes.append("openliga ok")
        except Exception as e:  # noqa: BLE001
            notes.append(f"openliga failed: {e}")
    try:
        lists.append(sdb_schedule(lid))
        notes.append("sdb ok")
    except Exception as e:  # noqa: BLE001
        notes.append(f"sdb failed: {e}")
    lo, hi = (NOW - 4 * 3600) * 1000, (NOW + (AHEAD_DAYS + 1) * 86400) * 1000
    schedule = [m for m in merge(lists) if m["state"] == "in" or lo <= m["t"] <= hi]
    schedule.sort(key=lambda m: m["t"])

    standings = []
    if slug not in NO_ESPN:
        try:
            standings = espn_standings(slug)
        except Exception as e:  # noqa: BLE001
            notes.append(f"espn standings failed: {e}")
    if not standings:
        try:
            standings = sdb_standings(lid)
        except Exception as e:  # noqa: BLE001
            notes.append(f"sdb standings failed: {e}")
    logos = team_logos(slug, lid)

    result = {
        "generated": int(time.time() * 1000), "league": slug,
        "schedule": schedule or old.get("schedule", []),
        "standings": standings or old.get("standings", []),
        "logos": logos or old.get("logos", []),
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{slug}: {len(schedule)} matches, {len(standings)} table rows, {len(logos)} logos ({'; '.join(notes)})")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    only = sys.argv[1:] or list(LEAGUES)
    for slug in only:
        try:
            run(slug, LEAGUES[slug])
        except Exception as e:  # noqa: BLE001
            print(f"{slug}: FAILED {e}")
