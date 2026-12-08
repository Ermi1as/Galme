"""Galmee football proxy: one small, cached JSON API for the app's Football tab.

Why: browsers block most football APIs (CORS) or the phone's network may not reach them.
This server fetches the data for you (ESPN first, TheSportsDB as backup), caches it,
and returns one simple format with CORS enabled.

Run locally:  uvicorn app:app --host 0.0.0.0 --port 7860
"""
import asyncio
import datetime as dt
import time
from typing import Any, Awaitable, Callable

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Galmee football proxy")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])

# league key used by the app -> TheSportsDB league id
LEAGUES = {
    "eth.1": 4959,           # Ethiopian Premier League
    "eng.1": 4328,           # English Premier League
    "uefa.champions": 4480,  # UEFA Champions League
    "ger.1": 4331,           # Bundesliga
    "esp.1": 4335,           # La Liga
    "ita.1": 4332,           # Serie A
}
ESPN = "https://site.api.espn.com/apis"
SDB = "https://www.thesportsdb.com/api/v1/json/3"
SCHEDULE_TTL = 60       # seconds
STANDINGS_TTL = 600

_cache: dict[str, tuple[float, Any]] = {}
_client = httpx.AsyncClient(timeout=10, headers={"User-Agent": "Mozilla/5.0 galmee-football"}, follow_redirects=True)


async def cached(key: str, ttl: int, fn: Callable[[], Awaitable[Any]]) -> Any:
    now = time.time()
    hit = _cache.get(key)
    if hit and hit[0] > now:
        return hit[1]
    try:
        data = await fn()
    except Exception:
        if hit:  # serve stale data if the upstream is down
            return hit[1]
        raise
    _cache[key] = (now + ttl, data)
    return data


async def get_json(url: str) -> Any:
    r = await _client.get(url)
    r.raise_for_status()
    return r.json()


def _ms(iso: str) -> int:
    return int(dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)


async def espn_schedule(slug: str, start: dt.date, end: dt.date) -> list[dict]:
    url = f"{ESPN}/site/v2/sports/soccer/{slug}/scoreboard?dates={start:%Y%m%d}-{end:%Y%m%d}&limit=300"
    out = []
    for e in (await get_json(url)).get("events", []):
        comp = (e.get("competitions") or [{}])[0]
        cps = comp.get("competitors") or []
        home = next((c for c in cps if c.get("homeAway") == "home"), cps[0] if cps else {})
        away = next((c for c in cps if c.get("homeAway") == "away"), cps[1] if len(cps) > 1 else {})
        st = (e.get("status") or {}).get("type") or {}
        try:
            t = _ms(e["date"])
        except Exception:
            continue
        h, a = home.get("team") or {}, away.get("team") or {}
        if not h.get("displayName") or not a.get("displayName"):
            continue
        out.append({
            "t": t, "home": h["displayName"], "away": a["displayName"],
            "hl": h.get("logo", ""), "al": a.get("logo", ""),
            "hs": home.get("score"), "as": away.get("score"),
            "state": st.get("state", "pre"),
            "detail": st.get("shortDetail") or st.get("description") or "",
            "clock": (e.get("status") or {}).get("displayClock", ""),
        })
    return out


def _sdb_event(e: dict) -> dict | None:
    if not e.get("strHomeTeam") or not e.get("strAwayTeam") or not e.get("dateEvent"):
        return None
    has_time = bool(e.get("strTime")) and e["strTime"] != "00:00:00"
    try:
        t = _ms(f'{e["dateEvent"]}T{e["strTime"][:8] if has_time else "12:00:00"}' + ("Z" if has_time else "+00:00"))
    except Exception:
        return None
    done = e.get("intHomeScore") not in (None, "")
    return {
        "t": t, "home": e["strHomeTeam"], "away": e["strAwayTeam"],
        "hl": e.get("strHomeTeamBadge") or "", "al": e.get("strAwayTeamBadge") or "",
        "hs": e.get("intHomeScore") if done else "", "as": e.get("intAwayScore") if done else "",
        "state": "post" if done else "pre", "detail": e.get("strStatus") or "", "clock": "", "noTime": not has_time,
    }


def _seasons() -> list[str]:
    y = dt.date.today().year
    return [f"{y}-{y + 1}", f"{y - 1}-{y}", f"{y}"]


async def sdb_schedule(league_id: int) -> list[dict]:
    for se in _seasons():
        data = await get_json(f"{SDB}/eventsseason.php?id={league_id}&s={se}")
        evs = [x for x in (_sdb_event(e) for e in (data.get("events") or [])) if x]
        if evs:
            return evs
    out: list[dict] = []
    for ep in ("eventspastleague", "eventsnextleague"):
        try:
            data = await get_json(f"{SDB}/{ep}.php?id={league_id}")
            out += [x for x in (_sdb_event(e) for e in (data.get("events") or [])) if x]
        except Exception:
            pass
    return out


def window_or_nearest(items: list[dict], start: dt.date, end: dt.date) -> list[dict]:
    items = sorted({(m["home"], m["away"], m["t"]): m for m in items}.values(), key=lambda m: m["t"])
    t0 = int(dt.datetime.combine(start, dt.time.min, dt.timezone.utc).timestamp() * 1000)
    t1 = int(dt.datetime.combine(end, dt.time.max, dt.timezone.utc).timestamp() * 1000)
    win = [m for m in items if t0 <= m["t"] <= t1]
    if win:
        return win
    now = int(time.time() * 1000)  # league break: last 10 + next 10
    return [m for m in items if m["t"] < now][-10:] + [m for m in items if m["t"] >= now][:10]


@app.get("/")
async def root():
    return {"ok": True, "leagues": list(LEAGUES), "endpoints": ["/api/schedule?league=eng.1", "/api/standings?league=eng.1"]}


@app.get("/api/schedule")
async def schedule(league: str = Query(...), back: int = 8, ahead: int = 10):
    if league not in LEAGUES:
        raise HTTPException(404, "unknown league")
    today = dt.date.today()
    start, end = today - dt.timedelta(days=back), today + dt.timedelta(days=ahead)

    async def load():
        try:
            items = await espn_schedule(league, start, end)
            if items:
                return window_or_nearest(items, start, end)
        except Exception:
            pass
        return window_or_nearest(await sdb_schedule(LEAGUES[league]), start, end)

    try:
        return await cached(f"fx:{league}:{back}:{ahead}", SCHEDULE_TTL, load)
    except Exception as e:
        raise HTTPException(502, f"upstream error: {e}")


async def espn_standings(slug: str) -> list[dict]:
    data = await get_json(f"{ESPN}/v2/sports/soccer/{slug}/standings")
    entries: list = []

    def walk(n: Any):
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
        logos = team.get("logos") or [{}]
        rows.append({"team": team.get("displayName", ""), "logo": logos[0].get("href", ""), "rank": st.get("rank"),
                     "p": st.get("gamesPlayed"), "w": st.get("wins"), "d": st.get("ties"), "l": st.get("losses"),
                     "gd": st.get("pointDifferential"), "pts": st.get("points")})
    rows.sort(key=lambda r: ((r["rank"] or 99), -(r["pts"] or 0)))
    return rows


async def sdb_standings(league_id: int) -> list[dict]:
    for se in _seasons():
        data = await get_json(f"{SDB}/lookuptable.php?l={league_id}&s={se}")
        t = data.get("table") or []
        if t:
            return [{"team": r.get("strTeam"), "logo": r.get("strBadge") or r.get("strTeamBadge") or "",
                     "rank": int(r.get("intRank") or 0), "p": r.get("intPlayed"), "w": r.get("intWin"),
                     "d": r.get("intDraw"), "l": r.get("intLoss"), "gd": r.get("intGoalDifference"),
                     "pts": r.get("intPoints")} for r in t]
    return []


@app.get("/api/standings")
async def standings(league: str = Query(...)):
    if league not in LEAGUES:
        raise HTTPException(404, "unknown league")

    async def load():
        try:
            rows = await espn_standings(league)
            if rows:
                return rows
        except Exception:
            pass
        return await sdb_standings(LEAGUES[league])

    try:
        return await cached(f"st:{league}", STANDINGS_TTL, load)
    except Exception as e:
        raise HTTPException(502, f"upstream error: {e}")
