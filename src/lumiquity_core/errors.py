class CoreError(Exception):
    """Pass only a stable code. Never include credentials or raw responses."""

    def __init__(self, code: str, retryable: bool = False) -> None:
        self.code, self.retryable = code, retryable
        super().__init__(code)


class ProviderError(CoreError):
    pass


class DataError(ProviderError):
    pass


class ModelError(ProviderError):
    pass


class EvidenceError(CoreError):
    """An agent output violates an evidence constraint."""


class ReportValidationError(CoreError):
    """A report cannot be reconciled with its source snapshot."""


class WorkflowError(CoreError):
    """Invalid workflow definition or node result."""


class CheckpointError(WorkflowError):
    """A checkpoint could not be read, verified or persisted."""
