# Feature Specification: Reservation and Booking Orchestration

**Feature Branch**: `001-reservation`

**Created**: 2026-12-04

**Status**: Approved (v1.1)

**Input**: User description: "Reservation and booking orchestration: guests search rooms and flights, get a dynamic price (season, occupancy surge, length-of-stay and tier discounts, in that order), and book through hold (15 min) then pay, confirm & cancel with refund. Include AC-1 through AC-6 as Given/When/Then. Out of scope: real payments, loyalty points, UI."

## User Scenarios & Testing

### User Story 1 - Search Available Rooms (Priority: P1)

A guest searches for available rooms at a location for specific dates and number of guests. The system returns matching rooms with availability.

**Why this priority**: Search is the entry point for all bookings. Without search, guests cannot discover available inventory.

**Independent Test**: Can be tested by calling `search_rooms()` with valid parameters and verifying room records are returned.

**Acceptance Scenarios**:

1. **AC-1: Given** a location with available rooms, **When** a guest searches for rooms with valid check-in/check-out dates and guest count, **Then** the system returns a list of available room records with room details.

2. **Given** a location with no available rooms for the requested dates, **When** a guest searches, **Then** the system returns an empty list.

---

### User Story 2 - Dynamic Pricing Calculation (Priority: P1)

A guest receives a dynamically calculated price for a room stay. The price applies discounts in a specific order: season adjustment, occupancy surge, length-of-stay discount, and tier discount.

**Why this priority**: Accurate pricing is essential before any booking can proceed. The pricing order affects the final amount.

**Independent Test**: Can be tested by calling `price_stay()` and verifying the breakdown contains steps in the correct order with expected calculations.

**Acceptance Scenarios**:

1. **AC-2: Given** a room and stay dates, **When** the system calculates the price, **Then** the Quote includes a breakdown with steps applied in order: `season`, `occupancy_surge`, `los_discount`, `tier_discount`, and a final `.total`.

2. **Given** a guest with elite tier status, **When** pricing is calculated, **Then** the tier discount is applied last after all other adjustments.

---

### User Story 3 - Hold a Booking (Priority: P1)

A guest places a hold on a room or flight. The hold reserves the inventory for 15 minutes, after which it expires automatically.

**Why this priority**: Holds prevent double-booking and give guests time to complete payment.

**Independent Test**: Can be tested by calling `hold()` and verifying a Booking is returned with status PENDING and an expiration time 15 minutes in the future.

**Acceptance Scenarios**:

1. **AC-3: Given** an available room, **When** a guest places a hold, **Then** the system creates a Booking with `status=PENDING`, a unique `booking_id`, `expires_at` set to 15 minutes from now, and the calculated `total`.

2. **AC-4: Given** a room already on hold (unexpired), **When** another guest attempts to hold the same room for overlapping dates, **Then** the system raises `NotAvailable` (no double-booking).

---

### User Story 4 - Expire Stale Holds (Priority: P1)

The system automatically expires holds that have passed their 15-minute window, freeing up inventory.

**Why this priority**: Prevents inventory from being locked indefinitely by abandoned holds.

**Independent Test**: Can be tested by creating a hold, advancing the clock past expiration, calling `expire_holds()`, and verifying the booking is cancelled.

**Acceptance Scenarios**:

1. **AC-5: Given** one or more bookings with `status=PENDING` and `expires_at` in the past (or equal to now), **When** `expire_holds()` is called, **Then** those bookings transition to `status=CANCELLED`, audit entries are written, and the method returns the list of cancelled `booking_id`s.

2. **Given** a booking with `status=PENDING` and `expires_at` strictly in the future, **When** `expire_holds()` is called, **Then** that booking remains `status=PENDING`.

---

### User Story 5 - Confirm a Booking with Approval (Priority: P1)

A guest confirms a held booking. Confirmation REQUIRES a named human approver and triggers payment capture.

**Why this priority**: Confirmation is the critical state transition that commits the booking and captures payment.

**Independent Test**: Can be tested by calling `confirm()` with a valid `booking_id` and `approved_by` name, verifying status changes to CONFIRMED.

**Acceptance Scenarios**:

1. **Given** a booking with `status=PENDING` and a valid (unexpired) hold, **When** `confirm(booking_id, approved_by="John Doe")` is called, **Then** the booking transitions to `status=CONFIRMED`, payment is captured with an idempotency key, and an audit entry is written.

2. **Given** a booking with `status=PENDING`, **When** `confirm(booking_id, approved_by=None)` is called, **Then** the system raises `ApprovalRequired`.

3. **Given** an expired hold, **When** `confirm()` is called, **Then** the system raises `InvalidTransition`.

---

### User Story 6 - Cancel a Booking with Refund (Priority: P2)

A guest or operator cancels a booking. If the booking was confirmed, a refund is issued. Cancellation of a confirmed booking REQUIRES a named human approver.

**Why this priority**: Cancellation with refund is essential for customer service but secondary to the booking flow.

**Independent Test**: Can be tested by calling `cancel()` on a confirmed booking and verifying refund is issued.

**Acceptance Scenarios**:

1. **AC-6: Given** a booking with `status=CONFIRMED`, **When** `cancel(booking_id, approved_by="Jane Doe")` is called, **Then** the booking transitions to `status=CANCELLED`, a refund is issued (`.refund_id` is set), and an audit entry is written. Calling cancel again returns the same `refund_id` (idempotent).

2. **Given** a booking with `status=PENDING`, **When** `cancel(booking_id, approved_by="Jane Doe")` is called, **Then** the booking transitions to `status=CANCELLED` without a refund (no payment was captured).

3. **Given** a CONFIRMED booking, **When** `cancel(booking_id, approved_by=None)` is called, **Then** the system raises `ApprovalRequired`.

---

### User Story 7 - Search Available Flights (Priority: P3)

A guest searches for available flights between origin and destination on a specific date.

**Why this priority**: Flight search extends the system to multi-modal bookings but is not core to room reservations.

**Independent Test**: Can be tested by calling `search_flights()` with valid parameters.

**Acceptance Scenarios**:

1. **Given** flights available on the requested date, **When** a guest searches for flights, **Then** the system returns a list of flight records.

---

### Edge Cases

- What happens when a guest tries to confirm an already-cancelled booking? System raises `InvalidTransition`.
- What happens when a guest tries to cancel an already-cancelled booking? System raises `InvalidTransition`.
- How does the system handle concurrent hold requests for the same room? First hold wins; second raises `NotAvailable`.
- What happens if payment capture fails during confirm? Transaction should be rolled back, booking remains PENDING.
- What happens if refund fails during cancel? System should log the failure and may require manual intervention.

## Requirements

### Functional Requirements

- **FR-001**: System MUST allow guests to search for available rooms by location, dates, and guest count via `search_rooms()`.
- **FR-002**: System MUST allow guests to search for available flights by origin, destination, date, and seats via `search_flights()`.
- **FR-003**: System MUST calculate dynamic pricing with breakdown steps in order: `season`, `occupancy_surge`, `los_discount`, `tier_discount`.
- **FR-004**: System MUST allow placing a hold on a room or flight via `hold()`, creating a PENDING booking.
- **FR-005**: System MUST expire holds after 15 minutes (configurable via `pricing_rules.hold_minutes`).
- **FR-006**: System MUST require a named `approved_by` parameter for `confirm()` and `cancel()` operations.
- **FR-007**: System MUST capture payment on confirm with an idempotency key derived from `booking_id + operation`.
- **FR-008**: System MUST issue refund on cancel of a CONFIRMED booking.
- **FR-009**: System MUST write audit entries for every state transition with `booking_id`, `from`, `to`, `at`, `actor`.
- **FR-010**: System MUST enforce valid state transitions: PENDING -> CONFIRMED -> CANCELLED, or PENDING -> CANCELLED only.
- **FR-011**: System MUST NOT allow expired holds to block inventory.

### Non-Functional Requirements

- **NFR-001**: All business logic MUST use an injected clock, never `datetime.now()` directly.
- **NFR-002**: System MUST NOT log or expose PII (guest names, emails, phone numbers, payment refs).
- **NFR-003**: All dates MUST be `datetime.date`; all timestamps MUST be timezone-aware `datetime` (UTC).

### Key Entities

- **Booking**: Represents a reservation with `booking_id`, `status` (PENDING/CONFIRMED/CANCELLED), `item_type`, `item_id`, `guest_id`, `check_in`, `check_out`, `total`, `expires_at`, `refund_id`.
- **Quote**: Pricing result with `.total: float` and `.breakdown: list` of pricing steps.
- **StayRequest**: Input model with `location`, `check_in`, `check_out`, `guests`, `guest_id`.
- **AuditEntry**: Record of state transitions with `booking_id`, `from`, `to`, `at`, `actor`.

## Out of Scope

- Real payment processing (use `MockPaymentGateway`)
- Loyalty points earning or redemption
- User interface (API only)
- Authentication and authorization
- Multi-currency support
- Notification/email sending

## Success Criteria

### Measurable Outcomes

- **SC-001**: All acceptance criteria AC-1 through AC-6 pass via `python -m pytest checks -q`.
- **SC-002**: 100% of state transitions are audited with correct `from`, `to`, `at`, `actor` fields.
- **SC-003**: No PII appears in logs, test names, or commit messages.
- **SC-004**: All pricing breakdowns contain exactly 4 steps in the correct order.
- **SC-005**: Expired holds are correctly identified and cancelled by `expire_holds()`.

## Clarifications (Resolved Ambiguities)

The following ambiguities have been resolved for this specification:

### C-1: Half-Open Date Ranges
**Question**: Does the check-out night block the room?  
**Resolution**: **No.** Date ranges are half-open. A stay from Dec 21 to Dec 24 occupies the nights of Dec 21, 22, and 23. The morning of Dec 24 (check-out day) is free for a new guest to arrive. A stay ending on the 24th and a stay starting on the 24th can both be held without conflict.

### C-2: Expired Holds and Inventory Blocking
**Question**: Does an expired hold still block inventory before the scheduler sweeps it?  
**Resolution**: **No.** An expired hold does NOT block inventory, even if `expire_holds()` has not yet been called. What matters is whether `expires_at` is still strictly in the future. Search and hold operations MUST check the expiry time, not just the status.

### C-3: Exact 15-Minute Boundary
**Question**: Is a hold that is exactly 15 minutes old still active?  
**Resolution**: **No.** A hold is active only if `expires_at > now` (strictly greater than). At exactly 15 minutes (when `expires_at == now`), the hold is already expired. At 14:59 the hold is active; at 15:00 and 15:01 it is expired.

### C-4: Occupancy Calculation for Surge Pricing
**Question**: How is occupancy measured for surge pricing?  
**Resolution**: Occupancy for a given night = (active bookings at that property for that night) ÷ (total rooms at that property). Active bookings include CONFIRMED and unexpired PENDING holds. Expired holds and CANCELLED bookings do not count.

### C-5: Rounding Rules
**Question**: When and how is the price rounded?  
**Resolution**: Round the stay total **once**, at the very end, using half-up rounding to 2 decimal places. Do NOT round each night individually. Do NOT round after each discount step. Apply all multipliers and discounts first, then round the final result.

### C-6: Approval Requirements
**Question**: Who may approve confirm and refund operations?  
**Resolution**: A duty manager or above, stored as the `approved_by` string parameter. The parameter MUST be a non-empty string. Cancelling a PENDING hold (never paid) does NOT require approval because there is nothing to refund.

### C-7: Idempotent Cancel
**Question**: What happens if cancel is called twice on the same booking?  
**Resolution**: The second cancel returns the same booking with the same `refund_id`. The payment gateway is NOT called again. This prevents double-refunds.

## Assumptions

- Data is accessed only through `seed.get_store()` as per constitution.
- The `MockPaymentGateway` from `reservation.payment` is used for all payment operations.
- Hold duration of 15 minutes is configured in `pricing_rules.hold_minutes`.
- The clock is injected via `src/reservation/clock.py` for testability.
- All operations are single-threaded; no concurrent transaction handling required.

## Change Log

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-12-04 | Initial draft with AC-1 through AC-6 |
| 1.1 | 2026-12-04 | Added Clarifications section (C-1 through C-7) resolving ambiguities |
