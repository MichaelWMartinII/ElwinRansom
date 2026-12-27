"""Parse agent.conf and provide companion defaults."""

import os
import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_CONF = _ROOT / "agent.conf"


def _parse_conf(path: Path) -> dict[str, str]:
    """Parse a simple KEY=\"VALUE\" shell config file."""
    vals: dict[str, str] = {}
    if not path.exists():
        return vals
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r'^([A-Z_]+)\s*=\s*"?(.*?)"?\s*$', line)
        if m:
            vals[m.group(1)] = m.group(2)
    return vals


_conf = _parse_conf(_CONF)

# Model selection
MODEL = _conf.get("MODEL", "")
OLLAMA_MODEL = _conf.get("OLLAMA_MODEL", "gemma4-free")

# LLM server
LLM_HOST = _conf.get("HOST", "127.0.0.1")
LLM_PORT = int(_conf.get("PORT", "8080"))
LLM_API_KEY = _conf.get("API_KEY", "")
LLM_BASE_URL = f"http://{LLM_HOST}:{LLM_PORT}"

# Context budget — all values scale with CTX_SIZE so changing agent.conf
# is the only knob needed.
CTX_SIZE = int(_conf.get("CTX_SIZE", "4096"))
RESPONSE_BUDGET  = max(256, CTX_SIZE // 4)        # 25% for the reply
PROMPT_BUDGET    = CTX_SIZE - RESPONSE_BUDGET      # 75% for the input

SYSTEM_TOKEN_BUDGET = max(400, CTX_SIZE // 6)      # ~17% for system prompt
MEMORY_TOKEN_BUDGET = int(_conf.get("MEMORY_TOKEN_BUDGET", max(200, CTX_SIZE // 8)))  # ~12% for retrieved memories; retrieved text changes every turn, so on a slow-prefill model keep it small
# Most recent facts allowed into the system prompt.
MAX_PROMPT_FACTS = int(_conf.get("MAX_PROMPT_FACTS", "40"))
RECENT_TOKEN_BUDGET = PROMPT_BUDGET - SYSTEM_TOKEN_BUDGET - MEMORY_TOKEN_BUDGET

# Paths
DATA_DIR = _ROOT / "memories"
DB_PATH = DATA_DIR / "companion.db"


def _memory_conf(name: str, default: str) -> str:
    """A RECORDAMUR_ setting, or the DORY_ one it was called before the rename."""
    return _conf.get(f"RECORDAMUR_{name}", _conf.get(f"DORY_{name}", default))


# A memory made before the rename keeps its file, so nothing is lost or moved.
_old_memory = DATA_DIR / "dory_elwin.db"
RECORDAMUR_DB_PATH = Path(_memory_conf(
    "DB_PATH", str(_old_memory if _old_memory.exists() else DATA_DIR / "recordamur_elwin.db")
)).expanduser()
if not RECORDAMUR_DB_PATH.is_absolute():
    # Resolve against the repo, not the launcher's cwd.
    RECORDAMUR_DB_PATH = _ROOT / RECORDAMUR_DB_PATH

# Speech-to-text (Qwen3-ASR via mlx-audio). Hotwords bias recognition toward
# names the model would otherwise mishear ("Alwyn", "Dori", "Marysville").
STT_MODEL = _conf.get("STT_MODEL", "mlx-community/Qwen3-ASR-1.7B-4bit")
STT_HOTWORDS = [
    w.strip()
    for w in _conf.get("STT_HOTWORDS", "Elwin,Lila,Recordamur").split(",")
    if w.strip()
]

# Embedding
EMBED_MODEL = "all-MiniLM-L6-v2"
EMBED_DIM = 384
TOP_K_MEMORIES = int(_conf.get("TOP_K_MEMORIES", "5"))

# Telegram
TELEGRAM_BOT_TOKEN = _conf.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_OWNER_ID = int(_conf.get("TELEGRAM_OWNER_ID", "0") or "0")

# Brave Search
BRAVE_SEARCH_API_KEY = _conf.get("BRAVE_SEARCH_API_KEY", "")

# Vision server
VISION_HOST = _conf.get("VISION_HOST", "127.0.0.1")
VISION_PORT = int(_conf.get("VISION_PORT", "55507"))
VISION_API_KEY = _conf.get("VISION_API_KEY", "")
VISION_BASE_URL = f"http://{VISION_HOST}:{VISION_PORT}"

# Butler / wake-up alarm. ALARM_TIME is only the initial default; the live
# setting is stored in the database and changed from chat.
ALARM_TIME = _conf.get("ALARM_TIME", "06:30")

# Read-only calendar sync from iCal links (space-separated per provider).
# Apple hands out webcal:// links, which are plain HTTPS underneath.
CALENDAR_ICS_URLS = [
    re.sub(r"^webcal://", "https://", url)
    for key in ("GOOGLE_CALENDAR_URLS", "APPLE_CALENDAR_URLS")
    for url in _conf.get(key, "").split()
]

# Weather: "Name=lat,lon; Name=lat,lon"
def _parse_places(raw: str) -> list[tuple[str, float, float]]:
    places = []
    for item in raw.split(";"):
        name, _, coords = item.partition("=")
        try:
            lat, lon = (float(x) for x in coords.split(","))
        except ValueError:
            continue
        places.append((name.strip(), lat, lon))
    return places


WEATHER_LOCATIONS = _parse_places(_conf.get(
    "WEATHER_LOCATIONS",
    "Alexandria, VA=38.8048,-77.0469; Washington, DC=38.9072,-77.0369",
))

# Browser origins allowed to call the public demo API (space-separated)
DEMO_ORIGINS = set(_conf.get(
    "DEMO_ORIGINS",
    "https://michaelwmartinjr.com https://physicsfieldguide.michaelwmartinjr.com",
).split())

# Web UI
WEB_HOST          = _conf.get("WEB_HOST", "0.0.0.0")
WEB_PORT          = int(_conf.get("WEB_PORT", "7272"))
WEB_PASSWORD      = _conf.get("WEB_PASSWORD", "")
TLS_CERT_PATH     = _conf.get("TLS_CERT_PATH", "")
TLS_KEY_PATH      = _conf.get("TLS_KEY_PATH", "")

# Web Push (VAPID)
VAPID_PRIVATE_KEY = _conf.get("VAPID_PRIVATE_KEY", "")
VAPID_PUBLIC_KEY  = _conf.get("VAPID_PUBLIC_KEY", "")
VAPID_CLAIM_EMAIL = _conf.get("VAPID_CLAIM_EMAIL", "")

# Recordamur integration
RECORDAMUR_ENABLED = _memory_conf("ENABLED", "1").lower() not in {"0", "false", "no", "off"}
RECORDAMUR_MODE = _memory_conf("MODE", "stable").strip().lower() or "stable"

_RECORDAMUR_MODE_DEFAULTS = {
    "stable": {"observer_threshold": 8, "flush_turn_threshold": 12},
    "aggressive": {"observer_threshold": 3, "flush_turn_threshold": 4},
    "manual": {"observer_threshold": 999999, "flush_turn_threshold": 999999},
}
_recordamur_defaults = _RECORDAMUR_MODE_DEFAULTS.get(RECORDAMUR_MODE, _RECORDAMUR_MODE_DEFAULTS["stable"])

RECORDAMUR_OBSERVER_THRESHOLD = int(
    _memory_conf("OBSERVER_THRESHOLD", str(_recordamur_defaults["observer_threshold"]))
)
RECORDAMUR_FLUSH_TURN_THRESHOLD = int(
    _memory_conf("FLUSH_TURN_THRESHOLD", str(_recordamur_defaults["flush_turn_threshold"]))
)
