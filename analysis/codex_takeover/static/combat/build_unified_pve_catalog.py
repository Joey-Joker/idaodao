"""Build the unified cross-mode PvE Boss/Mob skill, timing, geometry, and super-armor catalog.

Merges:
- static/combat/all_dungeon_npc_skills.json (5,684 dungeon FullSkill rows, 65 maps / 235 bosses)
- static/combat/all_mode_skills_capture.json (1,985 newly captured Tianbofu/Shensi/Yulingong/AI FullSkill rows)
- static/combat/all_pve_behavior_timings.json (3,528 SkillBehavior animation & strike timings)
- All 605 FightAI XMLs on disk (static/dungeons/all_sources, heart_sword)
- Mode registries: Dungeons, Tianbofu, Shensi, Yulingong (+ Hunyuan), World Mobs, NPC XMLs

Outputs:
- static/combat/unified_pve_skill_catalog.json
"""
from pathlib import Path
import collections
import datetime
import hashlib
import json
import math
import re
import struct
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
sys.path.insert(0, str(CORE))

from native_dungeon_damage import _raw_node, _reach, DamageRejected
from world_mob_targeting import decode_geometry

SHAPE_NAMES = {
    0: 'self_or_point',
    1: 'single',
    2: 'circle',
    3: 'sector',
    4: 'rectangle',
    8: 'ring',
}

# Explicit alias normalization for Yulingong / Tianbofu bosses referencing dungeon bosses
NAME_ALIASES = {
    '孤魂断常': '孤魂 段常',
    '琴魔': '练清商',
    '久蚩长老': '久蚩',
    '大罗汉': '释楼云',
    '恶蛟岛主': '蛟王',
    '苗天王': '苗斩鬼',
    '武煞·黑蜈蚣': '武煞·黑蜈蚣',
    '文煞·丁裘': '文煞·丁裘',
    '丁裘': '文煞·丁裘',
    '谢晋': '奔雷锤 谢晋',
    '许季鹰': '快刀 许季鹰',
    '鹰眼老七': '鹰眼老七 殷七爷',
    '黑蜈蚣': '武煞·黑蜈蚣',
    '段常': '孤魂 段常',
}

BATI_TOKENS = ('BUFF_Gen_BossBaTi', 'BUFF_HB_ALL_BATI', 'BaTi', 'BATI', '2122')


def parse_ai_xml_skills(path):
    raw = path.read_bytes()
    txt = re.sub(rb'\s+\[[^\]]+\]="[^"]*"', b'', raw)
    try:
        tree = ET.fromstring(txt)
    except Exception:
        return []
    out = []
    for elem in tree.iter():
        if elem.get('iDelayMS') is not None and elem.get('iType') == '1':
            params = [p.get('v') for vp in elem.findall('vecParams') for p in vp if p.get('v')]
            if params and params[0].isdigit():
                out.append(int(params[0]))
    return list(dict.fromkeys(out))


def load_all_ai_xml_skills():
    ai_map = {}
    for folder in (CORE / 'static/dungeons/all_sources', CORE / 'static/dungeons/heart_sword', CORE / 'static/dungeons'):
        if not folder.is_dir():
            continue
        for xf in sorted(folder.glob('*.xml')):
            m = re.search(r'ai_(\d+)', xf.name)
            if not m:
                continue
            aid = int(m.group(1))
            skills = parse_ai_xml_skills(xf)
            if skills:
                cur = ai_map.setdefault(aid, [])
                for s in skills:
                    if s not in cur:
                        cur.append(s)
    return ai_map


def decode_skill_profile(row, beh_timings):
    """Build a compact, combat-ready tactical descriptor for one FullSkill row."""
    sid = row['id']
    beh_id = int(row.get('behaviorID') or 0)
    node = _raw_node(row)
    fields = node['fields'] if node else {}
    raw_hex = row['raw_hex']
    raw_bytes = bytes.fromhex(raw_hex)
    geom = decode_geometry(raw_hex)

    # Original windup at 0x5c when words[21] == 2
    orig_windup = 0
    if row['words'][21] == 2:
        ms = struct.unpack_from('<f', raw_bytes, 0x5c)[0]
        if math.isfinite(ms) and 0 < ms <= 15000:
            orig_windup = int(round(ms))

    # Behavior timing from client BehaviorManager
    binfo = beh_timings.get(str(beh_id), {}) if beh_id > 0 else {}
    anim_ms = int(binfo.get('max_anim_ms') or 0)
    strikes = [t for t in binfo.get('strike_times_ms', ()) if 0 < t <= 12000]
    first_strike_ms = strikes[0] if strikes else 0

    # Reach
    try:
        min_r, max_r = _reach(node, [dict(node=node)]) if node else (0.0, 400.0)
    except DamageRejected:
        sel = row.get('selection', {})
        min_r = float(max(0, sel.get('distanceMin') or 0))
        max_r = float(max(sel.get('distanceMax') or 0, sel.get('range') or 0, 400))
    if not math.isfinite(min_r) or min_r < 0:
        min_r = 0.0
    if not math.isfinite(max_r) or max_r <= min_r:
        max_r = max(min_r + 350.0, 400.0)

    # Damage fields
    dtype = int(fields.get('m_eLifeDamageType') or 0)
    flat = float(fields.get('m_nLifeDamageValue') or 0.0)
    factor = float(fields.get('m_fLifeDamageFactor') or 0.0)
    gongli = float(fields.get('m_fGongLiDamageFactor') or 0.0)
    if not math.isfinite(flat) or flat < 0:
        flat = 0.0
    if not math.isfinite(factor) or factor < 0:
        factor = 0.0
    if not math.isfinite(gongli) or gongli < 0:
        gongli = 0.0
    has_direct = dtype > 0 and (flat > 0 or factor > 0 or gongli > 0)

    cd_raw = float(row.get('cdLength') or 0.0)
    cd_ms = int(round(cd_raw)) if math.isfinite(cd_raw) and 0 <= cd_raw <= 300000 else 0

    model = int(geom['modelType'])
    rng_cm = float(geom['range']) if math.isfinite(geom['range']) and geom['range'] > 0 else 0.0
    width_cm = float(geom['width']) if math.isfinite(geom['width']) and geom['width'] > 0 else 0.0
    angle_deg = float(geom['angle']) if math.isfinite(geom['angle']) and geom['angle'] > 0 else 0.0
    dist_off = float(geom['distanceOffset']) if math.isfinite(geom['distanceOffset']) else 0.0
    height_cm = float(geom['height']) if math.isfinite(geom['height']) and geom['height'] > 0 else 0.0
    # True wipe/enrage punishment skill: 0 CD + huge factor or 80m+ full-arena punishment
    is_wipe = (cd_ms == 0 and factor >= 10.0) or (cd_ms == 0 and model == 2 and rng_cm >= 8000) or (flat >= 200000.0)

    # Classify tactical role
    if beh_id <= 0:
        role = 'utility'
    elif model == 0 and not has_direct and rng_cm < 300:
        # Self-cast buff/idle animation without damage or geometry — don't pollute basic attack pool
        role = 'utility'
    elif model == 8 and rng_cm >= 400:
        role = 'ring'
    elif model == 4 and rng_cm >= 450:
        role = 'directional'
    elif model == 3 and rng_cm >= 450 and 0 < angle_deg <= 220:
        role = 'directional'
    elif model == 2 and rng_cm >= 1500:
        role = 'ultimate'
    elif model == 2 and rng_cm >= 450:
        role = 'aoe_circle'
    elif (cd_ms >= 18000 and model != 1) or (anim_ms >= 3200 and rng_cm >= 600):
        role = 'ultimate'
    else:
        role = 'basic'

    # Readable telegraph window & counterplay hint
    if role == 'basic':
        telegraph_ms = 0
        eff_cd = max(1800, min(cd_ms or 2500, 6000))
        eff_factor = min(max(factor, 0.9), 1.4) if has_direct else 1.0
        dodge_rule = 'none'
        hint = ''
    elif role == 'directional':
        telegraph_ms = max(1200, min(orig_windup or first_strike_ms or 1400, 2000))
        eff_cd = max(7000, min(cd_ms or 10000, 22000))
        eff_factor = min(max(factor, 1.4), 2.2) if has_direct else 1.65
        dodge_rule = 'side_roll'
        shape_cn = '直线矩形' if model == 4 else '扇形横扫'
        meters = max(4, round(rng_cm / 100))
        hint = f'蓄力释放{shape_cn}重击（约{meters}米），请向两侧翻滚或绕背规避！'
    elif role == 'ring':
        telegraph_ms = max(1600, min(orig_windup or first_strike_ms or 1800, 2400))
        eff_cd = max(12000, min(cd_ms or 16000, 28000))
        eff_factor = min(max(factor, 1.8), 2.6) if has_direct else 2.0
        dodge_rule = 'inner_safe'
        inner_m = max(3, round((width_cm or 500) / 100))
        outer_m = max(inner_m + 4, round(rng_cm / 100))
        hint = f'蓄力释放环形冲击波（{inner_m}~{outer_m}米），请贴近内圈或迅速撤出外圈！'
    elif role == 'aoe_circle':
        telegraph_ms = max(1400, min(orig_windup or first_strike_ms or 1600, 2200))
        eff_cd = max(9000, min(cd_ms or 13000, 24000))
        eff_factor = min(max(factor, 1.5), 2.3) if has_direct else 1.8
        dodge_rule = 'outer_safe'
        meters = max(5, round(rng_cm / 100))
        hint = f'蓄力释放大范围爆发（半径约{meters}米），请及时撤出红圈或翻滚躲避！'
    elif role == 'ultimate':
        telegraph_ms = max(1800, min(orig_windup or first_strike_ms or 2200, 2800))
        eff_cd = max(16000, min(cd_ms or 22000, 35000))
        eff_factor = min(max(factor, 2.0), 3.0) if has_direct else 2.4
        dodge_rule = 'jump_or_roll' if rng_cm >= 2000 else 'outer_safe'
        if dodge_rule == 'jump_or_roll':
            hint = '正在蓄力全屏大招，请三段跳滞空、翻滚无敌帧或趁机破定打断！'
        else:
            meters = max(8, round((rng_cm or 1200) / 100))
            hint = f'正在蓄力强力绝技（约{meters}米），请远离范围、翻滚或破定压制！'
    else:
        telegraph_ms = 0
        eff_cd = cd_ms
        eff_factor = 0.0
        dodge_rule = 'none'
        hint = ''

    # Ensure max_range makes sense for engagement (don't require Boss to stand 80m away!)
    engage_min = min(min_r, 600.0) if role != 'basic' else 0.0
    engage_max = max(350.0, min(max_r, max(rng_cm, 2500.0)))
    if engage_max < engage_min + 200.0:
        engage_min = 0.0

    return {
        'skill_id': sid,
        'behavior_id': beh_id,
        'role': role,
        'anim_ms': anim_ms or max(1000, telegraph_ms + 400),
        'strike_ms': first_strike_ms,
        'orig_windup_ms': orig_windup,
        'telegraph_ms': telegraph_ms,
        'orig_cd_ms': cd_ms,
        'effective_cd_ms': eff_cd,
        'min_range': round(engage_min, 1),
        'max_range': round(engage_max, 1),
        'has_logic': str(row.get('logicFunction', '0x0')) != '0x0',
        'sub_skills': list(row.get('subSkills', {}).get('values', ())),
        'geometry': {
            'model_type': model,
            'shape': SHAPE_NAMES.get(model, f'type_{model}'),
            'method': int(geom['method']),
            'range': round(rng_cm, 1),
            'width': round(width_cm, 1),
            'angle': round(angle_deg, 1),
            'distance_offset': round(dist_off, 1),
            'height': round(height_cm, 1),
        },
        'damage': {
            'type': dtype or 1,
            'flat': round(flat, 1),
            'orig_factor': round(factor, 3),
            'gongli_factor': round(gongli, 3),
            'has_direct_damage': has_direct,
            'effective_factor': round(eff_factor, 3),
            'is_wipe_skill': is_wipe,
        },
        'dodge_rule': dodge_rule,
        'counterplay_hint': hint,
    }


def expand_visual_candidates(skill_ids, raw_rows, decoded_skills):
    """Given raw skill IDs from AI XML / NPC def, collect all visual castable skills (incl. direct subSkills)."""
    out = []
    seen = set()
    for sid in skill_ids:
        r = raw_rows.get(sid)
        if not r:
            continue
        if r['behaviorID'] > 0 and sid in decoded_skills and sid not in seen:
            seen.add(sid)
            out.append(decoded_skills[sid])
        else:
            for sub in r.get('subSkills', {}).get('values', ()):
                sr = raw_rows.get(sub)
                if sr and sr['behaviorID'] > 0 and sub in decoded_skills and sub not in seen:
                    seen.add(sub)
                    out.append(decoded_skills[sub])
    return out


def build_phased_kit(candidates, *, rank='boss', fallback_basic=62105):
    """Curate a balanced, readable, interactive 3-phase rotation from an enemy's real visual skills."""
    # Prefer non-wipe skills first; keep wipe skills only as clamped ultimates if no other ultimate exists
    basics = [s for s in candidates if s['role'] == 'basic' and not s['damage']['is_wipe_skill']]
    directionals = [s for s in candidates if s['role'] == 'directional' and not s['damage']['is_wipe_skill']]
    aoes = [s for s in candidates if s['role'] in ('aoe_circle', 'ring') and not s['damage']['is_wipe_skill']]
    ults = [s for s in candidates if s['role'] == 'ultimate' and not s['damage']['is_wipe_skill']]
    wipe_ults = [s for s in candidates if s['damage']['is_wipe_skill'] and s['behavior_id'] > 0]

    # Sort each bucket to prefer direct-damage, readable finite-range skills with distinct behavior_ids
    def score(s):
        rng_cm = s['geometry']['range']
        huge_blind = 1 if rng_cm >= 7500 else 0
        slow_basic = 1 if (s['role'] == 'basic' and s['anim_ms'] > 3200) else 0
        return (
            huge_blind,
            slow_basic,
            0 if s['damage']['has_direct_damage'] else 1,
            0 if not s['has_logic'] else 1,
            abs(s['anim_ms'] - 1800),
            s['skill_id'],
        )

    def pick_distinct(pool, limit):
        picked = []
        used_beh = set()
        for s in sorted(pool, key=score):
            if s['behavior_id'] in used_beh and len(pool) > limit:
                continue
            used_beh.add(s['behavior_id'])
            picked.append(s['skill_id'])
            if len(picked) >= limit:
                break
        if len(picked) < limit:
            for s in sorted(pool, key=score):
                if s['skill_id'] not in picked:
                    picked.append(s['skill_id'])
                    if len(picked) >= limit:
                        break
        return picked

    sel_basic = pick_distinct(basics, 2)
    sel_dir = pick_distinct(directionals, 2 if rank == 'boss' else 1)
    sel_aoe = pick_distinct(aoes, 2 if rank == 'boss' else 1)
    sel_ult = pick_distinct(ults, 2 if rank == 'boss' else 0)
    if not sel_ult and rank == 'boss' and wipe_ults:
        sel_ult = pick_distinct(wipe_ults, 1)

    # Ensure at least 1 basic attack
    if not sel_basic:
        if sel_dir:
            sel_basic = [sel_dir[0]]
        elif sel_aoe:
            sel_basic = [sel_aoe[0]]
        elif sel_ult:
            sel_basic = [sel_ult[0]]
        else:
            sel_basic = [fallback_basic]

    if rank == 'normal':
        p1 = sel_basic[:1]
        return {'p1': p1, 'p2': p1, 'p3': p1, 'all_selected': p1}

    if rank == 'elite':
        p1 = list(dict.fromkeys(sel_basic[:1] + sel_dir[:1]))
        p2 = list(dict.fromkeys(sel_basic[:1] + sel_dir[:1] + sel_aoe[:1]))
        all_sel = list(dict.fromkeys(p1 + p2))
        return {'p1': p1, 'p2': p2, 'p3': p2, 'all_selected': all_sel}

    # Boss: clean 3-phase escalation!
    # P1 (100%~70%): basic(s) + 1 directional/aoe probe
    p1 = list(dict.fromkeys(sel_basic[:2] + (sel_dir[:1] or sel_aoe[:1])))
    # P2 (70%~35%): unlocks more directional + AoE/ring + first signature ultimate
    p2 = list(dict.fromkeys(sel_basic[:2] + sel_dir[:2] + sel_aoe[:1] + sel_ult[:1]))
    # P3 (<35%): full kit including all selected AoE/ring + ultimates
    p3 = list(dict.fromkeys(sel_basic[:2] + sel_dir[:2] + sel_aoe[:2] + sel_ult[:2]))
    all_sel = list(dict.fromkeys(p1 + p2 + p3))
    return {'p1': p1, 'p2': p2, 'p3': p3, 'all_selected': all_sel}


def has_born_bati(attrs):
    be = str(attrs.get('BornEvent') or '')
    if any(tok in be for tok in BATI_TOKENS):
        return True
    return attrs.get('enumNpcType') == 'ET_BOSS'


def normalize_boss_name(name):
    n = re.sub(r'^狂[·\s]*', '', name.strip())
    n = re.sub(r'[·\s]*(炼心|忠魂)$', '', n).strip()
    return NAME_ALIASES.get(n, n)


def main():
    dung_raw = json.loads((HERE / 'all_dungeon_npc_skills.json').read_bytes())
    cap_raw = json.loads((HERE / 'all_mode_skills_capture.json').read_bytes())
    beh_timings = json.loads((HERE / 'all_pve_behavior_timings.json').read_bytes())['timings']
    aoc = json.loads((CORE / 'static/dungeons/all_offline_content.json').read_bytes())
    tb = json.loads((CORE / 'static/tianbofu/runtime.json').read_bytes())
    ss = json.loads((CORE / 'static/shensi/runtime.json').read_bytes())
    yl = json.loads((CORE / 'static/yulingong/runtime.json').read_bytes())
    wm = json.loads((CORE / 'static/world_mobs/catalog.json').read_bytes())
    npc_xml = json.loads((CORE / 'static/npc/npc_xml_definitions.json').read_bytes())
    npc_by_id = {str(r['attributes']['dwNpcID']): r['attributes'] for r in npc_xml['rows'] if r.get('attributes', {}).get('dwNpcID')}

    # Merge all raw FullSkill rows (7,642 unique)
    raw_rows = {r['id']: r for r in dung_raw['resources']['rows']}
    for r in cap_raw['rows']:
        raw_rows[r['id']] = r

    # Decode all skills
    decoded = {sid: decode_skill_profile(r, beh_timings) for sid, r in raw_rows.items()}
    ai_xml_skills = load_all_ai_xml_skills()

    # Check which dungeon maps/bosses already have dedicated mechanics in native_dungeon_mechanics.py
    mech_src = (CORE / 'native_dungeon_mechanics.py').read_text(encoding='utf-8', errors='ignore')

    # 1. DUNGEONS (65 maps, 235 bosses)
    dungeon_entries = {}
    dungeon_by_name = {}
    dung_stats = collections.Counter()
    for rec in dung_raw['recommendations']:
        mid = rec['map_id']
        bid = rec['boss_id']
        key = f'{mid}:{bid}'
        boss_meta = next((b for b in aoc['maps'].get(str(mid), {}).get('bosses', []) if b['boss_id'] == bid), {})
        attrs = boss_meta.get('original_definition', {}).get('attributes', {})
        orig_lits = list(dict.fromkeys(rec['original_skill_literals']))
        cands = expand_visual_candidates(orig_lits, raw_rows, decoded)
        kit = build_phased_kit(cands, rank='boss')
        entry = {
            'map_id': mid,
            'map_name': aoc['maps'].get(str(mid), {}).get('name', ''),
            'boss_id': bid,
            'template_id': rec['template_id'],
            'name': rec['name'],
            'rank': 'boss',
            'born_bati': has_born_bati(attrs),
            'max_dingli': int(attrs.get('nMAX_DINGLI') or 0),
            'original_ai_id': rec['original_ai_id'],
            'source': 'exact_ai_xml',
            'visual_pool_count': len(cands),
            'kit': kit,
        }
        dungeon_entries[key] = entry
        dung_stats['total'] += 1
        dung_stats['total_kit_skills'] += len(kit['all_selected'])
        # Register name lookup for Tianbofu & Yulingong reuse (prefer richest visual pool)
        for alias_key in (rec['name'].strip(), normalize_boss_name(rec['name']), rec['name'].strip().split()[-1]):
            prev = dungeon_by_name.get(alias_key)
            if prev is None or entry['visual_pool_count'] > prev['visual_pool_count']:
                dungeon_by_name[alias_key] = entry

    # Build real Tianbofu boss fallback blocks (exclude 3300100..3300110 player-career mirror blocks such as 3300105 Shenwei Yunlong Wuxian!)
    tbf_blocks = []
    tbf_by_100 = collections.defaultdict(list)
    for sid in sorted(raw_rows):
        if 330011100 <= sid <= 330012199 and decoded[sid]['behavior_id'] > 0:
            tbf_by_100[sid // 100].append(decoded[sid])
    for blk_id, items in sorted(tbf_by_100.items()):
        if len(items) >= 4:
            tbf_blocks.append((blk_id, items))

    # Build real Shensi 2642xxxx / 97xxx archetype pools
    shensi_visual = [decoded[sid] for sid in sorted(raw_rows) if (26420000 <= sid <= 26429999 or 97000 <= sid <= 97999) and decoded[sid]['behavior_id'] > 0]
    shensi_elite_kit = build_phased_kit(shensi_visual[:24], rank='elite', fallback_basic=26420001)
    shensi_normal_kit = build_phased_kit([s for s in shensi_visual if s['role'] == 'basic'][:8], rank='normal', fallback_basic=26420001)

    # 2. TIANBOFU (95 将领层 + 500 精英层)
    all_tbf_visual = [s for items in tbf_by_100.values() for s in items]
    tbf_elite_cands = (
        [decoded[330011022]]
        + [s for s in all_tbf_visual if s['role'] == 'directional' and s['damage']['has_direct_damage'] and s['geometry']['range'] <= 1200][:2]
        + [s for s in all_tbf_visual if s['role'] == 'aoe_circle' and s['damage']['has_direct_damage'] and s['geometry']['range'] <= 900][:2]
    )
    tianbofu_entries = {
        'elite_default': {
            'rank': 'elite',
            'born_bati': False,
            'dingli_bati': True,
            'source': 'exact_npc_plus_tianbofu_block',
            'kit': build_phased_kit(tbf_elite_cands, rank='elite', fallback_basic=330011022),
        },
        'bosses': {},
    }
    tbf_stats = collections.Counter()
    unmatched_tbf_idx = 0
    for tid_s, d in sorted(tb['definitions'].items()):
        if not tid_s.startswith('268'):
            continue
        attrs = d['attributes']
        name = attrs.get('szName', '').strip()
        aid = int(attrs['dwFightingAI']) if attrs.get('dwFightingAI') else 0
        norm = normalize_boss_name(name)
        if aid in ai_xml_skills and ai_xml_skills[aid]:
            cands = expand_visual_candidates(ai_xml_skills[aid], raw_rows, decoded)
            source = 'exact_ai_xml'
            kit = build_phased_kit(cands, rank='boss', fallback_basic=330011022)
        elif norm in dungeon_by_name:
            ref = dungeon_by_name[norm]
            cands = [decoded[s] for s in ref['kit']['all_selected'] if s in decoded]
            source = f'matched_dungeon:{ref["name"]}'
            kit = ref['kit']
        else:
            blk_id, blk_items = tbf_blocks[unmatched_tbf_idx % len(tbf_blocks)]
            unmatched_tbf_idx += 1
            cands = blk_items
            source = f'tianbofu_skill_block:{blk_id}'
            kit = build_phased_kit(cands, rank='boss', fallback_basic=330011022)
        tbf_stats[source.split(':')[0]] += 1
        tianbofu_entries['bosses'][tid_s] = {
            'template_id': int(tid_s),
            'name': name,
            'rank': 'boss',
            'born_bati': has_born_bati(attrs),
            'max_dingli': int(attrs.get('nMAX_DINGLI') or 0),
            'original_ai_id': aid,
            'source': source,
            'kit': kit,
        }
        if source == 'exact_ai_xml':
            for alias_key in (name, norm):
                if alias_key and alias_key not in dungeon_by_name:
                    dungeon_by_name[alias_key] = {'name': name, 'kit': kit, 'visual_pool_count': len(cands)}

    # 3. SHENSI (180 levels / 1,277 definitions)
    shensi_entries = {}
    ss_stats = collections.Counter()
    for tid_s, d in sorted(ss['definitions'].items()):
        attrs = d['attributes']
        et = attrs.get('enumNpcType', 'ET_NORMAL')
        rank = 'boss' if et == 'ET_BOSS' else 'elite' if et == 'ET_ELITE' else 'normal'
        aid = int(attrs['dwFightingAI']) if attrs.get('dwFightingAI') else 0
        name = attrs.get('szName', '').strip()
        norm = normalize_boss_name(name)
        explicit_sk = list(d.get('skills', ()))
        if aid in ai_xml_skills and ai_xml_skills[aid]:
            combined = list(dict.fromkeys(explicit_sk + ai_xml_skills[aid]))
            cands = expand_visual_candidates(combined, raw_rows, decoded)
            source = 'exact_ai_xml'
            kit = build_phased_kit(cands, rank=rank, fallback_basic=26420001)
        elif explicit_sk:
            cands = expand_visual_candidates(explicit_sk, raw_rows, decoded)
            source = 'exact_npc_skills'
            kit = build_phased_kit(cands, rank=rank, fallback_basic=26420001)
        elif rank == 'boss' and norm in dungeon_by_name:
            ref = dungeon_by_name[norm]
            source = f'matched_dungeon:{ref["name"]}'
            kit = ref['kit']
        else:
            source = 'shensi_archetype'
            kit = shensi_elite_kit if rank in ('boss', 'elite') else shensi_normal_kit
        ss_stats[source.split(':')[0]] += 1
        shensi_entries[tid_s] = {
            'template_id': int(tid_s),
            'name': name,
            'rank': rank,
            'born_bati': has_born_bati(attrs),
            'dingli_bati': rank == 'elite',
            'max_dingli': int(attrs.get('nMAX_DINGLI') or 0),
            'original_ai_id': aid,
            'source': source,
            'kit': kit,
        }

    # 4. YULINGONG & HUNYUAN (231 unique templates)
    yl_tids = set(['2694222', '2698004'])
    def walk_tids(obj):
        if isinstance(obj, dict):
            for k in ('template_id', 'dwNpcID', 'npc_id'):
                if k in obj and str(obj[k]).isdigit():
                    yl_tids.add(str(obj[k]))
            for v in obj.values():
                walk_tids(v)
        elif isinstance(obj, list):
            for x in obj:
                walk_tids(x)
    walk_tids(yl['maps'])

    yulingong_entries = {}
    yl_stats = collections.Counter()
    yl_block_idx = 0
    for tid_s in sorted(yl_tids):
        attrs = npc_by_id.get(tid_s, {})
        et = attrs.get('enumNpcType', 'ET_NORMAL')
        rank = 'boss' if et == 'ET_BOSS' else 'elite' if et == 'ET_ELITE' else 'normal'
        name = attrs.get('szName', tid_s).strip()
        norm = normalize_boss_name(name)
        if norm in dungeon_by_name:
            ref = dungeon_by_name[norm]
            source = f'matched_dungeon:{ref["name"]}'
            kit = ref['kit'] if rank == 'boss' else build_phased_kit([decoded[s] for s in ref['kit']['all_selected'] if s in decoded], rank=rank)
        elif rank == 'boss':
            blk_id, blk_items = tbf_blocks[yl_block_idx % len(tbf_blocks)]
            yl_block_idx += 1
            source = f'pve_boss_block:{blk_id}'
            kit = build_phased_kit(blk_items, rank='boss', fallback_basic=330011022)
        elif rank == 'elite':
            source = 'pve_elite_archetype'
            kit = tianbofu_entries['elite_default']['kit']
        else:
            source = 'pve_normal_archetype'
            kit = shensi_normal_kit
        yl_stats[source.split(':')[0]] += 1
        yulingong_entries[tid_s] = {
            'template_id': int(tid_s),
            'name': name,
            'rank': rank,
            'born_bati': has_born_bati(attrs) or rank == 'boss',
            'dingli_bati': rank == 'elite',
            'max_dingli': int(attrs.get('nMAX_DINGLI') or 0),
            'source': source,
            'kit': kit,
        }

    # 5. WORLD MOBS (81 unique templates across 51 maps)
    world_mob_entries = {}
    wm_stats = collections.Counter()
    for mid, mdata in wm['maps'].items():
        for tid_s, td in mdata.get('definitions', {}).items():
            attrs = td.get('attributes', {})
            dw = str(attrs.get('dwNpcID', tid_s))
            if dw in world_mob_entries:
                continue
            et = attrs.get('enumNpcType', 'ET_NORMAL')
            rank = 'boss' if et == 'ET_BOSS' else 'elite' if et == 'ET_ELITE' else 'normal'
            kit = tianbofu_entries['elite_default']['kit'] if rank in ('boss', 'elite') else shensi_normal_kit
            wm_stats[rank] += 1
            world_mob_entries[dw] = {
                'template_id': int(dw),
                'name': attrs.get('szName', dw).strip(),
                'rank': rank,
                'born_bati': rank == 'boss',
                'dingli_bati': rank == 'elite',
                'max_dingli': int(attrs.get('nMAX_DINGLI') or 0),
                'source': f'world_{rank}_archetype',
                'kit': kit,
            }

    # Collect ONLY the skills actually referenced across all modes (plus 62105 / 330011022 / 26420001)
    used_skill_ids = {62105, 330011022, 26420001}
    def collect_used(kit):
        used_skill_ids.update(kit.get('all_selected', ()))
    for e in dungeon_entries.values(): collect_used(e['kit'])
    collect_used(tianbofu_entries['elite_default']['kit'])
    for e in tianbofu_entries['bosses'].values(): collect_used(e['kit'])
    for e in shensi_entries.values(): collect_used(e['kit'])
    for e in yulingong_entries.values(): collect_used(e['kit'])
    for e in world_mob_entries.values(): collect_used(e['kit'])

    active_skills = {str(sid): decoded[sid] for sid in sorted(used_skill_ids) if sid in decoded}
    role_counts = collections.Counter(s['role'] for s in active_skills.values())

    catalog = {
        'schema': 'unified-pve-skill-catalog-v1',
        'version': 1,
        'built_at': datetime.datetime.now().isoformat(timespec='seconds'),
        'super_armor_buff_id': 2122,
        'super_armor_behavior_id': 99103,
        'summary': {
            'total_merged_raw_skills': len(raw_rows),
            'active_catalog_skills': len(active_skills),
            'skill_roles': dict(role_counts),
            'dungeons': {'bosses': dung_stats['total'], 'avg_kit_skills': round(dung_stats['total_kit_skills'] / max(1, dung_stats['total']), 2)},
            'tianbofu_bosses': dict(tbf_stats),
            'shensi': dict(ss_stats),
            'yulingong': dict(yl_stats),
            'world_mobs': dict(wm_stats),
        },
        'skills': active_skills,
        'modes': {
            'dungeons': dungeon_entries,
            'tianbofu': tianbofu_entries,
            'shensi': shensi_entries,
            'yulingong': yulingong_entries,
            'world_mobs': world_mob_entries,
        },
    }

    dest = HERE / 'unified_pve_skill_catalog.json'
    dest.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({
        'path': str(dest),
        'size_kb': round(dest.stat().st_size / 1024, 1),
        'summary': catalog['summary'],
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
