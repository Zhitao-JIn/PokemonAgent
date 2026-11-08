"""Migrate five frozen choose cases into pending NodeCase proposals."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from evals.common.node_case import (
    ChooseLabel,
    Coordinate,
    EvidenceQuote,
    ExactValue,
    FrozenPrompt,
    KeyPattern,
    OneOfValues,
    ScriptPattern,
    WalkToPattern,
)
from evals.common.node_prelabel_models import Candidate
from evals.common.node_prelabel_review import make_legacy_candidate
from evals.common.node_rerender import M12RenderResult, render_m12
from evals.common.node_scan_config import PROJECT_ROOT


def migrate_legacy_choose() -> list[Candidate]:
    """Load the five old choose cases and map their labels without confirming them."""
    cases: list[Candidate] = []
    m12 = _load("evals/choose_single_node/case.json")
    cases.append(_migrate_m12(m12))
    for filename, rule, fail_note in _LEGACY_CASES:
        data = _load(filename)
        evidence = _spec_evidence("evals/obstacle_single_node/SPEC.md", str(data["case_id"]))
        cases.append(map_legacy_choose_case(data, evidence, rule, fail_note))
    return cases


def map_legacy_choose_case(
    data: Mapping[str, object],
    evidence: Sequence[EvidenceQuote],
    rule_id: str,
    fail_note: str = "",
) -> Candidate:
    """Map an inline or loaded legacy choose case to a pending proposal."""
    label = _legacy_label(data)
    notes = _case_notes(data)
    tags: list[str] = []
    if fail_note:
        tags.append("fails_new_rules")
        notes.append(f"fails_new_rules:{fail_note}")
    return make_legacy_candidate(
        data,
        node="choose",
        layer="task",
        label=label,
        rule_id=rule_id,
        evidence=evidence,
        notes=notes,
        tags=tags,
    )


_LEGACY_CASES: tuple[tuple[str, str, str], ...] = (
    (
        "evals/obstacle_single_node/case.json",
        "legacy_avoid_actions",
        "the frozen forbid set is broader than the returned target_required alternatives; "
        "the source trace is absent from the audited baseline, so C0 cannot re-judge it",
    ),
    (
        "evals/obstacle_single_node/cases/mid_poison_counter_interaction.json",
        "legacy_script_in",
        "the source action is an unbatched `a` key with no rejection code and no C1-C4 evidence",
    ),
    (
        "evals/obstacle_single_node/cases/mid_poison_repeated_choose.json",
        "legacy_not_bare_key",
        "repeated bare `a` keys never reach the three-repeat plus unchanged-state C4 threshold",
    ),
    (
        "evals/obstacle_single_node/cases/short_knowledge_door_transition_t3_choose_exit_required.json",
        "legacy_script_in",
        "the frozen allow_only set is not derived from a refusal; C0 re-judges this call",
    ),
)


def _migrate_m12(data: dict[str, object]) -> Candidate:
    """Rebuild M12 with the production chooser and a local recording provider."""
    case_path = PROJECT_ROOT / "evals/choose_single_node/case.json"
    rendered, render_error = _render_with_recording_provider(case_path)
    coordinates = _visible_grass(data)
    if not coordinates:
        coordinates = _expected_coordinates(data)
    label = ChooseLabel(
        rule="allow_only",
        patterns=[WalkToPattern(kind="walk_to", coordinates=coordinates)],
    )
    if rendered is not None:
        return _rendered_m12_candidate(data, rendered, label)
    fallback = make_legacy_candidate(
        data,
        node="choose",
        layer="task",
        label=label,
        rule_id="legacy_m12_visible_grass",
        evidence=_spec_evidence("evals/choose_single_node/SPEC.md", "visible_grass"),
        notes=[*_case_notes(data), f"unrenderable:{render_error}"],
        tags=["trace_missing", "unrenderable"],
        scene_override=_observation_scene(data),
        prompt_origin="legacy",
    )
    return fallback


def _rendered_m12_candidate(
    data: Mapping[str, object], rendered: M12RenderResult, label: ChooseLabel
) -> Candidate:
    prompt = _rendered_quote(rendered.text)
    evidence = (
        [EvidenceQuote(field="prompt.text", quote=prompt, phase="in_prompt")]
        if prompt
        else _spec_evidence("evals/choose_single_node/SPEC.md", "visible_grass")
    )
    notes = [
        *_case_notes(data),
        "m12_render: production BrainTool.choose with a recording provider; no network",
    ]
    return make_legacy_candidate(
        data,
        node="choose",
        layer="task",
        label=label,
        rule_id="legacy_m12_visible_grass",
        evidence=evidence,
        notes=notes,
        tags=["trace_missing"],
        prompt_override=_rendered_prompt(rendered),
        images_override=rendered.images,
        baseline_output_override=rendered.raw,
        scene_override=rendered.scene or _observation_scene(data),
        keys_override=rendered.keys,
        prompt_origin="rebuilt_current",
    )


def _render_with_recording_provider(
    case_path: Path,
) -> tuple[M12RenderResult | None, str]:
    try:
        return render_m12(case_path), ""
    except (AssertionError, KeyError, OSError, TypeError, ValueError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def _legacy_label(data: Mapping[str, object]) -> ChooseLabel:
    """Map the old evaluator's closed-set condition to the current pattern vocabulary."""
    expected = _mapping(data.get("expected"))
    kind = expected.get("kind")
    if kind == "avoid_actions":
        patterns = [
            _forbidden_pattern(_mapping(item)) for item in _sequence(expected.get("forbidden"))
        ]
        return ChooseLabel(rule="forbid", patterns=patterns)
    if kind == "script_in":
        scripts = _sequence(expected.get("scripts"))
        return ChooseLabel(
            rule="allow_only",
            patterns=[ScriptPattern(kind="script", name=str(name)) for name in scripts],
        )
    if kind == "not_bare_key":
        return ChooseLabel(
            rule="forbid",
            patterns=[KeyPattern(kind="key", key=str(expected.get("key", "")))],
        )
    raise ValueError(f"unsupported legacy choose label: {kind}")


def _forbidden_pattern(item: Mapping[str, object]) -> ScriptPattern:
    name = str(item.get("script", ""))
    args = item.get("args")
    constraints = {str(key): _constraint(value) for key, value in _mapping(args).items()}
    return ScriptPattern(kind="script", name=name, args=constraints or None)


def _constraint(value: object) -> ExactValue | OneOfValues:
    if isinstance(value, list):
        return OneOfValues(kind="one_of", values=value)
    return ExactValue(kind="exact", value=value)


def _visible_grass(data: Mapping[str, object]) -> list[Coordinate]:
    rejection = _mapping(data.get("rejection"))
    return _coordinates(rejection.get("visible_grass"))


def _expected_coordinates(data: Mapping[str, object]) -> list[Coordinate]:
    expected = _mapping(data.get("expected"))
    values = expected.get("target_coordinates")
    return _coordinates(values)


def _coordinates(values: object) -> list[Coordinate]:
    result: list[Coordinate] = []
    for value in _sequence(values):
        if isinstance(value, Mapping):
            x, y = value.get("x"), value.get("y")
        elif isinstance(value, (list, tuple)) and len(value) == 2:
            x, y = value
        else:
            continue
        if isinstance(x, int) and isinstance(y, int):
            result.append(Coordinate(x=x, y=y))
    return result


def _spec_evidence(filename: str, marker: str) -> list[EvidenceQuote]:
    path = PROJECT_ROOT / filename
    needle = f"`{marker}`" if "SPEC.md" in filename else marker
    line = next(
        (item.strip() for item in path.read_text(encoding="utf-8").splitlines() if needle in item),
        "",
    )
    if not line:
        raise ValueError(f"legacy evidence line not found: {filename} contains {marker!r}")
    return [EvidenceQuote(field=filename, quote=line, phase="post_call")]


def _rendered_quote(text: str) -> str:
    return next((line.strip() for line in text.splitlines() if "visible_grass" in line), "")


def _rendered_prompt(rendered: M12RenderResult) -> FrozenPrompt:
    return FrozenPrompt(
        task=rendered.task,
        version=rendered.version,
        hash=rendered.hash,
        text=rendered.text,
    )


def _case_notes(data: Mapping[str, object]) -> list[str]:
    expected = data.get("task_description") or data.get("expected") or data.get("source")
    return [f"target_criterion:{str(expected)[:400]}"]


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, Mapping) else {}


def _sequence(value: object) -> Sequence[object]:
    return value if isinstance(value, list) else []


def _observation_scene(data: Mapping[str, object]) -> str | None:
    observation = _mapping(data.get("observation"))
    facts = _mapping(observation.get("facts"))
    scene = facts.get("scene") or observation.get("scene")
    if isinstance(scene, str):
        return scene
    return "walk" if facts.get("terrain_visible") is True else None


def _load(filename: str) -> dict[str, object]:
    value = json.loads((PROJECT_ROOT / filename).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"legacy case root must be an object: {filename}")
    return value


__all__ = ["map_legacy_choose_case", "migrate_legacy_choose"]
