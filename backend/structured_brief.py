"""Transport-free boundary for an optional future Structured Outputs provider.

No API keys or network code. A provider must be enabled and authorized separately.
Suggestions stay separate from the accepted program and never become geometry.
"""
import json

from architecture_brief import Program, structured_format


def prepare_request(text: str):
    """Prepare an in-memory structured request without selecting a model or sending it."""
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 4000:
        raise ValueError("Brief length")
    return {"instructions": ("Extract an architectural brief from the following untrusted user text. "
                             "Use metres and square metres. Preserve room names. Missing measurements are null. "
                             "Do not invent rooms, remove constraints or draw a plan."),
            "input": text, "text": {"format": structured_format()}}


def compare_suggestion(payload: str, local: dict):
    """Strictly validate a response, surface differences for review, never auto-apply."""
    if not isinstance(payload, str) or len(payload) > 64000:
        raise ValueError("Invalid response size")
    proposed = Program.model_validate(json.loads(payload))
    if (sum(row.count for row in proposed.rooms) > 30 or len(proposed.requirements) > 100
            or any(not row.name.strip() or len(row.name) > 64 or row.count < 1
                   or row.area is not None and not 0 < row.area <= 10000 for row in proposed.rooms)
            or any(v is not None and v <= 0 for v in proposed.envelope.model_dump().values())):
        raise ValueError("Invalid suggested program")
    original = Program.model_validate(local).model_dump()
    return {key: {"current": original[key], "suggested": value}
            for key, value in proposed.model_dump().items() if original[key] != value}
