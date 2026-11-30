"""Loading and validating the approved Jyotish rule data (jyotish-rules-v1.json)."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path

import pytest

from chart_engine.houses import SIGNS
from chart_engine.rules import (
    RULES_FILENAME,
    RulesError,
    load_rules,
    parse_rules,
    read_json_file,
)

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "src" / "chart_engine" / "data"


@pytest.fixture(scope="module")
def raw() -> dict:
    return json.loads((DATA_DIR / RULES_FILENAME).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def names() -> dict:
    return json.loads((DATA_DIR / "nakshatra-names.json").read_text(encoding="utf-8"))


def test_packaged_rules_load_once_and_are_v1() -> None:
    rules = load_rules()
    assert rules is load_rules()  # cached: loaded once per process
    assert rules.version == "1.0.0"
    assert rules.signs == SIGNS
    assert rules.node_type == "mean"
    assert rules.nodes_always_retrograde is True


def test_packaged_copy_matches_ndna_rules() -> None:
    # Optional: point NDNA_RULES_FILE at NDNA docs/rules/jyotish-rules-v1.json.
    other = os.environ.get("NDNA_RULES_FILE")
    if not other:
        pytest.skip("NDNA_RULES_FILE not set")
    assert Path(other).read_bytes() == (DATA_DIR / RULES_FILENAME).read_bytes()


def test_nakshatra_names_from_design_table(names: dict) -> None:
    rules = load_rules()
    assert len(rules.nakshatra_names) == 27
    assert rules.nakshatra_names[0] == ("Ashwini", "अश्विनी")
    assert rules.nakshatra_names[26] == ("Revati", "रेवती")
    assert [n for n, _ in rules.nakshatra_names] == [e["name"] for e in names["nakshatras"]]


def test_missing_file_fails_loudly(tmp_path: Path) -> None:
    with pytest.raises(RulesError, match="not found"):
        read_json_file(tmp_path / "nope.json")


def test_malformed_json_fails_loudly(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{ not json", encoding="utf-8")
    with pytest.raises(RulesError, match="malformed"):
        read_json_file(bad)


def _set(path: tuple, value):
    def mutate(d: dict) -> None:
        target = d
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
    return mutate


def _delete(path: tuple):
    def mutate(d: dict) -> None:
        target = d
        for key in path[:-1]:
            target = target[key]
        del target[path[-1]]
    return mutate


MUTATIONS = {
    "no_version": _delete(("version",)),
    "bad_version": _set(("version",), "v1"),
    "signs_reordered": _set(("signs",), list(reversed(SIGNS))),
    "sign_lord_not_a_graha": _set(("sign_lords", 0), "Pluto"),
    "eleven_sign_lords": lambda d: d["sign_lords"].pop(),
    "node_type_unknown": _set(("nodes", "type"), "osculating"),
    "always_retrograde_not_bool": _set(("nodes", "always_retrograde"), "yes"),
    "ketu_rule_changed": _set(("nodes", "ketu"), "rahu + 90"),
    "nakshatra_count": _set(("nakshatra", "count"), 28),
    "nakshatra_span": _set(("nakshatra", "span_deg"), 13.0),
    "pada_span": _set(("nakshatra", "pada_span_deg"), 3.0),
    "lord_sequence_bad_graha": _set(("nakshatra", "lord_sequence", 0), "Pluto"),
    "lord_sequence_short": lambda d: d["nakshatra"]["lord_sequence"].pop(),
    "lord_rule_changed": _set(("nakshatra", "lord_rule"), "lord = something else"),
    "d9_method": _set(("navamsa_d9", "method"), "somanatha"),
    "d9_rule_changed": _set(("navamsa_d9", "rule"), "d9 = sign"),
    "exaltation_missing_graha": _delete(("exaltation", "Saturn")),
    "exaltation_bad_sign": _set(("exaltation", "Sun", "sign"), "Ophiuchus"),
    "exaltation_bad_deep_deg": _set(("exaltation", "Sun", "deep_deg"), 30),
    "debilitation_rule_changed": _set(("debilitation_rule",), "sign before exaltation"),
    "mt_from_ge_to": _set(("moolatrikona", "Sun", "to_deg"), 0),
    "mt_out_of_range": _set(("moolatrikona", "Sun", "to_deg"), 31),
    "mt_unknown_graha": _set(("moolatrikona", "Pluto"), {"sign": "Leo", "from_deg": 0, "to_deg": 1}),
    "mt_range_rule_changed": _set(("moolatrikona_range_rule",), "inclusive both ends"),
    "own_signs_disagree_with_lords": _set(("own_signs", "Sun"), ["Leo", "Aries"]),
    "own_signs_missing_graha": _delete(("own_signs", "Ketu")),
    "precedence_unknown_step": _set(("dignity_precedence",), ["exalted", "debilitated", "moolatrikona", "own", "vibes"]),
    "precedence_missing_step": _set(("dignity_precedence",), ["exalted", "debilitated", "own", "compound_relationship"]),
    "natural_friend_and_enemy": _set(("natural_relationship", "Sun", "enemies"), ["Moon"]),
    "natural_self_friend": _set(("natural_relationship", "Sun", "friends"), ["Sun"]),
    "natural_missing_graha": _delete(("natural_relationship", "Venus")),
    "natural_rule_changed": _set(("natural_relationship_rule",), "unlisted planets are enemies"),
    "temporal_bad_house": _set(("temporal_relationship", "friend_if_dispositor_in_house_from_planet"), [2, 13]),
    "temporal_otherwise_changed": _set(("temporal_relationship", "otherwise"), "neutral"),
    "compound_label_missing": _delete(("compound_relationship", "labels", "-2")),
    "compound_label_unknown": _set(("compound_relationship", "labels", "2"), "bestie"),
    "orb_negative": _set(("combustion_orbs_deg", "Moon"), -1),
    "orb_for_sun": _set(("combustion_orbs_deg", "Sun"), 5),
    "retro_orb_without_direct_orb": _set(("combustion_orbs_retrograde_deg", "Rahu"), 5),
    "combustion_rule_changed": _set(("combustion_rule",), "combust if distance < orb"),
}


@pytest.mark.parametrize("case", sorted(MUTATIONS))
def test_invalid_rules_rejected(raw: dict, names: dict, case: str) -> None:
    broken = copy.deepcopy(raw)
    MUTATIONS[case](broken)
    with pytest.raises(RulesError):
        parse_rules(broken, names)


def test_unmodified_rules_parse(raw: dict, names: dict) -> None:
    assert parse_rules(copy.deepcopy(raw), names).version == "1.0.0"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda n: n["nakshatras"].pop(),
        lambda n: n["nakshatras"][3].update(index=99),
        lambda n: n["nakshatras"][3].update(name=""),
    ],
)
def test_invalid_nakshatra_names_rejected(raw: dict, names: dict, mutate) -> None:
    broken = copy.deepcopy(names)
    mutate(broken)
    with pytest.raises(RulesError):
        parse_rules(copy.deepcopy(raw), broken)


def test_app_startup_loads_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    import chart_engine.main as main

    def broken() -> None:
        raise RulesError("rules data file not found: x.json")

    monkeypatch.setattr(main, "load_rules", broken)
    with pytest.raises(RulesError):
        with TestClient(main.app):
            pass
