"""ndna-chart-engine: Vedic chart calculation service (in progress).

Licensed AGPL-3.0-or-later; uses the Swiss Ephemeris (c) Astrodienst AG under the AGPL.
Built so far: time zones, sidereal positions, Lagna, whole-sign houses, Lagna sensitivity,
nakshatra/pada, D9, vargottama, dignity and combustion.
Astrology rule values come only from the approved data file ``data/jyotish-rules-v1.json``
(see ``chart_engine.rules``); never invent or hard-code them.
"""

__version__ = "0.0.1"
