"""Search functions for rooms and flights (AC-1)."""
from datetime import date, datetime


def search_rooms(
    store,
    location: str,
    check_in: date,
    check_out: date,
    guests: int,
    now: datetime
) -> list[dict]:
    """
    Search for available rooms at a location for specific dates.
    
    Args:
        store: Data store with rooms and bookings
        location: Location to search (e.g., "Miami, FL")
        check_in: Check-in date
        check_out: Check-out date
        guests: Number of guests
        now: Current time (for checking hold expiry)
    
    Returns:
        List of available room records
    
    Raises:
        ValueError: If check_in >= check_out (invalid date range)
    """
    # Validate date range
    if check_in >= check_out:
        raise ValueError("check_in must be before check_out")
    
    # Get all rooms at the location with sufficient occupancy
    rooms = store.where("rooms", location=location)
    rooms = [r for r in rooms if r["max_occupancy"] >= guests]
    
    # Get all bookings
    bookings = store.all("bookings")
    
    # Find rooms that are blocked
    blocked_room_ids = set()
    
    for booking in bookings:
        if booking["item_type"] != "room":
            continue
        
        # Skip cancelled bookings
        if booking["status"] == "CANCELLED":
            continue
        
        # Skip expired PENDING holds
        if booking["status"] == "PENDING":
            expires_at = booking.get("expires_at")
            if expires_at:
                # Parse expires_at if it's a string
                if isinstance(expires_at, str):
                    expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
                # Expired hold does NOT block (expires_at <= now means expired)
                if expires_at <= now:
                    continue
        
        # Check for date overlap (half-open ranges)
        # Booking blocks nights: booking_check_in to booking_check_out - 1
        # Request needs nights: check_in to check_out - 1
        booking_check_in = booking["check_in"]
        booking_check_out = booking["check_out"]
        
        # Parse dates if they're strings
        if isinstance(booking_check_in, str):
            booking_check_in = date.fromisoformat(booking_check_in)
        if isinstance(booking_check_out, str):
            booking_check_out = date.fromisoformat(booking_check_out)
        
        # Half-open overlap: [a, b) overlaps [c, d) if a < d and c < b
        if check_in < booking_check_out and booking_check_in < check_out:
            blocked_room_ids.add(booking["item_id"])
    
    # Return rooms that are not blocked
    return [r for r in rooms if r["room_id"] not in blocked_room_ids]


def search_flights(
    store,
    origin: str,
    destination: str,
    on: date,
    seats: int,
    now: datetime
) -> list[dict]:
    """
    Search for available flights between origin and destination on a specific date.
    
    Args:
        store: Data store with flights
        origin: Origin airport code (e.g., "MIA")
        destination: Destination airport code (e.g., "JFK")
        on: Flight date
        seats: Number of seats needed
        now: Current time (unused for flights, but kept for interface consistency)
    
    Returns:
        List of available flight records
    """
    flights = store.all("flights")
    
    available = []
    for flight in flights:
        # Check origin and destination
        if flight["origin"] != origin or flight["destination"] != destination:
            continue
        
        # Check date (parse depart_at)
        depart_at = flight["depart_at"]
        if isinstance(depart_at, str):
            flight_date = datetime.fromisoformat(depart_at).date()
        else:
            flight_date = depart_at.date() if hasattr(depart_at, 'date') else depart_at
        
        if flight_date != on:
            continue
        
        # Check seats available
        if flight["seats_available"] < seats:
            continue
        
        available.append(flight)
    
    return available
