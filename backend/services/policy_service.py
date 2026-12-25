from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import BUSINESS_TIMEZONE
from backend.models import HolidayDate, LeaveType


def business_today() -> date:
    return datetime.now(ZoneInfo(BUSINESS_TIMEZONE)).date()


def active_holidays(
    db: Session,
    start_date: date,
    end_date: date,
) -> set[date]:
    return set(
        db.scalars(
            select(HolidayDate.holiday_date).where(
                HolidayDate.active.is_(True),
                HolidayDate.holiday_date >= start_date,
                HolidayDate.holiday_date <= end_date,
            )
        ).all()
    )


def counted_leave_days(
    start_date: date,
    end_date: date,
    policy: LeaveType,
    holidays: set[date],
) -> int:
    total = 0
    current = start_date
    while current <= end_date:
        weekend = current.weekday() >= 5
        holiday = current in holidays
        if (policy.count_weekends or not weekend) and (
            policy.count_holidays or not holiday
        ):
            total += 1
        current += timedelta(days=1)
    return total


def working_days_between(
    start_date: date,
    end_date: date,
    holidays: set[date],
) -> int:
    if end_date < start_date:
        return 0
    total = 0
    current = start_date
    while current <= end_date:
        if current.weekday() < 5 and current not in holidays:
            total += 1
        current += timedelta(days=1)
    return total


def calculate_policy_days(
    db: Session,
    policy: LeaveType,
    start_date: date,
    end_date: date,
) -> int:
    holidays = active_holidays(db, start_date, end_date)
    return counted_leave_days(start_date, end_date, policy, holidays)
