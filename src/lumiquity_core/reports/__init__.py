"""Build and reconcile ReportV1 documents without choosing a research strategy."""

from .builder import ReportBuilder, validate_report

__all__ = ["ReportBuilder", "validate_report"]
