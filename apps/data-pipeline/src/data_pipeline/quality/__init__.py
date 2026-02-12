"""Quality checks for data pipeline."""

from __future__ import annotations

from enum import Enum


class QualityStatus(str, Enum):
    """Data quality status levels."""

    OK = "ok"
    DEGRADED = "degraded"
    FAILED = "failed"

    def __str__(self) -> str:
        return self.value
