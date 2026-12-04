# Pricing Rules

## Calculation Order
1. **Nightly rate** = base_rate × season(night) × surge(occupancy_that_night)
2. **Stay total** = Σ(nightly rates) × (1 − LOS_discount) × (1 − tier_discount)
3. **Round once**, half-up, to 2 decimal places at the end

## Season Multipliers
| Season | Date Range | Multiplier |
|--------|------------|------------|
| Holiday Peak | Dec 18 → Jan 3 (wraps year) | ×1.30 |
| Spring | Mar 1 → Apr 30 | ×1.10 |
| Otherwise | All other dates | ×1.00 |

## Occupancy Surge
| Occupancy Level | Multiplier |
|-----------------|------------|
| ≥ 80% | ×1.25 |
| ≥ 50% | ×1.10 |
| < 50% | ×1.00 |

**Occupancy** = active bookings at the property that night ÷ total rooms at the property

## Length of Stay (LOS) Discount
| Stay Length | Discount |
|-------------|----------|
| ≥ 7 nights | 12% off |
| ≥ 3 nights | 5% off |
| < 3 nights | 0% |

Apply the **largest applicable band only** (not cumulative).

## Tier Discount
| Tier | Discount |
|------|----------|
| Member | 0% |
| Silver | 2% |
| Gold | 5% |
| Platinum | 8% |
| Titanium | 10% |
| Ambassador | 12% |

## Worked Example
**Room**: R-MIA-104 (base_rate: 209)  
**Dates**: Dec 21 → Dec 24, 2026 (3 nights: 21st, 22nd, 23rd)  
**Guest Tier**: Platinum (8% discount)

**Calculation**:
- Nightly: 209 × 1.30 (holiday peak) = 271.70 per night
- 3 nights: 271.70 × 3 = 815.10
- LOS discount (3 nights = 5%): 815.10 × 0.95 = 774.345
- Tier discount (Platinum = 8%): 774.345 × 0.92 = 712.3974
- **Round once**: **712.40 USD**
