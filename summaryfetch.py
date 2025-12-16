#!/usr/bin/env python3
"""Lightweight summary fetcher to minimize API calls.

Usage:
    python summaryfetch.py <character_id>

Makes a single zKill stats request and prints selected fields as JSON.
"""
import json
import sys
import time
from typing import Optional

import requests

ZKILL_STATS_URL = "https://zkillboard.com/api/stats/characterID/{id}/"


def fetch_zkill_stats(character_id: int, timeout: float = 8.0) -> Optional[dict]:
    headers = {"User-Agent": "pyntel-summaryfetch/1.0", "Accept": "application/json"}
    url = ZKILL_STATS_URL.format(id=character_id)
    try:
        time.sleep(1.0)
        r = requests.get(url, headers=headers, timeout=timeout)
    except requests.RequestException as e:
        return {"error": f"network: {e}"}
    if not r.ok:
        return {"error": f"http {r.status_code}"}
    try:
        return r.json()
    except ValueError:
        return {"error": "invalid json"}


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    if not argv:
        print(json.dumps({"error": "character_id required"}))
        return 2
    try:
        cid = int(argv[0])
    except ValueError:
        print(json.dumps({"error": "invalid character_id"}))
        return 2
    stats = fetch_zkill_stats(cid) or {}
    # Select a few useful summary fields to keep payload small
    info = stats.get("info", {}) if isinstance(stats, dict) else {}
    out = {
        "character_id": cid,
        "name": info.get("name") or info.get("l_name"),
        "shipsDestroyed": stats.get("shipsDestroyed"),
        "shipsLost": stats.get("shipsLost"),
        "iskDestroyed": stats.get("iskDestroyed"),
        "iskLost": stats.get("iskLost"),
        "soloKills": stats.get("soloKills"),
        "dangerRatio": stats.get("dangerRatio"),
    }
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
import requests
from apipaths import ZKILL_KILLS_URL, ZKILL_CHAR_MONTH_URL, ZKILL_KILLID_URL, ESI_KILLMAIL_URL, ZKILL_STATS_URL, ESI_CORP_URL, ESI_TYPE_URL, ESI_GROUP_URL, ESI_ALLIANCE_URL
from typing import Optional

def _resolve_corporation_name(corp_id: int, timeout: float = 5.0, debug: bool = False) -> Optional[str]:
    """Resolve a corporation ID to its name via ESI.

    Returns the corporation name on success, or None on failure.
    """
    if corp_id is None:
        return None
    url = ESI_CORP_URL.format(id=corp_id)
    params = {"datasource": "tranquility"}
    headers = {"User-Agent": "getzkillboard-script/1.0 (+https://github.com/)", "Accept": "application/json"}
    try:
        r = requests.get(url, params=params, headers=headers, timeout=timeout)
        if debug:
            print(f"DEBUG: ESI corp lookup URL: {r.request.method} {r.request.url}")
            print(f"DEBUG: response status: {r.status_code}")
        if not r.ok:
            return None
        data = r.json()
        return data.get("name")
    except requests.RequestException:
        return None

def print_summary(stats: dict) -> None:
    """Print a compact human-friendly summary of commonly useful stats."""
    info = stats.get("info", {})
    name = info.get("name") or info.get("l_name") or f"ID {info.get('id')}"
    print(f"zKillboard summary for: {name}")

    # Current corporation (if present in zKill's info)
    corp_id = info.get("corporationID") or info.get("corporation_id")
    if corp_id:
        corp_name = _resolve_corporation_name(corp_id) or str(corp_id)
        print(f"  Current corporation: {corp_name} ({corp_id})")

    # Top corporation from topAllTime (if present)
    top_all = stats.get("topAllTime") or []
    top_corp_name = None
    top_corp_kills = None
    for entry in top_all:
        if entry.get("type") == "corporation":
            data = entry.get("data") or []
            if data:
                top = data[0]
                top_corp_id = top.get("corporationID") or top.get("corporation_id")
                top_corp_kills = top.get("kills")
                if top_corp_id:
                    top_corp_name = _resolve_corporation_name(top_corp_id) or str(top_corp_id)
            break
    if top_corp_name:
        print(f"  Top corporation (all time): {top_corp_name} ({top_corp_kills} kills)")

    ships_destroyed = stats.get("shipsDestroyed")
    ships_lost = stats.get("shipsLost")
    isk_destroyed = stats.get("iskDestroyed")
    isk_lost = stats.get("iskLost")
    solo_kills = stats.get("soloKills")
    danger_ratio = stats.get("dangerRatio")

    if ships_destroyed is not None:
        print(f"  Ships destroyed: {ships_destroyed}")
    if ships_lost is not None:
        print(f"  Ships lost:      {ships_lost}")
    if isk_destroyed is not None:
        print(f"  ISK destroyed:   {isk_destroyed}")
    if isk_lost is not None:
        print(f"  ISK lost:        {isk_lost}")
    if solo_kills is not None:
        print(f"  Solo kills:      {solo_kills}")
    if danger_ratio is not None:
        print(f"  Danger ratio:    {danger_ratio}")