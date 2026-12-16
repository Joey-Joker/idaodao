"""上星的原叠星星底座、人数状态和加入事务。"""
from contextlib import nullcontext
from dataclasses import dataclass
from functools import lru_cache
import copy
import hashlib
import json
import math

from native_buff_protocol import build_buff_add, build_buff_remove
from skill_protocol import build_cast_visual_probe, decode_cast_request


ROOT = 20201634
JOIN = 20201635
LEAVE = 20201715
EXIT_ROLL = 1107005
NPC = 20186136
BASE = 402014
MEMBER = 402015
STACK = 402016
NAME = '上星'
POLICY = 'original star-stack carrier and persistent GES container'
BASE_STATUSES = ((54, 1), (12, 1))


@dataclass(frozen=True)
class Membership:
    group: dict
    scope: tuple
    entry: object
    store: object
    lease: object
    serial: int

    def marker(self):
        if self.entry.scope != self.scope or self.entry.state is None:
            return None
        row = self.entry.state['buffs'].get(str(self.scope[0]), {}).get(str(MEMBER))
        if row is not None and row['serial'] == self.serial and row['source'] == self.group['actors'][0]:
            return row
        return None

    def active(self, registry):
        marker = self.marker()
        return (marker is not None and marker['until'] > self.entry.clock()
                and JOIN in self.entry.profile.get('_literal_book_skills', ())
                and self.store.state.powers[0][0] > 0 and self.store.state.travel['pending'] is None
                and (self.lease is None or registry is not None and self.lease.token in registry.peers
                     and registry.interaction_invites.live_scope(self.scope)))


@lru_cache(maxsize=2)
def action_row(spell):
    from literal_skill_books import material as books

    expected = {
        JOIN: '82df3e337f11c67568708cf8bffd6e5f97dd238bc98ff93f7aadae6ae4d9fed5',
        LEAVE: 'bbee586691d588b3d40942a13ee82905a77a9c93138f902938a8ed6ca97f9d21',
    }[spell]
    row = books()['rows'][spell]
    raw = json.dumps(row, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('Original star-stack action changed: ' + str(spell))
    return dict(row, literal_book_source=True)


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books

    row = books()['rows'][ROOT]
    raw = json.dumps(row, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(raw).hexdigest() != '1fe0515077c02c7cd04dc26ba20463a2da054f47956a0d61c0b64d92cda33c36':
        raise ValueError('Original star-stack summon changed')
    op, = row['functions']['LogicFunc']['frames'][0]['operations']
    args = [arg['value'] for arg in op['arguments']]
    # NPC原表在tablebin_decomp.bin偏移1606009563起1011字节，出生状态由原召唤回调提供。
    template = dict(name='叠星星', level=90, hp=(1000, 1000), camp=14, nature=3,
                    buffs=(BASE,), permanent_buffs=(BASE,), birth_statuses={BASE: BASE_STATUSES})
    return dict(root=row, name=NAME, parents=(NPC,), children=(), templates={NPC: template},
                lease_ms=None, remove_birth_on_leave=True, policy=POLICY,
                bearing=int(args[6]), distance=int(args[8]), facing=int(args[10]))


def placement(sample, direction, data):
    x, y, _, layer = sample['position']
    bearing = direction + math.radians(data['bearing'])
    distance = data['distance']
    return dict(key='star-base', x=round(x + distance * math.cos(bearing)),
                y=round(y + distance * math.sin(bearing)), layer=layer,
                direction=(direction + math.radians(data['facing'])) % math.tau)


def revise_layers(group, *, local):
    star = group['star_stack']
    actor, = group['actors']
    row = star['marks'].pop(str(STACK), None)
    packets = [build_buff_remove(actor, STACK, row['serial'])] if local and row is not None else []
    members = star['members']
    if members:
        star['stack_serial'] += 1
        source = next(reversed(members))
        row = dict(id=STACK, source=source, serial=star['stack_serial'], until=math.inf, layers=len(members))
        star['marks'][str(STACK)] = row
        if local:
            packets.append(build_buff_add(actor, STACK, source, row['serial'], 0,
                                          layers=row['layers'], run_forever=True))
    return packets


def expire_members(group, registry):
    members = group['star_stack']['members']
    old = [actor for actor, member in members.items() if not member.active(registry)]
    if not old:
        return []
    for actor in old:
        del members[actor]
    return revise_layers(group, local=registry is None)


def retire(group, *, local):
    star = group['star_stack']
    star['retired'] = True
    star['members'].clear()
    return revise_layers(group, local=local)


def release_member(manager, scope, team, *, force=False):
    from fashion_temporary_skills import changes

    member = manager.star_member
    if member is None:
        return []
    registry = team.registry if team is not None else None
    group = member.group
    star = group['star_stack']
    target, = group['actors']
    entry = member.entry
    current = scope == member.scope and entry is manager.c.active[0].entry_skills
    base_live = not star['retired'] and (member.lease is None or
                registry is not None and registry.star_stacks.live(target) is not None)
    if not force and current and base_live and member.active(registry):
        return []
    manager.star_member = None
    out = []
    marker = member.marker()
    if marker is not None:
        before = copy.deepcopy(entry.state)
        del entry.state['buffs'][str(member.scope[0])][str(MEMBER)]
        entry.state['version'] += 1
        out.append(build_buff_remove(entry.actor, MEMBER, member.serial))
        out.extend(changes(entry, before, entry.state))
    if star['members'].get(member.scope[0]) is member:
        del star['members'][member.scope[0]]
        out.extend(revise_layers(group, local=member.lease is None))
    return out


def join(manager, packet, scope, flow):
    from fashion_temporary_skills import changes
    from literal_skill_books import before_cast, buff_material, native_battle
    from native_fashion_summons import prepare_cast_state
    from world_mob_combat import request_target

    request = decode_cast_request(packet)
    target = request_target(request)
    explicit = int(request['target_raw'], 16) if request['target_type'] in (1, 5) else 0
    direction = request['caster_direction']
    if (not math.isfinite(direction) or request['target_type'] in (2, 4, 7)
            or explicit not in (0, target)):
        raise ValueError('加入叠星星的目标或朝向无效')
    c = manager.c
    entry, store = c.active[0].entry_skills, c.active[2].store
    if (JOIN not in c.profile.get('_literal_book_skills', ()) or not store.state.powers[0][0]
            or store.state.travel['pending'] is not None):
        raise ValueError('当前角色无法加入叠星星')
    team = manager._online_team()
    registry = team.registry if team is not None else None
    with registry.lock if registry is not None else nullcontext():
        if registry is not None:
            group = registry.star_stacks.select(team.lease, scope, target)
        else:
            group = manager.groups.get(ROOT)
            if group is not None and (group['scope'] != scope or group['actors'] != (target,)):
                group = None
        if group is None or group['star_stack']['retired']:
            raise ValueError('请选择当前场景中的叠星星')
        star = group['star_stack']
        row = action_row(JOIN)
        sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
        if (sample is None or sample['position'][3] != star['layer']
                or math.dist(sample['physical_position'], star['position']) > row['selection']['distanceMax']):
            raise ValueError('请靠近叠星星底座')
        if registry is not None:
            expire_members(group, registry)
        before = entry.fresh_state(scope)
        context = dict(scope=scope, target=target, literal_book_root=JOIN, battle=native_battle(sample),
                       powers=store.state.powers, star_stack_layers=len(star['members']),
                       cosmetic_stack_caps={str(STACK): buff_material()[STACK]['maxStack']})
        entry.check(row, before, context)
        before_cast(entry, row, before, context)
        state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, target=target)
        state['buffs'][str(target)] = copy.deepcopy(star['marks'])
        worker = copy.copy(entry)
        worker.state, worker.serial = state, serial
        worker.operations(row, 'LogicFunc', state, context, packets)
        proposed_stack = state['buffs'].pop(str(target)).get(str(STACK))
        member = state['buffs'].get(str(entry.actor), {}).get(str(MEMBER))
        if (member is None or proposed_stack is None
                or proposed_stack['layers'] != context['star_stack_layers'] + 1):
            raise ValueError('叠星星底座已满或当前无法加入')
        packets = [p for p in packets if not (int.from_bytes(p[4:8], 'big') in (0x161, 0x162)
                                               and int.from_bytes(p[12:20], 'big') == target)]
        packets.extend(changes(entry, before, state))
        state['version'] += 1
        visual = build_cast_visual_probe(JOIN, entry.actor, flow, routine=0x101,
                                         caster_direction=direction, target=target)
        store._commit(copy.deepcopy(store.state))
        entry.cancel('other_accepted_cast')
        entry.scope, entry.state, entry.serial = scope, state, worker.serial
        binding = Membership(group, scope, entry, store, team.lease if team is not None else None, member['serial'])
        manager.star_member = binding
        star['members'][entry.actor] = binding
        out = revise_layers(group, local=registry is None)
        if registry is not None:
            out.extend(registry.star_stacks.poll(team.lease, scope, sample))
        return [*out, visual, *packets]
