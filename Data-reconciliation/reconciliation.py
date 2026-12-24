"""Compatibility exports for current-run in-memory reconciliation.

Call ``reconcile_validation(source_df, valid_df, rejected_df, summary)`` with
frames returned by the same validation run. No fixed CSV files are read.
"""

from src.reconciliation.validation_reconciliation import (
    calculate_net_sales,
    reconcile_validation,
    write_reconciliation_report,
)

__all__ = [
    "calculate_net_sales",
    "reconcile_validation",
    "write_reconciliation_report",
]
