"""Approved Jyotish rule data (``data/jyotish-rules-v1.json``), loaded once and validated.

Every astrology rule value the engine uses (sign lords, nakshatra lords, exaltation,
moolatrikona, own signs, friendships, combustion orbs, node settings) comes from this file.
Code never hard-codes those values. The file is a byte-identical copy of NDNA
``docs/rules/jyotish-rules-v1.json`` (approved by the user, 30 Nov 2026).

Some rules in the file are written as text (e.g. the D9 formula). The code implements exactly
that text, and the loader pins the text: if a future version of the file changes a textual rule,
loading fails until the code is updated to match. Nothing is silently reinterpreted.

Display names of the 27 nakshatras come from ``data/nakshatra-names.json`` (DESIGN.md §2).

Loading fails loudly (``RulesError``) if a file is missing, is not valid JSON, or does not pass
validation. The service also loads the rules at startup so a broken file stops it immediately.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from importlib import resources
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

from chart_engine.houses import SIGNS

RULES_FILENAME = "jyotish-rules-v1.json"
NAMES_FILENAME = "nakshatra-names.json"

GRAHAS: tuple[str, ...] = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")
NODES = ("Rahu", "Ketu")

# Dignity steps the code knows how to evaluate. Their ORDER comes from dignity_precedence.
DIGNITY_STEPS = frozenset({"exalted", "debilitated", "moolatrikona", "own", "compound_relationship"})
# Compound-relationship labels the response contract (schema "dignity" enum) can carry.
COMPOUND_LABELS = frozenset({"great_friend", "friend", "neutral", "enemy", "great_enemy"})

# Textual rules implemented in code; the file must still say exactly this (see module doc).
PINNED_TEXT: dict[tuple[str, ...], str] = {
    ("nodes", "ketu"): "rahu + 180",
    ("nakshatra", "lord_rule"): "lord = lord_sequence[(index0) mod 9]",
    ("navamsa_d9", "method"): "parashari",
    ("navamsa_d9", "rule"): "d9_sign_index0 = (sign_index0 * 9 + floor(degree_in_sign / (30/9))) mod 12",
    ("debilitation_rule",): "the sign opposite (7th from) the exaltation sign",
    ("moolatrikona_range_rule",): "from_deg inclusive, to_deg exclusive",
    ("natural_relationship_rule",): "any planet not listed as friend or enemy is neutral",
    ("temporal_relationship", "otherwise"): "enemy",
    ("compound_relationship", "score"): "natural (+1 friend / 0 neutral / -1 enemy) + temporal (+1 / -1)",
    ("combustion_rule",): "combust if angular distance to the Sun <= orb; Sun, Rahu, Ketu are never combust",
}
# Planets the pinned combustion_rule text names as never combust.
_NEVER_COMBUST_IN_TEXT = frozenset({"Sun", "Rahu", "Ketu"})


class RulesError(RuntimeError):
    """The rules data file is missing, malformed or invalid."""


@dataclass(frozen=True)
class Rules:
    version: str
    signs: tuple[str, ...]
    sign_lords: tuple[str, ...]  # index 0 = Aries
    node_type: str  # "mean" or "true"
    nodes_always_retrograde: bool
    nakshatra_count: int
    nakshatra_lords: tuple[str, ...]  # lord_sequence
    nakshatra_names: tuple[tuple[str, str], ...]  # (English, Hindi), index 0 = nakshatra 1
    exaltation: Mapping[str, int]  # graha -> sign index (1..12)
    debilitation: Mapping[str, int]  # graha -> sign index (1..12)
    moolatrikona: Mapping[str, tuple[int, float, float]]  # graha -> (sign index, from_deg, to_deg)
    own_signs: Mapping[str, frozenset[int]]
    dignity_precedence: tuple[str, ...]
    natural_friends: Mapping[str, frozenset[str]]
    natural_enemies: Mapping[str, frozenset[str]]
    temporal_friend_houses: frozenset[int]
    compound_labels: Mapping[int, str]
    combustion_orbs: Mapping[str, float]
    combustion_orbs_retrograde: Mapping[str, float]

    @property
    def never_combust(self) -> frozenset[str]:
        return frozenset(GRAHAS) - frozenset(self.combustion_orbs)


# ---------------------------------------------------------------- reading


def read_json_file(path: Path) -> Any:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise RulesError(f"rules data file not found: {Path(path).name}") from None
    except OSError as exc:
        raise RulesError(f"rules data file unreadable: {Path(path).name} ({exc.strerror})") from None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RulesError(f"rules data file is malformed JSON: {Path(path).name} (line {exc.lineno})") from None


def _read_package_json(filename: str) -> Any:
    resource = resources.files("chart_engine").joinpath("data", filename)
    with resources.as_file(resource) as path:
        return read_json_file(path)


@lru_cache(maxsize=1)
def load_rules() -> Rules:
    """The packaged, validated rules. Loaded once per process."""
    return parse_rules(_read_package_json(RULES_FILENAME), _read_package_json(NAMES_FILENAME))


# ---------------------------------------------------------------- validation helpers


def _fail(msg: str) -> None:
    raise RulesError(f"invalid rules data: {msg}")


def _get(d: Any, *path: str) -> Any:
    cur = d
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            _fail(f"missing key {'.'.join(path)}")
        cur = cur[key]
    return cur


def _sign(name: Any, where: str) -> int:
    if name not in SIGNS:
        _fail(f"{where}: unknown sign {name!r}")
    return SIGNS.index(name) + 1


def _graha(name: Any, where: str) -> str:
    if name not in GRAHAS:
        _fail(f"{where}: unknown graha {name!r}")
    return name


def _number(value: Any, where: str, lo: float, hi: float, *, hi_inclusive: bool = True) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        _fail(f"{where}: not a number")
    if value < lo or value > hi or (not hi_inclusive and value == hi):
        _fail(f"{where}: {value} out of range")
    return float(value)


def _graha_table(table: Any, where: str, *, required: frozenset[str] | None) -> dict:
    if not isinstance(table, dict):
        _fail(f"{where}: must be an object")
    for key in table:
        _graha(key, where)
    if required is not None and set(table) != set(required):
        _fail(f"{where}: must list exactly {sorted(required)}")
    return table


# ---------------------------------------------------------------- parsing


def parse_rules(raw: Any, names: Any) -> Rules:
    """Validate the raw rules + names JSON and build an immutable ``Rules``."""
    if not isinstance(raw, dict):
        _fail("top level must be an object")
    all_grahas = frozenset(GRAHAS)

    for path, text in PINNED_TEXT.items():
        if _get(raw, *path) != text:
            _fail(f"{'.'.join(path)} changed; update the code before using a new rule text")

    version = _get(raw, "version")
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        _fail("version must be MAJOR.MINOR.PATCH")

    signs = _get(raw, "signs")
    if signs != list(SIGNS):
        _fail("signs must be the 12 signs Aries..Pisces in order (contract names)")

    lords = _get(raw, "sign_lords")
    if not isinstance(lords, list) or len(lords) != 12:
        _fail("sign_lords must list 12 grahas")
    sign_lords = tuple(_graha(g, "sign_lords") for g in lords)

    node_type = _get(raw, "nodes", "type")
    if node_type not in ("mean", "true"):
        _fail("nodes.type must be 'mean' or 'true'")
    always_retro = _get(raw, "nodes", "always_retrograde")
    if not isinstance(always_retro, bool):
        _fail("nodes.always_retrograde must be true or false")

    count = _get(raw, "nakshatra", "count")
    if count != 27:
        _fail("nakshatra.count must be 27")
    if _get(raw, "nakshatra", "span_deg") != float(Fraction(360, count)):
        _fail("nakshatra.span_deg must equal 360 / count")
    if _get(raw, "nakshatra", "pada_span_deg") != float(Fraction(360, count * 4)):
        _fail("nakshatra.pada_span_deg must equal span_deg / 4")
    seq = _get(raw, "nakshatra", "lord_sequence")
    if not isinstance(seq, list) or len(seq) != 9 or set(seq) != all_grahas:
        _fail("nakshatra.lord_sequence must list each of the 9 grahas once")

    if not isinstance(names, dict) or not isinstance(names.get("nakshatras"), list):
        _fail("nakshatra names: missing 'nakshatras' list")
    entries = names["nakshatras"]
    if len(entries) != count:
        _fail("nakshatra names: need exactly 27 entries")
    nak_names = []
    for i, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict) or entry.get("index") != i:
            _fail(f"nakshatra names: entry {i} has the wrong index")
        en, hi = entry.get("name"), entry.get("name_hi")
        if not (isinstance(en, str) and en.strip() and isinstance(hi, str) and hi.strip()):
            _fail(f"nakshatra names: entry {i} needs name and name_hi")
        nak_names.append((en, hi))

    exaltation, debilitation = {}, {}
    for g, row in _graha_table(_get(raw, "exaltation"), "exaltation", required=all_grahas).items():
        s = _sign(_get(row, "sign"), f"exaltation.{g}")
        _number(_get(row, "deep_deg"), f"exaltation.{g}.deep_deg", 0, 30, hi_inclusive=False)
        exaltation[g] = s
        debilitation[g] = (s - 1 + 6) % 12 + 1  # pinned debilitation_rule: 7th from exaltation

    moolatrikona = {}
    for g, row in _graha_table(_get(raw, "moolatrikona"), "moolatrikona", required=None).items():
        s = _sign(_get(row, "sign"), f"moolatrikona.{g}")
        lo = _number(_get(row, "from_deg"), f"moolatrikona.{g}.from_deg", 0, 30)
        hi = _number(_get(row, "to_deg"), f"moolatrikona.{g}.to_deg", 0, 30)
        if not lo < hi:
            _fail(f"moolatrikona.{g}: from_deg must be < to_deg")
        moolatrikona[g] = (s, lo, hi)

    own_signs = {}
    for g, lst in _graha_table(_get(raw, "own_signs"), "own_signs", required=all_grahas).items():
        if not isinstance(lst, list) or not lst:
            _fail(f"own_signs.{g}: must be a non-empty list")
        own_signs[g] = frozenset(_sign(s, f"own_signs.{g}") for s in lst)
    for g in GRAHAS:
        if g in NODES:
            continue
        ruled = frozenset(i + 1 for i, lord in enumerate(sign_lords) if lord == g)
        if own_signs[g] != ruled:
            _fail(f"own_signs.{g} disagrees with sign_lords")

    precedence = _get(raw, "dignity_precedence")
    if not isinstance(precedence, list) or len(precedence) != len(DIGNITY_STEPS) or set(precedence) != DIGNITY_STEPS:
        _fail(f"dignity_precedence must order exactly {sorted(DIGNITY_STEPS)}")

    friends, enemies = {}, {}
    for g, row in _graha_table(_get(raw, "natural_relationship"), "natural_relationship", required=all_grahas).items():
        f = _get(row, "friends")
        e = _get(row, "enemies")
        if not isinstance(f, list) or not isinstance(e, list):
            _fail(f"natural_relationship.{g}: friends/enemies must be lists")
        fs = frozenset(_graha(x, f"natural_relationship.{g}") for x in f)
        es = frozenset(_graha(x, f"natural_relationship.{g}") for x in e)
        if fs & es or g in fs | es:
            _fail(f"natural_relationship.{g}: overlapping or self-referencing lists")
        friends[g], enemies[g] = fs, es

    houses = _get(raw, "temporal_relationship", "friend_if_dispositor_in_house_from_planet")
    if not isinstance(houses, list) or not houses or any(
        isinstance(h, bool) or not isinstance(h, int) or not 1 <= h <= 12 for h in houses
    ):
        _fail("temporal_relationship houses must be integers 1..12")

    labels_raw = _get(raw, "compound_relationship", "labels")
    if not isinstance(labels_raw, dict) or set(labels_raw) != {"2", "1", "0", "-1", "-2"}:
        _fail("compound_relationship.labels must cover scores -2..2")
    labels = {int(k): v for k, v in labels_raw.items()}
    if set(labels.values()) != COMPOUND_LABELS:
        _fail(f"compound_relationship.labels must be {sorted(COMPOUND_LABELS)}")

    orbs = {
        g: _number(v, f"combustion_orbs_deg.{g}", 0, 180)
        for g, v in _graha_table(_get(raw, "combustion_orbs_deg"), "combustion_orbs_deg", required=None).items()
    }
    if all_grahas - frozenset(orbs) != _NEVER_COMBUST_IN_TEXT:
        _fail("combustion_orbs_deg must list every graha except Sun, Rahu, Ketu")
    retro_orbs = {
        g: _number(v, f"combustion_orbs_retrograde_deg.{g}", 0, 180)
        for g, v in _graha_table(
            _get(raw, "combustion_orbs_retrograde_deg"), "combustion_orbs_retrograde_deg", required=None
        ).items()
    }
    if not set(retro_orbs) <= set(orbs):
        _fail("combustion_orbs_retrograde_deg lists a graha without a direct orb")

    return Rules(
        version=version,
        signs=tuple(signs),
        sign_lords=sign_lords,
        node_type=node_type,
        nodes_always_retrograde=always_retro,
        nakshatra_count=count,
        nakshatra_lords=tuple(seq),
        nakshatra_names=tuple(nak_names),
        exaltation=MappingProxyType(exaltation),
        debilitation=MappingProxyType(debilitation),
        moolatrikona=MappingProxyType(moolatrikona),
        own_signs=MappingProxyType(own_signs),
        dignity_precedence=tuple(precedence),
        natural_friends=MappingProxyType(friends),
        natural_enemies=MappingProxyType(enemies),
        temporal_friend_houses=frozenset(houses),
        compound_labels=MappingProxyType(labels),
        combustion_orbs=MappingProxyType(orbs),
        combustion_orbs_retrograde=MappingProxyType(retro_orbs),
    )
