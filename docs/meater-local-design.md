# MEATER (original) local Bluetooth integration for Home Assistant

Date: 2026-12-13. Status: approved by James in chat (design as proposed, probe model = original MEATER).

## Intent
Read the MEATER probe locally over Bluetooth, with no phone app and no MEATER cloud, so the sous vide automations keep working. The Athom RF IR Remote (ESP32, already a Home Assistant Bluetooth proxy) extends range.

## Goals
- HA custom integration using HA's own Bluetooth stack, so the best proxy (Athom, esp-bt, bedroombt) is chosen automatically and fails over.
- Connect to the probe, subscribe to notifications, expose tip temperature, ambient temperature, battery.
- Keep the existing entity ids (`sensor.meater_internal`, ambient) so the sous vide automations (bags in, pasteurisation monitor, table timer) need no edits.
- A switch to release the probe so the MEATER app can connect when wanted.

## Non-goals
- Cook name, target temperature, time remaining (app/cloud only). The table timer covers timing.
- MEATER+, 2 Plus, Pro, Block.
- Replacing the Athom's role: it stays a stock Bluetooth proxy, no ESPHome ble_client.

## Anti-goals
- Holding the probe connection so the app can never connect.
- Breaking the pasteurisation safety logic (planned time is never the safety signal).

## Constraints
- Probe accepts one BLE connection at a time (HA or app, not both).
- Protocol is community-reverse-engineered: service a75cc7fc-c956-488f-ac2a-2dbc08b63a04, temperature characteristic 7edda774-045e-4bbf-909b-45d1991a2876. Tip temp = (x0 + (x1 << 8) + 8) / 16 per forum; the ambient formula is unconfirmed and must be checked against the real probe.

## Approaches considered
1. HA custom integration over HA's Bluetooth stack (chosen). Proxy failover for free, entities native, keeps entity ids.
2. ESPHome `ble_client` config on the Athom. Simple, but pins the probe to one device, no failover, and mixes with its proxy role.
3. Standalone ESP32 MQTT bridge. More moving parts, no benefit here.

## Decided
Approach 1. Verify the byte layout against the real probe through a proxy before building the integration.

## Left to the builder
Integration domain/name, polling vs notify details, reconnect/backoff, config flow via Bluetooth discovery, ambient formula once confirmed.
