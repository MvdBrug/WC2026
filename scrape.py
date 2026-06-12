#!/usr/bin/env python3
"""
Scrapes the Navigator Gas World Cup 2026 leaderboard from kicktipp.com
and writes data/scores.json for the leaderboard app.

Kicktipp requires a login cookie for private groups.
Set KICKTIPP_EMAIL and KICKTIPP_PASSWORD as GitHub Actions secrets.
"""

import os
import json
import sys
from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup

BASE_URL  = "https://www.kicktipp.com"
GROUP     = "navigator-gas-world-cup-2026"
LOGIN_URL = f"{BASE_URL}/info/profil/login"
RANKING_URL = f"{BASE_URL}/{GROUP}/rangliste"
OVERVIEW_URL = f"{BASE_URL}/{GROUP}/tippuebersicht"

EMAIL    = os.environ.get("KICKTIPP_EMAIL", "")
PASSWORD = os.environ.get("KICKTIPP_PASSWORD", "")


def login(session: requests.Session) -> bool:
    """Log in to kicktipp and return True on success."""
    if not EMAIL or not PASSWORD:
        print("⚠️  No credentials set — trying public access")
        return False

    # Get the login page first (for any CSRF token)
    r = session.get(LOGIN_URL, timeout=15)
    soup = BeautifulSoup(r.text, "html.parser")

    # Find hidden inputs (kicktipp uses a simple form post)
    payload = {"kennung": EMAIL, "passwort": PASSWORD}
    hidden = soup.find_all("input", {"type": "hidden"})
    for h in hidden:
        if h.get("name"):
            payload[h["name"]] = h.get("value", "")

    r2 = session.post(LOGIN_URL, data=payload, timeout=15, allow_redirects=True)
    # Check we're logged in (kicktipp redirects to /info/profil/uebersicht on success)
    success = "logout" in r2.text.lower() or "abmelden" in r2.text.lower()
    print("✅ Logged in" if success else "❌ Login failed — check credentials")
    return success


def scrape_ranking(session: requests.Session) -> list[dict]:
    """Scrape the rangliste (ranking) page and return list of participant dicts."""
    r = session.get(RANKING_URL, timeout=15)
    soup = BeautifulSoup(r.text, "html.parser")

    # Kicktipp ranking table has class "ranking" or similar
    # The table rows contain: rank, name, total points, points per round
    participants = []

    # Try multiple possible table selectors kicktipp uses
    table = (
        soup.find("table", {"id": "ranking"}) or
        soup.find("table", class_="rankingTable") or
        soup.find("table", class_="kicktipp-table") or
        soup.find("table")  # fallback: first table
    )

    if not table:
        print("❌ No table found on ranking page. Page may require login.")
        print("Page content (first 500 chars):", r.text[:500])
        return []

    rows = table.find_all("tr")
    for row in rows:
        cells = row.find_all(["td", "th"])
        if not cells or len(cells) < 3:
            continue

        # Skip header rows
        if cells[0].name == "th":
            continue

        try:
            rank_text = cells[0].get_text(strip=True)
            if not rank_text.isdigit():
                continue

            rank = int(rank_text)

            # Name is usually in the 2nd cell, may contain an <a> tag
            name_cell = cells[1]
            name = name_cell.get_text(strip=True)

            # Points — last numeric cell
            pts_text = cells[-1].get_text(strip=True).replace(".", "").replace(",", "")
            pts = int(pts_text) if pts_text.lstrip("-").isdigit() else 0

            # Some kicktipp layouts have today's / last-round points in cell[2]
            today_pts = 0
            if len(cells) >= 4:
                t = cells[2].get_text(strip=True).replace(".", "").replace(",", "")
                if t.lstrip("-").isdigit():
                    today_pts = int(t)

            participants.append({
                "rank":      rank,
                "name":      name,
                "total":     pts,
                "todayPts":  today_pts,
            })
        except (ValueError, IndexError):
            continue

    print(f"✅ Scraped {len(participants)} participants from ranking page")
    return participants


def scrape_overview(session: requests.Session) -> list[dict]:
    """
    Fallback: scrape the tippuebersicht (overview) page.
    This page lists all players with total points in a table.
    """
    r = session.get(OVERVIEW_URL, timeout=15)
    soup = BeautifulSoup(r.text, "html.parser")

    participants = []
    table = soup.find("table")
    if not table:
        print("❌ No table on overview page either.")
        return []

    rows = table.find_all("tr")
    rank = 1
    for row in rows:
        cells = row.find_all("td")
        if not cells or len(cells) < 2:
            continue
        try:
            name = cells[0].get_text(strip=True)
            pts_text = cells[-1].get_text(strip=True).replace(".", "").replace(",","")
            if not name or not pts_text.lstrip("-").isdigit():
                continue
            participants.append({
                "rank":     rank,
                "name":     name,
                "total":    int(pts_text),
                "todayPts": 0,
            })
            rank += 1
        except (ValueError, IndexError):
            continue

    participants.sort(key=lambda x: x["total"], reverse=True)
    for i, p in enumerate(participants):
        p["rank"] = i + 1

    print(f"✅ Scraped {len(participants)} participants from overview page")
    return participants


def load_existing_history(path: str) -> dict:
    """Load existing scores.json to preserve historical data."""
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"history": [], "participants": []}


def build_output(participants: list[dict], existing: dict) -> dict:
    """
    Merge today's snapshot into the running history.
    history is a list of { date, scores: {name: pts} } entries.
    """
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    history = existing.get("history", [])

    # Build today's snapshot: { name: total }
    today_snapshot = {p["name"]: p["total"] for p in participants}

    # Remove any existing entry for today (idempotent re-runs)
    history = [h for h in history if h["date"] != today]
    history.append({"date": today, "scores": today_snapshot})
    history.sort(key=lambda h: h["date"])

    # Compute rank changes vs yesterday
    if len(history) >= 2:
        prev_scores = history[-2]["scores"]
        prev_ranked = sorted(prev_scores.items(), key=lambda x: x[1], reverse=True)
        prev_rank_map = {name: i + 1 for i, (name, _) in enumerate(prev_ranked)}
    else:
        prev_rank_map = {}

    for p in participants:
        prev = prev_rank_map.get(p["name"], p["rank"])
        p["rankChange"] = prev - p["rank"]  # positive = moved up

    return {
        "updatedAt":    datetime.now(timezone.utc).isoformat(),
        "today":        today,
        "participants": participants,
        "history":      history,
    }


def main():
    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/125.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })

    login(session)

    participants = scrape_ranking(session)
    if not participants:
        participants = scrape_overview(session)

    if not participants:
        print("❌ No data scraped — aborting without writing file.")
        sys.exit(1)

    out_path = "data/scores.json"
    os.makedirs("data", exist_ok=True)
    existing = load_existing_history(out_path)
    output = build_output(participants, existing)

    with open(out_path, "w") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"✅ Written {out_path} — {len(participants)} participants, {len(output['history'])} days of history")


if __name__ == "__main__":
    main()
