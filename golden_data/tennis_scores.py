"""Official Odds API score-enabled tennis tournaments, not an unrestricted feed.

Keys reviewed 2026-12-30 against
https://the-odds-api.com/sports-odds-data/sports-apis
Only use keys explicitly marked Scores & Results. Preserve the full tournament
key and the numeric provider score; the feed does not establish a unit such as
sets, games, or points for every tournament. Do not derive winners or train a
model from these values until their semantics are validated.
"""
TENNIS_SCORE_KEYS = (
    "tennis_atp_canadian_open", "tennis_atp_china_open",
    "tennis_atp_cincinnati_open", "tennis_atp_japan_open",
    "tennis_atp_shanghai_masters", "tennis_atp_swiss_indoors",
    "tennis_atp_us_open", "tennis_atp_vienna_open",
    "tennis_atp_washington_open", "tennis_wta_canadian_open",
    "tennis_wta_china_open", "tennis_wta_cincinnati_open",
    "tennis_wta_guadalajara_open", "tennis_wta_monterrey_open",
    "tennis_wta_ningbo_open", "tennis_wta_pan_pacific_open",
    "tennis_wta_singapore_open", "tennis_wta_us_open",
    "tennis_wta_washington_open", "tennis_wta_wuhan_open",
)
