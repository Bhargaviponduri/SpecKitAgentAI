"""BookingService: hold, confirm, expire_holds, cancel (AC-3, AC-4, AC-5, AC-6)."""
from datetime import date, datetime, timedelta
from typing import Optional

from reservation.audit import AuditLog
from reservation.errors import NotAvailable, ApprovalRequired, InvalidTransition, NotFound
from reservation.models import Booking
from reservation.pricing import price_stay


class BookingService:
    """
    Manages booking lifecycle: hold -> confirm -> cancel.
    
    All state transitions are audited.
    Money operations (confirm, cancel with refund) require human approval.
    """
    
    def __init__(self, store, clock, payment):
        """
        Initialize the booking service.
        
        Args:
            store: Data store with rooms, bookings, pricing_rules
            clock: Clock for getting current time (never use datetime.now())
            payment: Payment gateway (MockPaymentGateway)
        """
        self.store = store
        self.clock = clock
        self.payment = payment
        self.audit = AuditLog()
    
    def hold(
        self,
        item_type: str,
        item_id: str,
        guest_id: str,
        check_in: date,
        check_out: date
    ) -> Booking:
        """
        Place a hold on a room or flight.
        
        Creates a PENDING booking with 15-minute expiry.
        
        Args:
            item_type: "room" or "flight"
            item_id: Room or flight ID
            guest_id: Guest ID
            check_in: Check-in date
            check_out: Check-out date
        
        Returns:
            Booking with status=PENDING, expires_at=now+15min
        
        Raises:
            NotAvailable: If item is already booked for overlapping dates
        """
        now = self.clock.now()
        
        # Check availability
        if not self._is_available(item_type, item_id, check_in, check_out, now):
            raise NotAvailable(f"{item_type} {item_id} is not available for {check_in} to {check_out}")
        
        # Calculate total (for rooms, use price_stay)
        total = 0.0
        if item_type == "room":
            # Get guest tier
            guest = self.store.get("guests", guest_id)
            tier = guest["tier"] if guest else "Member"
            quote = price_stay(self.store, item_id, check_in, check_out, tier, now)
            total = quote.total
        
        # Generate booking ID
        booking_id = self.store.next_id("bookings", "B-")
        
        # Calculate expiry (15 minutes from now)
        expires_at = now + timedelta(minutes=15)
        
        # Create booking record
        booking_record = {
            "booking_id": booking_id,
            "item_type": item_type,
            "item_id": item_id,
            "guest_id": guest_id,
            "check_in": check_in.isoformat() if isinstance(check_in, date) else check_in,
            "check_out": check_out.isoformat() if isinstance(check_out, date) else check_out,
            "status": "PENDING",
            "created_at": now.isoformat(),
            "expires_at": expires_at.isoformat(),
            "total": total,
            "payment_ref": None
        }
        
        self.store.insert("bookings", booking_record)
        
        # Audit the transition
        self.audit.log(booking_id, None, "PENDING", now, "system")
        
        return Booking(
            booking_id=booking_id,
            item_type=item_type,
            item_id=item_id,
            guest_id=guest_id,
            check_in=check_in,
            check_out=check_out,
            status="PENDING",
            total=total,
            expires_at=expires_at,
            created_at=now
        )
    
    def confirm(self, booking_id: str, approved_by: Optional[str]) -> Booking:
        """
        Confirm a held booking.
        
        Requires human approval. Captures payment.
        
        Args:
            booking_id: Booking to confirm
            approved_by: Name of approver (required, non-empty)
        
        Returns:
            Booking with status=CONFIRMED
        
        Raises:
            ApprovalRequired: If approved_by is falsy
            NotFound: If booking doesn't exist
            InvalidTransition: If booking is not PENDING or is expired
        """
        # Check approval
        if not approved_by:
            raise ApprovalRequired("confirm requires approved_by parameter")
        
        now = self.clock.now()
        
        # Get booking
        record = self.store.get("bookings", booking_id)
        if not record:
            raise NotFound(f"Booking {booking_id} not found")
        
        # Check status
        if record["status"] != "PENDING":
            raise InvalidTransition(f"Cannot confirm booking with status {record['status']}")
        
        # Check expiry
        expires_at = record.get("expires_at")
        if expires_at:
            if isinstance(expires_at, str):
                expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            # Expired if expires_at <= now
            if expires_at <= now:
                raise InvalidTransition("Cannot confirm expired hold")
        
        # Authorize and capture payment
        idempotency_key = f"{booking_id}:authorize"
        auth_result = self.payment.authorize(
            booking_id, 
            record["total"], 
            "USD", 
            idempotency_key
        )
        
        capture_key = f"{booking_id}:capture"
        capture_result = self.payment.capture(auth_result["auth_ref"], capture_key)
        
        # Update booking
        self.store.update("bookings", booking_id, 
                         status="CONFIRMED", 
                         payment_ref=capture_result["payment_ref"],
                         expires_at=None)
        
        # Audit the transition
        self.audit.log(booking_id, "PENDING", "CONFIRMED", now, approved_by)
        
        # Return updated booking
        record = self.store.get("bookings", booking_id)
        return self._record_to_booking(record)
    
    def expire_holds(self) -> list[str]:
        """
        Cancel all expired holds.
        
        A hold is expired if expires_at <= now (not strictly greater).
        
        Returns:
            List of booking_ids that were cancelled
        """
        now = self.clock.now()
        cancelled = []
        
        for booking in self.store.all("bookings"):
            if booking["status"] != "PENDING":
                continue
            
            expires_at = booking.get("expires_at")
            if not expires_at:
                continue
            
            if isinstance(expires_at, str):
                expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            
            # Expired if expires_at <= now
            if expires_at <= now:
                booking_id = booking["booking_id"]
                self.store.update("bookings", booking_id, status="CANCELLED")
                self.audit.log(booking_id, "PENDING", "CANCELLED", now, "scheduler")
                cancelled.append(booking_id)
        
        return cancelled
    
    def cancel(self, booking_id: str, approved_by: Optional[str]) -> Booking:
        """
        Cancel a booking.
        
        If CONFIRMED, requires approval and issues refund (idempotent).
        If PENDING, no refund needed.
        If already CANCELLED, returns same booking (idempotent).
        
        Args:
            booking_id: Booking to cancel
            approved_by: Name of approver (required for CONFIRMED bookings)
        
        Returns:
            Booking with status=CANCELLED, refund_id if refunded
        
        Raises:
            ApprovalRequired: If CONFIRMED and approved_by is falsy
            NotFound: If booking doesn't exist
        """
        now = self.clock.now()
        
        # Get booking
        record = self.store.get("bookings", booking_id)
        if not record:
            raise NotFound(f"Booking {booking_id} not found")
        
        current_status = record["status"]
        
        # Already cancelled - return idempotently
        if current_status == "CANCELLED":
            return self._record_to_booking(record)
        
        # CONFIRMED requires approval and refund
        if current_status == "CONFIRMED":
            if not approved_by:
                raise ApprovalRequired("cancel of CONFIRMED booking requires approved_by parameter")
            
            # Check if already refunded (idempotent)
            if not record.get("refund_id"):
                # Issue refund
                refund_key = f"{booking_id}:refund"
                refund_result = self.payment.refund(
                    record["payment_ref"],
                    booking_id,
                    record["total"],
                    refund_key
                )
                self.store.update("bookings", booking_id, 
                                 status="CANCELLED",
                                 refund_id=refund_result["refund_id"])
            else:
                # Already refunded, just update status
                self.store.update("bookings", booking_id, status="CANCELLED")
            
            self.audit.log(booking_id, "CONFIRMED", "CANCELLED", now, approved_by)
        
        # PENDING - no refund needed
        elif current_status == "PENDING":
            self.store.update("bookings", booking_id, status="CANCELLED")
            actor = approved_by if approved_by else "system"
            self.audit.log(booking_id, "PENDING", "CANCELLED", now, actor)
        
        else:
            raise InvalidTransition(f"Cannot cancel booking with status {current_status}")
        
        # Return updated booking
        record = self.store.get("bookings", booking_id)
        return self._record_to_booking(record)
    
    def _is_available(
        self,
        item_type: str,
        item_id: str,
        check_in: date,
        check_out: date,
        now: datetime
    ) -> bool:
        """Check if an item is available for the given dates."""
        for booking in self.store.all("bookings"):
            if booking["item_type"] != item_type:
                continue
            if booking["item_id"] != item_id:
                continue
            
            # Skip cancelled bookings
            if booking["status"] == "CANCELLED":
                continue
            
            # Skip expired PENDING holds
            if booking["status"] == "PENDING":
                expires_at = booking.get("expires_at")
                if expires_at:
                    if isinstance(expires_at, str):
                        expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
                    # Expired if expires_at <= now
                    if expires_at <= now:
                        continue
            
            # Check date overlap (half-open ranges)
            booking_check_in = booking["check_in"]
            booking_check_out = booking["check_out"]
            
            if isinstance(booking_check_in, str):
                booking_check_in = date.fromisoformat(booking_check_in)
            if isinstance(booking_check_out, str):
                booking_check_out = date.fromisoformat(booking_check_out)
            
            # Half-open overlap: [a, b) overlaps [c, d) if a < d and c < b
            if check_in < booking_check_out and booking_check_in < check_out:
                return False
        
        return True
    
    def _record_to_booking(self, record: dict) -> Booking:
        """Convert a store record to a Booking model."""
        check_in = record["check_in"]
        check_out = record["check_out"]
        expires_at = record.get("expires_at")
        created_at = record.get("created_at")
        
        if isinstance(check_in, str):
            check_in = date.fromisoformat(check_in)
        if isinstance(check_out, str):
            check_out = date.fromisoformat(check_out)
        if isinstance(expires_at, str):
            expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        if isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        
        return Booking(
            booking_id=record["booking_id"],
            item_type=record["item_type"],
            item_id=record["item_id"],
            guest_id=record["guest_id"],
            check_in=check_in,
            check_out=check_out,
            status=record["status"],
            total=record["total"],
            expires_at=expires_at,
            refund_id=record.get("refund_id"),
            created_at=created_at,
            payment_ref=record.get("payment_ref")
        )
