"""Pydantic models for the reservation system."""
from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel


class StayRequest(BaseModel):
    """Input model for booking a stay."""
    location: str
    check_in: date
    check_out: date
    guests: int
    guest_id: str


class PricingStep(BaseModel):
    """A single step in the pricing breakdown."""
    step: str
    description: str
    value: float


class Quote(BaseModel):
    """Pricing result with total and breakdown."""
    total: float
    breakdown: list[PricingStep]


class Booking(BaseModel):
    """Represents a reservation."""
    booking_id: str
    item_type: str
    item_id: str
    guest_id: str
    check_in: date
    check_out: date
    status: str  # PENDING, CONFIRMED, CANCELLED
    total: float
    expires_at: Optional[datetime] = None
    refund_id: Optional[str] = None
    created_at: Optional[datetime] = None
    payment_ref: Optional[str] = None
