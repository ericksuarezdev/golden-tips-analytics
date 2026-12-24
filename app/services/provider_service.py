from math import isfinite
from app.providers.registry import registry
from app.schemas.normalizer import (
    normalize_football_fixture,
    normalize_odds_event,
    normalize_odds
)


class ProviderService:
    def __init__(self, providers=None):
        self.registry = providers or registry

    def available_providers(self):
        return self.registry.available()

    def football_fixtures(self, **params):
        provider = self.registry.get("api_football")
        fixtures = provider.get_fixtures(**params)
        if not isinstance(fixtures,list):
            from app.providers.base import ProviderError
            raise ProviderError("Formato de fixtures no esperado.")

        return [
            normalized
            for item in fixtures
            if isinstance(item,dict) and (normalized := normalize_football_fixture(item)) is not None
        ]

    def sports(self, all_sports=False):
        provider = self.registry.get("the_odds_api")
        return provider.get_sports(all_sports=all_sports)

    def odds_events(self, sport, regions="us", markets="h2h"):
        provider = self.registry.get("the_odds_api")

        raw_events = provider.get_odds(
            sport=sport,
            regions=regions,
            markets=markets
        )

        if not isinstance(raw_events, list):
            from app.providers.base import ProviderError
            raise ProviderError("Respuesta de cuotas inesperada.")
        normalized_events = []
        normalized_odds = []

        for item in raw_events:
            if not isinstance(item,dict): continue
            event = normalize_odds_event(item)

            if event is None:
                continue

            normalized_events.append(event)

            odds_data = normalize_odds(item)

            if odds_data is None:
                continue

            for market_data in odds_data.get("odds", []):
                bookmaker = market_data.get("bookmaker") or "unknown"
                market = market_data.get("market") or "unknown"

                for outcome in market_data.get("outcomes", []):
                    if not isinstance(outcome,dict): continue
                    try:
                        decimal_odds = float(outcome.get("price"))
                    except (TypeError, ValueError):
                        continue

                    selection = outcome.get("name")

                    if not isfinite(decimal_odds) or decimal_odds <= 1 or not selection:
                        continue

                    point=outcome.get("point")
                    if point is not None:
                        try: point=float(point)
                        except (TypeError,ValueError): continue
                        if not isfinite(point): continue
                    normalized_odds.append({
                        "external_event_id": event["external_id"],
                        "bookmaker": bookmaker,
                        "market": market,
                        "selection": selection,
                        "decimal_odds": decimal_odds,
                        "point": point,
                        "provider_updated_at": market_data.get("provider_updated_at")
                    })

        return {
            "events": normalized_events,
            "odds": normalized_odds
        }


provider_service = ProviderService()



