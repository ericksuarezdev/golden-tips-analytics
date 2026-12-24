import os
from app.providers.base import BaseProvider, ProviderError


class TheOddsAPIProvider(BaseProvider):
    name = "the_odds_api"
    BASE_URL = "https://api.the-odds-api.com/v4"

    def __init__(self):
        super().__init__()
        self.api_key = os.getenv("THE_ODDS_API_KEY") or os.getenv("ODDS_API_KEY")

    def _request(self, endpoint, params=None):
        if not self.api_key:
            raise ProviderError("Falta configurar THE_ODDS_API_KEY.")

        query = dict(params or {})
        query["apiKey"] = self.api_key

        from flask import has_app_context, current_app
        from datetime import datetime, timezone
        from app.v4data import quota
        if has_app_context() and not current_app.config.get("TESTING"):
            now=datetime.now(timezone.utc)
            try:
                if endpoint.strip("/")!="sports":
                    cost=len(str(query.get("regions","us")).split(","))*len(str(query.get("markets","h2h")).split(","))
                    quota(current_app.config["DATABASE_TARGET"],[("odds-"+now.strftime("%Y-%m-%d"),15),("odds-"+now.strftime("%Y-%m"),450)],cost)
            except ValueError as exc:
                raise ProviderError(str(exc)) from exc

        return self.get(
            f"{self.BASE_URL}/{endpoint}",
            params=query
        )

    def get_sports(self, all_sports=False):
        return self._request(
            "sports/",
            {"all": str(all_sports).lower()}
        )

    def get_odds(
        self,
        sport,
        regions="us",
        markets="h2h",
        odds_format="decimal"
    ):
        if not sport:
            raise ProviderError("Debes indicar el deporte.")

        return self._request(
            f"sports/{sport}/odds/",
            {
                "regions": regions,
                "markets": markets,
                "oddsFormat": odds_format
            }
        )
