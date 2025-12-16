#!/usr/bin/env python3
"""Resolve EVE character names to IDs via ESI /universe/ids.

This module exposes simple helpers used by other scripts:
- fetch_character_ids(name): returns list[int] of matching character IDs for exact name
- fetch_character_ids_bulk(names): returns dict[name -> id] for exact names
"""
import argparse
import sys
from typing import List, Optional, Dict
import requests
from apipaths import UNIVERSE_IDS_URL, HEADERS


def fetch_character_ids(name: str, timeout: float = 8.0) -> list[int]:
    """Resolve an exact character name to one or more IDs using POST /universe/ids.

    Returns list of IDs or empty list on no match/error.
    """
    cleaned = name.strip()
    if not cleaned:
        return []
    params = {"datasource": "tranquility"}
    try:
        resp = requests.post(UNIVERSE_IDS_URL, params=params, json=[cleaned], headers=HEADERS, timeout=timeout)
    except requests.RequestException:
        return []
    if not resp.ok:
        return []
    try:
        data = resp.json()
    except ValueError:
        return []
    chars = data.get("characters") or []
    result: list[int] = []
    for item in chars:
        try:
            cid = int(item.get("id"))
            nm = item.get("name")
            if cid and nm and nm == cleaned:
                result.append(cid)
        except Exception:
            continue
    return result


def fetch_character_ids_bulk(names: list[str], timeout: float = 8.0) -> dict[str, int]:
	"""Resolve multiple exact character names to IDs in a single ESI call.

	Returns a mapping of provided name -> character_id for names that resolve.
	Names that do not resolve will be absent from the mapping.
	"""
	cleaned = [n.strip() for n in names if n and n.strip()]
	if not cleaned:
		return {}
	params = {"datasource": "tranquility"}
	try:
		resp = requests.post(UNIVERSE_IDS_URL, params=params, json=cleaned, headers=HEADERS, timeout=timeout)
	except requests.RequestException:
		return {}
	if not resp.ok:
		return {}
	try:
		data = resp.json()
	except ValueError:
		return {}
	chars = data.get("characters") or []
	result: Dict[str, int] = {}
	for item in chars:
		try:
			nm = item.get("name")
			cid = int(item.get("id"))
			if nm and cid:
				result[nm] = cid
		except Exception:
			continue
	return result


def main(argv: Optional[List[str]] = None) -> int:
	parser = argparse.ArgumentParser(description="Resolve exact EVE character names to IDs via ESI /universe/ids")
	parser.add_argument("name", help="Exact character name to resolve (quote if contains spaces)")
	parser.add_argument("--timeout", type=float, default=8.0, help="HTTP timeout seconds (default: 8)")
	parser.add_argument("--raw", action="store_true", help="Print raw JSON response from ESI instead of only IDs")

	args = parser.parse_args(argv)

	ids = fetch_character_ids(args.name, timeout=args.timeout)
	if not ids:
		print("No character IDs found.")
		return 1

	if args.raw:
		print(ids)
		return 0

	if len(ids) == 1:
		print(f"Found character ID: {ids[0]}")
	else:
		print(f"Found {len(ids)} character IDs:")
		for i in ids:
			print(f" - {i}")

	return 0


if __name__ == "__main__":
	raise SystemExit(main())

