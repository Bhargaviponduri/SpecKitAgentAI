# Implementation Plan: Reservation and Booking Orchestration

**Branch**: `001-reservation` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-reservation/spec.md` (v1.1 Approved)

## Summary

Build a reservation and booking orchestration service that enables guests to search rooms/flights, receive dynamic pricing, and complete bookings through a hold-confirm-cancel workflow with human approval gates and audit trails.

**Technical Approach**: 
- Implement modules per `docs/INTERFACE.md` signatures
- Use three subagents: `pricing-agent`, `booking-agent`, `payment-agent`
- TDD: Write failing tests before each implementation
- All state transitions audited; money operations require approval

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: FastAPI, Pydantic v2, pytest (no new dependencies allowed)

**Storage**: In-memory via `seed.get_store()` (JSON dataset)

**Testing**: pytest with fixtures for `store` and `clock` (FakeClock)

**Target Platform**: Python service (no UI)

**Project Type**: Library/Service

**Constraints**: 
- Never call `datetime.now()` - use injected clock
- Never read `data/pii/` - excluded by `.cursorignore`
- Never edit `checks/` - immutable acceptance tests

## Constitution Check

| Rule | Status |
|------|--------|
| No code without approved spec | ✅ spec.md v1.1 approved |
| Failing test before implementation | ✅ TDD approach in tasks |
| Signatures from INTERFACE.md | ✅ All modules mapped |
| Data only through seed.get_store() | ✅ Documented |
| No PII in logs/prompts/tests/commits | ✅ Use booking_id/guest_id only |
| Injected clock only | ✅ clock.py provided |
| approved_by required for confirm/refund | ✅ In spec |
| Idempotency key = booking_id:operation | ✅ In spec |
| Audit every state transition | ✅ In spec |

## Project Structure

### Source Code Layout

```text
src/reservation/
├── __init__.py          # Package init (exports)
├── clock.py             # PROVIDED - Clock protocol
├── payment.py           # PROVIDED - MockPaymentGateway
├── errors.py            # YOU BUILD - NotAvailable, ApprovalRequired, InvalidTransition, NotFound
├── models.py            # YOU BUILD - StayRequest, Quote, Booking, PricingStep
├── search.py            # YOU BUILD - search_rooms(), search_flights()
├── pricing.py           # YOU BUILD - price_stay() -> Quote
├── audit.py             # YOU BUILD - AuditLog class
├── booking.py           # YOU BUILD - BookingService
├── orchestrator.py      # YOU BUILD - Orchestrator.book_stay()
└── api.py               # YOU BUILD - FastAPI endpoints (thin)

tests/
├── test_search.py       # YOUR TESTS - AC-1
├── test_pricing.py      # YOUR TESTS - AC-2
├── test_booking.py      # YOUR TESTS - AC-3, AC-4, AC-5, AC-6
├── test_orchestrator.py # YOUR TESTS - Governance
└── conftest.py          # PROVIDED - fixtures

checks/
└── test_acceptance.py   # DO NOT EDIT - 16 final checks
```

## Module Ownership by Subagent

| Module | Owner | Acceptance Criteria |
|--------|-------|---------------------|
| `search.py` | Orchestrator (main agent) | AC-1 |
| `pricing.py` | `pricing-agent` | AC-2 |
| `booking.py` | `booking-agent` | AC-3, AC-4, AC-5, AC-6 |
| Payment integration | `payment-agent` | Governance |
| `orchestrator.py` | Orchestrator (main agent) | Governance |
| `audit.py` | `booking-agent` | Governance |

## Acceptance Criteria to Test Mapping

| AC | Description | Module | Test File | Checks |
|----|-------------|--------|-----------|--------|
| AC-1 | Search returns only available rooms/flights | search.py | test_search.py | test_ac1_* (4) |
| AC-2 | Pricing order: season, surge, los, tier | pricing.py | test_pricing.py | test_ac2_* (3) |
| AC-3 | Hold creates PENDING with 15-min expiry | booking.py | test_booking.py | test_ac3_* (1) |
| AC-4 | No double-booking | booking.py | test_booking.py | test_ac4_* (2) |
| AC-5 | Expired holds cancelled, inventory released | booking.py | test_booking.py | test_ac5_* (2) |
| AC-6 | Cancel refunds once (idempotent) | booking.py | test_booking.py | test_ac6_* (1) |
| Gov | Approval required, audit trail | booking.py, orchestrator.py | test_orchestrator.py | test_gov_* (2), test_orchestrator_* (1) |

## Risks and Mitigations

| Risk | Mitigation |
|------|------------|
| Double-booking race condition | Atomic check-and-insert under lock in `hold()` |
| Double-refund on retry | Store `refund_id` on first cancel; return same on retry |
| 15:00 boundary off-by-one | Use strict `expires_at > now` comparison |
| Rounding drift (1 cent) | Round ONCE at end with `Decimal` half-up |
| Expired hold blocking search | Check `expires_at > now`, not just status |

## Model Recommendations

| Task | Recommended Model |
|------|-------------------|
| Search, errors, models | Fast model (simple logic) |
| Pricing | Reasoning model (math, order matters) |
| Booking hold/lock | Reasoning model (race conditions) |
| Payment wiring | Fast model (integration only) |
| Orchestrator | Fast model (sequencing) |

## Verification Commands

```bash
# After each phase
python -m pytest tests -q                    # Your tests
python -m pytest checks -q -k "ac1"          # AC-1 only
python -m pytest checks -q -k "ac1 or (ac2 and not surge)"  # Until booking exists
python -m pytest checks -q                   # All 16 checks (final)
python demo/demo.py 4                        # Full flow demo
python demo/demo.py 5                        # Double-booking + expiry demo
```
