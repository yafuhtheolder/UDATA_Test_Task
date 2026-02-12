from pydantic import BaseModel, Field, condecimal
from datetime import datetime
from typing import Optional


class LotCreate(BaseModel):
    title: str
    start_price: condecimal(max_digits=10, decimal_places=2)
    duration_seconds: int = Field(..., gt=0)


class BidCreate(BaseModel):
    bidder: str
    amount: condecimal(max_digits=10, decimal_places=2)


class LotOut(BaseModel):
    id: int
    title: str
    start_price: float
    current_price: float
    current_bidder: Optional[str]
    status: str
    ends_at: datetime
    model_config = {"from_attributes": True}