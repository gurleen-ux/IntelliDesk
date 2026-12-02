from datetime import datetime, timezone, time, timedelta
from typing import Optional, List
from app.core import runtime_config

class SystemClock:
    _simulated_time: Optional[datetime] = None

    @classmethod
    def get_now(cls) -> datetime:
        if cls._simulated_time is not None:
            return cls._simulated_time
        return datetime.now(timezone.utc)

    @classmethod
    def set_simulated_time(cls, dt: datetime) -> datetime:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        cls._simulated_time = dt
        return cls._simulated_time

    @classmethod
    def advance_time(cls, seconds: int = 0, minutes: int = 0, hours: int = 0, days: int = 0) -> datetime:
        current = cls.get_now()
        new_time = current + timedelta(seconds=seconds, minutes=minutes, hours=hours, days=days)
        cls._simulated_time = new_time
        return new_time

    @classmethod
    def reset(cls) -> None:
        cls._simulated_time = None

    @classmethod
    def is_simulated(cls) -> bool:
        return cls._simulated_time is not None

    @classmethod
    def is_weekend(cls, dt: Optional[datetime] = None) -> bool:
        dt = dt or cls.get_now()
        return dt.weekday() not in runtime_config.get("business_hours_config")["days"]

    @classmethod
    def is_business_hours(cls, dt: Optional[datetime] = None, holidays: Optional[List[str]] = None) -> bool:
        dt = dt or cls.get_now()
        if cls.is_weekend(dt):
            return False

        if holidays:
            date_str = dt.strftime("%Y-%m-%d")
            if date_str in holidays:
                return False

        cfg = runtime_config.get("business_hours_config")
        start_h, start_m = map(int, cfg["start"].split(":"))
        end_h, end_m = map(int, cfg["end"].split(":"))
        start_time = time(start_h, start_m)
        end_time = time(end_h, end_m)

        current_time = dt.time()
        return start_time <= current_time < end_time

    @classmethod
    def is_maintenance_window(cls, dt: Optional[datetime] = None) -> bool:
        dt = dt or cls.get_now()
        cfg = runtime_config.get("maintenance_window_config")
        start_h, start_m = map(int, cfg["start"].split(":"))
        end_h, end_m = map(int, cfg["end"].split(":"))
        start_time = time(start_h, start_m)
        end_time = time(end_h, end_m)

        current_time = dt.time()
        if start_time <= end_time:
            return start_time <= current_time < end_time
        return current_time >= start_time or current_time < end_time
