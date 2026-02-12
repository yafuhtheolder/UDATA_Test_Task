from sqlalchemy import Column, Integer, String, Numeric, DateTime, ForeignKey, func, Enum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import expression
from .database import Base
import enum


class LotStatus(str, enum.Enum):
    running = "running"
    ended = "ended"


class Lot(Base):
    __tablename__ = 'lots'

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    start_price = Column(Numeric(10, 2), nullable=False)
    current_price = Column(Numeric(10, 2), nullable=False)
    current_bidder = Column(String, nullable=True)
    status = Column(Enum(LotStatus), nullable=False, server_default=LotStatus.running.value)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    ends_at = Column(DateTime(timezone=True), nullable=False)

    bids = relationship('Bid', back_populates='lot', cascade='all, delete-orphan')


class Bid(Base):
    __tablename__ = 'bids'

    id = Column(Integer, primary_key=True, index=True)
    lot_id = Column(Integer, ForeignKey('lots.id', ondelete='CASCADE'), nullable=False)
    bidder = Column(String, nullable=False)
    amount = Column(Numeric(10, 2), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    lot = relationship('Lot', back_populates='bids')