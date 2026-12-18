from __future__ import annotations

import re

from phoenix_rescue.catalog import Catalog
from phoenix_rescue.models import Advice
from phoenix_rescue.redaction import redact_text


class DiagnosisEngine:
    def __init__(self, catalog: Catalog) -> None:
        self.catalog = catalog

    def diagnose(self, tool: str, error: str) -> Advice:
        safe_tool = tool.strip() or "unknown"
        safe_error = redact_text(error)
        for runbook in self.catalog.runbooks:
            if runbook.tool_patterns and not any(
                re.search(pattern, safe_tool, re.IGNORECASE) for pattern in runbook.tool_patterns
            ):
                continue
            if any(
                re.search(pattern, safe_error, re.IGNORECASE) for pattern in runbook.error_patterns
            ):
                return Advice.from_runbook(safe_tool, runbook)
        return Advice.no_match(safe_tool)


def format_advice(advice: Advice) -> str:
    lines = [
        f"Phoenix Rescue: {advice.title}",
        f"Matched runbook: {advice.runbook_id or 'none'}",
        f"Diagnosis: {advice.diagnosis}",
        "Next steps:",
    ]
    lines.extend(f"{index}. {step}" for index, step in enumerate(advice.next_steps, start=1))
    lines.append("Verification:")
    lines.extend(f"- {step}" for step in advice.verification)
    lines.append("Stop conditions:")
    lines.extend(f"- {condition}" for condition in advice.stop_conditions)
    lines.append(f"Retry safe: {str(advice.retry_safe).lower()} — {advice.retry_reason}")
    lines.append(f"Evidence: {advice.evidence}")
    return "\n".join(lines)
