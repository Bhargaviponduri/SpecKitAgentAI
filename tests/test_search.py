"""
AC-1 Tests: Search returns only available rooms/flights

Test-first approach: These tests MUST FAIL before implementation.

Dataset context:
- B-0001: CONFIRMED, R-MIA-101, Dec 20-23 (blocks R-MIA-101)
- B-0002: PENDING (expired at 2026-11-30T08:15:00Z), R-MIA-102, Dec 20-22 (should NOT block)
- B-0003: CONFIRMED flight FL-1001
- B-0004: CANCELLED, R-MIA-103 (should NOT block)
- FL-1004: seats_available=0 (sold out)

Half-open date ranges: check_in to check_out-1 are blocked nights.
Expired holds (expires_at <= now) do NOT block inventory.
"""
from datetime import date, datetime, timezone
import pytest


class TestSearchRoomsReturnsOnlyAvailable:
    """T005: Rooms free for full date range are returned."""

    def test_search_rooms_returns_available_rooms(self, store, clock):
        """Search Miami for Dec 25-27 (no bookings) should return all Miami rooms."""
        from reservation.search import search_rooms

        results = search_rooms(
            store,
            location="Miami, FL",
            check_in=date(2026, 12, 25),
            check_out=date(2026, 12, 27),
            guests=2,
            now=clock.now()
        )

        # Miami has 6 rooms, all should be available for these dates
        room_ids = {r["room_id"] for r in results}
        assert len(results) >= 4  # At least King rooms (max_occupancy=2)
        assert all(r["location"] == "Miami, FL" for r in results)


class TestSearchRoomsExcludesConfirmedBookings:
    """T006: R-MIA-101 blocked by B-0001 (CONFIRMED, Dec 20-23)."""

    def test_search_rooms_excludes_confirmed_bookings(self, store, clock):
        """R-MIA-101 has CONFIRMED booking B-0001 for Dec 20-23, should be excluded."""
        from reservation.search import search_rooms

        results = search_rooms(
            store,
            location="Miami, FL",
            check_in=date(2026, 12, 20),
            check_out=date(2026, 12, 23),
            guests=2,
            now=clock.now()
        )

        room_ids = {r["room_id"] for r in results}
        assert "R-MIA-101" not in room_ids, "R-MIA-101 should be blocked by CONFIRMED booking B-0001"


class TestSearchRoomsExcludesUnexpiredHolds:
    """T007: PENDING with future expires_at blocks the room."""

    def test_search_rooms_excludes_unexpired_holds(self, store, clock):
        """A PENDING booking with expires_at in the future should block the room."""
        from reservation.search import search_rooms

        # Create an unexpired hold by setting clock before B-0002's expiry
        # B-0002: expires_at = 2026-11-30T08:15:00Z, room R-MIA-102, Dec 20-22
        # Set clock to 2026-11-30T08:10:00Z (5 minutes before expiry)
        clock.t = datetime(2026, 11, 30, 8, 10, tzinfo=timezone.utc)

        results = search_rooms(
            store,
            location="Miami, FL",
            check_in=date(2026, 12, 20),
            check_out=date(2026, 12, 22),
            guests=2,
            now=clock.now()
        )

        room_ids = {r["room_id"] for r in results}
        assert "R-MIA-102" not in room_ids, "R-MIA-102 should be blocked by unexpired PENDING hold B-0002"


class TestSearchRoomsIncludesExpiredHolds:
    """T008: B-0002 expired, R-MIA-102 should be available."""

    def test_search_rooms_includes_expired_holds(self, store, clock):
        """B-0002 is PENDING but expired (expires_at=2026-11-30T08:15:00Z), room should be available."""
        from reservation.search import search_rooms

        # Default clock is 2026-12-01 09:00 UTC, well after B-0002 expired
        results = search_rooms(
            store,
            location="Miami, FL",
            check_in=date(2026, 12, 20),
            check_out=date(2026, 12, 22),
            guests=2,
            now=clock.now()
        )

        room_ids = {r["room_id"] for r in results}
        assert "R-MIA-102" in room_ids, "R-MIA-102 should be available (B-0002 hold is expired)"


class TestSearchRoomsRespectsOccupancy:
    """T009: max_occupancy >= guests filter."""

    def test_search_rooms_respects_occupancy(self, store, clock):
        """Searching for 4 guests should only return rooms with max_occupancy >= 4."""
        from reservation.search import search_rooms

        results = search_rooms(
            store,
            location="Miami, FL",
            check_in=date(2026, 12, 25),
            check_out=date(2026, 12, 27),
            guests=4,
            now=clock.now()
        )

        # Miami rooms with max_occupancy >= 4: R-MIA-103, R-MIA-104 (Queen Queen, max_occupancy=4)
        assert all(r["max_occupancy"] >= 4 for r in results)
        room_ids = {r["room_id"] for r in results}
        assert "R-MIA-103" in room_ids or "R-MIA-104" in room_ids


class TestSearchRoomsHalfOpenDates:
    """T010: Checkout day is free for new arrival (half-open range)."""

    def test_search_rooms_half_open_dates(self, store, clock):
        """
        B-0001 is Dec 20-23 (blocks nights 20, 21, 22).
        A new stay starting Dec 23 should NOT conflict (checkout day is free).
        """
        from reservation.search import search_rooms

        results = search_rooms(
            store,
            location="Miami, FL",
            check_in=date(2026, 12, 23),  # Same as B-0001's checkout
            check_out=date(2026, 12, 25),
            guests=2,
            now=clock.now()
        )

        room_ids = {r["room_id"] for r in results}
        assert "R-MIA-101" in room_ids, "R-MIA-101 should be available starting Dec 23 (B-0001 checks out)"


class TestSearchRoomsInvalidRangeRejected:
    """T011: check_in == check_out raises ValueError."""

    def test_search_rooms_invalid_range_rejected(self, store, clock):
        """Zero-night stay (check_in == check_out) should raise ValueError."""
        from reservation.search import search_rooms

        with pytest.raises(ValueError):
            search_rooms(
                store,
                location="Miami, FL",
                check_in=date(2026, 12, 25),
                check_out=date(2026, 12, 25),  # Same day = invalid
                guests=2,
                now=clock.now()
            )


class TestSearchFlightsRespectsSeats:
    """T012: FL-1004 sold out (seats_available=0) should not be returned."""

    def test_search_flights_respects_seats(self, store, clock):
        """FL-1004 has seats_available=0, should not be returned."""
        from reservation.search import search_flights

        # FL-1004: LHR -> MIA on 2026-12-27, seats_available=0
        results = search_flights(
            store,
            origin="LHR",
            destination="MIA",
            on=date(2026, 12, 27),
            seats=1,
            now=clock.now()
        )

        flight_ids = {f["flight_id"] for f in results}
        assert "FL-1004" not in flight_ids, "FL-1004 should not be returned (sold out)"

    def test_search_flights_returns_available_flights(self, store, clock):
        """Flights with sufficient seats should be returned."""
        from reservation.search import search_flights

        # FL-1001: MIA -> JFK on 2026-12-20, seats_available=42
        results = search_flights(
            store,
            origin="MIA",
            destination="JFK",
            on=date(2026, 12, 20),
            seats=2,
            now=clock.now()
        )

        flight_ids = {f["flight_id"] for f in results}
        assert "FL-1001" in flight_ids, "FL-1001 should be returned (42 seats available)"
