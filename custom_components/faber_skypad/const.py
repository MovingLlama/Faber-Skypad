"""Konstanten für die Faber Skypad Integration."""

DOMAIN = "faber_skypad"

# Konfigurations-Schlüssel
CONF_REMOTE_ENTITY = "remote_entity"   # Sender: remote.* (z. B. Broadlink) oder infrared.*
CONF_POWER_SENSOR = "power_sensor"
CONF_SYNC_DELAY = "sync_delay"   # Sperrzeit (s) der Zustandserkennung nach eigenen Befehlen

# Standardwerte
DEFAULT_RUN_ON_SECONDS = 60
DEFAULT_DELAY = 0.75
CMD_HOLD_SECS = 0.4
CMD_MAX_RETRIES = 3            # Wiederholungen, wenn sich die Leistung nach einem Befehl nicht ändert

# Commands - Base64 Codes
CMD_TURN_ON_OFF = "JgAUABgYFy0vFxgXFi4vQxgsGBcvAA0F"
CMD_INCREASE = "JgASABkXRxcXFxcYRhcYQ0ctMAANBQ=="
CMD_DECREASE = "JgASABgtMBYXFxgtLxcXWi8tLwANBQ=="
CMD_BOOST = "JgASABgYLy0XFxgWLy4XQzBDLwANBQ=="
CMD_LIGHT = "JgAUABkXFxYwLRgWFxcwWRgWFxdIAA0F"

# Sender-Domains
SENDER_DOMAIN_REMOTE = "remote"
SENDER_DOMAIN_INFRARED = "infrared"

# Rohzeiten für die HA-Infrarot-Plattform (µs, positiv = Puls, negativ = Pause).
# Aus den Broadlink-Codes oben umgerechnet (Einheit 269/8192 ms), die
# Schluss-Pause 0x0d05 (~109 ms) ist weggelassen. broadlink_b64_to_raw() in
# ir_sender.py liefert genau diese Werte (siehe tests/test_ir_sender.py).
IR_RAW_TURN_ON_OFF = (788, -788, 755, -1478, 1543, -755, 788, -755, 722, -1510, 1543, -2200, 788, -1445, 788, -755, 1543)
IR_RAW_INCREASE = (821, -755, 2331, -755, 755, -755, 755, -788, 2299, -755, 788, -2200, 2331, -1478, 1576)
IR_RAW_DECREASE = (788, -1478, 1576, -722, 755, -755, 788, -1478, 1543, -755, 755, -2955, 1543, -1478, 1543)
IR_RAW_BOOST = (788, -788, 1543, -1478, 755, -755, 788, -722, 1543, -1510, 755, -2200, 1576, -2200, 1543)
IR_RAW_LIGHT = (821, -755, 755, -722, 1576, -1478, 788, -722, 755, -755, 1576, -2922, 788, -722, 755, -755, 2364)

# Zuordnung Broadlink-Code -> Rohzeiten
IR_RAW_TIMINGS = {
    CMD_TURN_ON_OFF: IR_RAW_TURN_ON_OFF,
    CMD_INCREASE: IR_RAW_INCREASE,
    CMD_DECREASE: IR_RAW_DECREASE,
    CMD_BOOST: IR_RAW_BOOST,
    CMD_LIGHT: IR_RAW_LIGHT,
}

IR_CARRIER_FREQUENCY = 38000   # Trägerfrequenz (Hz)
IR_REPEATS = 3                 # Sendungen pro Befehl (entspricht hold_secs 0,4 s beim Broadlink)
IR_REPEAT_GAP_US = 110000      # Pause (µs) zwischen den Wiederholungen

# Logik & Kalibrierung Einstellungen
SPEED_MAPPING = {
    1: 33,
    2: 66,
    3: 100
}

PRESET_BOOST = "BOOST"
MATCH_TOLERANCE = 15.0         # Obergrenze der Matching-Toleranz (W)
MIN_MATCH_TOLERANCE = 2.0      # Untergrenze der Matching-Toleranz (W)
FALLBACK_THRESHOLD = 15.0

# Kalibrierung: jeder Befehl wird über den Leistungssensor bestätigt
CALIB_MIN_CHANGE = 3.0         # Mindeständerung (W), die einen Befehl bestätigt
CALIB_CHANGE_TIMEOUT = 15.0   # Wartezeit (s) auf die Leistungsänderung pro Versuch
CALIB_MAX_ATTEMPTS = 3         # Versuche pro Befehl, danach Abbruch
CALIB_STABLE_WINDOW = 8.0      # Zeitfenster (s), in dem die Leistung stabil sein muss
CALIB_STABLE_BAND = 2.0        # Maximale Schwankung (W) innerhalb des Fensters
CALIB_STABLE_TIMEOUT = 45.0    # Maximale Wartezeit (s) auf einen stabilen Wert
CALIB_COMMAND_GAP = 2.0        # Mindestabstand (s) zwischen zwei Befehlen
CALIB_POLL_INTERVAL = 0.5      # Abtastintervall (s) des Leistungssensors

# Zustandserkennung im Normalbetrieb
DETECTION_SETTLE_TIME = 4.0    # Erkannter Zustand muss so lange (s) anliegen
COMMAND_SETTLE_TIME = 8.0      # Standard für CONF_SYNC_DELAY: nach eigenen Befehlen (s) keine Übernahme
SYNC_DELAY_MAX = 300           # Obergrenze (s) für CONF_SYNC_DELAY
RETRY_CHECK_DELAY = 10.0       # Mindestwartezeit (s) bis zur Prüfung, ob ein Befehl gewirkt hat