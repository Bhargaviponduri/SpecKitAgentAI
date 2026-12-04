"""Dynamic pricing calculation (AC-2)."""
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from reservation.models import Quote, PricingStep


def price_stay(
    store,
    room_id: str,
    check_in: date,
    check_out: date,
    tier: str,
    now: datetime
) -> Quote:
    """
    Calculate dynamic pricing for a room stay.
    
    Pricing order:
    1. Season multiplier (per night)
    2. Occupancy surge (per night)
    3. LOS discount (on total)
    4. Tier discount (on total)
    
    Round once at the end, half-up, to 2 decimal places.
    
    Args:
        store: Data store with rooms, bookings, and pricing_rules
        room_id: Room ID to price
        check_in: Check-in date
        check_out: Check-out date
        tier: Guest tier (Member, Silver, Gold, Platinum, Titanium, Ambassador)
        now: Current time (for occupancy calculation)
    
    Returns:
        Quote with total and breakdown
    """
    # Get room info
    room = store.get("rooms", room_id)
    base_rate = Decimal(str(room["base_rate"]))
    property_id = room["property_id"]
    
    # Get pricing rules
    rules = store.pricing_rules
    
    # Count rooms at this property
    all_rooms = store.all("rooms")
    property_rooms = [r for r in all_rooms if r["property_id"] == property_id]
    total_rooms_at_property = len(property_rooms)
    
    # Calculate number of nights
    num_nights = (check_out - check_in).days
    
    # Track season and surge multipliers for breakdown
    season_multipliers = []
    surge_multipliers = []
    
    # Calculate nightly rates
    nightly_total = Decimal("0")
    
    current_date = check_in
    while current_date < check_out:
        # 1. Get season multiplier for this night
        season_mult = Decimal(str(_get_season_multiplier(current_date, rules)))
        season_multipliers.append(float(season_mult))
        
        # 2. Get occupancy surge for this night
        occupancy = _calculate_occupancy(store, property_id, current_date, now, total_rooms_at_property)
        surge_mult = Decimal(str(_get_surge_multiplier(occupancy, rules)))
        surge_multipliers.append(float(surge_mult))
        
        # Nightly rate = base_rate × season × surge
        nightly_rate = base_rate * season_mult * surge_mult
        nightly_total += nightly_rate
        
        current_date += timedelta(days=1)
    
    # 3. Apply LOS discount
    los_discount = Decimal(str(_get_los_discount(num_nights, rules)))
    after_los = nightly_total * (Decimal("1") - los_discount)
    
    # 4. Apply tier discount
    tier_discount = Decimal(str(_get_tier_discount(tier, rules)))
    after_tier = after_los * (Decimal("1") - tier_discount)
    
    # Round once at the end
    final_total = float(after_tier.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    
    # Build breakdown
    avg_season = sum(season_multipliers) / len(season_multipliers) if season_multipliers else 1.0
    avg_surge = sum(surge_multipliers) / len(surge_multipliers) if surge_multipliers else 1.0
    
    breakdown = [
        PricingStep(
            step="season",
            description=f"Season multiplier (avg {avg_season:.2f}x)",
            value=avg_season
        ),
        PricingStep(
            step="occupancy_surge",
            description=f"Occupancy surge (avg {avg_surge:.2f}x)",
            value=avg_surge
        ),
        PricingStep(
            step="los_discount",
            description=f"Length of stay discount ({float(los_discount)*100:.0f}%)",
            value=float(los_discount)
        ),
        PricingStep(
            step="tier_discount",
            description=f"Tier discount for {tier} ({float(tier_discount)*100:.0f}%)",
            value=float(tier_discount)
        ),
    ]
    
    return Quote(total=final_total, breakdown=breakdown)


def _get_season_multiplier(night: date, rules: dict) -> float:
    """Get the season multiplier for a specific night."""
    seasons = rules.get("seasons", [])
    default = rules.get("default_season_multiplier", 1.0)
    
    for season in seasons:
        if _date_in_season(night, season["from"], season["to"]):
            return season["multiplier"]
    
    return default


def _date_in_season(d: date, from_str: str, to_str: str) -> bool:
    """Check if a date falls within a season range (may wrap year end)."""
    # Parse MM-DD format
    from_month, from_day = map(int, from_str.split("-"))
    to_month, to_day = map(int, to_str.split("-"))
    
    # Create comparison tuples (month, day)
    check = (d.month, d.day)
    start = (from_month, from_day)
    end = (to_month, to_day)
    
    if start <= end:
        # Normal range (e.g., Mar 1 to Apr 30)
        return start <= check <= end
    else:
        # Wrapping range (e.g., Dec 18 to Jan 3)
        return check >= start or check <= end


def _calculate_occupancy(
    store,
    property_id: str,
    night: date,
    now: datetime,
    total_rooms: int
) -> float:
    """
    Calculate occupancy for a property on a specific night.
    
    Occupancy = active bookings / total rooms
    Active = CONFIRMED or unexpired PENDING (expires_at > now)
    """
    if total_rooms == 0:
        return 0.0
    
    bookings = store.all("bookings")
    active_count = 0
    
    # Get all room IDs at this property
    all_rooms = store.all("rooms")
    property_room_ids = {r["room_id"] for r in all_rooms if r["property_id"] == property_id}
    
    for booking in bookings:
        # Only count room bookings at this property
        if booking["item_type"] != "room":
            continue
        if booking["item_id"] not in property_room_ids:
            continue
        
        # Check status
        status = booking["status"]
        if status == "CANCELLED":
            continue
        
        if status == "PENDING":
            expires_at = booking.get("expires_at")
            if expires_at:
                if isinstance(expires_at, str):
                    expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
                # Expired holds don't count
                if expires_at <= now:
                    continue
        
        # Check if booking covers this night (half-open range)
        booking_check_in = booking["check_in"]
        booking_check_out = booking["check_out"]
        
        if isinstance(booking_check_in, str):
            booking_check_in = date.fromisoformat(booking_check_in)
        if isinstance(booking_check_out, str):
            booking_check_out = date.fromisoformat(booking_check_out)
        
        # Night is covered if check_in <= night < check_out
        if booking_check_in <= night < booking_check_out:
            active_count += 1
    
    return active_count / total_rooms


def _get_surge_multiplier(occupancy: float, rules: dict) -> float:
    """Get the surge multiplier based on occupancy level."""
    surge_rules = rules.get("occupancy_surge", [])
    
    # Sort by min_occupancy descending to find highest applicable
    sorted_rules = sorted(surge_rules, key=lambda x: x["min_occupancy"], reverse=True)
    
    for rule in sorted_rules:
        if occupancy >= rule["min_occupancy"]:
            return rule["multiplier"]
    
    return 1.0


def _get_los_discount(num_nights: int, rules: dict) -> float:
    """Get the length-of-stay discount (largest applicable band only)."""
    los_rules = rules.get("los_discounts", [])
    
    # Sort by min_nights descending to find highest applicable
    sorted_rules = sorted(los_rules, key=lambda x: x["min_nights"], reverse=True)
    
    for rule in sorted_rules:
        if num_nights >= rule["min_nights"]:
            return rule["discount"]
    
    return 0.0


def _get_tier_discount(tier: str, rules: dict) -> float:
    """Get the tier discount for a guest tier."""
    tier_discounts = rules.get("tier_discounts", {})
    return tier_discounts.get(tier, 0.0)
