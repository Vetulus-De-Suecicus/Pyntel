**Overview**
- **Purpose:** Helper to fetch zKillboard and ESI data for an EVE character.
- **File:** [getzkill.py](getzkill.py)
- **Behavior:** Returns a compact JSON payload with latest kill summary, optional full killmail, latest attacker/victim ship names, and optional cyno ship detections.

**Basic Usage**
- **By ID:** `/path/to/python getzkill.py 96629752`
- **By Name:** `/path/to/python getzkill.py "isabella Andedare"`
- **JSON Output:** Prints to stdout; redirect or pipe as needed.

**Positional Argument**
- **`character`**: Exact character name or numeric character ID.

**Flags**
- **`--full`:** Include full killmail payload when resolvable.
- **`--page1-only`:** Fetch only zKill page 1 (skip month scanning).
- **`--fallback-months <n>`:** Months to search when not page-1-only. Default: `6`.
- **`--scan-cyno-window <win>`:** Generic cyno scan window (e.g., `72h`, `7d`, `1w`, `1m`).
- **`--attacker-cyno-window <win>`:** Cyno scan for latest attacker cyno ship.
- **`--victim-cyno-window <win>`:** Cyno scan for latest victim cyno ship.
- **`--throttle-seconds <secs>`:** Sleep before each HTTP request; set `0` to disable. Default: `1.0`.

**Examples**
- **Latest (month-aware):** `/path/to/python getzkill.py 96629752`
- **Latest (page 1 only):** `/path/to/python getzkill.py 96629752 --page1-only`
- **Full killmail:** `/path/to/python getzkill.py 96629752 --full`
- **By name + attacker/victim cyno:** `/path/to/python getzkill.py "isabella Andedare" --attacker-cyno-window 7d --victim-cyno-window 7d`
- **Faster (no throttle):** `/path/to/python getzkill.py 96629752 --throttle-seconds 0`

**Output Fields**
- **`character_id`:** Resolved character ID.
- **`summary`:** Latest kill summary object.
- **`full_killmail`:** Present with `--full` when available.
- **`latest_attacker_ship_type_id` / `latest_attacker_ship_name`:** From latest kill.
- **`latest_victim_ship_type_id` / `latest_victim_ship_name`:** From latest kill.
- **`cyno_scan_3d`:** List of generic cyno findings if `--scan-cyno-window` is set.
- **`latest_cyno_attacker_ship_type_id` / `latest_cyno_attacker_ship_name`:** From `--attacker-cyno-window`.
- **`latest_cyno_victim_ship_type_id` / `latest_cyno_victim_ship_name`:** From `--victim-cyno-window`.

**Windows Format**
- **Hours:** `48h`
- **Days:** `7d`
- **Weeks:** `2w`
- **Months:** `1m` (approx. 30 days)

**Notes**
- **Rate Limits:** Disabling throttling (`--throttle-seconds 0`) may increase rate-limit risks.
- **Exact Names:** Name resolution requires exact matches; unresolved names exit with an error.
- **Minimal Calls:** zKill page-1 mode reduces calls; month scan improves accuracy when page 1 isn’t latest.

**Textual TUI (app.py)**
- **File:** [app.py](app.py)
- **Run:** `/path/to/python app.py`
- **Layout:** Left 20% width input panel; right 80% width `DataTable`.
- **Input:** Paste multiple character names, one per line.
- **Toggle:** “Page 1 only” checkbox to pass `--page1-only` to `getzkill.py`.
- **Columns:** Name, DangerRatio, Latest Attacker Ship, Latest Victim Ship, Latest Cyno Ship (Attacker), Latest Cyno Ship (Victim).
- **Behavior:** Resolves names in bulk, fetches stats and ships asynchronously, populates incrementally.

**Summary Fetch (summaryfetch.py)**
- **File:** [summaryfetch.py](summaryfetch.py)
- **Purpose:** Minimal zKill stats request for a character ID.
- **Usage:** `/path/to/python summaryfetch.py <character_id>`
- **Output:** Compact JSON including `dangerRatio`, `shipsDestroyed`, `shipsLost`, and basic aggregates.
