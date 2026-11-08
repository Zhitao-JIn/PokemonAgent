"""Fixed trace roots and rule vocabulary for the 871 node scan."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TRACE_ROOT = PROJECT_ROOT.parent / "prompt-cache" / ".tmp" / "prompt_cache_cp4"
SHORT_ROOT = TRACE_ROOT / "rerun_after872/short_baseline_20261107/epochs/short_e1/runs"
MID_OLD_ROOT = TRACE_ROOT / "rerun_continued_20261106T170233Z/mid_e1/runs"
MID_NEW_ROOT = TRACE_ROOT / "rerun_after872/targeted_divergence/mid_e1/runs"
COMPOSITION_FILE = (
    TRACE_ROOT / "rerun_after872/composite_baseline_20261107/mid_baseline_composite.json"
)
ATTEMPTS_FILE = TRACE_ROOT / "workbook_source_20261107/prompt_cache_all_scorers_input.json"
REFUSAL_CODES = {"exit_required", "target_required", "rejected", "script_rejected", "invalid_args"}
BARE_KEYS = {"up", "down", "left", "right", "a", "b", "start"}
IMAGE_AUDIT_UUIDS = {
    "01a1b3be-7e05-7ed9-823a-7b609a5652ea",
    "01a1b1d1-6892-721f-a858-c7e5df23b63d",
    "01a1b1d3-c3f8-7d0a-ba08-8b350b7e202e",
}
