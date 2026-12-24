from app.providers.football_api import APIFootballProvider
from app.providers.odds_api import TheOddsAPIProvider


class ProviderRegistry:
    def __init__(self):
        self._providers = {
            "api_football": APIFootballProvider,
            "the_odds_api": TheOddsAPIProvider
        }

    def get(self, name):
        provider = self._providers.get(name)

        if provider is None:
            raise ValueError(f"Proveedor desconocido: {name}")

        return provider()

    def available(self):
        return list(self._providers.keys())


registry = ProviderRegistry()
