from datetime import date as date_cls, timedelta
from app.providers.base import BaseProvider, ProviderError
from app.professional import normalize_time, safe_score, state_of
from app.team_logos import espn_identity, nhl_identity, catalog_rows


class PublicSportsProvider(BaseProvider):
    """Unauthenticated public scoreboards. ESPN endpoints are unofficial and may change."""
    ESPN = "https://site.api.espn.com/apis/site/v2/sports"
    NHL = "https://api-web.nhle.com/v1"
    MLB = "https://statsapi.mlb.com/api/v1"

    # Explicit public league codes; never interpolate arbitrary URL fragments.
    SOCCER_LEAGUES = {
        "col.1":"Colombia Primera A", "eng.1":"Premier League",
        "esp.1":"La Liga", "ita.1":"Serie A", "ger.1":"Bundesliga",
        "fra.1":"Ligue 1", "uefa.champions":"UEFA Champions League",
        "bra.1":"Brasil Serie A",
    }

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

    @classmethod
    def soccer_code(cls, league):
        if league in cls.SOCCER_LEAGUES: return league
        return next((k for k,v in cls.SOCCER_LEAGUES.items() if v==league),None)

    def soccer_events(self, league, start, end=None):
        if league not in self.SOCCER_LEAGUES: raise ProviderError("Liga pública de fútbol no soportada.")
        start=self._date(start);end=self._date(end or start)
        if not 0 <= (date_cls.fromisoformat(end)-date_cls.fromisoformat(start)).days <= 6:
            raise ProviderError("El intervalo público debe ser de hasta siete días.")
        dates=start.replace("-","") if start==end else start.replace("-","")+"-"+end.replace("-","")
        data=self._get_dict(f"{self.ESPN}/soccer/{league}/scoreboard",{"dates":dates,"limit":150})
        rows=[]
        for e in data.get("events") or []:
            for c in (e.get("competitions") or [])[:1]:
                row=self._espn_competition(c,"football",league,e.get("name"))
                if row and row["external_id"]: rows.append(row)
        return rows

    def soccer_catalog(self, league):
        if league not in self.SOCCER_LEAGUES: raise ProviderError("Liga pública de fútbol no soportada.")
        return self._get_dict(f"{self.ESPN}/soccer/{league}/teams",{"limit":100})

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
                    draw=str((grouping.get("grouping") or {}).get("displayName") or "")
                    # Doubles have different identity and match structure; do not
                    # attribute a pair's performance to a single athlete.
                    if "singles" not in draw.casefold(): continue
                    for competition in grouping.get("competitions") or []:
                        normalized.append(self._espn_competition(competition, sport, league, event.get("name")))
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
        if len(competitors)!=2 or not all(isinstance(x,dict) for x in competitors): return None
        home = next((x for x in competitors if x.get("homeAway") == "home"), competitors[0])
        away = next((x for x in competitors if x.get("homeAway") == "away" and x is not home), None)
        if away is None: away=next((x for x in competitors if x is not home),None)
        if not home or not away: return None
        def name(c):
            return (c.get("team") or {}).get("displayName") or (c.get("athlete") or {}).get("displayName") or c.get("displayName")
        hname,aname=name(home),name(away)
        if not hname or not aname or hname==aname: return None
        status=(comp.get("status") or {}).get("type") or {}
        rawstatus=status.get("name") or status.get("description") or "scheduled"
        # Do not turn an abandoned/retired match into a completed normal match.
        special=any(x in (str(rawstatus)+" "+str(status.get("description",""))).lower() for x in ("retir","withdraw","walkover","cancel","abandon","postpon","suspend"))
        st="cancelled" if special else "status_final" if status.get("completed") else "status_in_progress" if status.get("state")=="in" else rawstatus
        result={
            "external_id":str(comp.get("id") or comp.get("uid") or ""),
            "source": f"espn_{sport}_{league}" if sport=="tennis" else f"espn_{sport}", "sport":sport,
            "league":PublicSportsProvider.SOCCER_LEAGUES[league] if sport=="football" else league.upper() if sport!="tennis" else f"{league.upper()} · {event_name or 'Circuito'}",
            "home_team":hname,"away_team":aname,"home_logo":espn_identity(home),"away_logo":espn_identity(away),
            "start_time":normalize_time(comp.get("date")),"status":st,"provider_event_name":event_name,
            "home_score":PublicSportsProvider._score(home.get("score")), "away_score":PublicSportsProvider._score(away.get("score"))
        }
        if sport=="tennis":
            # Scores expressed in sets, not points or games. Only publish
            # when both complete singles set lines were actually delivered.
            result["home_score"]=result["away_score"]=None
            if not special and state_of(st)=="finished":
                def sets(c):
                    raw=c.get("linescores") or c.get("lineScores") or []
                    return [safe_score(x.get("value")) if isinstance(x,dict) else None for x in raw]
                h,a=sets(home),sets(away)
                if h and len(h)==len(a) and 2<=len(h)<=5 and all(x is not None and y is not None and x!=y and 0<=x<=7 and 0<=y<=7 and ((max(x,y)==6 and min(x,y)<=4) or (max(x,y)==7 and min(x,y) in (5,6))) for x,y in zip(h,a)):
                    hw=sum(x>y for x,y in zip(h,a));aw=len(h)-hw
                    if max(hw,aw) in (2,3) and hw!=aw:
                        result.update(home_score=hw,away_score=aw,tennis_games=(sum(h),sum(a)))
        return result

    def mlb_range(self,start,end):
        start=self._date(start);end=self._date(end)
        if not 0 <= (date_cls.fromisoformat(end)-date_cls.fromisoformat(start)).days <= 6:
            raise ProviderError("El intervalo MLB debe ser de hasta siete días.")
        return self._mlb_events({"startDate":start,"endDate":end})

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
            return self._mlb_events({"date":date_value})
        raise ProviderError("Deporte no soportado por las fuentes públicas.")

    def _mlb_events(self,params):
        data = self._get_dict(f"{self.MLB}/schedule", {"sportId":1,"hydrate":"team",**params})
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

    def team_catalog(self,sport):
        sports={"nba":("basketball","nba"),"nfl":("football","nfl"),"nhl":("hockey","nhl"),"mlb":("baseball","mlb")}
        if sport not in sports: raise ProviderError("Catálogo no disponible para este deporte.")
        path,league=sports[sport]
        data=self._get_dict(f"{self.ESPN}/{path}/{league}/teams", {"limit":100})
        return catalog_rows(data,sport)

    def event_statistics(self, sport, event_id, tour=None, league=None):
        if not event_id:
            raise ProviderError("Debes indicar el ID del evento.")
        if sport=="football":
            code=self.soccer_code(league)
            if not code:raise ProviderError("Liga de fútbol público no soportada.")
            return self._get_dict(f"{self.ESPN}/soccer/{code}/summary",{"event":event_id})
        if sport == "nhl":
            return self._get_dict(f"{self.NHL}/gamecenter/{event_id}/boxscore")
        if sport == "mlb":
            return self._get_dict(f"{self.MLB}/game/{event_id}/boxscore")
        if sport in ("nba", "nfl", "tennis"):
            league = {"nba": ("basketball", "nba"), "nfl": ("football", "nfl"), "tennis": ("tennis", "wta" if tour == "wta" else "atp")}[sport]
            path, league_name = league
            return self._get_dict(f"https://site.api.espn.com/apis/site/v2/sports/{path}/{league_name}/summary", {"event": event_id})
        raise ProviderError("No hay endpoint de estadísticas para este deporte.")
