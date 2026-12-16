"""Original 极乐花 and 馥郁芬芳 timed appearance effects."""

import json

from native_footprints import ORIGINAL


ITEM = 40103225
FRAGRANCE_ITEM = 40103049
OPENING = 2500916
LINGERING = 2500917
FRAGRANCE = 2500909
FRAGRANCE_SECONDS = 21600
OPENING_SECONDS = 10
LINGERING_SECONDS = 86400
BLOCKED = '已有类似装扮效果，不能重复使用。'
SCRIPT = f'ActorAddBuff({OPENING},{OPENING_SECONDS});ActorAddBuff({LINGERING},{LINGERING_SECONDS})'
CONDITION = (
    f"if CheckBuffLayerNum({LINGERING},1) then LuaSendNotice('{BLOCKED}') return false "
    f"elseif CheckBuffLayerNum({FRAGRANCE},1) then LuaSendNotice('{BLOCKED}') return false else return true end"
)


def apply_gift_rule(catalog):
    original_rows = json.loads(ORIGINAL.read_bytes())['items']
    fragrance_script = f'ActorAddBuff({FRAGRANCE},{FRAGRANCE_SECONDS})'
    for item, script, cooldown, binding in ((ITEM, SCRIPT, 20, 0),
                                           (FRAGRANCE_ITEM, fragrance_script, 3000, 2)):
        key = str(item)
        original = original_rows[key]
        if (original['other_effect'] != script or original['condition'] != CONDITION
                or original['other_batch_effect'] or original['extra_type']
                or original['sex'] != [1, 2, 3] or original['careers'] != [-1]
                or (original['batch_max'], original['use_num'], original['cooldown']) != (1, 1, cooldown)):
            raise ValueError(f'Unexpected original flower effect {item}')
        effect = dict(bliss_flower=True, mode='native_bliss_flower') if item == ITEM else dict(
            timed_appearance=(FRAGRANCE, FRAGRANCE_SECONDS), blockers=(LINGERING, FRAGRANCE),
            mode='native_timed_appearance', notice=BLOCKED)
        catalog['items'][key] = dict(id=item, name=original['name'], min_level=original['min_level'],
            max_level=original['max_level'], binding=binding, cooldown_ms=cooldown, script=script, grants=[], **effect)
        catalog['unsupported'].pop(key, None)


def validate(started_at):
    if type(started_at) is not int or not 0 <= started_at < 2**32 - LINGERING_SECONDS:
        raise ValueError('Invalid bliss flower start time')


def deadlines(started_at):
    return {OPENING: started_at + OPENING_SECONDS, LINGERING: started_at + LINGERING_SECONDS}
