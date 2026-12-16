"""射月的本次炮台绑定与操作炮位。"""
import copy
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

from cooldown_protocol import CooldownRow, build_cooldown_instance
from fashion_pendant_resources import SHEYUE as ROOT
from fashion_xiangsi_trees import Packet as ViewPacket, SummonViews
from native_buff_protocol import build_buff_add, build_buff_remove
from skill_protocol import build_cast_visual_probe, decode_cast_request

CONTROL = 20162613
INVITE = 20162612
SIT = 20162611
ALIGN = 20162618
FIRE = (20162619, 20162620, 20162621)
WASH = 20162661
BARREL = 20162616
READY = 400100
INVITED = 400101
PASSENGER = 400103
BIRTH = 400110
COUNTDOWN = 400112
OPERATOR = 400105
CONTROL_EFFECTS = (400102, 400107)
BOARD_EFFECTS = (400106, 400108)
SEAT_CASTS = {OPERATOR: CONTROL, PASSENGER: ALIGN}
GCD = 0
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/sheyue_original_control.json'


@lru_cache(maxsize=1)
def source():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '7334ee76a6534ba8e6b16b00042aaf38e6bfa624b35e6df7455c4a3556574f96':
        raise ValueError('Original Sheyue control definitions changed')
    return json.loads(raw)


def definitions():
    return {int(bid): row for bid, row in source()['buffs'].items()}


@lru_cache(maxsize=2)
def seat_recipe(buff):
    spell = SEAT_CASTS[buff]
    data = source()
    row = data['control'] if spell == CONTROL else data['passenger_actions'][str(spell)]['row']
    duration, = (int(op['arguments'][3]['value']) for frame in row['functions']['LogicFunc']['frames']
                 for op in frame['operations'] if op['operation_name'] == 'AddBuff'
                 and [arg['value'] for arg in op['arguments'][:3]] == ['EventTarget', 'EventSource', str(buff)])
    return CannonViews.statuses(buff), duration


def bind(manager, entry, store, sender, point, layer, actor, spawn, countdown_until):
    return dict(manager=manager, entry=entry, store=store, sender=sender, position=point, layer=layer, spawn=spawn,
                passenger_serial=2,
                birth_packet=build_buff_add(actor,BIRTH,actor,2,0,run_forever=True),
                buffs={str(COUNTDOWN): dict(id=COUNTDOWN, serial=1, until=countdown_until, source=actor, layers=1)})


class BarrelCue(bytes):
    def __new__(cls, raw, group, *, passenger=None):
        cue = super().__new__(cls, raw)
        cue.group = group
        cue.passenger = passenger
        cue.cancellation = group['cannon']['entry'].cancellation_serial
        return cue


class CannonViews(SummonViews):
    def __init__(self, registry):
        super().__init__(registry, key='cannon', birth=BIRTH, mark_statuses=self.statuses,
                         birth_serial=2, include_owner=False)

    @staticmethod
    def statuses(bid):
        from literal_skill_books import status_parameters
        return () if bid == COUNTDOWN else status_parameters(bid, source()['buffs'][str(bid)])

    def marks(self, own):
        # 400102 is the operator's original private fire button.
        return (row for row in own['buffs'].values() if row['id'] != CONTROL_EFFECTS[0])

    def pose_visible(self, lease, viewer, subject, pose):
        group = self.visible_group(lease, viewer, pose.source)
        if group is None:
            return False
        own = group['cannon']
        if pose.id == OPERATOR:
            operation = own.get('operation')
            return (operation is not None and operation[0] == pose.serial
                    and subject.scope == group['scope'] and subject.generation == id(own['entry']))
        passenger = own.get('passenger')
        return (passenger is not None and passenger.pose == pose.serial
                and subject.scope == passenger.scope and subject.generation == id(passenger.entry))

    def birth_releasable(self, lease, actor):
        return not self.peers.has_summon_pose(lease, actor, ROOT, SEAT_CASTS)

    def publish_barrel(self, lease, entry, cue):
        from fashion_youyu_peers import FRESH_SECONDS

        group = cue.group
        actor, = group['actors']
        binding = self.live(actor)
        own = group['cannon']
        if (binding is None or binding[0] is not lease or binding[1] is not group
                or own['entry'] is not entry or entry.scope != group['scope']
                or entry.cancellation_serial != cue.cancellation):
            return
        recipients = {}
        for token, views in self.views.items():
            view = views.get(actor)
            if (view is not None and view.visible and view.birth and view.scope[0] != cue.passenger
                    and self.registry.interaction_invites.live_scope(view.scope)):
                recipients[token] = view
        if recipients:
            serial = own.get('barrel_serial', 0) + 1
            own['barrel_serial'] = serial
            own.setdefault('barrel_cues', {})[serial] = (
                self.registry.clock() + FRESH_SECONDS, bytes(cue), recipients)

    def _changes(self, lease, actor, view):
        packets = super()._changes(lease, actor, view)
        binding = self.live(actor)
        if binding is None:
            return packets
        cues = binding[1]['cannon'].get('barrel_cues', {})
        now = self.registry.clock()
        for serial, (until, raw, recipients) in tuple(cues.items()):
            if now >= until:
                del cues[serial]
            elif recipients.get(lease.token) is view:
                if not view.visible:
                    del recipients[lease.token]
                elif view.birth and serial not in view.cues:
                    packets.append(ViewPacket(raw, lease, actor, view, 'cue', delivery=self, mark=serial))
        return packets


def cooldowns(manager, actor, now):
    from fashion_sheyue_flight import GLIDE, LAND, row as flight_row

    rows = []
    actions = source()
    action_rows = (actions['control'], *(actions['passenger_actions'][str(s)]['row'] for s in (INVITE, SIT)),
                   *(actions['firing_actions'][str(s)]['row'] for s in (*FIRE, WASH)), flight_row(GLIDE), flight_row(LAND))
    groups = [(1, row['group_at8'], int(row['cdLength'])) for row in action_rows]
    shared = [(0, key, total) for key, total in actions['firing_actions'][str(FIRE[0])]['row']['gcd']]
    shared.extend((0, key, total) for key, total in flight_row(LAND)['gcd'] if key != GCD)
    for kind, key, total in (*groups, *shared):
        left = math.ceil((manager.cooldowns.get((actor, key), 0) - now) * 1000)
        if left > 0:
            rows.append(CooldownRow(kind, key, min(left, total), total))
    return [build_cooldown_instance(rows)] if rows else []


def cleanup(group):
    target, = group['actors']
    cannon = group['cannon']
    passenger = cannon.get('passenger')
    shared = [build_buff_remove(target, buff['id'], buff['serial'])
              for buff in cannon['buffs'].values() if buff['id'] not in (COUNTDOWN, *BOARD_EFFECTS)]
    if passenger is not None and not passenger.opening:
        shared.extend(passenger.owner_removals)
        if passenger.owner_ejection is not None:
            shared.append(passenger.owner_ejection)
    return shared


def poll(group, now):
    cannon = group['cannon']
    operation = cannon.get('operation')
    if operation is None:
        return []
    entry = cannon['entry']
    pose_serial, effects = operation
    owned = entry.state['buffs'].get(str(entry.actor), {}) if entry.scope == group['scope'] else {}
    pose = owned.get(str(OPERATOR))
    if pose is not None and pose['serial'] == pose_serial and now < pose['until']:
        return []
    del cannon['operation']
    target, = group['actors']
    packets = []
    for bid, serial in effects:
        marker = cannon['buffs'].get(str(bid))
        if marker is not None and marker['serial'] == serial:
            del cannon['buffs'][str(bid)]
            packets.append(build_buff_remove(target, bid, serial))
    return packets


def owned_cast(manager, packet, scope, row, *, use_occupied_target=False):
    group = manager.groups.get(ROOT)
    now = manager.clock()
    if group is None or group['scope'] != scope or now >= group['until']:
        raise ValueError('炮台已消失')
    cannon = group['cannon']
    c = manager.c
    entry, store = c.active[0].entry_skills, c.active[2].store
    if (cannon['entry'] is not entry or cannon['store'] is not store
            or cannon['sender'] is not manager.terrain.sender
            or ROOT not in c.profile.get('_literal_book_skills', ())
            or store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None):
        raise ValueError('当前不能操作炮台')
    gcd_keys = (key for key, duration in row.get('gcd', ((GCD, row['gcd_ms']),)) if duration)
    if any(now < manager.cooldowns.get((entry.actor, key), 0) for key in (row['group_at8'], *gcd_keys)):
        raise ValueError('炮台动作尚在冷却')
    target, = group['actors']
    selected, direction = selection(packet)
    if selected != target and not (use_occupied_target and selected == 0):
        raise ValueError('请选择本次召出的炮台')
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    battle = sample.get('native_status', {}).get('battle', {}) if sample else {}
    if (battle.get('known') is not True or sample['position'][3] != cannon['layer']
            or math.dist(sample['physical_position'], cannon['position']) > row['selection']['distanceMax']):
        raise ValueError('请靠近炮台')

    before = entry.fresh_state(scope)
    ready = before['buffs'].get(str(entry.actor), {}).get(str(READY))
    if ready is None or (entry, READY, ready['serial']) not in group['owned_buffs']:
        raise ValueError('当前没有操作炮台的许可')
    before['buffs'][str(target)] = cannon['buffs']
    current = dict(scope=scope, powers=store.state.powers, battle=battle['value'],
                   literal_book_root=ROOT, target=target)
    entry.check(row, before, current)
    return group, entry, store, sample, before, current, direction


def start_cooldowns(manager, actor, row, now):
    manager.cooldowns[(actor, row['group_at8'])] = now + row['cdLength']/1000
    for key, duration in row.get('gcd', ((GCD, row['gcd_ms']),)):
        if duration:
            manager.cooldowns[(actor, key)] = now + duration/1000
    return cooldowns(manager, actor, now)


def control(manager, packet, scope, flow):
    from literal_skill_books import before_cast
    from native_fashion_summons import prepare_cast_state

    row = source()['control']
    group, entry, store, sample, before, current, direction = owned_cast(manager, packet, scope, row)
    cannon = group['cannon']
    if 'wash' in cannon:
        raise ValueError('请等待本次洗炮结束')
    target = current['target']
    now = manager.clock()
    # 本次召唤的实际实体满足原PreCast第一帧IsSummon。
    occupancy, = row['functions']['PreCastFunc']['frames'][1:]
    if entry.condition(occupancy['conditions'], before, current):
        raise ValueError('当前炮位无法操作')
    before_cast(entry, row, before, current)

    state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=ROOT)
    state['buffs'][str(target)] = copy.deepcopy(cannon['buffs'])
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    worker.operations(row, 'LogicFunc', state, current, packets)
    cannon_buffs = state['buffs'].pop(str(target))
    operator = state['buffs'][str(entry.actor)][str(OPERATOR)]
    visual = build_cast_visual_probe(CONTROL, entry.actor, flow, routine=0x101,
                                     caster_direction=direction, target=target)
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, worker.serial
    cannon['buffs'] = cannon_buffs
    cannon['operation'] = (operator['serial'], tuple((bid, cannon_buffs[str(bid)]['serial']) for bid in CONTROL_EFFECTS))
    group['owned_buffs'] += ((entry, operator['id'], operator['serial']),)
    return [*packets, visual, *start_cooldowns(manager, entry.actor, row, now)]


def selection(packet):
    req = decode_cast_request(packet)
    direction, selected = req['caster_direction'], req['selected_target_id']
    explicit = int(req['target_raw'], 16) if req['target_type'] in (1, 5) else 0
    if (not math.isfinite(direction) or req['target_type'] in (2, 4, 7)
            or explicit and selected not in (0, explicit)):
        raise ValueError('炮台互动目标无效')
    return selected or explicit, direction
