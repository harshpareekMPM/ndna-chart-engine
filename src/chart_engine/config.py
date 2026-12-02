"""Runtime configuration (environment variables only; no secrets live here).

- ``SE_EPHE_PATH``: optional directory with Swiss Ephemeris ``.se1`` data files. If unset
  (the default), the built-in **Moshier** ephemeris is used and no data files are needed.
- ``NODE_TYPE``: **required** for any chart calculation: ``MEAN`` or ``TRUE`` lunar node for
  Rahu (Ketu = Rahu + 180 degrees). There is deliberately no default: the choice belongs to the
  astrologer (NDNA TASKS P0-08), so a missing value is a configuration error.
- ``SOURCE_CODE_URL``: public URL of this service's source code, offered to every network
  user as required by AGPL-3.0 section 13.
- ``CHART_ENGINE_TOKEN``: **required** for ``POST /chart``: callers must send
  ``Authorization: Bearer <token>`` (at least 24 characters). Without it, ``/chart`` answers 503.
"""

from __future__ import annotations

import enum
import os
from dataclasses import dataclass

# Public repository of this service (AGPL-3.0 section 13 source offer).
DEFAULT_SOURCE_CODE_URL = "https://github.com/harshpareekMPM/ndna-chart-engine"


class ConfigError(RuntimeError):
    """Required configuration is missing or invalid."""


class NodeType(str, enum.Enum):
    MEAN = "mean"
    TRUE = "true"


@dataclass(frozen=True)
class EphemerisSettings:
    mode: str  # "moshier" or "swiss_files"
    ephe_path: str | None


def ephemeris_settings() -> EphemerisSettings:
    """Decide which Swiss Ephemeris backend to use. Does not compute anything."""
    path = os.environ.get("SE_EPHE_PATH", "").strip()
    if not path:
        return EphemerisSettings(mode="moshier", ephe_path=None)
    if not os.path.isdir(path):
        raise RuntimeError("SE_EPHE_PATH is set but is not a directory")
    return EphemerisSettings(mode="swiss_files", ephe_path=path)


def node_type() -> NodeType:
    """Rahu node type from the required ``NODE_TYPE`` env var. No silent default."""
    raw = os.environ.get("NODE_TYPE", "").strip()
    if not raw:
        raise ConfigError(
            "NODE_TYPE is not set. Set NODE_TYPE=MEAN or NODE_TYPE=TRUE "
            "(astrologer decision, NDNA TASKS P0-08); there is no default."
        )
    try:
        return NodeType(raw.lower())
    except ValueError:
        raise ConfigError("NODE_TYPE must be MEAN or TRUE") from None


def source_code_url() -> str:
    return os.environ.get("SOURCE_CODE_URL", "").strip() or DEFAULT_SOURCE_CODE_URL


MIN_TOKEN_LENGTH = 24


def chart_token() -> str | None:
    """Shared secret for ``POST /chart``; ``None`` when unset or too short (endpoint then refuses)."""
    raw = os.environ.get("CHART_ENGINE_TOKEN", "").strip()
    return raw if len(raw) >= MIN_TOKEN_LENGTH else None
