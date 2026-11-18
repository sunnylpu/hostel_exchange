class P04BaseException(Exception):
    """Base exception for P04 Hostel Room Exchange system."""
    pass

class ERPServiceUnavailableException(P04BaseException):
    """Raised when institutional ERP hold service fails or times out (fail-closed)."""
    pass

class PolicyViolationException(P04BaseException):
    """Raised when an operation violates institutional exchange policies."""
    def __init__(self, message, reasons=None):
        super().__init__(message)
        self.reasons = reasons or []

class ConcurrencyConflictException(P04BaseException):
    """Raised when an overlapping proposal or allocation state change conflicts with execution."""
    pass
