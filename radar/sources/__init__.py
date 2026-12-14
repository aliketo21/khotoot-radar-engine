from .worldbank import WorldBankWDI
from .unhcr import UNHCRPopulation
from .gdelt import GdeltTimeline
from .ucdp import UCDPBattleDeaths, UCDPGedCountryYear
from .energy import EmberYearly
from .wikidata import WikidataCountries
from .pageviews import WikipediaPageviews
from .bluesky import BlueskyProbe
from .sipri import SipriMilex
from .rss import IraqiNewsRSS
from .expansion import (UCDPPrioACD, OWIDCO2, NASAGistemp, EpochAIModels, WBCommodityPrices,
                        ECBExchangeRates, ArxivAICounts)

REGISTRY = {c.meta.source_id: c for c in [
    WorldBankWDI, UNHCRPopulation, GdeltTimeline, UCDPBattleDeaths, UCDPGedCountryYear,
    EmberYearly, WikidataCountries, WikipediaPageviews, BlueskyProbe, SipriMilex, IraqiNewsRSS,
    UCDPPrioACD, OWIDCO2, NASAGistemp, EpochAIModels, WBCommodityPrices, ECBExchangeRates, ArxivAICounts]}
# Sources that may run in the PUBLIC engine (public data, redistribution allowed)
PUBLIC_OK = {k for k, c in REGISTRY.items() if c.meta.classification == "public"
             and c.meta.redistribution in ("allowed", "attribution-required")}
