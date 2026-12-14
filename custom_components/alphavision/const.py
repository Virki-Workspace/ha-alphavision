"""Constants for the Alphatronics AlphaVision integration."""

DOMAIN = "alphavision"
CONF_SHARED_KEY = "shared_key"
CONF_USER_CODE = "user_code"
CONF_REQUIRE_CODE_ARM = "require_code_arm"
CONF_REQUIRE_CODE_DISARM = "require_code_disarm"
CONF_ENABLE_BYPASS = "enable_bypass"
CONF_HOME_SECTIONS = "home_sections"
CONF_SECTION_NAMES = "section_names"
# Outputs that Home Assistant may switch, for example "3,4". Empty by default.
CONF_OUTPUTS = "outputs"
DEFAULT_PORT = 6502
CONF_FIRE_ZONE_TYPES = "fire_zone_types"
# Zone type numbers that are fire zones; to be confirmed on a real panel.
DEFAULT_FIRE_ZONE_TYPES = ""

# Consecutive handshake failures before Home Assistant asks for the key again.
AUTH_FAILURE_LIMIT = 10

MANUFACTURER = "Alphatronics"
MODEL = "AlphaVision"
MODEL_ZONE = "Zone"

# Name of the panel device when it is added, by Home Assistant language.
DEFAULT_NAMES = {"nl": "Alarmcentrale", "de": "Alarmzentrale", "es": "Central de alarma"}
DEFAULT_NAME = "Alarm panel"
DEFAULT_HOME_SECTIONS = "1"

# Section states in the section status answer (0x0117).
SECTION_NOT_PROGRAMMED = 0
SECTION_ARMED = 1
SECTION_DISARMED = 2
SECTION_READY = 3
SECTION_NOT_READY = 4
SECTION_NOT_AUTHORISED = 5
SECTION_SYSTEM_ERROR = 6

# Event ids in EventOccured (0x0102).
EVENT_INTRUSION = 1
EVENT_SECTION_ARMED = 25
EVENT_SECTION_DISARMED = 28
# Exit and entry delay events: ids still to be confirmed on a real panel.
# Fill these after the test; until then sections never show arming/pending.
EVENT_EXIT_DELAY_IDS: set[int] = set()
EVENT_ENTRY_DELAY_IDS: set[int] = set()

# Zone status low nibble (0x0105).
ZONE_REST = 0x0
ZONE_ALARM = 0x1
ZONE_TAMPER = 0x2
ZONE_MASKING = 0x4
ZONE_DISABLED = 0xF

# Fired on the Home Assistant event bus for every panel event.
EVENT_PANEL = f"{DOMAIN}_event"
# Fired for each zone that detects during the walk test.
EVENT_WALK_TEST = f"{DOMAIN}_walk_test"
