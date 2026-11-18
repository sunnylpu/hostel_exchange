class P04BaseException(Exception):
    """Base exception for P04 Hostel Room Exchange system."""
    pass

class ERPServiceUnavailableException(P04BaseException):
    """Raised when institutional ERP hold service fails or times out (fail-closed)."""
    pass

class PolicyViolationException(P04BaseException):
    """Raised when an operation violates institutional exchange policies (HTTP 422)."""
    def __init__(self, message, reasons=None):
        super().__init__(message)
        self.reasons = reasons or []

class ActiveRequestConflictException(P04BaseException):
    """Raised when an active request already exists for the student (HTTP 409)."""
    pass

class RequestLockedException(P04BaseException):
    """Raised when attempting to modify/withdraw a request locked in a proposal (HTTP 400)."""
    pass

class ProposalExpiredException(P04BaseException):
    """Raised when attempting to act on an expired proposal (HTTP 410 Gone)."""
    pass

class UnauthorizedParticipantException(P04BaseException):
    """Raised when an unauthorized user attempts to vote or act on a proposal (HTTP 403 Forbidden)."""
    pass

class ConcurrencyConflictException(P04BaseException):
    """Raised when an overlapping proposal or allocation state change conflicts with execution."""
    pass

class MatchingTimeoutException(P04BaseException):
    """Raised when cycle search exceeds the execution timeout limit."""
    pass
