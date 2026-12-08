"""Small helpers shared by prototype services."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any


JsonObject = dict[str, Any]


def completed(**fields: Any) -> JsonObject:
    return {
        "status": "completed",
        "completed_at": datetime.now(UTC).isoformat(),
        **fields,
    }


def identifier(prefix: str, *parts: object) -> str:
    material = "\x1f".join(str(part) for part in parts)
    digest = hashlib.sha256(material.encode()).hexdigest()[:12].upper()
    return f"{prefix}-{digest}"

