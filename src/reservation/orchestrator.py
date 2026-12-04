"""Orchestrator: coordinates search, pricing, and booking for a complete stay booking flow."""
from datetime import date
from typing import Optional

from reservation.models import StayRequest
from reservation.search import search_rooms
from reservation.pricing import price_stay
from reservation.errors import NotAvailable


class Orchestrator:
    """
    Orchestrates the booking flow: search -> price -> hold -> (optionally) confirm.
    
    Returns a dict with:
    - status: "no_availability" | "awaiting_approval" | "confirmed"
    - booking_id: if a booking was created
    - total: the quoted price
    """
    
    def __init__(self, store, clock, service):
        """
        Initialize the orchestrator.
        
        Args:
            store: Data store with rooms, bookings, pricing_rules
            clock: Clock for getting current time
            service: BookingService instance
        """
        self.store = store
        self.clock = clock
        self.service = service
    
    def book_stay(self, request: StayRequest, approved_by: Optional[str] = None) -> dict:
        now = self.clock.now()
        trace = []
        
        # Step 1: Search for available rooms
        trace.append(f"[search] Looking for rooms in {request.location} for {request.guests} guests")
        available_rooms = search_rooms(
            self.store,
            request.location,
            request.check_in,
            request.check_out,
            request.guests,
            now
        )
        
        if not available_rooms:
            trace.append("[search] No rooms available")
            return {"status": "no_availability", "trace": trace}
        
        trace.append(f"[search] Found {len(available_rooms)} available room(s)")
        
        # Step 2: Pick the first available room
        room = available_rooms[0]
        room_id = room["room_id"]
        trace.append(f"[search] Selected room {room_id}")
        
        # Step 3: Get guest tier for pricing
        guest = self.store.get("guests", request.guest_id)
        tier = guest["tier"] if guest else "Member"
        trace.append(f"[pricing] Guest tier: {tier}")
        
        # Step 4: Price the stay
        quote = price_stay(
            self.store,
            room_id,
            request.check_in,
            request.check_out,
            tier,
            now
        )
        trace.append(f"[pricing] Calculated total: {quote.total} USD")
        
        # Step 5: Place a hold
        booking = self.service.hold(
            item_type="room",
            item_id=room_id,
            guest_id=request.guest_id,
            check_in=request.check_in,
            check_out=request.check_out
        )
        trace.append(f"[booking] Created hold {booking.booking_id}, expires {booking.expires_at}")
        
        # Step 6: Authorize payment (pre-auth during hold)
        idempotency_key = f"{booking.booking_id}:authorize"
        auth_result = self.service.payment.authorize(
            booking.booking_id,
            booking.total,
            "USD",
            idempotency_key
        )
        trace.append(f"[payment] Authorized {auth_result['auth_ref']}")
        
        # Step 7: If approved_by is provided, confirm immediately
        if approved_by:
            trace.append(f"[booking] Confirming with approval from {approved_by}")
            confirmed_booking = self.service.confirm(booking.booking_id, approved_by=approved_by)
            trace.append(f"[booking] Confirmed {confirmed_booking.booking_id}")
            return {
                "status": "confirmed",
                "booking_id": confirmed_booking.booking_id,
                "total": confirmed_booking.total,
                "quote": {"total": quote.total, "currency": "USD"},
                "trace": trace
            }
        
        # Otherwise, return awaiting_approval
        trace.append("[booking] Awaiting human approval to confirm")
        return {
            "status": "awaiting_approval",
            "booking_id": booking.booking_id,
            "total": booking.total,
            "quote": {"total": quote.total, "currency": "USD"},
            "trace": trace
        }