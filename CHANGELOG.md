# Changelog

## 1.5.0

- **Neu:** Senden über die native Home-Assistant-Infrarot-Plattform (`infrared.*`, ab HA 2026.4), z. B. ESPHome mit Seeed XIAO IR Mate, zusätzlich zu `remote.*` (Broadlink).
  - Die Faber-Codes werden als Rohzeiten (µs, 38 kHz) gesendet, je Befehl 3× mit ~110 ms Pause (entspricht `hold_secs` 0,4 s beim Broadlink).
  - Unterstützt beide Formate von `infrared-protocols` (1.x in HA 2026.4 und ≥ 2.0).
  - Reine Infrarot-Empfänger werden im Config-/Options-Flow abgelehnt.
- Zentrale Sendefunktion `async_send_ir()` (`ir_sender.py`) für Lüfter, Licht und Sync-Buttons; der Remote-Pfad bleibt unverändert.
- Config-/Options-Flow: Auswahl „Sender (Remote oder Infrarot)“; der Konfigurationsschlüssel `remote_entity` bleibt, bestehende Einträge laufen ohne Migration weiter.
- `manifest.json`: `infrared` als `after_dependencies` (die Integration läuft weiterhin ohne Infrarot-Plattform).
- Tests für die Broadlink-Umrechnung (`broadlink_b64_to_raw()`) und die Senderauswahl (`tests/`).
