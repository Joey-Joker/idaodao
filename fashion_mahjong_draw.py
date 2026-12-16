"""摸牌的原随机分支和清一色上衣对应的离线穿着状态。"""
from functools import lru_cache
import hashlib
import random

ROOT, SELECTOR = 20201388, 20201398
LEAVES = (20201389, 20201390, 20201391)
JACKET, MARKER = 2781, 401635  # 原上衣的被动技能为20201397。


@lru_cache(maxsize=1)
def selector_row():
    from static.mall.fashion_resources.parse_skill_logical_source import SOURCE, Reader, entry_row, schema

    with SOURCE.open('rb') as source:
        source.seek(1297986)
        raw = source.read(955)
    if hashlib.sha256(raw).hexdigest() != 'f9f4024f14b92ce1cfcde3f32fcd41aba7a04d63f37902044789d7150526abde':
        raise ValueError('Original tile draw selector changed')
    return entry_row(Reader(raw).record(schema())['fields'])


def pick(row, rng):
    first, *frames = row['functions']['LogicFunc']['frames']
    maximum = int(first['conditions'][0]['arguments'][0]['value'])
    value = rng.randint(0, maximum)
    for frame in frames:
        low, high = (int(arg['value']) for arg in frame['conditions'][0]['arguments'])
        if low <= value <= high:
            return value, frame['operations']
    raise ValueError('Original tile draw intervals do not cover the random result')


def resolve(controller, plan, context, prior):
    from literal_skill_books import outgoing

    spell, state, packets = plan['spell'], plan['state'], plan['packets']
    initial_rng = controller.cosmetic_rng.getstate()
    trial = random.Random(0)
    trial.setstate(initial_rng)
    row = controller.row(spell)
    if spell == ROOT:
        selector = selector_row()
        _, operations = pick(selector, trial)
        leaf = int(operations[0]['arguments'][2]['value'])
        outgoing(controller, selector, state, context, packets, prior)
        row = controller.row(leaf)
    value, operations = pick(row, trial)
    settled = dict(row, functions={'LogicFunc': {'frames': [dict(conditions=[], operations=operations)]}})
    controller.operations(settled, 'LogicFunc', state, context, packets)
    plan.update(cosmetic_random_state=(initial_rng, trial.getstate()), cosmetic_random_value=value)
