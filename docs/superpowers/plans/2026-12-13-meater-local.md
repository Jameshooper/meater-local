# MEATER Local Bluetooth Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Home Assistant custom integration that reads James's original MEATER probe over Bluetooth through HA's proxies, with no phone app or MEATER cloud, keeping `sensor.meater_internal` working for his sous vide automations.

**Architecture:** `meater_local` custom integration. A pure-Python `protocol.py` decodes the probe's GATT data. A coordinator connects through HA's Bluetooth stack (`bleak_retry_connector`), so any proxy (Athom RF IR Remote, esp-bt, bedroombt) is used and failed over automatically. Sensor and switch entities sit on top of it.

**Tech Stack:** Python, Home Assistant custom component, `bleak`, `bleak_retry_connector`, `pytest-homeassistant-custom-component`.

**Spec:** `docs/meater-local-design.md`

## Global Constraints
- Probe model: original MEATER only. Integration domain `meater_local` (core already owns `meater`).
- Service `a75cc7fc-c956-488f-ac2a-2dbc08b63a04`, temperature characteristic `7edda774-045e-4bbf-909b-45d1991a2876`. Tip temp from forum: `(x[0] + (x[1] << 8) + 8) / 16` °C. Ambient formula and battery characteristic are unconfirmed until Task 2.
- One BLE connection at a time: HA and the MEATER app cannot both be connected.
- Athom stays a stock Bluetooth proxy. No ESPHome `ble_client` on it.
- Must not change the logic of `automation.pasteurisation_monitor` (food safety). It depends on `sensor.meater_internal` going `unavailable` when the probe is not delivering readings (3 min warning, 30 min cook over) and on `unavailable` to value starting a cook.
- Before renaming or removing cloud entities, read HA best-practices `references/safe-refactoring.md` and offer a backup first.

## Review Focus
1. Probe out of range, in charger or asleep: sensors go `unavailable` within 90 s, never a stale last value (a stale value would keep adding pasteurisation kill).
2. Wrong scale or offset in the decoder: values outside -20 to 150 °C become `unavailable`; accuracy gate in Task 6 against a reference thermometer. An over-reading probe is the unsafe direction.
3. MEATER app (or another host) holds the probe: HA shows `unavailable` and the release switch reads off, with no reconnect storm (backoff, at most one attempt per 30 s).
4. The proxy in use goes offline mid-cook: reconnects through another proxy, readings resume, no duplicate entities.
5. HA restart mid-cook: probe goes `unavailable` then back; the monitor's `idle`-only reset must not start a second cook while `input_select.pasteurisation_state` is `heating` or `holding`.

---

### Task 1: Scaffold, discovery and config flow

**Files:**
- Create: `custom_components/meater_local/{manifest.json,__init__.py,const.py,config_flow.py,strings.json,translations/en.json}`, `tests/conftest.py`, `tests/test_config_flow.py`, `hacs.json`

**Interfaces:**
- Produces: `DOMAIN = "meater_local"`, `SERVICE_UUID`, `TEMP_CHAR_UUID` in `const.py`; a config entry whose `unique_id` is the probe MAC and `data = {"address": str}`.

- [ ] **Step 1: Find how the probe advertises.** Ask James to take the probe out of its charger near a proxy. In HA, Settings → Devices & Services → Bluetooth → Advertisement monitor, record its local name and advertised service UUIDs in `docs/captures.md`.
- [ ] **Step 2: Write failing test** `test_bluetooth_discovery_creates_entry` (discovery info with the recorded name/UUID, user confirms, entry created with `unique_id == address`) and `test_second_probe_same_address_aborts` (`already_configured`).
- [ ] **Step 3: Implement** `manifest.json` with `"dependencies": ["bluetooth_adapters"]`, a `bluetooth` matcher using what Step 1 recorded, and `MeaterConfigFlow.async_step_bluetooth` / `async_step_bluetooth_confirm` in `config_flow.py`.
- [ ] **Step 4: Run** `pytest tests/test_config_flow.py -v`; expect PASS.
- [ ] **Step 5: Commit** `add integration scaffold and config flow`.

### Task 2: Raw capture (verify before building)

**Files:**
- Create: `custom_components/meater_local/coordinator.py` (capture-only version), `docs/captures.md`

**Interfaces:**
- Produces: `MeaterCoordinator(hass, address)` with `async_start()` / `async_stop()`; logs each notification at INFO as `raw temp: <hex>`.

- [ ] **Step 1: Implement** `coordinator.py` to connect with `establish_connection(BleakClientWithServiceCache, ble_device, address)` via `bluetooth.async_ble_device_from_address(hass, address, connectable=True)`, `start_notify(TEMP_CHAR_UUID, ...)`, and log hex. List all service/characteristic UUIDs once at INFO (this finds the battery characteristic).
- [ ] **Step 2: Deploy** to HA as a custom component (James restarts HA), set `custom_components.meater_local: info` log level.
- [ ] **Step 3: Capture with James:** probe tip in ice water (about 0 °C), in a bath at a known temperature read on a reference thermometer (say 40 and 60 °C), and the handle end in air vs warm. Record the hex values and reference temperatures in `docs/captures.md`.
- [ ] **Step 4: Confirm or fix** the tip formula against those rows (max error 0.5 °C) and derive the ambient formula. If ambient can't be validated, say so in `docs/captures.md`; Task 5 then leaves ambient disabled by default.

### Task 3: Protocol decoder

**Files:**
- Create: `custom_components/meater_local/protocol.py`, `tests/test_protocol.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) class ProbeReading: tip_c: float; ambient_c: float | None`; `parse_temperature(data: bytes) -> ProbeReading` (raises `ValueError` if `len(data) < 2` or the tip is outside -20 to 150 °C); `parse_battery(data: bytes) -> int | None` (percent).

- [ ] **Step 1: Write failing tests:** `test_tip_little_endian` (`parse_temperature(bytes([0x78, 0x01, 0, 0, 0, 0])).tip_c == 24.0`), `test_captured_rows_within_half_degree` (parametrised over every row in `docs/captures.md` with its reference temperature), `test_short_data_raises`, `test_out_of_range_raises`.
- [ ] **Step 2: Run** `pytest tests/test_protocol.py -v`; expect FAIL.
- [ ] **Step 3: Implement** the functions with the formulas confirmed in Task 2.
- [ ] **Step 4: Run** the tests; expect PASS. **Commit** `add probe protocol decoder`.

### Task 4: Coordinator with availability and release

**Files:**
- Modify: `custom_components/meater_local/coordinator.py`; Test: `tests/test_coordinator.py`

**Interfaces:**
- Consumes: `parse_temperature`, `parse_battery`.
- Produces: `MeaterCoordinator.reading -> ProbeReading | None`, `.battery -> int | None`, `.available -> bool` (true only if a reading arrived in the last 90 s), `.released -> bool`, `async_release()` (disconnect and hold off reconnecting), `async_resume()`, `async_add_listener(cb)`.

- [ ] **Step 1: Write failing tests** with a fake BLE client: `test_reading_published_on_notify`, `test_unavailable_after_90s_without_data` (Review Focus 1), `test_bad_data_marks_unavailable` (2), `test_connect_failure_backs_off_30s` (3), `test_release_disconnects_and_stops_reconnecting`, `test_reconnects_after_disconnect` (4).
- [ ] **Step 2: Run** `pytest tests/test_coordinator.py -v`; expect FAIL.
- [ ] **Step 3: Implement** with `establish_connection` and a disconnected callback that schedules a reconnect through `bluetooth.async_register_callback` on the probe's address; availability from a 15 s timer comparing `monotonic()` to the last notification.
- [ ] **Step 4: Run** the tests; expect PASS. **Commit** `coordinator with availability and release`.

### Task 5: Entities

**Files:**
- Create: `custom_components/meater_local/{sensor.py,switch.py}`; Modify: `__init__.py`; Test: `tests/test_sensor.py`

**Interfaces:**
- Consumes: `MeaterCoordinator` (Task 4).
- Produces: sensors `internal` (tip, `device_class=temperature`, `state_class=measurement`, °C), `ambient` (disabled by default if Task 2 left it unvalidated), `battery`; switch `connected` (on = HA holds the probe; off = released for the app). Unique ids `<address>-internal`, `-ambient`, `-battery`, `-connected`.

- [ ] **Step 1: Write failing tests:** `test_internal_sensor_value_and_unavailable`, `test_switch_off_releases_probe`, `test_switch_on_resumes`, and `test_restart_mid_cook_probe_returns_available` (5).
- [ ] **Step 2: Run** `pytest tests/test_sensor.py -v`; expect FAIL.
- [ ] **Step 3: Implement** `async_setup_entry` creating the coordinator, forwarding to `sensor` and `switch`, and stopping it on unload.
- [ ] **Step 4: Run** all tests: `pytest -v`; expect PASS. **Commit** `sensors and release switch`.

### Task 6: Cutover and accuracy gate

**Files:** none in the repo (HA changes); record results in `docs/captures.md`.

- [ ] **Step 1: Ask James** whether to take an HA backup first (needed before removing an integration), and wait for his answer.
- [ ] **Step 2: Impact analysis:** `ha_search` for `sensor.meater_internal` (consumers: `automation.pasteurisation_monitor`, the table timer, bags-in, the template helper "Meat at pasteurisation temperature"). Follow safe-refactoring.
- [ ] **Step 3: Disable the cloud `meater` config entry**, then rename the new entities to `sensor.meater_internal` and the ambient/battery equivalents. Confirm the helper and automations show no missing entity.
- [ ] **Step 4: Accuracy gate:** probe in ice water and in a 60 °C bath next to a reference thermometer; both within ±1 °C, or stop and do not use it for pasteurisation.
- [ ] **Step 5: Dry run:** start a plain-water cook with `script.sous_vide_cook`; verify `input_select.pasteurisation_state` goes idle to heating when the probe comes online. Pull the probe out; verify the 3-minute offline notification. Unplug the Athom mid-run; verify the probe reconnects via another proxy.
- [ ] **Step 6: Commit** the capture notes. James decides when to remove the cloud entry for good.
