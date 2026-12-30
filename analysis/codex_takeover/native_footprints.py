"""Original mall footprint items and their native actor status."""

from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re


BUFFS = {2490747: 400496, 20162011: 300024, 20162026: 300048}
DURATION = 259200
WEEK_BUFFS = {
    2460096: 400698, 2460121: 400771, 2460127: 400801, 2460143: 400870,
    2490662: 400429, 2490748: 400496, 2490826: 400657, 20162012: 300024,
    20162027: 300048, 20171012: 400117, 20200896: 400989, 20200952: 401284,
}
WEEK_DURATION = 604800
SUPPORTED_BUFFS = frozenset((*BUFFS.values(), *WEEK_BUFFS.values(), 401324))
BLOCKED = '已有步步效果，不能重复使用。'
ORIGINAL = Path(__file__).resolve().parent / 'static/gifts/item_gift_rows.json'
SHORT_BLOCKERS = frozenset((300024, 300048, 400117, 400429, 400496, 400657, 400698, 400771, 400801, 400870))
ALL_BLOCKERS = SHORT_BLOCKERS | {400989, 401284, 401324}
SHORT_CONDITION_ITEMS = {2490747, 2490662, 2490748, 2490826}
EXTRA_SOURCE = ORIGINAL.with_name('nonmall_footprint_items_v2_20261205.json')
EXTRA_SOURCE_SHA256 = 'e16296456b85ce7d0bb134130bb028f6e0a3f15f622eb7aa372981e83b23af57'


@cache
def extra_resources():
    raw = EXTRA_SOURCE.read_bytes()
    if sha256(raw).hexdigest() != EXTRA_SOURCE_SHA256:
        raise ValueError('Original nonmall footprint resources changed')
    return json.loads(raw)


def apply_gift_rules(catalog):
    rows = json.loads(ORIGINAL.read_bytes())['items']
    for item, buff in {**BUFFS, **WEEK_BUFFS}.items():
        key = str(item)
        original = rows[key]
        duration = DURATION if item in BUFFS else WEEK_DURATION
        script = f'ActorAddBuff({buff},{duration})'
        blockers = frozenset(map(int, re.findall(r'CheckBuffLayerNum\((\d+),1\)', original['condition'])))
        if (original['other_effect'] != script or original['other_batch_effect']
                or original['extra_type'] or original['sex'] != [1, 2, 3]
                or original['careers'] != [-1]
                or (original['batch_max'], original['use_num'], original['cooldown']) != (1, 1, 2000)
                or blockers != (SHORT_BLOCKERS if item in SHORT_CONDITION_ITEMS else ALL_BLOCKERS)):
            raise ValueError(f'Unexpected original footprint item {item}')
        catalog['items'][key] = dict(id=item, name=original['name'],
            min_level=original['min_level'], max_level=original['max_level'],
            binding=0, cooldown_ms=original['cooldown'], mode='native_footprint',
            footprint=buff, footprint_duration=duration, footprint_blockers=sorted(blockers), script=script, grants=[])
        catalog['unsupported'].pop(key, None)
    policies = json.loads((ORIGINAL.parent.parent / 'mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key, saved in extra_resources()['sources'].items():
        original, policy = rows[key], policies[key]
        if original != saved['row'] or policy != saved['policy']:
            raise ValueError('Original nonmall footprint source changed: ' + key)
        buff, seconds = map(int, re.fullmatch(r'ActorAddBuff\((\d+),(\d+)\)', original['other_effect']).groups())
        long_lease = key == '1801671' and seconds == 5184000
        if buff not in SUPPORTED_BUFFS or not (0 < seconds * 1000 < 2**32 or long_lease):
            raise ValueError('Original nonmall footprint lifetime not representable: ' + key)
        for reference in saved['accepted_condition_examples']:
            if rows[reference]['condition'] != original['condition']:
                raise ValueError('Original footprint condition reference changed: ' + key)
        conditions = saved['condition_branches']
        rule = dict(id=int(key), name=original['name'], min_level=original['min_level'], max_level=original['max_level'],
                    binding=policy['binding'], cooldown_ms=original['cooldown'], mode='native_footprint', footprint=buff,
                    footprint_duration=seconds, footprint_blockers=sorted({p[0] for p in conditions}),
                    script=original['other_effect'], grants=[])
        if len({p[1] for p in conditions}) > 1:
            rule['footprint_notice_by_buff'] = conditions
        if rule != saved['expected_rule']:
            raise ValueError('Original nonmall footprint projection changed: ' + key)
        catalog['items'][key] = rule
        catalog['unsupported'].pop(key, None)


def validate(owned):
    if type(owned) is not dict or any(
        type(buff) is not int or buff not in SUPPORTED_BUFFS
        or type(deadline) is not int or not 0 < deadline < 2**63
        for buff, deadline in owned.items()
    ):
        raise ValueError('Invalid footprint status')


def from_legacy(owned):
    if (type(owned) is not dict or set(owned) != {'buff', 'deadline'}
            or type(owned['buff']) is not int or owned['buff'] not in BUFFS.values()):
        raise ValueError('Invalid legacy footprint status')
    result = {owned['buff']: owned['deadline']}
    validate(result)
    return result

