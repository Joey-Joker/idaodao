"""动愈守中·破军的原状态、请求和道法天地三式来源。"""
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
import struct

from native_buff_protocol import build_buff_remove, build_buff_update
from skill_protocol import decode_cast_request
from skill_support import build_cast_failure

DAFA = 18101001
SHOUZHONG = 18109501
DECO = 18109701
ROOT = 18101601
LEAVES = (18101701, 18101801, 18101901)
BUFF = 181539
LAYERS = 10
DURATION_MS = 30000
MARKER = '_shouzhong_sword_source'
SHAPE = 'original_shouzhong_sword_rectangle'
SOURCE = 'static/skill_semantics/zhenwu_shouzhong_sword_source_20261121.json'
SOURCE_SHA = '5c644ad6b6861b3960a9b047945a2903aac8bbe0f951fa08f7b16f1c3e2115e6'


@lru_cache(maxsize=1)
def _rows():
    raw = (Path(__file__).resolve().parent / SOURCE).read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('道法天地·破军原技能来源已变化')
    records = json.loads(raw)['logical_rows']
    rows = {}
    for ordinal, skill in enumerate((ROOT, *LEAVES)):
        record = records[str(skill)]
        f = record['fields']
        if (f['m_nSkillID'], f['m_nCastGroupID'], f['m_nCastGroupSN']) != (skill, ROOT, ordinal):
            raise ValueError('道法天地·破军原连击编号已变化')
        words = [0] * 32
        words[0], words[2], words[10], words[21] = skill, f['m_nLevelGroup'], f['m_nLevel'], f['m_eCastType']
        words[11:15] = [f['m_nCategory'+str(n)] for n in range(1, 5)]
        words[23] = struct.unpack('<I', struct.pack('<f', f['m_fCastLength']))[0]
        words[24:29] = struct.unpack('<5I', struct.pack('<iifff', f['m_eLifeDamageType'],
            f['m_nLifeDamageValue'], f['m_fLifeDamageFactor'], f['m_fLifeDamageParam'], f['m_fGongLiDamageFactor']))
        words[30] = f['m_eGroupType']
        functions = {name: dict(null=value is None, frames=[] if value is None else value['frames'])
                     for name, value in f.items() if name.endswith('Func')}
        selection = dict(cooperatorType=f['m_eCooperatorType'], refPoint=f['m_eSelectRefPoint'],
            method=f['m_eSelectMethod'], connectivity=f['m_eSelectConnectivity'], modelType=f['m_eSelectModelType'],
            identity=f['m_eSelectIdentity'], range=f['m_fSelectRange'], distanceMin=f['m_nNeedsDistanceMin'],
            distanceMax=f['m_nNeedsDistanceMax'])
        bounds = dict(height=f['m_nSelectHeight'], width=f['m_fSelectWide'], direction=f['m_eSkillDirection'],
            distanceOffset=f['m_fSelectDistanceOffset'])
        # The quoted 3-D distance encloses the original rectangle and height.
        selection.update(heightMax=bounds['height'],
                         distanceMax=math.hypot(selection['range'], bounds['width']/2, bounds['height']))
        rows[skill] = dict(id=skill, group_at8=words[2], byte_at28=words[10], words=words, selection=selection,
            costMP=f['m_nCostMP'], cdLength=f['m_fCDLength'], behaviorID=f['m_nBehaviorID'], functions=functions,
            subSkills=dict(values=f['m_kSubSkillsArray']), additional_categories=f['m_nCategoryArray'],
            gcdGroups=dict(values=f['m_nGCDGroupIDArray']), gcdLengths=dict(values=f['m_fGCDLengthArray']),
            gcdFactors=dict(values=f['m_fGCDFactorArray']),
            **{MARKER:dict(fields=bounds, sha256=record['sha256'])})
    return rows


def entry_rows(profile):
    if profile['id'] == 0 and profile.get('_description_semantics_enabled') is True and DAFA in profile['skills']:
        return deepcopy(_rows())
    return {}


def active(entry, state, scope, now):
    if entry.profile['id'] != 0 or DECO not in entry.profile.get('_knack_deco_groups', ()):
        return None
    row = (state or {}).get('buffs', {}).get(str(entry.actor), {}).get(str(BUFF))
    if (row and row['until'] > now and row['layers'] > 0
        and (row['source'], row.get('career_effect_source'), row.get('career_effect_scope'))
            == (entry.actor, SHOUZHONG, scope)):
        return row
    return None


def grant(entry, state, context, packets):
    if DECO not in entry.profile.get('_knack_deco_groups', ()) or DAFA not in entry.profile['skills']:
        return
    from native_knack_effects import expand_groups
    if not set(expand_groups([DECO])) <= set(entry.profile['deco_ids']):
        raise ValueError('动愈守中·破军未实际选中')
    entry.add_buff(state, entry.actor, BUFF, DURATION_MS, packets, layers=LAYERS, at=context['now'])
    state['buffs'][str(entry.actor)][str(BUFF)].update(career_effect_source=SHOUZHONG,
        career_effect_scope=context['scope'])
    state['combos'].pop(str(ROOT), None)


def configure(entry, clone, root, context):
    if root != DAFA or not active(entry, entry.state, context['scope'], entry.clock()):
        return False
    meta = clone.data['entries'][root]
    meta.update(basic_attack=False, stages=list(LEAVES), input_groups=[[skill] for skill in LEAVES],
                combo_slot=ROOT, original_variant_root=ROOT)
    return True


def finish(entry, clone, plan, context):
    stage, = plan['stages']
    if stage['skill'] not in LEAVES:
        raise ValueError('道法天地·破军每次施放须签发一个原连击阶段')
    row = active(entry, plan['state'], context['scope'], entry.clock())
    if row is None:
        raise ValueError('道法天地·破军增益已失效')
    clone.check(stage['row'], plan['state'], context)
    # This original NeedsStatus gate was checked before deducting the paid use.
    # Its authorized stage must still settle when that use consumed the last layer.
    stage['row']['functions']['NeedsStatusFunc'] = dict(null=True, frames=[])
    remaining = max(1, math.ceil((row['until']-entry.clock())*1000))
    row['layers'] -= 1
    if row['layers']:
        packet = build_buff_update(entry.actor, BUFF, row['serial'], remaining, layers=row['layers'])
    else:
        del plan['state']['buffs'][str(entry.actor)][str(BUFF)]
        plan['state']['combos'].pop(str(ROOT), None)
        packet = build_buff_remove(entry.actor, BUFF, row['serial'])
    plan['packets'].append(packet)
    plan['ack_spell'] = ROOT


def dispatch(coordinator, mid, raw, normal):
    if mid != 0x172 or len(raw) < 36 or int.from_bytes(raw[32:36], 'big') != ROOT:
        return normal(mid, raw)
    request = decode_cast_request(raw)
    flow = request['request_flow']
    entry = coordinator.active[0].entry_skills if coordinator.active else None
    if (entry is None or coordinator.profile is not entry.profile or not coordinator.scene_ready
        or int.from_bytes(raw[16:24], 'big') != entry.actor or not entry.handles(DAFA)
        or entry.scope is None or entry.scope[:3] != (entry.actor, coordinator.npcs.map_id, coordinator.npcs.scene)):
        return [build_cast_failure(ROOT, flow)]
    if (DAFA, flow) in entry.seen:
        return []
    if not active(entry, entry.state, entry.scope, entry.clock()):
        return [build_cast_failure(ROOT, flow)]
    # 原请求方向、作用目标与流水不变，内部沿已学习的道法天地持有付款。
    packets = normal(mid, raw[:32] + DAFA.to_bytes(4, 'big') + raw[36:])
    return [packet[:12] + ROOT.to_bytes(4, 'big') + packet[16:]
            if len(packet) == 22 and struct.unpack_from('>I', packet, 4)[0] == 0x17d
            and struct.unpack_from('>IH', packet, 12) == (DAFA, flow) else packet for packet in packets or ()]


def geometry(row):
    original = _rows()[row['id']]
    source = row[MARKER]
    if source != original[MARKER]:
        raise ValueError('道法天地·破军原选取来源已变化')
    result = dict(original['selection'], **source['fields'])
    result.update(shape=SHAPE, scalar_max=math.hypot(result['range'], result['width']/2, result['height']),
                  complete_raw=False, source_kind='serialized_original_skill_logical',
                  source_raw_sha256=source['sha256'], policy_notes=())
    return result
