# Acceptance Criteria (AC-1 through AC-6)

## AC-1: Search Availability
**GIVEN** valid dates and occupancy  
**WHEN** `search_rooms()` is called  
**THEN** only rooms available for the full date range are returned.

## AC-2: Dynamic Pricing
**GIVEN** pricing_rules from the dataset  
**WHEN** `price_stay()` is called  
**THEN** season × occupancy surge × LOS discount × tier discount are applied in that exact order.

## AC-3: Hold Creation
**GIVEN** an available item (room or flight)  
**WHEN** `hold()` is called  
**THEN** status = PENDING with expires_at = now + 15 minutes.

## AC-4: No Double-Booking
**GIVEN** a held item (unexpired PENDING booking)  
**WHEN** a second booking targets the same item for overlapping dates  
**THEN** the second booking is rejected with `NotAvailable`.

## AC-5: Hold Expiry
**GIVEN** a PENDING hold that is > 15 minutes old and unpaid  
**WHEN** the scheduler (`expire_holds()`) runs  
**THEN** status = CANCELLED and inventory is released.

## AC-6: Cancel with Refund
**GIVEN** a CONFIRMED booking  
**WHEN** `cancel()` is called with a valid approver  
**THEN** status = CANCELLED, inventory released, refund requested (idempotent - same refund_id on retry).

## Governance
- `confirm()` and `cancel()` (for refund) REQUIRE a named `approved_by` parameter.
- Every state transition MUST be written to the audit log with `booking_id`, `from`, `to`, `at`, `actor`.
