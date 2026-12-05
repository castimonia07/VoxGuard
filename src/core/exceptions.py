"""Domain-specific exceptions for VoxGuard."""


class VoxGuardError(Exception):
    """Base exception for VoxGuard errors."""


class InvalidStateTransitionError(VoxGuardError):
    """Raised when an invalid call state or auth level transition is requested."""


class ConcurrencyConflictError(VoxGuardError):
    """Raised when optimistic concurrency control detects a stale session version."""


class PolicyEngineError(VoxGuardError):
    """Raised when policy resolution or knowledge graph validation fails."""


class AuthorizationError(VoxGuardError):
    """Raised when a response or tool invocation fails authorization."""


class IdempotencyConflictError(VoxGuardError):
    """Raised when an idempotency key is reused with conflicting parameters."""


class ResourceNotFoundError(VoxGuardError):
    """Raised when a requested resource does not exist."""
