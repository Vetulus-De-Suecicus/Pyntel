"""Centralized API endpoint templates used across the project.

Each constant is a format string and expects specific fields:
- ZKILL_KILLS_URL: id, page
- ZKILL_CHAR_MONTH_URL: id, year, month, page
- ZKILL_KILLID_URL: id
- ESI_KILLMAIL_URL: id, hash
- ZKILL_STATS_URL: id
- ESI_CORP_URL: id
- ESI_TYPE_URL: id
- ESI_GROUP_URL: id
- ESI_ALLIANCE_URL: id
- UNIVERSE_IDS_URL: (POST body contains names; params may include datasource)
- HEADERS: standard headers for requests
"""

ZKILL_KILLS_URL = "https://zkillboard.com/api/kills/characterID/{id}/page/{page}/"
ZKILL_CHAR_MONTH_URL = "https://zkillboard.com/api/characterID/{id}/year/{year}/month/{month}/page/{page}/"
ZKILL_KILLID_URL = "https://zkillboard.com/api/killID/{id}/"
ESI_KILLMAIL_URL = "https://esi.evetech.net/latest/killmails/{id}/{hash}/"
ZKILL_STATS_URL = "https://zkillboard.com/api/stats/characterID/{id}/"
ESI_CORP_URL = "https://esi.evetech.net/latest/corporations/{id}/"
ESI_TYPE_URL = "https://esi.evetech.net/latest/universe/types/{id}/"
ESI_GROUP_URL = "https://esi.evetech.net/latest/universe/groups/{id}/"
ESI_ALLIANCE_URL = "https://esi.evetech.net/latest/alliances/{id}/"
UNIVERSE_IDS_URL = "https://esi.evetech.net/latest/universe/ids/"
HEADERS = {
    "User-Agent": "pyntel-apipaths/1.0",
    "Accept": "application/json",
    "Email": "vetulusmontanis@gmail.com"
}