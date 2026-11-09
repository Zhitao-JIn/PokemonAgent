"""Shared frozen case and model output schemas for choose and judge node evaluations."""

from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    model_validator,
)

Scalar: TypeAlias = StrictStr | StrictInt | StrictFloat | StrictBool | None


class ExactValue(BaseModel):
    """Match one exact JSON scalar value."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["exact"]
    value: Scalar


class OneOfValues(BaseModel):
    """Match any value in a non-empty set."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["one_of"]
    values: list[Scalar] = Field(min_length=1)


class NumericRange(BaseModel):
    """Match a numeric value in an inclusive interval."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["range"]
    minimum: StrictInt | StrictFloat
    maximum: StrictInt | StrictFloat

    @model_validator(mode="after")
    def _ordered_bounds(self) -> NumericRange:
        """Require the interval's lower bound to be no greater than its upper bound."""
        if self.minimum > self.maximum:
            raise ValueError("range minimum must be less than or equal to maximum")
        return self


ArgumentConstraint: TypeAlias = Annotated[
    ExactValue | OneOfValues | NumericRange,
    Field(discriminator="kind"),
]


class ScriptPattern(BaseModel):
    """Match a script name and optional argument constraints."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["script"]
    name: StrictStr = Field(min_length=1)
    args: dict[str, ArgumentConstraint] | None = None


class KeyPattern(BaseModel):
    """Match one unbatched, argument-free keyboard key."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["key"]
    key: StrictStr = Field(min_length=1)


class Coordinate(BaseModel):
    """One map coordinate used by a walk_to pattern."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    x: StrictInt
    y: StrictInt


class WalkToPattern(BaseModel):
    """Match walk_to when its destination is in the declared coordinate set."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["walk_to"]
    coordinates: list[Coordinate] = Field(min_length=1)


ChoosePattern: TypeAlias = Annotated[
    ScriptPattern | KeyPattern | WalkToPattern,
    Field(discriminator="kind"),
]


class ChooseLabel(BaseModel):
    """A closed-set predicate describing forbidden or exclusively allowed actions."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    rule: Literal["forbid", "allow_only"]
    patterns: list[ChoosePattern] = Field(min_length=1)


class JudgeLabel(BaseModel):
    """A mechanically supported expected judge decision and error category."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    expected_decision: Literal["achieved", "continue", "blocked"]
    error_type: Literal["false_achieved", "missed_achieved", "hard_positive", "correct"]
    basis: StrictStr = Field(min_length=1)


NodeLabel: TypeAlias = ChooseLabel | JudgeLabel


class CaseSource(BaseModel):
    """Trace and baseline locator for one frozen call."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    baseline: StrictStr
    sample_id: StrictStr
    time_index: StrictInt
    run_id: StrictStr
    task_id: StrictStr
    trace_uuid: StrictStr
    trace_seq: StrictInt
    trace_file: StrictStr


class FrozenPrompt(BaseModel):
    """The exact prompt version and text supplied to the sampled call."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    task: StrictStr
    version: StrictStr
    hash: StrictStr
    text: StrictStr


class EvidenceQuote(BaseModel):
    """One verbatim review quotation and whether it was visible in the frozen prompt."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    field: StrictStr = Field(min_length=1)
    quote: StrictStr
    phase: Literal["in_prompt", "post_call"]


class LabelReview(BaseModel):
    """Review state, timestamp, evidence quotations, and reviewer note."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["pending", "confirmed", "rejected"]
    reviewed_at: StrictStr
    evidence: list[EvidenceQuote]
    note: StrictStr


class NodeCase(BaseModel):
    """Complete required envelope for one frozen choose or judge invocation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: StrictStr = Field(min_length=1)
    node: Literal["choose", "judge"]
    tier: Literal["short", "mid"]
    layer: Literal["task", "episode", "run"]
    source: CaseSource
    prompt: FrozenPrompt
    prompt_origin: Literal["baseline_871", "rebuilt_current", "legacy"]
    images: list[StrictStr]
    scene: StrictStr | None
    keys: list[StrictStr]
    baseline_output: StrictStr
    label: NodeLabel
    label_review: LabelReview
    tags: list[StrictStr]

    @model_validator(mode="after")
    def _label_matches_node(self) -> NodeCase:
        """Keep choose labels on choose cases and judge labels on judge cases."""
        if self.node == "choose" and not isinstance(self.label, ChooseLabel):
            raise ValueError("choose cases require ChooseLabel")
        if self.node == "judge" and not isinstance(self.label, JudgeLabel):
            raise ValueError("judge cases require JudgeLabel")
        if self.node == "choose" and self.layer != "task":
            raise ValueError("choose cases must use the task layer")
        return self

    def assert_prompt_is_unleaked(self) -> None:
        """Assert that frozen prompts exclude baseline output and review quotations."""
        if self.baseline_output:
            assert self.baseline_output not in self.prompt.text, (
                f"{self.case_id}: prompt contains baseline_output"
            )
        for evidence in self.label_review.evidence:
            if evidence.phase == "post_call" and evidence.quote:
                assert evidence.quote not in self.prompt.text, (
                    f"{self.case_id}: prompt contains post-call label_review evidence"
                )


class ActionSegment(BaseModel):
    """One keyboard key and the number of consecutive presses."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: StrictStr = Field(min_length=1)
    times: StrictInt = Field(default=1, ge=1)


class ScriptCall(BaseModel):
    """A script action and its scalar arguments."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: StrictStr = Field(min_length=1)
    args: dict[str, Scalar]


class NodeAction(BaseModel):
    """Parsed choose output, containing exactly one script or keyboard sequence."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    sequence: list[ActionSegment] = Field(default_factory=list)
    script: ScriptCall | None = None

    @model_validator(mode="after")
    def _one_action_shape(self) -> NodeAction:
        """Require exactly one non-empty action representation."""
        if bool(self.sequence) == (self.script is not None):
            raise ValueError("action must contain exactly one of sequence or script")
        return self


class NodeModelOutput(BaseModel):
    """One model call result or a named failure for deterministic scoring."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    action: NodeAction | None = None
    decision: Literal["achieved", "continue", "blocked"] | None = None
    error_type: StrictStr | None = None
    error: StrictStr | None = None
    parse_failure: StrictBool = False
    attempts: StrictInt = Field(default=1, ge=1)

    @model_validator(mode="after")
    def _one_result_shape(self) -> NodeModelOutput:
        """Require either one valid node result or a named call failure."""
        has_value = self.action is not None or self.decision is not None
        if self.error_type and has_value:
            raise ValueError("model output cannot contain both a value and an error")
        if bool(self.error_type) == has_value:
            raise ValueError("model output must contain one value or a named error")
        if self.action is not None and self.decision is not None:
            raise ValueError("model output cannot contain both action and decision")
        return self


__all__ = [
    "ActionSegment",
    "ArgumentConstraint",
    "CaseSource",
    "ChooseLabel",
    "ChoosePattern",
    "Coordinate",
    "ExactValue",
    "EvidenceQuote",
    "FrozenPrompt",
    "JudgeLabel",
    "LabelReview",
    "NodeAction",
    "NodeCase",
    "NodeLabel",
    "NodeModelOutput",
    "NumericRange",
    "OneOfValues",
    "ScriptCall",
    "ScriptPattern",
    "WalkToPattern",
    "KeyPattern",
]
