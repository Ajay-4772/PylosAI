"""Machine-readable structured JSON logger."""

import json
import logging
from datetime import UTC, datetime
from typing import Any


def log_structured(level: str, event: str, **fields: Any) -> None:
    """Emit a single-line JSON log record."""
    payload = {
        "timestamp": datetime.now(UTC).isoformat(),
        "level": level.upper(),
        "event": event,
        **fields,
    }
    logger = logging.getLogger("pylosai")
    getattr(logger, level.lower(), logger.info)(json.dumps(payload, default=str))
