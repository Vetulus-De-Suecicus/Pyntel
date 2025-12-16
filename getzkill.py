#!/usr/bin/env python3
"""Simple helper to fetch the latest kill for a character from zKillboard.

Usage:
    python "Human Code/getzkill.py" 96629752 --full

By default prints a compact JSON summary for the latest kill on page 1.
Use --full to fetch the full killmail payload from zKillboard's killID API.
Use --page1-only to fetch only from page 1 (no month scanning).
"""
import argparse
import datetime as dt
import json
import sys
from typing import Optional, Tuple
import requests
import time
from getcharacter import fetch_character_ids
from evalcyno import CYNOGROUP_SUBSTRINGS, CYNOTYPE_NAME_SUBSTRINGS, CYNOTYPE_EXPLICIT
from apipaths import ( 
    ZKILL_KILLS_URL,
    ZKILL_CHAR_MONTH_URL,
    ZKILL_KILLID_URL,
    ESI_KILLMAIL_URL,
    ESI_TYPE_URL,
    ESI_GROUP_URL,
    ZKILL_STATS_URL,
    HEADERS,
    ESI_ALLIANCE_URL,
)

# Global throttle seconds between HTTP requests
THROTTLE_SECONDS: float = 1.0

def _sleep_throttle():
    try:
        if THROTTLE_SECONDS and THROTTLE_SECONDS > 0:
            time.sleep(THROTTLE_SECONDS)
    except Exception:
        pass


def _iter_monthly_kills(character_id: int, year: int, month: int, timeout: float = 8.0):
    """Yield kill summaries for the given character within a specific year/month across pages."""
    page = 1
    while True:
        url = ZKILL_CHAR_MONTH_URL.format(id=character_id, year=year, month=month, page=page)
        try:
            _sleep_throttle()
            r = requests.get(url, headers=HEADERS, timeout=timeout)
        except requests.RequestException as e:
            print(f"Network error fetching zKill {year}-{month:02d} page {page}: {e}", file=sys.stderr)
            return
        if r.status_code == 404:
            # no more pages
            return
        if not r.ok:
            print(f"zKillboard returned HTTP {r.status_code} for {url}", file=sys.stderr)
            return
        try:
            arr = r.json()
        except ValueError:
            print("Invalid JSON from zKillboard", file=sys.stderr)
            return
        if not isinstance(arr, list) or not arr:
            return
        for item in arr:
            yield item
        page += 1


def _coerce_kill_id(item) -> Optional[int]:
    if isinstance(item, dict):
        return item.get("killmail_id") or item.get("killID") or item.get("kill_id")
    if isinstance(item, int):
        return item
    if isinstance(item, str) and item.isdigit():
        return int(item)
    return None


def fetch_latest_kill_summary(character_id: int, timeout: float = 8.0, fallback_months: int = 6) -> Optional[dict]:
    """Find the latest killmail summary for a character by scanning current month, then going back.

    zKill no longer supports orderDirection/limit; this method queries year/month pages and
    selects the latest kill by killmail_time where available, otherwise by max killmail_id.
    """
    # Use timezone-aware UTC datetime to avoid deprecation warnings
    now = dt.datetime.now(dt.timezone.utc)
    y, m = now.year, now.month

    

    def pick_latest(candidates):
        # Prefer newest by killmail_time, fallback to max killmail_id
        def km_time(item):
            km = item.get("killmail_time") if isinstance(item, dict) else None
            if km:
                try:
                    return dt.datetime.fromisoformat(km.replace("Z", "+00:00"))
                except Exception:
                    return None
            return None

        with_time = [(km_time(it), it) for it in candidates]
        with_time = [x for x in with_time if x[0] is not None]
        if with_time:
            with_time.sort(key=lambda x: x[0], reverse=True)
            return with_time[0][1]
        # fallback: by kill id
        with_ids = [(_coerce_kill_id(it), it) for it in candidates]
        with_ids = [x for x in with_ids if x[0] is not None]
        if with_ids:
            with_ids.sort(key=lambda x: x[0], reverse=True)
            return with_ids[0][1]
        return None

    # Search current month then step back up to fallback_months
    for step in range(fallback_months + 1):
        yy = y
        mm = m - step
        while mm <= 0:
            yy -= 1
            mm += 12
        candidates = list(_iter_monthly_kills(character_id, yy, mm, timeout=timeout))
        if not candidates:
            continue
        latest = pick_latest(candidates)
        if latest:
            return latest

    # As a final fallback, check page 1 of generic kills and pick max by id.
    return fetch_latest_kill_from_page1(character_id, timeout=timeout)


def fetch_latest_kill_from_page1(character_id: int, timeout: float = 8.0) -> Optional[dict]:
    """Fetch only page 1 from zKillboard generic kills API and return the newest by killmail_id."""
    url = ZKILL_KILLS_URL.format(id=character_id, page=1)
    try:
        _sleep_throttle()
        r = requests.get(url, headers=HEADERS, timeout=timeout)
    except requests.RequestException:
        return None
    if not r.ok:
        return None
    try:
        arr = r.json()
    except ValueError:
        return None
    if not isinstance(arr, list) or not arr:
        return None
    max_pair: Tuple[Optional[int], Optional[dict]] = (None, None)
    for it in arr:
        kid = _coerce_kill_id(it)
        if kid is None:
            continue
        if max_pair[0] is None or kid > max_pair[0]:
            max_pair = (kid, it if isinstance(it, dict) else {"killmail_id": kid})
    return max_pair[1]


def fetch_full_kill_from_zkill(kill_id: int, timeout: float = 8.0) -> Optional[dict]:
    """Fetch zKill's /api/killID/{id}/ and return a normalized killmail dict (or None)."""
    url = ZKILL_KILLID_URL.format(id=kill_id)
    try:
        _sleep_throttle()
        r = requests.get(url, headers=HEADERS, timeout=timeout)
    except requests.RequestException as e:
        print(f"Network error fetching zKill killID: {e}", file=sys.stderr)
        return None

    if not r.ok:
        print(f"zKill killID endpoint returned HTTP {r.status_code}", file=sys.stderr)
        return None

    try:
        arr = r.json()
    except ValueError:
        print("Invalid JSON from zKill killID endpoint", file=sys.stderr)
        return None

    if not isinstance(arr, list) or not arr:
        return None

    elem = arr[0]
    # zKill often wraps the payload under 'killmail'
    if isinstance(elem, dict) and "killmail" in elem and isinstance(elem["killmail"], dict):
        return elem["killmail"]
    # sometimes the element *is* the killmail already
    if isinstance(elem, dict) and ("victim" in elem or "killmail_time" in elem):
        return elem
    return None


def fetch_full_kill_from_esi(kill_id: int, kill_hash: str, timeout: float = 8.0) -> Optional[dict]:
    url = ESI_KILLMAIL_URL.format(id=kill_id, hash=kill_hash)
    try:
        _sleep_throttle()
        r = requests.get(url, headers=HEADERS, timeout=timeout)
    except requests.RequestException as e:
        print(f"Network error fetching ESI killmail: {e}", file=sys.stderr)
        return None
    if not r.ok:
        print(f"ESI killmail endpoint returned HTTP {r.status_code}", file=sys.stderr)
        return None
    try:
        return r.json()
    except ValueError:
        print("Invalid JSON from ESI killmail endpoint", file=sys.stderr)
        return None


def fetch_zkill_stats(character_id: int, timeout: float = 8.0) -> Optional[dict]:
    """Fetch zKillboard stats for a character ID and return JSON or an error dict."""
    url = ZKILL_STATS_URL.format(id=character_id)
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout)
    except requests.RequestException as e:
        return {"error": f"network: {e}"}
    if not r.ok:
        return {"error": f"http {r.status_code}"}
    try:
        return r.json()
    except ValueError:
        return {"error": "invalid json"}


def _resolve_type_name(type_id: Optional[int], timeout: float = 8.0) -> Optional[str]:
    if not type_id:
        return None
    url = ESI_TYPE_URL.format(id=type_id)
    try:
        _sleep_throttle()
        r = requests.get(url, headers=HEADERS, timeout=timeout)
        if not r.ok:
            return None
        data = r.json()
        name = data.get("name")
        return name
    except requests.RequestException:
        return None
    except ValueError:
        return None


def fetch_latest_attacker_and_victim_ships(character_id: int, timeout: float = 8.0) -> Tuple[Optional[int], Optional[int]]:
    """Return (attacker_ship_type_id_for_character, victim_ship_type_id_for_latest_kill).

    Uses latest killmail for the character, fetches full payload, then extracts the
    attacker entry for the given character and the victim's ship_type_id.
    """
    summary = fetch_latest_kill_summary(character_id, timeout=timeout)
    if not summary:
        return None, None
    kill_id = summary.get("killmail_id") or summary.get("killID") or summary.get("kill_id")
    zkb = summary.get("zkb") or {}
    khash = zkb.get("hash")
    if not kill_id:
        return None, None
    full = fetch_full_kill_from_zkill(kill_id, timeout=timeout)
    if not full and khash:
        full = fetch_full_kill_from_esi(kill_id, khash, timeout=timeout)
    if not full:
        return None, None
    attackers = full.get("attackers", [])
    victim = full.get("victim", {})
    my_att = next((a for a in attackers if a.get("character_id") == character_id), None)
    a_ship = my_att.get("ship_type_id") if my_att else None
    v_ship = victim.get("ship_type_id")
    return a_ship, v_ship


def fetch_victim_cyno_kills(character_id: int, window_spec: str = "7d", timeout: float = 8.0) -> list:
    """Return a list of killmails in which the given character was the victim
    AND the victim ship is cyno-capable per evalcyno within the window.
    """
    def parse_window(spec: str) -> dt.timedelta:
        s = spec.strip().lower()
        if s.endswith("h"):
            return dt.timedelta(hours=int(s[:-1]))
        if s.endswith("d"):
            return dt.timedelta(days=int(s[:-1]))
        if s.endswith("w"):
            return dt.timedelta(weeks=int(s[:-1]))
        if s.endswith("m"):
            return dt.timedelta(days=int(s[:-1]) * 30)
        return dt.timedelta(hours=int(s))

    cutoff = dt.datetime.now(dt.timezone.utc) - parse_window(window_spec)
    now = dt.datetime.now(dt.timezone.utc)
    window_days = (now - cutoff).days
    months_span = max(1, (window_days // 28) + 1)
    months_to_check = []
    y, m = now.year, now.month
    for i in range(months_span):
        yy = y
        mm = m - i
        while mm <= 0:
            yy -= 1
            mm += 12
        months_to_check.append((yy, mm))

    

    def is_cyno_capable(type_id: Optional[int]) -> bool:
        if type_id is None:
            return False
        type_url = ESI_TYPE_URL.format(id=type_id)
        try:
            _sleep_throttle()
            tr = requests.get(type_url, headers=HEADERS, timeout=timeout)
            if not tr.ok:
                return False
            tdata = tr.json()
        except requests.RequestException:
            return False
        name = (tdata.get("name") or "").strip()
        group_id = tdata.get("group_id")
        if name in CYNOTYPE_EXPLICIT:
            return True
        lname = name.lower()
        for sub in CYNOTYPE_NAME_SUBSTRINGS:
            if sub.lower() in lname:
                return True
        if group_id:
            g_url = ESI_GROUP_URL.format(id=group_id)
            try:
                _sleep_throttle()
                gr = requests.get(g_url, headers=HEADERS, timeout=timeout)
                if gr.ok:
                    gdata = gr.json()
                    gname = (gdata.get("name") or "").lower()
                    for sub in CYNOGROUP_SUBSTRINGS:
                        if sub.lower() in gname:
                            return True
            except requests.RequestException:
                pass
        return False

    results = []
    for yy, mm in months_to_check:
        for item in _iter_monthly_kills(character_id, yy, mm, timeout=timeout):
            kid = _coerce_kill_id(item)
            zkb = item.get("zkb", {}) if isinstance(item, dict) else {}
            khash = zkb.get("hash")
            if not kid:
                continue
            full = fetch_full_kill_from_zkill(kid, timeout=timeout)
            if not full and khash:
                full = fetch_full_kill_from_esi(kid, khash, timeout=timeout)
            if not full:
                continue
            kt = full.get("killmail_time")
            try:
                kt_dt = dt.datetime.fromisoformat(kt.replace("Z", "+00:00"))
            except Exception:
                continue
            if kt_dt < cutoff:
                continue
            victim = full.get("victim", {})
            if victim.get("character_id") != character_id:
                continue
            v_ship = victim.get("ship_type_id")
            if is_cyno_capable(v_ship):
                results.append({
                    "killmail_id": kid,
                    "killmail_time": kt,
                    "victim_ship_type_id": v_ship,
                })
    return results


def fetch_attacker_cyno_kills(character_id: int, window_spec: str = "7d", timeout: float = 8.0) -> list:
    """Return a list of killmails in which the given character participated as an attacker
    AND the character's own attacker `ship_type_id` is cyno-capable per evalcyno.

    window_spec supports formats like "72h", "7d", "1w", "1m" (month approximated as 30 days).
    Each external HTTP request is throttled by 1 second to avoid rate limits.
    """
    def parse_window(spec: str) -> dt.timedelta:
        s = spec.strip().lower()
        if s.endswith("h"):
            return dt.timedelta(hours=int(s[:-1]))
        if s.endswith("d"):
            return dt.timedelta(days=int(s[:-1]))
        if s.endswith("w"):
            return dt.timedelta(weeks=int(s[:-1]))
        if s.endswith("m"):
            return dt.timedelta(days=int(s[:-1]) * 30)
        return dt.timedelta(hours=int(s))

    cutoff = dt.datetime.now(dt.timezone.utc) - parse_window(window_spec)

    # Determine months to check covering the window
    now = dt.datetime.now(dt.timezone.utc)
    window_days = (now - cutoff).days
    months_span = max(1, (window_days // 28) + 1)
    months_to_check = []
    y, m = now.year, now.month
    for i in range(months_span):
        yy = y
        mm = m - i
        while mm <= 0:
            yy -= 1
            mm += 12
        months_to_check.append((yy, mm))

    headers = {"User-Agent": "pyntel-getzkill/1.0", "Accept": "application/json"}

    def is_cyno_capable(type_id: Optional[int]) -> bool:
        if type_id is None:
            return False
        type_url = ESI_TYPE_URL.format(id=type_id)
        try:
            _sleep_throttle()
            tr = requests.get(type_url, headers=headers, timeout=timeout)
            if not tr.ok:
                return False
            tdata = tr.json()
        except requests.RequestException:
            return False
        name = (tdata.get("name") or "").strip()
        group_id = tdata.get("group_id")
        if name in CYNOTYPE_EXPLICIT:
            return True
        lname = name.lower()
        for sub in CYNOTYPE_NAME_SUBSTRINGS:
            if sub.lower() in lname:
                return True
        if group_id:
            g_url = ESI_GROUP_URL.format(id=group_id)
            try:
                _sleep_throttle()
                gr = requests.get(g_url, headers=headers, timeout=timeout)
                if gr.ok:
                    gdata = gr.json()
                    gname = (gdata.get("name") or "").lower()
                    for sub in CYNOGROUP_SUBSTRINGS:
                        if sub.lower() in gname:
                            return True
            except requests.RequestException:
                pass
        return False

    results = []
    for yy, mm in months_to_check:
        for item in _iter_monthly_kills(character_id, yy, mm, timeout=timeout):
            kid = _coerce_kill_id(item)
            zkb = item.get("zkb", {}) if isinstance(item, dict) else {}
            khash = zkb.get("hash")
            if not kid:
                continue
            # fetch full killmail
            full = fetch_full_kill_from_zkill(kid)
            if not full and khash:
                full = fetch_full_kill_from_esi(kid, khash)
            if not full:
                continue
            kt = full.get("killmail_time")
            try:
                kt_dt = dt.datetime.fromisoformat(kt.replace("Z", "+00:00"))
            except Exception:
                continue
            if kt_dt < cutoff:
                continue
            attackers = full.get("attackers", [])
            # Find attacker record for our character
            my_att = next((a for a in attackers if a.get("character_id") == character_id), None)
            if not my_att:
                continue
            my_ship = my_att.get("ship_type_id")
            if is_cyno_capable(my_ship):
                results.append({
                    "killmail_id": kid,
                    "killmail_time": kt,
                    "attacker_ship_type_id": my_ship,
                })
    return results


def _resolve_character_id(arg: str) -> Optional[int]:
    if arg.isdigit():
        try:
            return int(arg)
        except ValueError:
            return None
    ids = fetch_character_ids(arg)
    return ids[0] if ids else None


def main(argv=None):
    p = argparse.ArgumentParser(description="Fetch latest zKill for a character")
    p.add_argument("character", type=str, nargs="?", default="96629752", help="Eve character ID or exact character name")
    p.add_argument("--full", action="store_true", help="Fetch full killmail payload")
    p.add_argument("--fallback-months", type=int, default=6, help="How many previous months to search if current month has no kills")
    p.add_argument("--page1-only", action="store_true", help="Only fetch from page 1 of zKill (skip month scanning)")
    p.add_argument("--scan-cyno-window", type=str, default=None, help="Scan timeframe for cyno-capable ships, e.g. 72h, 7d, 1m")
    p.add_argument("--attacker-cyno-window", type=str, default=None, help="Scan timeframe specifically for attacker cyno ships for this character")
    p.add_argument("--victim-cyno-window", type=str, default=None, help="Scan timeframe specifically for victim cyno ships when this character was the victim")
    p.add_argument("--throttle-seconds", type=float, default=1.0, help="Seconds to sleep before each HTTP request (0 to disable)")
    p.add_argument("--stats-only", action="store_true", help="Output only compact stats fields for the character")
    args = p.parse_args(argv)

    # Configure global throttle from CLI
    try:
        global THROTTLE_SECONDS
        THROTTLE_SECONDS = float(args.throttle_seconds)
    except Exception:
        THROTTLE_SECONDS = 1.0

    character_id = _resolve_character_id(str(args.character))
    if not character_id:
        print("Could not resolve character to ID. Ensure exact name or numeric ID.", file=sys.stderr)
        return 2

    # Stats-only mode: fetch and print selected stats and exit.
    if args.stats_only:
        try:
            stats = fetch_zkill_stats(character_id)
        except Exception:
            stats = None
        out = {
            "character_id": character_id,
        }
        # Initialize fields
        out["kd_text"] = None
        out["kd_ratio"] = None
        out["gangRatio_percent"] = None
        out["recent_month_shipsDestroyed"] = None
        out["recent_month"] = None
        out["most_engaged_alliance_id"] = None
        out["most_engaged_alliance_name"] = None
        out["most_engaged_alliance_count"] = None
        try:
            if isinstance(stats, dict) and not stats.get("error"):
                ships_destroyed = stats.get("shipsDestroyed")
                ships_lost = stats.get("shipsLost")
                if isinstance(ships_destroyed, (int, float)) and isinstance(ships_lost, (int, float)):
                    out["kd_text"] = f"{int(ships_destroyed)}/{int(ships_lost)}"
                    out["kd_ratio"] = (float(ships_destroyed) / float(ships_lost)) if ships_lost != 0 else None
                gr = stats.get("gangRatio")
                if isinstance(gr, (int, float)):
                    out["gangRatio_percent"] = round(float(gr), 2)
                months = stats.get("months") or stats.get("recent") or {}
                if isinstance(months, dict) and months:
                    latest_key = sorted(months.keys())[-1]
                    latest_month = months.get(latest_key) or {}
                    val = latest_month.get("shipsDestroyed") if isinstance(latest_month, dict) else None
                    if isinstance(val, (int, float)):
                        out["recent_month_shipsDestroyed"] = int(val)
                        out["recent_month"] = latest_key
                # Most engaged alliance
                top_lists = stats.get("topAllTime") or stats.get("topLists") or []
                most_alliance_id = None
                most_alliance_count = -1
                for entry in top_lists if isinstance(top_lists, list) else []:
                    etype = entry.get("type") if isinstance(entry, dict) else None
                    if etype and etype.lower() == "alliance":
                        for d in entry.get("data", []):
                            aid = d.get("id") or d.get("alliance_id") or d.get("allianceID")
                            cnt = d.get("count") or d.get("kills") or d.get("value")
                            if isinstance(aid, int) and isinstance(cnt, (int, float)) and cnt > most_alliance_count:
                                most_alliance_id = aid
                                most_alliance_count = int(cnt)
                if most_alliance_id is None and isinstance(stats.get("alliances"), dict):
                    for k, v in stats.get("alliances").items():
                        try:
                            aid = int(k); cnt = int(v)
                            if cnt > most_alliance_count:
                                most_alliance_id = aid; most_alliance_count = cnt
                        except Exception:
                            continue
                if most_alliance_id:
                    out["most_engaged_alliance_id"] = most_alliance_id
                    out["most_engaged_alliance_count"] = most_alliance_count if most_alliance_count >= 0 else None
                    try:
                        _sleep_throttle()
                        ar = requests.get(ESI_ALLIANCE_URL.format(id=most_alliance_id), headers=HEADERS, timeout=8.0)
                        if ar.ok:
                            out["most_engaged_alliance_name"] = (ar.json().get("name") or None)
                    except requests.RequestException:
                        pass
        except Exception:
            pass
        print(json.dumps(out, indent=2, default=str))
        return 0

    if args.page1_only:
        summary = fetch_latest_kill_from_page1(character_id)
    else:
        summary = fetch_latest_kill_summary(character_id, fallback_months=args.fallback_months)
    if not summary:
        print("No recent kills found for that character.")
        return 2

    # extract id and hash where available
    kill_id = summary.get("killmail_id") or summary.get("killID") or summary.get("kill_id")
    zkb = summary.get("zkb") or {}
    khash = zkb.get("hash")

    out = {
        "character_id": character_id,
        "summary": summary,
    }

    if args.full:
        if not kill_id:
            print("Cannot determine kill id from summary; cannot fetch full killmail.", file=sys.stderr)
        else:
            # Prefer zKill, fallback to ESI using the hash
            full = fetch_full_kill_from_zkill(kill_id)
            if not full and khash:
                full = fetch_full_kill_from_esi(kill_id, khash)
            out["full_killmail"] = full

    # Latest attacker/victim ship names for the latest kill
    a_ship_id, v_ship_id = fetch_latest_attacker_and_victim_ships(character_id)
    out["latest_attacker_ship_type_id"] = a_ship_id
    out["latest_victim_ship_type_id"] = v_ship_id
    out["latest_attacker_ship_name"] = _resolve_type_name(a_ship_id)
    out["latest_victim_ship_name"] = _resolve_type_name(v_ship_id)

    # Add selected zKill stats: K:D, gangRatio %, recent month shipsDestroyed
    # Initialize keys so they are present even if stats fetch fails
    out.setdefault("kd_text", None)
    out.setdefault("kd_ratio", None)
    out.setdefault("gangRatio_percent", None)
    out.setdefault("recent_month_shipsDestroyed", None)
    out.setdefault("recent_month", None)
    out.setdefault("most_engaged_alliance_id", None)
    out.setdefault("most_engaged_alliance_name", None)
    out.setdefault("most_engaged_alliance_count", None)
    try:
        stats = fetch_zkill_stats(character_id)
        if isinstance(stats, dict) and not stats.get("error"):
            ships_destroyed = stats.get("shipsDestroyed")
            ships_lost = stats.get("shipsLost")
            if isinstance(ships_destroyed, (int, float)) and isinstance(ships_lost, (int, float)) and ships_lost is not None:
                # Represent K:D as a string "dest/lost" and numeric ratio when possible
                out["kd_text"] = f"{int(ships_destroyed)}/{int(ships_lost)}"
                try:
                    out["kd_ratio"] = (float(ships_destroyed) / float(ships_lost)) if ships_lost != 0 else None
                except Exception:
                    out["kd_ratio"] = None
            # gangRatio as percentage
            gr = stats.get("gangRatio")
            if isinstance(gr, (int, float)):
                out["gangRatio_percent"] = round(float(gr), 2)
            # recent month shipsDestroyed: pick latest key from months map
            months = stats.get("months") or stats.get("recent") or {}
            if isinstance(months, dict) and months:
                try:
                    # keys typically like "2025-12"
                    latest_key = sorted(months.keys())[-1]
                    latest_month = months.get(latest_key) or {}
                    val = latest_month.get("shipsDestroyed") if isinstance(latest_month, dict) else None
                    if isinstance(val, (int, float)):
                        out["recent_month_shipsDestroyed"] = int(val)
                        out["recent_month"] = latest_key
                except Exception:
                    pass
            # Most engaged alliance: use top lists from stats if available
            # Prefer all-time alliance interactions if present
            top_lists = stats.get("topAllTime") or stats.get("topLists") or []
            most_alliance_id = None
            most_alliance_count = -1
            try:
                # top_lists could be a list of dicts; look for entries keyed by 'alliance'
                # Some schemas have e.g. {"type": "alliance", "data": [{"id": 9900..., "count": 42}, ...]}
                for entry in top_lists if isinstance(top_lists, list) else []:
                    etype = entry.get("type") if isinstance(entry, dict) else None
                    if etype and etype.lower() == "alliance":
                        data = entry.get("data") or []
                        for d in data:
                            aid = d.get("id") or d.get("alliance_id") or d.get("allianceID")
                            cnt = d.get("count") or d.get("kills") or d.get("value")
                            if isinstance(aid, int) and isinstance(cnt, (int, float)):
                                if cnt > most_alliance_count:
                                    most_alliance_count = int(cnt)
                                    most_alliance_id = aid
                # Fallback: some versions provide 'alliances' map directly
                if most_alliance_id is None:
                    alliances_map = stats.get("alliances") if isinstance(stats.get("alliances"), dict) else None
                    if alliances_map:
                        # pick max by count
                        for k, v in alliances_map.items():
                            try:
                                aid = int(k)
                                cnt = int(v)
                                if cnt > most_alliance_count:
                                    most_alliance_count = cnt
                                    most_alliance_id = aid
                            except Exception:
                                continue
            except Exception:
                pass
            if most_alliance_id:
                out["most_engaged_alliance_id"] = most_alliance_id
                out["most_engaged_alliance_count"] = most_alliance_count if most_alliance_count >= 0 else None
                # Resolve alliance name via ESI
                try:
                    _sleep_throttle()
                    ar = requests.get(ESI_ALLIANCE_URL.format(id=most_alliance_id), headers=HEADERS, timeout=8.0)
                    if ar.ok:
                        aname = (ar.json().get("name") or None)
                        if aname:
                            out["most_engaged_alliance_name"] = aname
                except requests.RequestException:
                    pass
    except Exception:
        # ignore stats errors silently to keep main output resilient
        pass

    # Optional: scan for cyno-capable hulls within a configurable timeframe (generic)
    if args.scan_cyno_window:
        def parse_window(spec: str) -> dt.timedelta:
            s = spec.strip().lower()
            if s.endswith("h"):
                val = int(s[:-1])
                return dt.timedelta(hours=val)
            if s.endswith("d"):
                val = int(s[:-1])
                return dt.timedelta(days=val)
            if s.endswith("w"):
                val = int(s[:-1])
                return dt.timedelta(weeks=val)
            if s.endswith("m"):
                val = int(s[:-1])
                # approximate month as 30 days for scanning purposes
                return dt.timedelta(days=val * 30)
            # default assume hours
            return dt.timedelta(hours=int(s))

        cutoff = dt.datetime.now(dt.timezone.utc) - parse_window(args.scan_cyno_window)
        findings = []

        # Check current and previous month for coverage
        now = dt.datetime.now(dt.timezone.utc)
        # Determine how many months we may need to inspect based on window length
        window_days = (dt.datetime.now(dt.timezone.utc) - cutoff).days
        months_span = max(1, (window_days // 28) + 1)
        months_to_check = []
        y, m = now.year, now.month
        for i in range(months_span):
            yy = y
            mm = m - i
            while mm <= 0:
                yy -= 1
                mm += 12
            months_to_check.append((yy, mm))

        

        def is_cyno_capable(type_id: Optional[int]) -> bool:
            if type_id is None:
                return False
            # Fetch type name and group; apply substring + explicit lists
            type_url = ESI_TYPE_URL.format(id=type_id)
            try:
                _sleep_throttle()
                tr = requests.get(type_url, headers=HEADERS, timeout=8.0)
                if not tr.ok:
                    return False
                tdata = tr.json()
            except requests.RequestException:
                return False
            name = (tdata.get("name") or "").strip()
            group_id = tdata.get("group_id")
            if name in CYNOTYPE_EXPLICIT:
                return True
            lname = name.lower()
            for sub in CYNOTYPE_NAME_SUBSTRINGS:
                if sub.lower() in lname:
                    return True
            if group_id:
                g_url = ESI_GROUP_URL.format(id=group_id)
                try:
                    _sleep_throttle()
                    gr = requests.get(g_url, headers=HEADERS, timeout=8.0)
                    if gr.ok:
                        gdata = gr.json()
                        gname = (gdata.get("name") or "").lower()
                        for sub in CYNOGROUP_SUBSTRINGS:
                            if sub.lower() in gname:
                                return True
                except requests.RequestException:
                    pass
            return False

        for yy, mm in months_to_check:
            for item in _iter_monthly_kills(character_id, yy, mm, timeout=8.0):
                kid = _coerce_kill_id(item)
                zkb = item.get("zkb", {}) if isinstance(item, dict) else {}
                khash = zkb.get("hash")
                if not kid:
                    continue
                # Need full killmail
                full = fetch_full_kill_from_zkill(kid)
                if not full and khash:
                    full = fetch_full_kill_from_esi(kid, khash)
                if not full:
                    continue
                kt = full.get("killmail_time")
                try:
                    kt_dt = dt.datetime.fromisoformat(kt.replace("Z", "+00:00"))
                except Exception:
                    continue
                if kt_dt < cutoff:
                    continue
                victim = full.get("victim", {})
                attackers = full.get("attackers", [])
                v_ship = victim.get("ship_type_id")
                a_ship_types = [a.get("ship_type_id") for a in attackers]
                cyno_roles = []
                if is_cyno_capable(v_ship):
                    cyno_roles.append("victim")
                for stid in a_ship_types:
                    if is_cyno_capable(stid):
                        cyno_roles.append("attacker")
                        break
                if cyno_roles:
                    findings.append({
                        "killmail_id": kid,
                        "killmail_time": kt,
                        "roles": cyno_roles,
                        "victim_ship_type_id": v_ship,
                        "attacker_ship_type_ids": a_ship_types,
                    })

        out["cyno_scan_3d"] = findings

    # Specific attacker cyno scan
    if args.attacker_cyno_window:
        atk = fetch_attacker_cyno_kills(character_id, window_spec=args.attacker_cyno_window)
        # pick latest by time
        def parse_t(x):
            try:
                return dt.datetime.fromisoformat(x.get("killmail_time").replace("Z", "+00:00"))
            except Exception:
                return dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        latest = None
        if atk:
            latest = sorted(atk, key=parse_t, reverse=True)[0]
        out["latest_cyno_attacker_ship_type_id"] = latest.get("attacker_ship_type_id") if latest else None
        out["latest_cyno_attacker_ship_name"] = _resolve_type_name(out["latest_cyno_attacker_ship_type_id"]) if out.get("latest_cyno_attacker_ship_type_id") else None

    # Specific victim cyno scan
    if args.victim_cyno_window:
        vic = fetch_victim_cyno_kills(character_id, window_spec=args.victim_cyno_window)
        def parse_t2(x):
            try:
                return dt.datetime.fromisoformat(x.get("killmail_time").replace("Z", "+00:00"))
            except Exception:
                return dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        latest_v = None
        if vic:
            latest_v = sorted(vic, key=parse_t2, reverse=True)[0]
        out["latest_cyno_victim_ship_type_id"] = latest_v.get("victim_ship_type_id") if latest_v else None
        out["latest_cyno_victim_ship_name"] = _resolve_type_name(out["latest_cyno_victim_ship_type_id"]) if out.get("latest_cyno_victim_ship_type_id") else None

    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
