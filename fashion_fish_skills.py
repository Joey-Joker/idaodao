"""鱼乐的原召唤、角色状态及泡泡鱼交互动作。"""
import copy
import hashlib
import json
import math
from functools import lru_cache

from cooldown_protocol import CooldownRow, build_cooldown_instance
from skill_protocol import build_cast_visual_probe, decode_cast_request


ROOT = 20182601
NPC = 20161011
BUFF = 400401
LEASE_MS = 299700
OWNER_LEASE_MS = 300000
NAME = '鱼乐'
POLICY = 'original owned bubble fish, EventTag, variant actions and GCD52'
GCD = 52
ACTION_CD = 30000
LOCK = 400256
VARIANTS = ((400402, 158, (20182603, 20182604)),
            (400403, 107, (20182609, 20182610)),
            (400404, 97, (20182612, 20182613)))
# 原NeedNotLearn=1使六项可由400402..4的DynamicSkill解析，无需发布学习包。
ACTIONS = {skill: (buff, distance, 20182606 + index)
           for buff, distance, skills in VARIANTS for index, skill in enumerate(skills)}


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books

    root = books()['rows'][ROOT]
    graph = json.dumps({key: root[key] for key in ('functions', 'selection', 'cdLength', 'behaviorID', 'costMP')},
                       sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(graph).hexdigest() != '4aae2973f3c007ca015c936db0a1971d0205fd3c8b5702a26acb86b86249acc4':
        raise ValueError('Original bubble fish spell changed')
    template = dict(name='泡泡鱼', level=90, hp=(1000, 1000), camp=14, nature=3, buffs=(BUFF,))
    return dict(root=root, name=NAME, parents=(NPC,), children=(), lease_ms=LEASE_MS,
                templates={NPC: template}, remove_birth_on_leave=True, policy=POLICY)


def cooldown_packets(cooldowns, owner, now):
    rows = []
    # 原1B06900先以技能ID登记，完整Retail未发现任何父技能的SubSkills覆盖这六项。
    for kind, key in [(0, GCD), *((1, spell) for spell in ACTIONS)]:
        left = math.ceil((cooldowns.get((owner, key), 0) - now) * 1000)
        if left > 0:
            rows.append(CooldownRow(kind, key, min(left, ACTION_CD), ACTION_CD))
    return [build_cooldown_instance(rows)] if rows else []


def cast_action(manager, packet, scope, spell, flow):
    from literal_skill_books import before_cast
    from native_fashion_summons import add_owned_buff, prepare_cast_state

    c = manager.c
    owner = scope[0]
    buff, distance, npc_spell = ACTIONS[spell]
    group = manager.groups.get(ROOT)
    if group is None or group['scope'] != scope or manager.clock() >= group['until']:
        raise ValueError('泡泡鱼已消失')
    store, entry = c.active[2].store, c.active[0].entry_skills
    fish = group['fish']
    if (ROOT not in c.profile.get('_literal_book_skills', ()) or fish['buff'] != buff
            or fish['entry'] is not entry or fish['store'] is not store or fish['sender'] is not manager.terrain.sender
            or store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None):
        raise ValueError('当前不能与泡泡鱼互动')
    state = entry.fresh_state(scope)
    owned = state['buffs'].get(str(owner), {}).get(str(buff))
    if not owned or owned['serial'] != fish['serial'] or entry.clock() >= owned['until']:
        raise ValueError('鱼乐状态已消失')
    if manager.clock() < manager.cooldowns.get((owner, GCD), 0):
        raise ValueError('鱼乐动作尚在冷却')
    req = decode_cast_request(packet)
    direction = req['caster_direction']
    target = group['actors'][0]
    selected = req['selected_target_id']
    explicit = int(req['target_raw'], 16) if req['target_type'] in (1, 5) else 0
    if (not math.isfinite(direction) or (selected or explicit) != target
            or (explicit and explicit != target) or req['target_type'] in (2, 4, 7)):
        raise ValueError('请选择本次召出的泡泡鱼')
    sample = manager.terrain.player_sample(scope[2], owner, scope[1])
    battle = sample.get('native_status', {}).get('battle', {}) if sample else {}
    if battle.get('known') is not True or battle['value']:
        raise ValueError('当前状态无法使用鱼乐动作')
    if (sample['position'][3] != fish['layer']
            or math.dist(sample['physical_position'], fish['position']) > distance):
        raise ValueError('请靠近泡泡鱼')

    row = dict(id=spell, group_at8=spell, fixed_categories=(0, 0, 0, 0))
    context = dict(scope=scope, powers=store.state.powers, battle=battle['value'], literal_book_root=ROOT)
    before_cast(entry, row, state, context)
    state, serial, status = prepare_cast_state(entry, row, scope, sample, store)
    serial = add_owned_buff(entry, state, serial, status, spell, LOCK, 5000, anchor=ROOT)
    player = build_cast_visual_probe(spell, owner, flow, routine=0x101, caster_direction=direction,target=target)
    npc = build_cast_visual_probe(npc_spell, target, flow, routine=0x101)
    cd = build_cooldown_instance([CooldownRow(1, spell, ACTION_CD, ACTION_CD),
                                  CooldownRow(0, GCD, ACTION_CD, ACTION_CD)])
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, serial
    until = manager.clock() + ACTION_CD / 1000
    manager.cooldowns[(owner, GCD)] = manager.cooldowns[(owner, spell)] = until
    manager.emit('fashion_bubble_fish_action', spell=spell, flow=flow, owner=owner, actor=target, npc_spell=npc_spell)
    from fashion_fish_views import FishCue
    return [*status, player, FishCue(npc,entry,scope,group,player), cd]
