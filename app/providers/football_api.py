
import os

from app.providers.base import BaseProvider, ProviderError


class APIFootballProvider(BaseProvider):
    name = "api_football"
    BASE_URL = "https://v3.football.api-sports.io"

    def __init__(self):
        super().__init__()
        self.api_key = os.getenv("API_FOOTBALL_KEY")

    def _request(self, endpoint, params=None):
        if not self.api_key:
            raise ProviderError(
                "Falta configurar API_FOOTBALL_KEY."
            )

        from flask import has_app_context, current_app
        from datetime import datetime, timezone
        from app.v4data import quota
        if has_app_context() and not current_app.config.get("TESTING"):
            now=datetime.now(timezone.utc)
            try:
                quota(current_app.config["DATABASE_TARGET"],[("football-"+now.strftime("%Y-%m-%d"),80)],1)
            except ValueError as exc:
                raise ProviderError(str(exc)) from exc

        data = self.get(
            f"{self.BASE_URL}/{endpoint}",
            params=params or {},
            headers={
                "x-apisports-key": self.api_key
            }
        )

        if not isinstance(data, dict):
            raise ProviderError(
                "Respuesta inesperada de API-Football."
            )

        if data.get("errors"):
            # Classify known error keys; never expose response bodies or credentials.
            keys={str(k).lower() for k in data["errors"]} if isinstance(data["errors"],dict) else set()
            reason=("límite de solicitudes del proveedor" if keys & {"requests","rate_limit","ratelimit"} else
                    "restricción de plan o suscripción" if keys & {"plan","subscription","access"} else
                    "clave o autenticación" if keys & {"token","key","auth","authentication"} else
                    "filtros o parámetros" if keys & {"parameters","date","season","league","fixture"} else
                    "causa no identificada")
            raise ProviderError("API-Football rechazó la consulta: "+reason+".")

        result = data.get("response", [])

        if not isinstance(result, (list, dict)):
            raise ProviderError(
                "Formato de respuesta inesperado."
            )

        return result

    def get_fixtures(self, **params):
        return self._request("fixtures", params)

    def get_leagues(self, **params):
        return self._request("leagues", params)

    def get_fixture(self, fixture_id):
        if not fixture_id:
            raise ProviderError(
                "Debes indicar el ID del partido."
            )

        return self._request(
            "fixtures",
            {"id": fixture_id}
        )

    def get_fixture_statistics(self, fixture_id):
        return self._request("fixtures/statistics", {"fixture": fixture_id})

    def get_fixture_players(self, fixture_id):
        return self._request("fixtures/players", {"fixture": fixture_id})

    def get_team_statistics(self, league, season, team, date=None):
        params = {"league": league, "season": season, "team": team}
        if date:
            params["date"] = date
        return self._request("teams/statistics", params)

    def get_standings(self, league, season, team=None):
        params = {"league": league, "season": season}
        if team:
            params["team"] = team
        return self._request("standings", params)

    def get_players(self, **params):
        return self._request("players", params)
