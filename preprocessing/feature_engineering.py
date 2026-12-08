"""Feature engineering interface and modular pipeline skeleton.

Concrete domain features (rolling card velocity, Haversine distance, category
ratios, and implied travel speed) can be registered into `FeaturePipeline`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import pandas as pd

FeatureStep = Callable[[pd.DataFrame], pd.DataFrame]


@dataclass
class FeaturePipeline:
    """Composable feature engineering pipeline applying registered transforms."""

    steps: list[tuple[str, FeatureStep]] = field(default_factory=list)

    def add_step(self, name: str, func: FeatureStep) -> FeaturePipeline:
        """Register a named transformation function.

        Args:
            name: Descriptive step identifier.
            func: Callable taking a DataFrame and returning a transformed DataFrame.

        Returns:
            The pipeline instance for method chaining.
        """
        self.steps.append((name, func))
        return self

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply all registered feature engineering steps sequentially.

        Args:
            df: Input transaction DataFrame.

        Returns:
            Transformed DataFrame with engineered feature columns appended.
        """
        out = df.copy()
        for _, func in self.steps:
            out = func(out)
        return out
