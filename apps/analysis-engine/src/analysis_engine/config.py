"""Scoring configuration management.

This module provides configuration loading for scoring profiles.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(slots=True)
class ScoringProfile:
    """Scoring weights for funds and stocks."""

    name: str
    description: str = ""
    fund_weights: dict[str, float] = field(
        default_factory=lambda: {
            "ret_1y": 0.35,
            "ret_3y": 0.35,
            "ret_5y": 0.20,
            "ret_since_inception": 0.10,
        }
    )
    stock_weights: dict[str, float] = field(
        default_factory=lambda: {
            "pct_change": 0.7,
            "volume": 0.3,
        }
    )

    def validate(self) -> None:
        """Validate that weights sum to approximately 1.0."""
        fund_sum = sum(self.fund_weights.values())
        stock_sum = sum(self.stock_weights.values())

        if abs(fund_sum - 1.0) > 0.01:
            raise ValueError(f"Fund weights must sum to 1.0, got {fund_sum}")
        if abs(stock_sum - 1.0) > 0.01:
            raise ValueError(f"Stock weights must sum to 1.0, got {stock_sum}")


DEFAULT_PROFILE = ScoringProfile(
    name="default",
    description="Default balanced scoring weights",
)


def load_profiles(config_path: str | Path | None = None) -> dict[str, ScoringProfile]:
    """Load scoring profiles from YAML configuration file.

    Args:
        config_path: Path to profiles.yaml. Defaults to conf/profiles.yaml.

    Returns:
        Dictionary of profile name to ScoringProfile.
    """
    if config_path is None:
        config_path = Path("conf") / "profiles.yaml"
    else:
        config_path = Path(config_path)

    if not config_path.exists():
        return {"default": DEFAULT_PROFILE}

    with config_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if not data or "profiles" not in data:
        return {"default": DEFAULT_PROFILE}

    profiles: dict[str, ScoringProfile] = {}
    for name, config in data["profiles"].items():
        profile = ScoringProfile(
            name=name,
            description=config.get("description", ""),
            fund_weights=config.get("fund_weights", DEFAULT_PROFILE.fund_weights.copy()),
            stock_weights=config.get("stock_weights", DEFAULT_PROFILE.stock_weights.copy()),
        )
        profile.validate()
        profiles[name] = profile

    return profiles


def get_profile(name: str, config_path: str | Path | None = None) -> ScoringProfile:
    """Get a specific scoring profile by name.

    Args:
        name: Profile name to load.
        config_path: Path to profiles.yaml.

    Returns:
        ScoringProfile instance.

    Raises:
        KeyError: If profile name is not found.
    """
    profiles = load_profiles(config_path)
    if name not in profiles:
        available = list(profiles.keys())
        raise KeyError(f"Profile '{name}' not found. Available profiles: {available}")
    return profiles[name]
