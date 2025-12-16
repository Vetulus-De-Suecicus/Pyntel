#!/usr/bin/env python3
"""Fetch EVE Online character ID(s) for a given character name using CCP ESI /search.

Usage examples:
  python getcharacter.py "The Mittani"
  python getcharacter.py --strict false "Some Partial Name"

This script uses the EVE ESI /search endpoint and returns character id(s) when found.
"""
import argparse
import sys
from typing import List, Optional, Dict
import requests

# ESI_SEARCH_URL = "https://esi.evetech.net/latest/search/"
UNIVERSE_IDS_URL = "https://esi.evetech.net/latest/universe/ids/"

def fetch_character_ids(name: str, strict: bool = True, language: str = "en-us", timeout: float = 10.0, debug: bool = False) -> Optional[List[int]]:
	"""Search ESI for characters matching `name`.

	Returns a list of character IDs if found, or None if nothing matched or on error.
	"""
	# The legacy /search/ route has been deprecated/removed on some ESI versions
	# and may return 404. For exact (strict) name-to-ID resolution use the
	# POST /universe/ids/ endpoint which resolves exact names to IDs.
	if strict:
		# Use universe/ids POST for exact matches. ESI expects a JSON array of
		# names (e.g. ["isabella Andedare"]) not an object with a 'names' key.
		json_body = [name]
		params = {"datasource": "tranquility"}
		headers = {
			"User-Agent": "getcharacter-script/1.0)",
			"Accept": "application/json",
		}
		try:
			resp = requests.post(UNIVERSE_IDS_URL, params=params, json=json_body, headers=headers, timeout=timeout)
			if debug:
				print(f"DEBUG: requested URL: {resp.request.method} {resp.request.url}")
				print(f"DEBUG: request headers: {resp.request.headers}")
				print(f"DEBUG: response status: {resp.status_code}")
				preview = resp.text[:1000]
				print(f"DEBUG: response body preview (up to 1000 chars):\n{preview}")
		except requests.RequestException as e:
			print(f"Network error while contacting ESI: {e}", file=sys.stderr)
			return None

		if resp.status_code in (420, 429):
			print(f"ESI rate limited (HTTP {resp.status_code}). Try again later.", file=sys.stderr)
			return None

		if not resp.ok:
			print(f"ESI returned HTTP {resp.status_code}: {resp.text}", file=sys.stderr)
			return None

		try:
			data = resp.json()
		except ValueError:
			print("Invalid JSON response from ESI", file=sys.stderr)
			return None

		# data example: {"characters": [{"id": 12345, "name": "Foo"}], ...}
		chars = data.get("characters")
		if not chars:
			return None
		try:
			return [int(item["id"]) for item in chars]
		except (TypeError, KeyError, ValueError):
			return None

	# Non-strict (partial) searches are not supported via /universe/ids/ (only exact matches).
	# The legacy /search/ endpoint (which supported partial matches) is returning 404 for
	# the 'latest' ESI in some deployments. Inform the caller and return None.
	print("Partial (non-strict) searches are not supported by this script with the current ESI endpoint; try an exact name or use the ESI UI/other endpoints.", file=sys.stderr)
	return None


def fetch_character_ids_bulk(names: List[str], timeout: float = 10.0, debug: bool = False) -> Dict[str, int]:
	"""Resolve multiple exact character names to IDs in a single ESI call.

	Returns a mapping of provided name -> character_id for names that resolve.
	Names that do not resolve will be absent from the mapping.
	"""
	cleaned = [n.strip() for n in names if n and n.strip()]
	if not cleaned:
		return {}
	headers = {
		"User-Agent": "getcharacter-bulk/1.0",
		"Accept": "application/json",
	}
	params = {"datasource": "tranquility"}
	try:
		resp = requests.post(UNIVERSE_IDS_URL, params=params, json=cleaned, headers=headers, timeout=timeout)
		if debug:
			print(f"DEBUG BULK: {resp.request.method} {resp.request.url}")
			print(f"DEBUG BULK: status {resp.status_code}")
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
	parser = argparse.ArgumentParser(description="Fetch EVE Online character ID(s) by character name using CCP ESI /search")
	parser.add_argument("name", help="Character name to search for (quote if contains spaces)")
	parser.add_argument("--strict", dest="strict", choices=["true", "false"], default="true",
						help="Use strict matching (true) or allow partial matches (false). Default: true")
	parser.add_argument("--language", default="en-us", help="Language for the search (default: en-us)")
	parser.add_argument("--timeout", type=float, default=10.0, help="HTTP timeout seconds (default: 10)")
	parser.add_argument("--raw", action="store_true", help="Print raw JSON response from ESI instead of only IDs")
	parser.add_argument("--debug", action="store_true", help="Print debug information about the HTTP request/response")

	args = parser.parse_args(argv)

	strict_flag = args.strict.lower() == "true"

	ids = fetch_character_ids(args.name, strict=strict_flag, language=args.language, timeout=args.timeout, debug=args.debug)
	if ids is None:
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

