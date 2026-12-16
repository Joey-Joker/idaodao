"""花朝月夕的野餐物件、临时栏和赏茶原资源。"""
from functools import lru_cache
import hashlib
import json
from pathlib import Path

from fashion_skill_protocol import build_skill_change

ROOT = 20182876
TABLE = 20182878
PLACEMENT_BUFF = 400701
TABLE_SEATS = {20182879: 400703, 20182880: 400704}
LEAVE = 20182881
INVITE = 20182884
PROPS = {20182877: 20186027, TABLE: 20186026, 20182885: 20186028,
         20182886: 20186029, 20182887: 20186030}
NAME = '花朝月夕'
POLICY = 'original picnic objects and tea table bound to the current blanket'
LEASE_MS = 300000
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/fashion_picnic_original_actions.json'


@lru_cache(maxsize=1)
def source():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '9595db4544a3110cb6dcae5914381c3fddd07c27a1625daca4b8c67f7c019543':
        raise ValueError('Original picnic resources changed')
    return json.loads(raw)


@lru_cache(maxsize=len(PROPS))
def material(spell):
    if spell == ROOT:
        from literal_skill_books import material as books

        row = books()['rows'][spell]
        graph = {key: row[key] for key in ('functions', 'selection', 'cdLength', 'behaviorID', 'costMP')}
        encoded = json.dumps(graph, sort_keys=True, separators=(',', ':')).encode()
        if hashlib.sha256(encoded).hexdigest() != 'b200bd761478bf3df65926f5d86281f8e6551b5bb8dc75f64a1ec5e91ada2132':
            raise ValueError('Original picnic blanket spell changed')
        npc = 20186025
        template = dict(source()['templates'][str(npc)], buffs=(400707, 400702))
    else:
        row, npc = source()['rows'][str(spell)], PROPS[spell]
        template = source()['templates'][str(npc)]
    return dict(root=row, name=NAME, parents=(npc,), children=(), lease_ms=LEASE_MS,
                templates={npc: template}, remove_birth_on_leave=True, policy=POLICY)


def panel(*, forget):
    persist = source()['buffs'][str(PLACEMENT_BUFF)]['functions']['PersistFunc']
    frame, = persist['frames']
    return [build_skill_change(int(operation['arguments'][0]['value']), forget=forget, source_type=1)
            for operation in frame['operations']]


def cooldown_binding(spell):
    # 五条独立原技能，原基础CD键为自身技能ID。
    row = source()['rows'][str(spell)]
    return dict(id=spell, cd_id=spell, native_cd_ms=int(row['cdLength']), groups=[{'duration_ms': row['gcd_ms']}])
