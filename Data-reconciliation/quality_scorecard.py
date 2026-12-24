"""Compatibility exports for the reusable scorecard implementation.

Pass the current run's validation summary to these functions. This module no
longer reads a fixed validation-summary file from an earlier pipeline run.
"""

from src.quality.scorecard import build_quality_scorecard, generate_quality_reports

__all__ = ["build_quality_scorecard", "generate_quality_reports"]
