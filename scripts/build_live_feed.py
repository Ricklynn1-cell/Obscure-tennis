#!/usr/bin/env python3
"""Fetch and normalize public ESPN scoreboards for OBSCURE BETS THAT PAY.

This feed is scores/status only. It never invents bookmaker prices.
"""
import datetime as dt
import json
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

FEEDS = [
    ("tennis", "ATP", "https://site.api.espn.com/apis/site/v2/sports/tennis/atp/scoreboard?limit=100"),
    ("tennis", "WTA", "https://site.api.espn.com/apis/site/v2/sports/tennis/wta/scoreboard?limit=100"),
    ("hockey", "NHL", "https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard?limit=100"),
    ("soccer", "Premier League", "https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard?limit=100"),
    ("soccer", "La Liga", "https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/scoreboard?limit=100"),
    ("soccer", "Serie A", "https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/scoreboard?limit=100"),
    ("soccer", "Champions League", "https://site.api.espn.com/apis/site/v2/sports/soccer/uefa.champions/scoreboard?limit=100"),
    ("american", "NFL", "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?limit=100"),
]

def parse_time(value):
    if not value:
        return None
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None

def normalize_event(event, sport, league, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    comp = (event.get("competitions") or [{}])[0]
    competitors = comp.get("competitors") or []
    home = next((x for x in competitors if x.get("homeAway") == "home"), competitors[0] if competitors else {})
    away = next((x for x in competitors if x.get("homeAway") == "away"), competitors[1] if len(competitors) > 1 else {})
    if not home or not away:
        return None

    status = comp.get("status") or event.get("status") or {}
    status_type = status.get("type") or {}
    raw_state = str(status_type.get("state") or "unknown").lower()
    home_score, away_score = home.get("score"), away.get("score")
    has_score = home_score not in (None, "") and away_score not in (None, "")
    detail = status_type.get("shortDetail") or status_type.get("detail") or status_type.get("name") or ""
    display_clock = status.get("displayClock") or ""
    period = status.get("period")
    clock = str(detail or display_clock or "").strip()
    start = event.get("date") or ""
    parsed_start = parse_time(start)

    # A LIVE label requires provider state=in, both scores, and an explicit
    # clock/period detail. A past kickoff alone is never evidence of live play.
    verified_live = raw_state == "in" and has_score and bool(clock)
    if verified_live:
        state = "in"
    elif raw_state == "post":
        state = "post"
    elif raw_state == "pre" and parsed_start and parsed_start > now:
        state = "pre"
    elif raw_state == "in":
        state = "in_unverified"
    else:
        state = "unknown"

    teams = []
    for side in (home, away):
        team = side.get("team") or {}
        teams.append(team.get("displayName") or team.get("name") or side.get("displayName") or "Unknown")
    return {
        "id": str(event.get("id") or ""),
        "sport": sport,
        "league": league,
        "home": teams[0],
        "away": teams[1],
        "homeScore": str(home_score) if has_score else None,
        "awayScore": str(away_score) if has_score else None,
        "hasScore": bool(has_score),
        "state": state,
        "verifiedLive": bool(verified_live),
        "clock": clock if verified_live else "",
        "statusDetail": str(detail),
        "date": start,
    }

def fetch_feed(sport, league, url):
    request = urllib.request.Request(url, headers={
        "User-Agent": "ObscureBetsThatPay/2.0",
        "Accept": "application/json",
    })
    with urllib.request.urlopen(request, timeout=25) as response:
        payload = json.load(response)
    return [row for event in payload.get("events", [])
            if (row := normalize_event(event, sport, league)) is not None]

def main():
    all_rows, errors, successful = [], [], []
    # Fetch scoreboards concurrently so a slow league cannot consume most of
    # the five-minute refresh window before the remaining sports are queried.
    with ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
        futures = {
            pool.submit(fetch_feed, sport, league, url): (sport, league)
            for sport, league, url in FEEDS
        }
        for future in as_completed(futures):
            sport, league = futures[future]
            try:
                rows = future.result()
                all_rows.extend(rows)
                successful.append(league)
                print(f"{league}: normalized {len(rows)} events")
            except Exception as exc:
                errors.append(f"{league}: {exc}")
                print(f"Feed error: {league}: {exc}")

    # Do not publish an empty or wholly failed snapshot over a good feed.
    if not successful:
        raise SystemExit("All scoreboard feeds failed; refusing to publish.")
    payload = {
        "schemaVersion": 2,
        "provider": "ESPN public scoreboard",
        "updatedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "successfulFeeds": successful,
        "errors": errors,
        "events": all_rows,
    }
    with open("live-scores.json", "w", encoding="utf-8") as handle:
        json.dump(payload, handle, separators=(",", ":"), ensure_ascii=False)
    print(f"Published {len(all_rows)} normalized events; {len(errors)} feed errors.")

if __name__ == "__main__":
    main()
