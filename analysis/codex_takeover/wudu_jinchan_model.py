"""Isolated offline Jinchan model; not connected to live gameplay.

Integer rounding and refund as a fraction of maximum resource are offline
choices, not recovered official server arithmetic. Callers must commit
resource changes atomically and authenticate casts and scene ownership.
"""
from dataclasses import dataclass
import math

DURATION = 15.0
WUQU = 19005100

@dataclass(frozen=True)
class Shield:
    expires_at: float

def _clock(now):
    if type(now) not in (int, float) or not math.isfinite(now):
        raise ValueError('invalid time')

def _resource(current, maximum):
    if type(current) is not int or type(maximum) is not int or not 0 <= current <= maximum or maximum <= 0:
        raise ValueError('invalid resource')

def active(shield, now):
    _clock(now)
    return isinstance(shield, Shield) and now < shield.expires_at

def activate(now):
    _clock(now)
    return Shield(now + DURATION)

def cancel(shield, now, current, maximum, groups):
    _resource(current, maximum)
    if not active(shield, now):
        return None, current, False
    refund = maximum * 35 // 100 if WUQU in groups else 0
    return None, min(maximum, current + refund), True

def absorb(shield, now, current, maximum, damage):
    """Return shield, remaining resource, remaining damage, break flag."""
    _resource(current, maximum)
    if type(damage) is not int or damage < 0:
        raise ValueError('invalid damage')
    if not active(shield, now):
        return None, current, damage, False
    if damage == 0:
        return shield, current, 0, False
    absorbed = min(damage, current * 7 // 10)
    spent = (absorbed * 10 + 6) // 7
    remaining = current - spent
    broken = remaining == 0 or remaining * 7 // 10 == 0
    return (None if broken else shield), remaining, damage - absorbed, broken
