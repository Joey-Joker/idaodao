"""Original firework keepsakes and Heart King's timed appearance effects."""
import json

from native_footprints import ORIGINAL
from native_bliss_flower import FRAGRANCE


ITEMS = {
    2410326: (400674, 610, 2),
    10501271: (400617, 81, 2),
    2020031: (400995, 300, 0),
    2020016: (400859, 14400, 2),
    2020017: (400860, 3600, 2),
    2020018: (400861, 7200, 2),
}
COLD = (400617, 400674)
HEART = (400859, 400860, 400861)
NOTICES = ('已有冷烟花效果，不能重复使用。', '已有烟花效果，不能重复使用。')
BUFFS = {buff for buff, _, _ in ITEMS.values()}
ICE_WINGS_RECEIVED = 400616  # FlowerCfgTable, row 3.


def apply_gift_rules(catalog):
    rows = json.loads(ORIGINAL.read_bytes())['items']
    for tid, (buff, duration, binding) in ITEMS.items():
        original = rows[str(tid)]
        blockers = COLD if buff in COLD else HEART if buff in HEART else (buff,)
        notice = NOTICES[0 if buff in COLD else 1]
        condition = ' '.join(
            f"{'if' if index == 0 else 'elseif'} CheckBuffLayerNum({blocker},1) "
            f"then LuaSendNotice('{notice}') return false"
            for index, blocker in enumerate(blockers)
        ) + ' else return true end'
        script = f'ActorAddBuff({buff},{duration})'
        if (original['other_effect'] != script or original['condition'] != condition
                or original['careers'] != [-1] or original['sex'] != [1, 2, 3]
                or (original['use_num'], original['batch_max']) != (1, 1)
                or any(original[field] for field in ('other_batch_effect', 'client_effect', 'preprocess',
                    'skill', 'quest', 'extra_type', 'gift_drop_ctrl', 'reward_id', 'use_rewards',
                    'cost_item', 'cost_item_id', 'cost_item_counts'))):
            raise ValueError(f'Unexpected original firework keepsake {tid}')
        catalog['items'][str(tid)] = dict(id=tid, name=original['name'], min_level=original['min_level'],
            max_level=original['max_level'], binding=binding, cooldown_ms=original['cooldown'],
            mode='native_firework_ash', timed_appearance=(buff, duration), blockers=blockers, notice=notice,
            script=script, grants=[])
        catalog['unsupported'].pop(str(tid), None)


def validate(deadlines):
    if type(deadlines) is not dict or any(
        type(buff) is not int or (buff not in BUFFS and buff not in (FRAGRANCE, ICE_WINGS_RECEIVED))
        or type(deadline) is not int or not 0 < deadline < 2**32
        for buff, deadline in deadlines.items()
    ):
        raise ValueError('Invalid timed appearance effect deadlines')
