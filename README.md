# MEATER (local Bluetooth)

Home Assistant custom integration that reads the original MEATER probe locally over Bluetooth,
through any Home Assistant Bluetooth adapter or ESPHome Bluetooth proxy. No phone app, no cloud.

- Sensors: internal (tip) and ambient temperature.
- Switch "Connected to Home Assistant": turn off to release the probe so the MEATER app can connect.
  The probe accepts one Bluetooth connection at a time.
- Sensors go unavailable if the probe is out of range, asleep, or held by the app.

Status: v0.1, experimental. The temperature decoding is being validated against a real probe.
