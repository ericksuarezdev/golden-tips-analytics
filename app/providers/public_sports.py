from datetime import date as date_cls
from app.providers.base import BaseProvider, ProviderError
from app.professional import normalize_time, safe_score
from app.team_logos import espn_identity, nhl_identity, catalog_rows


class PublicSportsProvider(BaseProvider):
    """Unauthenticated public scoreboards. ESPN endpoints are unofficial and may change."""
    ESPN = "https://site.api.espn.com/apis/site/v2/sports"
    NHL = "https://api-web.nhle.com/v1"
    MLB = "https://statsapi.mlb.com/api/v1"

    ESPN_LEAGUES = {
        "nba": ("basketball", "nba"),
        "nfl": ("football", "nfl"),
        "tennis_atp": ("tennis", "atp"),
        "tennis_wta": ("tennis", "wta"),
    }

    def _get_dict(self, url, params=None):
        data = self.get(url, params=params or {})
        if not isinstance(data, dict):
            raise ProviderError("El proveedor devolvió una respuesta no válida.")
        return data

    @staticmethod
    def _date(value):
        if not value:
            return date_cls.today().isoformat()
        try:
            date_cls.fromisoformat(value)
        except ValueError as exc:
            raise ProviderError("Fecha inválida. Usa YYYY-MM-DD.") from exc
        return value

    def _espn_events(self, sport, date_value, tour=None):
        league_key = f"tennis_{(tour or 'atp').lower()}" if sport == "tennis" else sport
        if league_key not in self.ESPN_LEAGUES:
            raise ProviderError("Deporte o circuito no soportado por ESPN.")
        sport_path, league = self.ESPN_LEAGUES[league_key]
        data = self._get_dict(f"{self.ESPN}/{sport_path}/{league}/scoreboard", {"dates": date_value.replace('-', '')})
        events = data.get("events") or []
        normalized = []
        for event in events:
            if sport == "tennis":
                # Tennis scoreboard groups matches inside tournament events.
                for grouping in event.get("groupings") or []:
                    for competition in grouping.get("competitions") or []:
                        normalized.append(self._espn_competition(competition, sport, league, grouping.get("grouping", {}).get("displayName")))
            else:
                competitions = event.get("competitions") or []
                if competitions:
                    normalized.append(self._espn_competition(competitions[0], sport, league, event.get("name")))
        return [item for item in normalized if item]

    @staticmethod
    def _score(value):
        try:
            return safe_score(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _espn_competition(comp, sport, league, event_name=None):
        competitors = comp.get("competitors") or []
        home = next((x for x in competitors if x.get("homeAway") == "home"), None)
        away = next((x for x in competitors if x.get("homeAway") == "away"), None)
        if not home and len(competitors) > 0: home = competitors[0]
        if not away and len(competitors) > 1: away = competitors[1]
        if not home or not away: return None
        status = (comp.get("status") or {}).get("type") or {}
        return {
            "external_id": str(comp.get("id") or comp.get("uid") or ""),
            "source": f"espn_{sport}_{league}" if sport == "tennis" else f"espn_{sport}", "sport": sport,
            "league": league.upper() if sport != "tennis" else f"ATP/WTA {league.upper()}",
            "home_team": (home.get("team") or {}).get("displayName") or home.get("athlete", {}).get("displayName") or home.get("displayName") or "TBD",
            "away_team": (away.get("team") or {}).get("displayName") or away.get("athlete", {}).get("displayName") or away.get("displayName") or "TBD",
            "home_logo": espn_identity(home), "away_logo": espn_identity(away),
            "start_time": normalize_time(comp.get("date")),
            "status": "status_final" if status.get("completed") else "status_in_progress" if status.get("state")=="in" else status.get("name") or status.get("description") or "scheduled",
            "provider_event_name": event_name,
            "home_score": PublicSportsProvider._score(home.get("score")),
            "away_score": PublicSportsProvider._score(away.get("score")),
        }

    def events(self, sport, date_value=None, tour=None):
        date_value = self._date(date_value)
        if sport in ("nba", "nfl"):
            return self._espn_events(sport, date_value)
        if sport == "tennis":
            if tour and tour.lower() not in ("atp", "wta"):
                raise ProviderError("tour debe ser atp o wta.")
            tours = [tour.lower()] if tour else ["atp", "wta"]
            output = []
            for item in tours:
                output.extend(self._espn_events("tennis", date_value, item))
            return output
        if sport == "nhl":
            data = self._get_dict(f"{self.NHL}/score/{date_value}")
            output = []
            for game in data.get("games") or []:
                home = game.get("homeTeam") or {}; away = game.get("awayTeam") or {}
                game_id = game.get("id")
                if not game_id: continue
                output.append({
                    "external_id": str(game_id), "source": "nhl_public_api", "sport": "nhl",
                    "league": "NHL", "home_team": home.get("name", {}).get("default") or " ".join(str(home.get(k,{}).get("default","")) for k in ("placeName","commonName")).strip() or home.get("abbrev","TBD"),
                    "away_team": away.get("name", {}).get("default") or " ".join(str(away.get(k,{}).get("default","")) for k in ("placeName","commonName")).strip() or away.get("abbrev","TBD"),
                    "home_logo": nhl_identity(home), "away_logo": nhl_identity(away),
                    "start_time": normalize_time(game.get("startTimeUTC")), "status": game.get("gameState") or "scheduled",
                    "home_score": home.get("score"), "away_score": away.get("score")
                })
            return output
        if sport == "mlb":
            data = self._get_dict(f"{self.MLB}/schedule", {"sportId": 1, "date": date_value, "hydrate": "team"})
            output = []
            for day in data.get("dates") or []:
                for game in day.get("games") or []:
                    teams = game.get("teams") or {}; home = teams.get("home", {}).get("team", {}); away = teams.get("away", {}).get("team", {})
                    game_id = game.get("gamePk")
                    if not game_id: continue
                    output.append({
                        "external_id": str(game_id), "source": "mlb_stats_api", "sport": "mlb",
                        "league": "MLB", "home_team": home.get("name", "TBD"), "away_team": away.get("name", "TBD"),
                        "home_logo": espn_identity({"team":home}), "away_logo": espn_identity({"team":away}),
                        "start_time": normalize_time(game.get("gameDate")), "status": (game.get("status") or {}).get("detailedState", "scheduled"),
                        "home_score": teams.get("home",{}).get("score"), "away_score": teams.get("away",{}).get("score")
                    })
            return output
        raise ProviderError("Deporte no soportado por las fuentes públicas.")

    def team_catalog(self,sport):
        sports={"nba":("basketball","nba"),"nfl":("football","nfl"),"nhl":("hockey","nhl"),"mlb":("baseball","mlb")}
        if sport not in sports: raise ProviderError("Catálogo no disponible para este deporte.")
        path,league=sports[sport]
        data=self._get_dict(f"{self.ESPN}/{path}/{league}/teams", {"limit":100})
        return catalog_rows(data,sport)

    def event_statistics(self, sport, event_id, tour=None):
        if not event_id:
            raise ProviderError("Debes indicar el ID del evento.")
        if sport == "nhl":
            return self._get_dict(f"{self.NHL}/gamecenter/{event_id}/landing")
        if sport == "mlb":
            return self._get_dict(f"{self.MLB}/game/{event_id}/boxscore")
        if sport in ("nba", "nfl", "tennis"):
            league = {"nba": ("basketball", "nba"), "nfl": ("football", "nfl"), "tennis": ("tennis", "wta" if tour == "wta" else "atp")}[sport]
            path, league_name = league
            return self._get_dict(f"https://site.api.espn.com/apis/site/v2/sports/{path}/{league_name}/summary", {"event": event_id})
        raise ProviderError("No hay endpoint de estadísticas para este deporte.")
