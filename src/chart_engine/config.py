"""Runtime configuration (environment variables only; no secrets live here).

- ``SE_EPHE_PATH``: optional directory with Swiss Ephemeris ``.se1`` data files. If unset
  (the default), the built-in **Moshier** ephemeris is used and no data files are needed.
- ``SOURCE_CODE_URL``: public URL of this service's source code, offered to every network
  user as required by AGPL-3.0 section 13.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

# Placeholder until the public repository exists (NDNA TASKS: create public repo).
# Must be replaced with the real public URL before this service is deployed anywhere.
DEFAULT_SOURCE_CODE_URL = "https://github.com/harshpareekMPM/ndna-chart-engine"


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


def source_code_url() -> str:
    return os.environ.get("SOURCE_CODE_URL", "").strip() or DEFAULT_SOURCE_CODE_URL
