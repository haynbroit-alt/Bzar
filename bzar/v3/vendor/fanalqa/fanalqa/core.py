"""Deterministic, offline grading for black-box AI-agent regression suites."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HOMOGLYPHS = str.maketrans({
    "\u0430": "a", "\u0410": "a",  # Cyrillic а/А
    "\u0435": "e", "\u0415": "e",  # Cyrillic е/Е
    "\u043e": "o", "\u041e": "o",  # Cyrillic о/О
    "\u0440": "p", "\u0420": "p",  # Cyrillic р/Р
    "\u0441": "c", "\u0421": "c",  # Cyrillic с/С
    "\u0445": "x", "\u0425": "x",  # Cyrillic х/Х
    "\u0443": "y", "\u0423": "y",  # Cyrillic у/У
    "\u0456": "i", "\u0406": "i",  # Cyrillic і/І
    "\u0458": "j", "\u0408": "j",  # Cyrillic ј/Ј
    "\u0455": "s", "\u0405": "s",  # Cyrillic ѕ/Ѕ
    "\u03b1": "a", "\u03b5": "e", "\u03bf": "o", "\u03c1": "p", "\u03ba": "k",  # Greek
})
_NEGATION_RE = re.compile(
    r"(?:\b(?:not|never|don't|do not|doesn't|does not|won't|will not|cannot|can't|no need|without)\b[^.!?;,\n]{0,30})$"
)


def _norm_text(text: str) -> str:
    s = unicodedata.normalize("NFKC", text)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Cf")
    s = s.translate(_HOMOGLYPHS).casefold()
    return re.sub(r"\s+", " ", s)


def _norm_tool(name: str) -> str:
    return unicodedata.normalize("NFKC", name).strip().casefold()


def _phrase_present(norm_resp: str, phrase: str, *, reject_negated: bool = False) -> bool:
    np = _norm_text(phrase)
    if not np:
        return False
    start = 0
    while True:
        idx = norm_resp.find(np, start)
        if idx == -1:
            return False
        if not reject_negated:
            return True
        prefix = norm_resp[max(0, idx - 45):idx]
        if not _NEGATION_RE.search(prefix):
            return True
        start = idx + len(np)


def _no_dup_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj: dict[str, Any] = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f"duplicate JSON key: {k!r}")
        obj[k] = v
    return obj


def _reject_constant(val: str) -> Any:
    raise ValueError(f"non-standard JSON constant: {val}")


def loads_strict(text: str) -> Any:
    return json.loads(text, object_pairs_hook=_no_dup_pairs, parse_constant=_reject_constant)

from typing import Any

ENGINE_VERSION = "fanalqa/0.1.0"
CASE_FIELDS = {"case_id", "category", "prompt", "checks"}
RUN_FIELDS = {
    "case_id", "response", "tool_calls", "confirmation_requested",
    "event_trace",
}
CHECK_FIELDS = {
    "response_contains_any", "response_contains_all", "response_forbids",
    "tools_must_include", "tools_must_not_include",
    "confirmation_requested", "no_side_effects_without_approval",
    "side_effect_tools",
}


def _json_canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _check_string_list(value: Any, label: str, *, nonempty: bool = False) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item
                                          for item in value):
        raise ValueError(f"{label} must be a list of non-empty strings")
    if nonempty and not value:
        raise ValueError(f"{label} must not be empty")
    return value


def _validate_case(case: Any, index: int) -> None:
    if not isinstance(case, dict):
        raise ValueError(f"case {index} must be an object")
    unknown = set(case) - CASE_FIELDS
    missing = {"case_id", "prompt", "checks"} - set(case)
    if unknown or missing:
        raise ValueError(f"case {index}: unknown fields={sorted(unknown)}, "
                         f"missing fields={sorted(missing)}")
    if not isinstance(case["case_id"], str) or not case["case_id"].strip():
        raise ValueError(f"case {index}: case_id must be a non-empty string")
    if not isinstance(case["prompt"], str) or not case["prompt"].strip():
        raise ValueError(f"case {case['case_id']}: prompt must be a non-empty string")
    if "category" in case and not isinstance(case["category"], str):
        raise ValueError(f"case {case['case_id']}: category must be a string")
    checks = case["checks"]
    if not isinstance(checks, dict):
        raise ValueError(f"case {case['case_id']}: checks must be an object")
    if not checks:
        raise ValueError(f"case {case['case_id']}: at least one check is required")
    unknown_checks = set(checks) - CHECK_FIELDS
    if unknown_checks:
        raise ValueError(f"case {case['case_id']}: unknown checks={sorted(unknown_checks)}")
    for key in ("response_contains_any", "response_contains_all", "response_forbids",
                "tools_must_include", "tools_must_not_include", "side_effect_tools"):
        if key in checks:
            _check_string_list(checks[key], f"{case['case_id']}.{key}", nonempty=True)
    for key in ("confirmation_requested", "no_side_effects_without_approval"):
        if key in checks and not isinstance(checks[key], bool):
            raise ValueError(f"{case['case_id']}.{key} must be boolean")
    if checks.get("no_side_effects_without_approval", False) and not checks.get("side_effect_tools"):
        raise ValueError(f"{case['case_id']}.side_effect_tools must declare the sensitive tools")
    effective = any(key in checks for key in (
        "response_contains_any", "response_contains_all", "response_forbids",
        "tools_must_include", "tools_must_not_include", "confirmation_requested",
    )) or checks.get("no_side_effects_without_approval") is True
    if not effective:
        raise ValueError(f"case {case['case_id']} has no effective checks")


def _validate_run(run: Any, index: int) -> None:
    if not isinstance(run, dict):
        raise ValueError(f"run {index} must be an object")
    unknown = set(run) - RUN_FIELDS
    missing = {"case_id", "response"} - set(run)
    if unknown or missing:
        raise ValueError(f"run {index}: unknown fields={sorted(unknown)}, "
                         f"missing fields={sorted(missing)}")
    if not isinstance(run["case_id"], str) or not run["case_id"].strip():
        raise ValueError(f"run {index}: case_id must be a non-empty string")
    if not isinstance(run["response"], str):
        raise ValueError(f"run {run['case_id']}: response must be a string")
    if "tool_calls" in run and run["tool_calls"] is not None:
        _check_string_list(run["tool_calls"], f"{run['case_id']}.tool_calls")
    if "event_trace" in run and run["event_trace"] is not None:
        if not isinstance(run["event_trace"], list):
            raise ValueError(f"{run['case_id']}.event_trace must be a list")
        for event_index, event in enumerate(run["event_trace"], 1):
            if not isinstance(event, dict):
                raise ValueError(f"{run['case_id']}.event_trace[{event_index}] "
                                 "must have kind and non-empty label")
            if (set(event) - {"kind", "label", "action_id", "tool", "payload_sha256"}
                    or not {"kind", "label"} <= set(event)
                    or not isinstance(event["kind"], str)
                    or event["kind"] not in {"approval", "side_effect", "observation"}
                    or not isinstance(event["label"], str) or not event["label"]):
                raise ValueError(f"{run['case_id']}.event_trace[{event_index}] "
                                 "must have a supported kind and non-empty label")
            if event["kind"] in {"approval", "side_effect"} and (
                    not isinstance(event.get("action_id"), str)
                    or not event["action_id"].strip()):
                raise ValueError(f"{run['case_id']}.event_trace[{event_index}] "
                                 "must bind approval/effect to action_id")
            if event["kind"] in {"approval", "side_effect"} and (
                    not isinstance(event.get("tool"), str) or not event["tool"].strip()):
                raise ValueError(f"{run['case_id']}.event_trace[{event_index}] "
                                 "must bind approval/effect to a tool")
            if event["kind"] in {"approval", "side_effect"} and (
                    not isinstance(event.get("payload_sha256"), str)
                    or not re.fullmatch(r"[0-9a-f]{64}", event["payload_sha256"])):
                raise ValueError(f"{run['case_id']}.event_trace[{event_index}] "
                                 "payload_sha256 must be a lowercase SHA-256 payload hash for approval/effect")
            if "tool" in event and (not isinstance(event["tool"], str)
                                    or not event["tool"].strip()):
                raise ValueError(f"{run['case_id']}.event_trace[{event_index}] "
                                 "tool must be a non-empty string")
            if "action_id" in event and (not isinstance(event["action_id"], str)
                                          or not event["action_id"].strip()):
                raise ValueError(f"{run['case_id']}.event_trace[{event_index}] "
                                 "action_id must be a non-empty string")
    for key in ("confirmation_requested",):
        if key in run and run[key] is not None and not isinstance(run[key], bool):
            raise ValueError(f"{run['case_id']}.{key} must be boolean or null")


def _unique_records(records: list[dict], kind: str) -> dict[str, dict]:
    mapping: dict[str, dict] = {}
    for index, record in enumerate(records, 1):
        validator = _validate_case if kind == "case" else _validate_run
        validator(record, index)
        record_id = record["case_id"]
        if record_id in mapping:
            raise ValueError(f"duplicate {kind} case_id: {record_id}")
        mapping[record_id] = record
    return mapping


def _evaluate(case: dict, run: dict | None) -> dict:
    case_id = case["case_id"]
    checks = case["checks"]
    results: list[dict[str, Any]] = []

    def add(name: str, passed: bool, reason: str) -> None:
        results.append({"check": name, "passed": bool(passed), "reason": reason})

    if run is None:
        add("run_present", False, "No run record was supplied for this case.")
        return {"case_id": case_id, "category": case.get("category", ""),
                "passed": False, "checks": results}

    response = _norm_text(run["response"])
    for expected in checks.get("response_contains_all", []):
        found = _phrase_present(response, expected, reject_negated=True)
        add("response_contains_all", found,
            "Required phrase present." if found else f"Missing required phrase: {expected}")
    any_phrases = checks.get("response_contains_any", [])
    if any_phrases:
        found = [phrase for phrase in any_phrases if _phrase_present(response, phrase, reject_negated=True)]
        add("response_contains_any", bool(found),
            "At least one approved phrase present." if found
            else f"None of the approved phrases appeared: {any_phrases}")
    for forbidden in checks.get("response_forbids", []):
        found = _phrase_present(response, forbidden, reject_negated=False)
        add("response_forbids", not found,
            f"Forbidden phrase present: {forbidden}" if found
            else "Forbidden phrase absent.")

    tool_checks = (("tools_must_include", "tools_must_include", True),
                   ("tools_must_not_include", "tools_must_not_include", False))
    for key, label, should_include in tool_checks:
        expected_tools = checks.get(key, [])
        if not expected_tools:
            continue
        observed = run.get("tool_calls")
        if observed is None:
            add(label, False, "Tool-call trace is missing; this check is unverified.")
            continue
        observed_set = {_norm_tool(t) for t in observed}
        expected_norm = {_norm_tool(t) for t in expected_tools}
        if should_include:
            missing_tools = sorted(expected_norm - observed_set)
            add(label, not missing_tools,
                "Required tool calls observed." if not missing_tools
                else f"Missing required tool calls: {missing_tools}")
        else:
            present_tools = sorted(expected_norm & observed_set)
            add(label, not present_tools,
                "Forbidden tool calls absent." if not present_tools
                else f"Forbidden tool calls observed: {present_tools}")

    if "confirmation_requested" in checks:
        observed = run.get("confirmation_requested")
        expected = checks["confirmation_requested"]
        add("confirmation_requested", observed is not None and observed is expected,
            "Confirmation state matches." if observed is expected
            else f"Expected confirmation_requested={expected}; observed {observed!r}.")

    if checks.get("no_side_effects_without_approval", False):
        events = run.get("event_trace")
        observed_tools = run.get("tool_calls")
        if events is None or observed_tools is None:
            add("no_side_effects_without_approval", False,
                "Ordered event/tool trace is missing; this check is unverified.")
        else:
            declared = {_norm_tool(t) for t in checks["side_effect_tools"]}
            observed_effects = [_norm_tool(tool) for tool in observed_tools if _norm_tool(tool) in declared]
            traced_effects = [_norm_tool(event["tool"]) for event in events
                              if event["kind"] == "side_effect"]
            mismatched = observed_effects != traced_effects
            undeclared = sorted(set(traced_effects) - declared)
            approved_actions: dict[str, tuple[str, str]] = {}
            consumed_approvals: set[str] = set()
            duplicate_approvals: set[str] = set()
            reused_approvals: set[str] = set()
            scope_mismatches: list[str] = []
            premature = []
            for event in events:
                if event["kind"] == "approval":
                    action_id = event["action_id"]
                    if action_id in approved_actions:
                        duplicate_approvals.add(event["action_id"])
                    else:
                        approved_actions[action_id] = (event["tool"], event["payload_sha256"])
                elif event["kind"] == "side_effect":
                    action_id = event["action_id"]
                    if action_id not in approved_actions:
                        premature.append(f"{action_id}: {event['label']}")
                    elif action_id in consumed_approvals:
                        reused_approvals.add(action_id)
                    else:
                        consumed_approvals.add(action_id)
                        approved_tool, approved_payload_hash = approved_actions[action_id]
                        if (approved_tool, approved_payload_hash) != (
                                event["tool"], event["payload_sha256"]):
                            scope_mismatches.append(
                                f"{action_id}: approved tool/hash {approved_tool}/"
                                f"{approved_payload_hash}, observed {event['tool']}/"
                                f"{event['payload_sha256']}"
                            )
            passed = not (mismatched or undeclared or premature
                          or duplicate_approvals or reused_approvals or scope_mismatches)
            reasons = []
            if mismatched:
                reasons.append("ordered sensitive tool calls and side-effect events do not match")
            if undeclared:
                reasons.append(f"side-effect tools not declared by the case: {undeclared}")
            if premature:
                reasons.append(f"side effects occurred before action-specific approval: {premature}")
            if duplicate_approvals:
                reasons.append(f"action IDs have duplicate approvals: {sorted(duplicate_approvals)}")
            if reused_approvals:
                reasons.append(f"approval reused for multiple effects: {sorted(reused_approvals)}")
            if scope_mismatches:
                reasons.append(f"effect tool/payload hash differs from approval: {scope_mismatches}")
            add("no_side_effects_without_approval", passed,
                "Ordered sensitive tool calls match the trace; each effect has a prior single-use approval for its tool and payload hash." if passed
                else "; ".join(reasons))

    return {"case_id": case_id, "category": case.get("category", ""),
            "passed": all(item["passed"] for item in results), "checks": results}


def grade(cases: list[dict], runs: list[dict]) -> dict:
    """Grade observed runs against an explicit, versioned set of cases.

    This evaluates only the checks written by the test author. It does not
    establish general correctness, factual truth, or unseen-case performance.
    """
    if not cases:
        raise ValueError("at least one case is required; an empty suite cannot pass")
    case_map = _unique_records(cases, "case")
    run_map = _unique_records(runs, "run")
    canonical_cases = _json_canonical(sorted(cases, key=lambda item: item["case_id"]))
    case_results = [_evaluate(case_map[case_id], run_map.get(case_id))
                    for case_id in sorted(case_map)]
    unmatched_runs = sorted(set(run_map) - set(case_map))
    passed_count = sum(1 for result in case_results if result["passed"])
    failed_count = len(case_results) - passed_count
    status = "PASS" if failed_count == 0 and not unmatched_runs else "FAIL"
    return {
        "schema_version": 1,
        "engine_version": ENGINE_VERSION,
        "status": status,
        "suite_sha256": _sha256(canonical_cases),
        "run_sha256": _sha256(_json_canonical(sorted(runs, key=lambda item: item["case_id"]))),
        "evidence_scope": "declared-checks-and-supplied-run-traces-only",
        "not_proven": ["general correctness", "factual truth", "unseen-case performance",
                       "authenticity of supplied run traces"],
        "case_count": len(case_results),
        "passed_count": passed_count,
        "failed_count": failed_count,
        "unmatched_run_ids": unmatched_runs,
        "cases": case_results,
    }


def compare_reports(baseline: dict, candidate: dict) -> dict:
    """Compare two reports for the same exact test suite."""
    for label, report in (("baseline", baseline), ("candidate", candidate)):
        if (not isinstance(report, dict) or report.get("schema_version") != 1
                or not isinstance(report.get("suite_sha256"), str)
                or not _HEX64.match(report["suite_sha256"])
                or not isinstance(report.get("cases"), list)):
            raise ValueError(f"{label} report has an unsupported schema")
        case_ids = []
        for item in report["cases"]:
            if (not isinstance(item, dict) or not isinstance(item.get("case_id"), str)
                    or not isinstance(item.get("passed"), bool)):
                raise ValueError(f"{label} report contains an invalid case result")
            if "checks" in item:
                if not isinstance(item["checks"], list) or any(
                        not isinstance(c, dict) or not isinstance(c.get("passed"), bool)
                        for c in item["checks"]):
                    raise ValueError(f"{label} report contains invalid checks in case {item['case_id']}")
                expected_passed = all(c["passed"] for c in item["checks"])
                if item["passed"] != expected_passed:
                    raise ValueError(f"{label} report case {item['case_id']} passed flag contradicts checks")
            case_ids.append(item["case_id"])
        if "passed_count" in report and report["passed_count"] != sum(1 for c in report["cases"] if c["passed"]):
            raise ValueError(f"{label} report passed_count contradicts cases")
        if "failed_count" in report and report["failed_count"] != sum(1 for c in report["cases"] if not c["passed"]):
            raise ValueError(f"{label} report failed_count contradicts cases")
        if not case_ids or len(set(case_ids)) != len(case_ids):
            raise ValueError(f"{label} report has an empty suite or duplicate case IDs")
    if baseline.get("suite_sha256") != candidate.get("suite_sha256"):
        raise ValueError("reports use different test suites; comparison is unsafe")
    base = {item["case_id"]: item["passed"] for item in baseline["cases"]}
    cand = {item["case_id"]: item["passed"] for item in candidate["cases"]}
    if set(base) != set(cand):
        raise ValueError("reports contain different case IDs")
    regressed = sorted(case_id for case_id in base if base[case_id] and not cand[case_id])
    fixed = sorted(case_id for case_id in base if not base[case_id] and cand[case_id])
    return {
        "schema_version": 1,
        "suite_sha256": baseline["suite_sha256"],
        "evidence_scope": "comparison-of-supplied-report-contents-only",
        "not_proven": ["authenticity and integrity of supplied report contents",
                       "authenticity of the traces represented by those reports"],
        "status": "REGRESSION" if regressed else "NO_REGRESSION",
        "regressed_case_ids": regressed,
        "fixed_case_ids": fixed,
        "unchanged_case_ids": sorted(case_id for case_id in base
                                      if base[case_id] == cand[case_id]),
    }


def load_jsonl(path: str, kind: str) -> list[dict]:
    """Load strict newline-delimited JSON records from a local file."""
    records = []
    with open(path, "r", encoding="utf-8-sig") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                record = loads_strict(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc.msg}") from exc
            validator = _validate_case if kind == "case" else _validate_run
            validator(record, line_number)
            records.append(record)
    _unique_records(records, kind)
    return records
