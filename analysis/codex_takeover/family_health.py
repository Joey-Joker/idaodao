"""按原帮派健康度表结算本地的每日帮资收入。"""
from fractions import Fraction
from functools import cache
import json
from pathlib import Path

from actor_activity_state import DAY, day_start

COMMISSION = 0
FORCE = 4
DONATION = 5
RESOURCE_DONATION = 6
LOCAL_SEAL_STAGE = '1'


@cache
def rules():
    path = Path(__file__).parent / 'static/social/family_health_rules.json'
    return json.loads(path.read_bytes())


def tier(health):
    return next(row for row in rules()['tiers'] if health <= row['maximum'])


def record(social, family, source, amount, now):
    day = day_start(now)
    history = social['health_income']
    for old in tuple(history):
        if int(old) not in (day - DAY, day):
            del history[old]
    rows = history.setdefault(str(day), {}).setdefault(f'{family:016x}', {})
    key = str(source)
    rows[key] = rows.get(key, 0) + amount


def income(actors, family, day):
    key = f'{family:016x}'
    total = {}
    for social in actors.values():
        for source, amount in social['health_income'].get(str(day), {}).get(key, {}).items():
            total[source] = total.get(source, 0) + amount
    return total


def change(health, rows, level):
    config = rules()
    baseline_factor = Fraction(tier(health)['baseline_factor'])
    points = 0
    for key, (baseline, maximum, minimum) in config['stages'][LOCAL_SEAL_STAGE].items():
        delta = rows.get(key, 0) - int(baseline * baseline_factor)
        gain, loss = config['rates'][key]
        points += max(minimum, min(maximum, int(Fraction(delta * (gain if delta >= 0 else loss), 10_000))))
    factor = level.health_increase if points >= 0 else level.health_decrease
    return max(0, min(config['tiers'][-1]['maximum'], health + int(points * factor))) - health
