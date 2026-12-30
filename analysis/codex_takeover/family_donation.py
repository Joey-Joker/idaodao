"""帮派捐献的角色日限额和分档帮贡。"""
from actor_activity_state import day_start

MIN_DONATION = 10_000
DAILY_LIMIT = 20_000_000
RATES = ((250_000, 1250), (500_000, 1666), (1_000_000, 2000),
         (2_500_000, 2500), (5_000_000, 5000), (10_000_000, 50000))


def initial():
    return dict(day=0, spent=0, families={})


def today(donation, now):
    return donation['spent'] if donation['day'] == day_start(now) else 0


def contribution(previous, amount):
    first, last = previous // 2, (previous + amount) // 2
    result = lower = 0
    for upper, rate in RATES:
        result += max(0, min(last, upper) - max(first, lower)) // rate
        lower = upper
    return result
