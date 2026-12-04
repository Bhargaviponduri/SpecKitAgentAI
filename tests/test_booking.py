"""
AC-4, AC-5, AC-6 Tests: Booking lifecycle

Test-first approach: These tests MUST FAIL before implementation.

AC-4: No double-booking
AC-5: Hold expiry at 15 minutes (boundary tests at 14:59, 15:00, 15:01)
AC-6: Cancel with refund (idempotent)
"""
from datetime import date, datetime, timedelta, timezone
import pytest


@pytest.fixture
def svc(store, clock):
    """Create a BookingService with fresh store, clock, and mock payment."""
    from reservation.booking import BookingService
    from reservation.payment import MockPaymentGateway
    return BookingService(store, clock, MockPaymentGateway())


# =============================================================================
# AC-4: No Double-Booking
# =============================================================================

class TestAC4NoDoubleBooking:
    """AC-4: No double-booking - second booking on same room for overlapping dates raises NotAvailable."""

    def test_hold_rejects_overlapping_hold(self, svc):
        """T028: Second hold on same room for overlapping dates raises NotAvailable."""
        from reservation.errors import NotAvailable

        # First hold succeeds
        b1 = svc.hold("room", "R-LON-102", "G-003", date(2026, 12, 21), date(2026, 12, 24))
        assert b1.status == "PENDING"

        # Second hold on same room with overlapping dates should fail
        with pytest.raises(NotAvailable):
            svc.hold("room", "R-LON-102", "G-005", date(2026, 12, 23), date(2026, 12, 26))

    def test_hold_rejects_overlapping_confirmed(self, svc):
        """T029: Hold on room with CONFIRMED booking raises NotAvailable."""
        from reservation.errors import NotAvailable

        # B-0001 in dataset: CONFIRMED, R-MIA-101, Dec 20-23
        with pytest.raises(NotAvailable):
            svc.hold("room", "R-MIA-101", "G-001", date(2026, 12, 22), date(2026, 12, 23))

    def test_hold_allows_adjacent_stays(self, svc):
        """T030: Checkout day can be next check-in (half-open ranges)."""
        # First hold: Dec 21-24 (blocks nights 21, 22, 23)
        b1 = svc.hold("room", "R-LON-102", "G-003", date(2026, 12, 21), date(2026, 12, 24))
        assert b1.status == "PENDING"

        # Second hold starting on checkout day should succeed
        b2 = svc.hold("room", "R-LON-102", "G-005", date(2026, 12, 24), date(2026, 12, 26))
        assert b2.status == "PENDING"


# =============================================================================
# AC-5: Hold Expiry at 15 Minutes
# =============================================================================

class TestAC5HoldExpiry:
    """AC-5: Expired holds cancelled, inventory released. Test exact 15-minute boundary."""

    def test_hold_creates_pending_with_15_min_expiry(self, svc, clock):
        """T026: Hold creates PENDING booking with expires_at = now + 15 min."""
        b = svc.hold("room", "R-LON-101", "G-003", date(2026, 12, 21), date(2026, 12, 23))
        
        assert b.status == "PENDING"
        assert b.booking_id is not None
        assert b.expires_at == clock.now() + timedelta(minutes=15)

    def test_expire_holds_at_14_59_still_active(self, svc, clock):
        """T031: At 14:59, hold is NOT cancelled (still active)."""
        b = svc.hold("room", "R-NYC-103", "G-002", date(2027, 1, 5), date(2027, 1, 7))
        
        # Advance to 14:59
        clock.advance(minutes=14, seconds=59)
        
        # expire_holds should NOT cancel this booking
        cancelled = svc.expire_holds()
        assert b.booking_id not in cancelled

    def test_expire_holds_at_15_00_expired(self, svc, clock):
        """T032: At exactly 15:00, hold IS cancelled (boundary case)."""
        b = svc.hold("room", "R-NYC-103", "G-002", date(2027, 1, 5), date(2027, 1, 7))
        
        # Advance to exactly 15:00
        clock.advance(minutes=15)
        
        # expire_holds SHOULD cancel this booking
        cancelled = svc.expire_holds()
        assert b.booking_id in cancelled

    def test_expire_holds_at_15_01_expired(self, svc, clock):
        """T033: At 15:01, hold IS cancelled."""
        b = svc.hold("room", "R-NYC-103", "G-002", date(2027, 1, 5), date(2027, 1, 7))
        
        # Advance to 15:01
        clock.advance(minutes=15, seconds=1)
        
        # expire_holds SHOULD cancel this booking
        cancelled = svc.expire_holds()
        assert b.booking_id in cancelled

    def test_expire_holds_releases_inventory(self, store, svc, clock):
        """T034: Room available after expiry."""
        from reservation.search import search_rooms

        b = svc.hold("room", "R-NYC-103", "G-002", date(2027, 1, 5), date(2027, 1, 7))
        
        # Advance past expiry and expire
        clock.advance(minutes=16)
        svc.expire_holds()
        
        # Room should now be available
        results = search_rooms(store, "New York, NY", date(2027, 1, 5), date(2027, 1, 7), 1, clock.now())
        room_ids = {r["room_id"] for r in results}
        assert "R-NYC-103" in room_ids

    def test_confirm_expired_hold_rejected(self, svc, clock):
        """T035: Confirming an expired hold raises InvalidTransition."""
        from reservation.errors import InvalidTransition

        b = svc.hold("room", "R-NYC-104", "G-002", date(2027, 1, 5), date(2027, 1, 7))
        
        # Advance past expiry
        clock.advance(minutes=16)
        
        # Confirm should fail
        with pytest.raises(InvalidTransition):
            svc.confirm(b.booking_id, approved_by="duty.manager")


# =============================================================================
# AC-6: Cancel with Refund
# =============================================================================

class TestAC6CancelWithRefund:
    """AC-6: Cancel confirmed booking issues refund (idempotent)."""

    def test_cancel_confirmed_issues_refund(self, svc):
        """T036: Cancel of CONFIRMED booking sets refund_id."""
        b = svc.hold("room", "R-LON-105", "G-006", date(2026, 12, 21), date(2026, 12, 24))
        svc.confirm(b.booking_id, approved_by="duty.manager")
        
        cancelled = svc.cancel(b.booking_id, approved_by="duty.manager")
        
        assert cancelled.status == "CANCELLED"
        assert cancelled.refund_id is not None

    def test_cancel_twice_same_refund_id(self, svc):
        """T037: Idempotent cancel - same refund_id, payment gateway NOT called twice."""
        b = svc.hold("room", "R-LON-105", "G-006", date(2026, 12, 21), date(2026, 12, 24))
        svc.confirm(b.booking_id, approved_by="duty.manager")
        
        c1 = svc.cancel(b.booking_id, approved_by="duty.manager")
        c2 = svc.cancel(b.booking_id, approved_by="duty.manager")
        
        assert c1.status == c2.status == "CANCELLED"
        assert c1.refund_id == c2.refund_id
        assert c1.refund_id is not None
        
        # Payment gateway should only be called once for refund
        refund_calls = [op for op, bid in svc.payment.calls if bid == b.booking_id and op == "refund"]
        assert len(refund_calls) == 1

    def test_cancel_pending_no_refund(self, svc):
        """T038: Cancel of PENDING booking - no refund needed (no payment captured)."""
        b = svc.hold("room", "R-LON-104", "G-005", date(2026, 12, 21), date(2026, 12, 24))
        
        cancelled = svc.cancel(b.booking_id, approved_by="duty.manager")
        
        assert cancelled.status == "CANCELLED"
        # No refund_id because no payment was captured
        # (refund_id may be None or not set)

    def test_cancel_releases_inventory(self, store, svc, clock):
        """T039: Room available after cancel."""
        from reservation.search import search_rooms

        b = svc.hold("room", "R-LON-105", "G-006", date(2026, 12, 21), date(2026, 12, 24))
        svc.confirm(b.booking_id, approved_by="duty.manager")
        svc.cancel(b.booking_id, approved_by="duty.manager")
        
        # Room should now be available
        results = search_rooms(store, "London, UK", date(2026, 12, 21), date(2026, 12, 24), 1, clock.now())
        room_ids = {r["room_id"] for r in results}
        assert "R-LON-105" in room_ids


# =============================================================================
# Governance: Approval and Audit
# =============================================================================

class TestGovernance:
    """Governance tests: approval required, audit trail."""

    def test_confirm_requires_approval(self, svc):
        """T040: confirm with approved_by=None raises ApprovalRequired."""
        from reservation.errors import ApprovalRequired

        b = svc.hold("room", "R-LON-106", "G-004", date(2026, 12, 21), date(2026, 12, 22))
        
        with pytest.raises(ApprovalRequired):
            svc.confirm(b.booking_id, approved_by=None)

    def test_cancel_confirmed_requires_approval(self, svc):
        """T041: cancel of CONFIRMED with approved_by='' raises ApprovalRequired."""
        from reservation.errors import ApprovalRequired

        b = svc.hold("room", "R-LON-106", "G-004", date(2026, 12, 21), date(2026, 12, 22))
        svc.confirm(b.booking_id, approved_by="duty.manager")
        
        with pytest.raises(ApprovalRequired):
            svc.cancel(b.booking_id, approved_by="")

    def test_audit_trail_complete(self, svc):
        """T042: All transitions logged with booking_id, from, to, at, actor."""
        b = svc.hold("room", "R-LON-103", "G-004", date(2026, 12, 21), date(2026, 12, 22))
        svc.confirm(b.booking_id, approved_by="duty.manager")
        svc.cancel(b.booking_id, approved_by="duty.manager")
        
        # Get audit trail for this booking
        trail = [(e["from"], e["to"]) for e in svc.audit.entries if e["booking_id"] == b.booking_id]
        
        assert trail == [(None, "PENDING"), ("PENDING", "CONFIRMED"), ("CONFIRMED", "CANCELLED")]
        
        # All entries should have an actor
        for entry in svc.audit.entries:
            if entry["booking_id"] == b.booking_id:
                assert entry["actor"], f"Missing actor for transition {entry['from']} -> {entry['to']}"
