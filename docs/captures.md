# Probe captures

Probe: original MEATER, address B8:1F:5E:02:2F:71, read via HA Bluetooth (2026-12-13).
Characteristic 7edda774-... notifies about once a second, 8 bytes.

| raw hex | tip raw (int16 LE) | ra | oa | reference | conditions |
|---|---|---|---|---|---|
| 9501 0900 1200 0900 | 405 | 9 | 18 | none; MEATER cloud shows 25.2 C | room, probe out of charger |
| 9401 0900 1200 0900 | 404 | 9 | 18 | same | same (value flips 404/405/with 0a00 in bytes 2-3) |

Findings so far
- Local decode (raw+8)/16 gives 25.81 C; MEATER cloud shows 25.2 C at the same time.
  Pure raw/16 would give about 25.3 C. The offset (+8) is unconfirmed: ice water decides.
- At rest ra < oa, so ambient == tip, matching the cloud (both 25.2). The hot-ambient term is untested.
