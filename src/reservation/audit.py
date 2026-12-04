"""Audit log for tracking state transitions."""
from datetime import datetime
from typing import Optional


class AuditLog:
    """Tracks all booking state transitions."""
    
    def __init__(self):
        self.entries: list[dict] = []
    
    def log(
        self,
        booking_id: str,
        from_status: Optional[str],
        to_status: str,
        at: datetime,
        actor: str
    ) -> None:
        """
        Record a state transition.
        
        Args:
            booking_id: The booking being transitioned
            from_status: Previous status (None for new bookings)
            to_status: New status
            at: Timestamp of the transition
            actor: Who performed the action (e.g., "system", "duty.manager")
        """
        self.entries.append({
            "booking_id": booking_id,
            "from": from_status,
            "to": to_status,
            "at": at,
            "actor": actor
        })
