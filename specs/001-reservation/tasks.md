# Tasks: Reservation and Booking Orchestration

**Input**: Design documents from `/specs/001-reservation/`

**Prerequisites**: spec.md (v1.1 Approved), plan.md, docs/INTERFACE.md, docs/PRICING.MD, docs/ACCEPTANCE.MD

**Tests**: TDD required - write failing tests BEFORE each implementation per constitution.

## Format: `[ID] [P?] [AC-?] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[AC-?]**: Which acceptance criterion this task serves
- Exact file paths included

---

## Phase 1: Foundation (Shared Infrastructure)

**Purpose**: Create base modules that all features depend on

- [ ] **T001** [P] Create `src/reservation/errors.py` with exceptions: `NotAvailable`, `ApprovalRequired`, `InvalidTransition`, `NotFound`
- [ ] **T002** [P] Create `src/reservation/models.py` with: `StayRequest`, `Quote`, `PricingStep`, `Booking` (Pydantic models per INTERFACE.md)
- [ ] **T003** [P] Create `src/reservation/audit.py` with `AuditLog` class: `.entries -> list[dict]` with keys `booking_id, from, to, at, actor`
- [ ] **T004** Update `src/reservation/__init__.py` to export all public symbols

**Checkpoint**: `python -c "from reservation.errors import NotAvailable"` works

---

## Phase 2: Search (AC-1)

**Goal**: Guests can search for available rooms and flights
**Owner**: Main agent
**Test File**: `tests/test_search.py`

### Tests for AC-1 (Write FIRST, must FAIL)

- [ ] **T005** [P] [AC-1] Write failing test: `test_search_rooms_returns_only_available` - rooms free for full date range
- [ ] **T006** [P] [AC-1] Write failing test: `test_search_rooms_excludes_confirmed_bookings` - R-MIA-101 blocked by B-0001
- [ ] **T007** [P] [AC-1] Write failing test: `test_search_rooms_excludes_unexpired_holds` - PENDING with future expires_at blocks
- [ ] **T008** [P] [AC-1] Write failing test: `test_search_rooms_includes_expired_holds` - B-0002 expired, R-MIA-102 available
- [ ] **T009** [P] [AC-1] Write failing test: `test_search_rooms_respects_occupancy` - max_occupancy >= guests
- [ ] **T010** [P] [AC-1] Write failing test: `test_search_rooms_half_open_dates` - checkout day is free for new arrival
- [ ] **T011** [P] [AC-1] Write failing test: `test_search_rooms_invalid_range_rejected` - check_in == check_out raises ValueError
- [ ] **T012** [P] [AC-1] Write failing test: `test_search_flights_respects_seats` - FL-1004 sold out not returned

### Implementation for AC-1

- [ ] **T013** [AC-1] Implement `search_rooms(store, location, check_in, check_out, guests, now) -> list[dict]` in `src/reservation/search.py`
  - Filter by location, max_occupancy >= guests
  - Exclude rooms with CONFIRMED bookings overlapping date range
  - Exclude rooms with PENDING bookings where expires_at > now (unexpired holds)
  - Include rooms with expired holds (expires_at <= now) or CANCELLED bookings
  - Half-open: check_in to check_out-1 are the blocked nights
  
- [ ] **T014** [AC-1] Implement `search_flights(store, origin, destination, on, seats, now) -> list[dict]` in `src/reservation/search.py`
  - Filter by origin, destination, date
  - Only return flights with seats_available >= seats

**Checkpoint**: `python -m pytest checks -q -k ac1` shows 4 passed

---

## Phase 3: Pricing (AC-2)

**Goal**: Dynamic pricing with correct order and rounding
**Owner**: `pricing-agent` subagent
**Test File**: `tests/test_pricing.py`

### Tests for AC-2 (Write FIRST, must FAIL)

- [ ] **T015** [P] [AC-2] Write failing test: `test_pricing_order_is_correct` - breakdown steps in order: season, occupancy_surge, los_discount, tier_discount
- [ ] **T016** [P] [AC-2] Write failing test: `test_pricing_worked_example` - R-MIA-104, Dec 21-24, Platinum = 712.40
- [ ] **T017** [P] [AC-2] Write failing test: `test_pricing_season_holiday_peak` - Dec 18 - Jan 3 gets x1.30
- [ ] **T018** [P] [AC-2] Write failing test: `test_pricing_season_spring` - Mar 1 - Apr 30 gets x1.10
- [ ] **T019** [P] [AC-2] Write failing test: `test_pricing_occupancy_surge_50_percent` - >=50% occupancy gets x1.10
- [ ] **T020** [P] [AC-2] Write failing test: `test_pricing_occupancy_surge_80_percent` - >=80% occupancy gets x1.25
- [ ] **T021** [P] [AC-2] Write failing test: `test_pricing_los_discount_3_nights` - 3+ nights gets 5% off
- [ ] **T022** [P] [AC-2] Write failing test: `test_pricing_los_discount_7_nights` - 7+ nights gets 12% off (not cumulative)
- [ ] **T023** [P] [AC-2] Write failing test: `test_pricing_tier_discounts` - Member 0%, Silver 2%, Gold 5%, Platinum 8%, Titanium 10%, Ambassador 12%
- [ ] **T024** [P] [AC-2] Write failing test: `test_pricing_round_once_at_end` - no per-night or per-step rounding

### Implementation for AC-2

- [ ] **T025** [AC-2] Implement `price_stay(store, room_id, check_in, check_out, tier, now) -> Quote` in `src/reservation/pricing.py`
  - Get room base_rate and property_id
  - For each night (check_in to check_out-1):
    - Apply season multiplier (holiday_peak, spring, or 1.0)
    - Calculate occupancy for that night at that property
    - Apply surge multiplier (>=80% x1.25, >=50% x1.10, else x1.0)
  - Sum nightly totals
  - Apply LOS discount (>=7 nights 12%, >=3 nights 5%, else 0%)
  - Apply tier discount
  - Round ONCE at end, half-up, 2 decimals
  - Return Quote with .total and .breakdown (4 PricingStep items)

**Checkpoint**: `python -m pytest checks -q -k "ac1 or (ac2 and not surge)"` shows 6 passed

---

## Phase 4: Booking Lifecycle (AC-3, AC-4, AC-5, AC-6)

**Goal**: Hold, confirm, cancel, expire with audit trail
**Owner**: `booking-agent` subagent
**Test File**: `tests/test_booking.py`

### Tests for AC-3 (Hold) - Write FIRST

- [ ] **T026** [P] [AC-3] Write failing test: `test_hold_creates_pending_booking` - status=PENDING, booking_id, expires_at = now + 15 min
- [ ] **T027** [P] [AC-3] Write failing test: `test_hold_calculates_total` - total from price_stay

### Tests for AC-4 (No Double-Booking) - Write FIRST

- [ ] **T028** [P] [AC-4] Write failing test: `test_hold_rejects_overlapping_hold` - second hold raises NotAvailable
- [ ] **T029** [P] [AC-4] Write failing test: `test_hold_rejects_overlapping_confirmed` - hold on confirmed room raises NotAvailable
- [ ] **T030** [P] [AC-4] Write failing test: `test_hold_allows_adjacent_stays` - checkout day can be next check-in

### Tests for AC-5 (Expiry) - Write FIRST

- [ ] **T031** [P] [AC-5] Write failing test: `test_expire_holds_at_14_59_still_active` - hold not cancelled
- [ ] **T032** [P] [AC-5] Write failing test: `test_expire_holds_at_15_00_expired` - hold cancelled (boundary)
- [ ] **T033** [P] [AC-5] Write failing test: `test_expire_holds_at_15_01_expired` - hold cancelled
- [ ] **T034** [P] [AC-5] Write failing test: `test_expire_holds_releases_inventory` - room available after expiry
- [ ] **T035** [P] [AC-5] Write failing test: `test_confirm_expired_hold_rejected` - raises InvalidTransition

### Tests for AC-6 (Cancel with Refund) - Write FIRST

- [ ] **T036** [P] [AC-6] Write failing test: `test_cancel_confirmed_issues_refund` - refund_id set
- [ ] **T037** [P] [AC-6] Write failing test: `test_cancel_twice_same_refund_id` - idempotent, no second refund call
- [ ] **T038** [P] [AC-6] Write failing test: `test_cancel_pending_no_refund` - no payment captured, no refund needed
- [ ] **T039** [P] [AC-6] Write failing test: `test_cancel_releases_inventory` - room available after cancel

### Tests for Governance - Write FIRST

- [ ] **T040** [P] [Gov] Write failing test: `test_confirm_requires_approval` - approved_by=None raises ApprovalRequired
- [ ] **T041** [P] [Gov] Write failing test: `test_cancel_confirmed_requires_approval` - approved_by="" raises ApprovalRequired
- [ ] **T042** [P] [Gov] Write failing test: `test_audit_trail_complete` - all transitions logged with booking_id, from, to, at, actor

### Implementation for AC-3, AC-4, AC-5, AC-6

- [ ] **T043** [AC-3,4] Implement `BookingService.__init__(store, clock, payment)` in `src/reservation/booking.py`
  - Initialize audit log
  - Store references to store, clock, payment

- [ ] **T044** [AC-3,4] Implement `BookingService.hold(item_type, item_id, guest_id, check_in, check_out) -> Booking`
  - Check availability (no overlapping CONFIRMED or unexpired PENDING)
  - Atomic check-and-insert (use lock)
  - Calculate total via price_stay (for rooms)
  - Create PENDING booking with expires_at = now + 15 min
  - Write audit entry (None -> PENDING, actor="system")
  - Return Booking

- [ ] **T045** [AC-5] Implement `BookingService.expire_holds() -> list[str]`
  - Find all PENDING where expires_at <= now
  - Update status to CANCELLED
  - Write audit entry for each (PENDING -> CANCELLED, actor="scheduler")
  - Return list of cancelled booking_ids

- [ ] **T046** [Gov] Implement `BookingService.confirm(booking_id, approved_by) -> Booking`
  - Raise ApprovalRequired if approved_by is falsy
  - Raise NotFound if booking doesn't exist
  - Raise InvalidTransition if not PENDING or if expired
  - Capture payment with idempotency_key = f"{booking_id}:capture"
  - Update status to CONFIRMED
  - Write audit entry (PENDING -> CONFIRMED, actor=approved_by)
  - Return Booking

- [ ] **T047** [AC-6,Gov] Implement `BookingService.cancel(booking_id, approved_by) -> Booking`
  - If CONFIRMED: require approved_by, issue refund (if not already refunded)
  - If PENDING: no refund needed, approval optional
  - If already CANCELLED: return same booking (idempotent)
  - Refund uses idempotency_key = f"{booking_id}:refund"
  - Store refund_id on booking
  - Update status to CANCELLED
  - Write audit entry (previous -> CANCELLED, actor=approved_by or "system")
  - Return Booking

**Checkpoint**: `python -m pytest checks -q -k "ac1 or ac2"` shows 7 passed (surge test now works)

---

## Phase 5: Orchestrator (Governance)

**Goal**: End-to-end booking flow with approval gate
**Owner**: Main agent
**Test File**: `tests/test_orchestrator.py`

### Tests for Orchestrator - Write FIRST

- [ ] **T048** [P] [Gov] Write failing test: `test_book_stay_no_availability` - returns status="no_availability"
- [ ] **T049** [P] [Gov] Write failing test: `test_book_stay_awaiting_approval` - no approved_by returns status="awaiting_approval", only authorize called
- [ ] **T050** [P] [Gov] Write failing test: `test_book_stay_confirmed` - with approved_by returns status="confirmed"

### Implementation for Orchestrator

- [ ] **T051** [Gov] Implement `Orchestrator.__init__(store, clock, service)` in `src/reservation/orchestrator.py`

- [ ] **T052** [Gov] Implement `Orchestrator.book_stay(request: StayRequest, approved_by=None) -> dict`
  - Search rooms for location, dates, guests
  - If no rooms: return {"status": "no_availability"}
  - Price best room (cheapest)
  - Hold the room
  - Authorize payment (idempotency_key = f"{booking_id}:authorize")
  - If no approved_by: return {"status": "awaiting_approval", "booking_id": ...}
  - If approved_by: confirm and return {"status": "confirmed", "booking_id": ...}

**Checkpoint**: `python -m pytest checks -q` shows 16 passed

---

## Phase 6: Final Verification

**Purpose**: Ensure all acceptance criteria pass

- [ ] **T053** Run `python -m pytest -q` - all tests green (target: 49 passed)
- [ ] **T054** Run `python -m pytest checks -q` - 16 acceptance checks pass
- [ ] **T055** Run `python demo/demo.py 4` - verify full flow trace matches expected
- [ ] **T056** Run `python demo/demo.py 5` - verify double-booking rejection and expiry

---

## Dependencies & Execution Order

```
Phase 1 (Foundation)
    │
    ├── T001 errors.py ──┐
    ├── T002 models.py ──┼── All parallel
    ├── T003 audit.py ───┘
    └── T004 __init__.py (after T001-T003)
            │
            ▼
Phase 2 (Search - AC-1)
    │
    ├── T005-T012 Tests ── All parallel (must FAIL)
    └── T013-T014 Implementation (after tests fail)
            │
            ▼
Phase 3 (Pricing - AC-2) ◄── pricing-agent
    │
    ├── T015-T024 Tests ── All parallel (must FAIL)
    └── T025 Implementation (after tests fail)
            │
            ▼
Phase 4 (Booking - AC-3,4,5,6) ◄── booking-agent
    │
    ├── T026-T042 Tests ── All parallel (must FAIL)
    └── T043-T047 Implementation (after tests fail)
            │
            ▼
Phase 5 (Orchestrator - Gov)
    │
    ├── T048-T050 Tests ── All parallel (must FAIL)
    └── T051-T052 Implementation (after tests fail)
            │
            ▼
Phase 6 (Verification)
    │
    └── T053-T056 Final checks
```

---

## Notes

- **TDD Required**: Every implementation task MUST have failing tests first
- **Subagent Ownership**: Use `pricing-agent` for T015-T025, `booking-agent` for T026-T047
- **Never Edit**: `checks/`, `data/pii/`, provided files (`clock.py`, `payment.py`)
- **Commit Strategy**: One commit per task with task ID (e.g., "T013: Implement search_rooms")
- **Clock**: Always use injected clock, never `datetime.now()`
- **PII**: Use booking_id and guest_id only in logs/tests/commits
