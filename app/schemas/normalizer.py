from app.team_logos import image_url


def normalize_football_fixture(item):
    fixture = item.get("fixture") or {}
    league = item.get("league") or {}
    teams = item.get("teams") or {}
    home = teams.get("home") or {}
    away = teams.get("away") or {}

    if not fixture.get("id") or not home.get("name") or not away.get("name"):
        return None

    return {
        "external_id": str(fixture["id"]),
        "source": "api_football",
        "sport": "football",
        "league": league.get("name") or "Unknown",
        "home_team": home["name"],
        "away_team": away["name"],
        "home_logo": image_url(home.get("logo")),
        "away_logo": image_url(away.get("logo")),
        "start_time": fixture.get("date"),
        "status": (fixture.get("status") or {}).get("short") or "scheduled",
        "home_score": (item.get("goals") or {}).get("home"),
        "away_score": (item.get("goals") or {}).get("away")
    }


def normalize_odds_event(item):
    if not item.get("id"):
        return None

    return {
        "external_id": str(item["id"]),
        "source": "the_odds_api",
        "sport": item.get("sport_key"),
        "league": item.get("sport_title"),
        "home_team": item.get("home_team"),
        "away_team": item.get("away_team"),
        "start_time": item.get("commence_time"),
        "status": "scheduled"
    }


def normalize_odds(item):
    event = normalize_odds_event(item)

    if event is None:
        return None

    bookmakers = item.get("bookmakers") or []
    normalized_markets = []

    for bookmaker in bookmakers:
        for market in bookmaker.get("markets") or []:
            normalized_markets.append({
                "bookmaker": bookmaker.get("title"),
                "market": market.get("key"),
                "provider_updated_at": market.get("last_update") or bookmaker.get("last_update"),
                "outcomes": market.get("outcomes") or []
            })

    event["odds"] = normalized_markets

    return event
