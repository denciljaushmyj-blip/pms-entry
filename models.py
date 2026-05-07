"""
PMS/models.py
"""

from sqlalchemy import Column, Integer, String, Date, DateTime
from database import Base
from datetime import datetime


class Guest(Base):
    __tablename__ = "guests"

    id         = Column(Integer, primary_key=True, index=True)
    room_no    = Column(Integer)
    guest_name = Column(String)
    check_in   = Column(Date, nullable=False)
    check_out  = Column(Date, nullable=False)
    meal_plan  = Column(String(20), nullable=True)


class Bill(Base):
    __tablename__ = "bills"

    id                   = Column(Integer, primary_key=True, index=True)
    room_no              = Column(Integer, nullable=False, index=True, unique=True)
    food_total           = Column(Integer, default=0)
    spa_total            = Column(Integer, default=0)
    entertainment_total  = Column(Integer, default=0)
    dine_total           = Column(Integer, default=0)
    grand_total          = Column(Integer, default=0)
    last_updated         = Column(DateTime, default=datetime.now)


class GroupBooking(Base):
    __tablename__ = "group_bookings"

    id              = Column(Integer, primary_key=True, index=True)
    group_name      = Column(String(150))
    welcome_message = Column(String(300))
    room_numbers    = Column(String, nullable=False)   # FIX: was Column(Integer) — must be String to store JSON
    check_in        = Column(String(20))
    check_out       = Column(String(20))
    is_active       = Column(Integer, default=1)
    created_at      = Column(String(30))
    meal_plan       = Column(String(20), nullable=True)