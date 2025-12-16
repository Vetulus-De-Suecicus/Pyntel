#!/usr/bin/env python3
import asyncio
import json
import os
import sys
from typing import Optional

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Static, TextArea, DataTable, Checkbox

# Import character lookup (modules now colocated in the same path)
from getcharacter import fetch_character_ids_bulk

async def run_summaryfetch(character_id: int) -> dict:
	"""Run summaryfetch.py asynchronously to fetch lightweight zKill stats with minimal calls."""
	script = os.path.join(os.path.dirname(__file__), "summaryfetch.py")
	if not os.path.exists(script):
		return {"error": "summaryfetch.py not found"}
	cmd = [sys.executable, script, str(character_id)]
	proc = await asyncio.create_subprocess_exec(
		*cmd,
		stdout=asyncio.subprocess.PIPE,
		stderr=asyncio.subprocess.PIPE,
	)
	out, err = await proc.communicate()
	try:
		return json.loads(out.decode() or "{}")
	except Exception:
		return {"raw": out.decode(), "stderr": err.decode()}


class Pyntel(App):
	CSS_PATH = "pyntel.css"

	def compose(self) -> ComposeResult:
		# Horizontal 20/80 split: left input, right data table
		yield Horizontal(
			Vertical(
				Static("Paste character names (one per line):"),
				TextArea(id="char_input", placeholder="e.g., isabella Andedare\nAnother Name"),
				Button("Populate", id="populate_btn"),
				Checkbox(label="Page 1 only", value=False, id="page1_only"),
				Static("", id="status"),
				id="left_panel",
			),
			Vertical(
				DataTable(id="data_table"),
				id="right_panel",
			),
		)

	async def on_button_pressed(self, event: Button.Pressed) -> None:
		if event.button.id != "populate_btn":
			return
		input_widget = self.query_one("#char_input", TextArea)
		status = self.query_one("#status", Static)
		table = self.query_one("#data_table", DataTable)
		page1_only_cb = self.query_one("#page1_only", Checkbox)
		page1_only = bool(page1_only_cb.value)

		# Prepare table columns per spec
		table.clear(columns=True)
		table.add_columns(
			"Name",
			"DangerRatio",
			"Latest Attacker Ship",
			"Latest Victim Ship",
			"Latest Cyno Ship (Attacker)",
			"Latest Cyno Ship (Victim)",
		)

		names_text = (input_widget.text or "")
		names = [n.strip() for n in names_text.splitlines() if n.strip()]
		if not names:
			status.update("Paste one or more names on separate lines.")
			return
		suffix = " (page 1 only)" if page1_only else ""
		status.update(f"Processing {len(names)} names…{suffix}")

		# Bulk-resolve IDs to minimize ESI calls
		id_map = await asyncio.to_thread(fetch_character_ids_bulk, names)

		sem = asyncio.Semaphore(5)

		async def process_name(name: str):
			async with sem:
				# Resolve ID
				character_id = id_map.get(name)

				# Fetch summary for DangerRatio
				danger_ratio = ""
				if character_id:
					sr = await run_summaryfetch(character_id)
					if isinstance(sr, dict):
						danger_ratio = str(sr.get("danger_ratio") or sr.get("dangerRatio") or "")

				# Fetch ship data via getzkill in a single combined call
				latest_attacker_ship = ""
				latest_victim_ship = ""
				latest_cyno_attacker_ship = ""
				latest_cyno_victim_ship = ""
				if character_id:
					# Single combined getzkill call (attacker & victim cyno windows)
					script = os.path.join(os.path.dirname(__file__), "getzkill.py")
					cmd = [
						sys.executable,
						script,
						str(character_id),
						"--attacker-cyno-window", "7d",
						"--victim-cyno-window", "7d",
					]
					if page1_only:
						cmd.append("--page1-only")
					proc = await asyncio.create_subprocess_exec(
						*cmd,
						stdout=asyncio.subprocess.PIPE,
						stderr=asyncio.subprocess.PIPE,
					)
					out, _ = await proc.communicate()
					try:
						gk = json.loads(out.decode() or "{}")
						latest_attacker_ship = gk.get("latest_attacker_ship_name") or ""
						latest_victim_ship = gk.get("latest_victim_ship_name") or ""
						latest_cyno_attacker_ship = gk.get("latest_cyno_attacker_ship_name") or ""
						latest_cyno_victim_ship = gk.get("latest_cyno_victim_ship_name") or ""
					except Exception:
						pass

				table.add_row(
					name,
					danger_ratio,
					latest_attacker_ship,
					latest_victim_ship,
					latest_cyno_attacker_ship,
					latest_cyno_victim_ship,
				)

		await asyncio.gather(*(process_name(n) for n in names))
		status.update(f"Done{suffix}.")


if __name__ == "__main__":
	Pyntel().run()
