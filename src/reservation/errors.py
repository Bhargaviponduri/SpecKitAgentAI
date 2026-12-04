"""Custom exceptions for the reservation system."""


class NotAvailable(Exception):
    """Raised when a room or flight is not available for the requested dates."""
    pass


class ApprovalRequired(Exception):
    """Raised when an operation requires human approval but none was provided."""
    pass


class InvalidTransition(Exception):
    """Raised when an invalid state transition is attempted."""
    pass


class NotFound(Exception):
    """Raised when a requested resource is not found."""
    pass
