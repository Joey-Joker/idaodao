"""万人屠二阶段的回中震地、酒坛波次和酒雾。"""
import copy
import hashlib
import math
import uuid
from functools import lru_cache
from xml.etree import ElementTree

from native_buff_protocol import build_buff_add, build_buff_remove
from native_career_target_registry import inside_radius
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_packets import build_npc_stop
from native_dungeon_units import position as unit_position
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn


THRESHOLD, NEXT_THRESHOLD = 85, 40
RECENTER, QUAKE, ROOT = 20262569, 20262616, 20262606
CHILDREN = ((0, 20262607), (4000, 20262608), (6000, 20262609))
FALL, BURST = 20262532, 20262830
FOG, TIPSY, DRUNK = 59515, 59513, 59514
WAVES = ((4500, range(55, 65)), (6000, range(65, 75)))
FALL_MS = 4000
PULSES, PULSE_MS, SOBER_MS = 5, 1000, 10000
RANGE, HEIGHT = 20000, 5000
INITIAL = dict(phase=0, bursts=0, pulses=0, dose=0, expires=0)
JARS = {202590: (20262510, 2255320296), 202591: (20262110, 2255129525)}


@lru_cache(maxsize=2)
def jar_layout(map_id):
    from native_dungeon_wanrentu import DESIGNER, SOURCE
    ident, offset = JARS[map_id]
    path = SOURCE / f'all_npc_{ident}_{offset}.fragment.xml'
    raw = path.read_bytes().split(b'>', 1)[0]
    attrs = ElementTree.fromstring(raw.rstrip(b'/') + b'/>').attrib
    design = (SOURCE / DESIGNER[map_id]).read_bytes().replace(b'[XlsProp]', b'XlsProp')
    points = {}
    for item in ElementTree.fromstring(design).iter('DesignerItem'):
        i = int(item.attrib['InstanceID'])
        if 55 <= i <= 74:
            if item.attrib['NPCID'] != attrs['dwNpcID']:
                raise ValueError('万人屠酒坛摆点模板不符')
            points[i] = (int(item.attrib['PosX']), int(item.attrib['PosY']))
    if points.keys() != set(range(55, 75)):
        raise ValueError('万人屠酒坛摆点不全')
    return attrs, points


def validate_saved(state, *, rings=False):
    if type(state) is not dict or state.keys() != INITIAL.keys():
        raise ValueError('雾满金山存档字段不符')
    phase, bursts, pulses, dose, expires = (state[k] for k in INITIAL)
    if (any(type(v) is not int for v in state.values())
            or not 0 <= phase <= 2 or not 0 <= bursts <= len(WAVES)
            or not 0 <= pulses <= PULSES or not 0 <= dose <= (PULSES if rings else pulses) or expires < 0
            or bool(expires) != bool(dose) or pulses and not bursts
            or phase == 0 and (bursts or pulses)
            or phase == 2 and (bursts != len(WAVES) or pulses != PULSES)):
        raise ValueError('雾满金山进度或醉意存档不符')


def multiplier(dose):
    if dose == PULSES:
        return .5
    return .7 if dose else 1.


def take_ground(owner, now, layout):
    r, wire = owner.r, owner.boss['spawn_wire']
    if owner.query is None:
        points = [dict(key=str(slot), x=x, y=y, layer=wire[3]) for slot, (x, y) in layout.items()]
        ticket = r.terrain.request(r.scene, owner.m.actor, owner.m.map_id, points, wire[2])
        if ticket is not None:
            owner.query = ticket, now + 3
        return False
    ticket, until = owner.query
    reply = r.terrain.take(ticket)
    if reply is None:
        if now >= until:
            r.terrain.cancel_height(ticket)
            owner.query = None
        return False
    owner.query = None
    ground = {int(p['key']): p for p in reply['points'] if p['ok'] and 0 <= p['wire_z'] < 2**24}
    if ground.keys() != layout.keys():
        return False
    owner.ground = ground
    return True


class JarWaves:
    def __init__(self, owner, scene_key):
        self.m, self.r, self.boss = owner, owner.r, owner.boss
        self.scene_key = scene_key
        self.query = None
        self.ground, self.jars = {}, {}
        self.wave_due = {}

    def take_ground(self, now):
        return take_ground(self, now, jar_layout(self.m.map_id)[1])

    def spawn_wave(self, slots):
        attrs, _ = jar_layout(self.m.map_id)
        packets = []
        for slot in slots:
            p = self.ground[slot]
            actor = (2 << 48) | int.from_bytes(hashlib.sha256(
                f'wanrentu:{self.scene_key}:{self.r.instance}:{slot}'.encode()).digest()[:6], 'big')
            hp = int(attrs['nMAX_HP'])
            npc = NpcSpawn(actor, int(attrs['dwNpcID']), p['x'], p['y'], p['wire_z'], layer=p['layer'],
                           name=attrs['szName'], level=int(attrs['nLevel']), instance_id=slot,
                           hp=(hp, hp), camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
            self.jars[slot] = actor
            packets.extend([build_npc_spawn(npc), self.m.cast(FALL, actor)])
            packets.extend(build_buff_add(actor, buff, actor, buff, 0, run_forever=True)
                           for buff in (59503, 59593))
        return packets

    def poll_waves(self, now, ms, spent, commit_wave):
        packets = []
        for i in range(spent, len(WAVES)):
            offset, slots = WAVES[i]
            if ms >= offset and slots.start not in self.jars:
                packets.extend(self.spawn_wave(slots))
                self.wave_due[i] = now + FALL_MS / 1000
            if i in self.wave_due and now >= self.wave_due[i]:
                committed = commit_wave(i + 1)
                if committed is None:
                    return packets, False
                packets.extend(committed)
                del self.wave_due[i]
                for slot in slots:
                    actor = self.jars.pop(slot)
                    packets.extend([self.m.cast(BURST, actor), build_npc_leave(actor)])
        return packets, True

    def retire_jars(self):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query[0])
            self.query = None
        packets = [build_npc_leave(actor) for actor in self.jars.values()]
        self.jars.clear()
        self.wave_due.clear()
        return packets


class WanMist(JarWaves):
    def __init__(self, owner):
        super().__init__(owner, 'jar')
        self.token = uuid.uuid4().hex
        self.quake_due = self.fog_after = self.fog_at = None
        self.next_pulse = None
        self.child = 0
        self.shown_dose = (0, 0)
        self.fog_shown = False
        self.visuals = CastVisuals()

    @property
    def saved(self):
        return self.m.progress.get('mist')

    @property
    def dose(self):
        return (self.saved or INITIAL)['dose']

    def pending(self):
        hp, maximum = self.boss['hp']
        return (self.m.reprise.saved is None and hp * 100 > maximum * NEXT_THRESHOLD
                and (self.saved is None or self.saved['phase'] != 2))

    def in_range(self):
        hp, maximum = self.boss['hp']
        return hp <= maximum * THRESHOLD // 100 and self.pending()

    def scope(self):
        return self.m.actor, self.m.map_id, self.r.scene, self.r.instance

    def install(self, position, *, restore_speed=False, rings=None, **changes):
        from native_career_speed_owner import Speed
        from native_career_speed_runtime import prepare, validate, installed
        from native_dungeon_speed import prepare_override
        from native_dungeon_wanrentu import KEY

        r = self.r
        before = r.store.state
        draft = copy.deepcopy(before)
        context = draft.travel['instance']
        progress = context[KEY] = copy.deepcopy(self.m.progress)
        state = dict(self.saved or INITIAL, **changes)
        progress.pop('trial', None)
        if rings is not None:
            progress['rings'] = rings
        progress['mist'] = state
        progress['weak_until'] = 0
        receipt = f'wanrentu:{self.token}:mist:{state["phase"]}:{state["bursts"]}:{state["pulses"]}:{state["dose"]}'
        if 'rings' in progress:
            receipt += f':{progress["rings"]["due"]}'
        entry = r.c.active[0].entry_skills
        speed = None
        if entry is not None and (restore_speed or state['dose'] != self.dose):
            scope = self.scope()
            fresh = entry.fresh_state(scope)
            override = None if restore_speed else prepare_override(r, state['dose'], receipt)
            if override is not None:
                context['casts'] = (context['casts'] + [receipt])[-256:]
            speed = prepare(r, entry, fresh, dict(scope=scope, position=position, now=r.clock()),
                            draft, document_override=override)
            validate(speed)

        def after():
            if isinstance(speed, Speed) and entry.state is None:
                entry.state, entry.scope = fresh, scope

        try:
            packets = r._commit(draft, after_store=after)
        except OSError as error:
            if r.store.state is not before:
                raise
            r.emit('wanrentu_mist_store_deferred', instance=r.instance, step=receipt, reason=str(error))
            return None
        return packets + installed(r, entry, speed, ())[0] + self.sync_dose()

    def sync_dose(self, *, clear=False):
        state = INITIAL if clear else self.saved or INITIAL
        dose, expires = state['dose'], state['expires']
        old, _ = self.shown_dose
        if self.shown_dose == (dose, expires):
            return []
        self.shown_dose = (dose, expires)
        packets = []
        if old and (not dose or (dose == PULSES) != (old == PULSES)):
            buff = DRUNK if old == PULSES else TIPSY
            packets.append(build_buff_remove(self.m.actor, buff, buff))
        left = expires - self.m.wall_ms()
        if dose and left > 0:
            buff = DRUNK if dose == PULSES else TIPSY
            packets.append(build_buff_add(self.m.actor, buff, self.boss['actor'], buff, left,
                                          layers=1 if buff == DRUNK else dose))
        return packets

    def update_dose(self, position):
        if self.dose and self.saved['expires'] <= self.m.wall_ms():
            return self.install(position, dose=0, expires=0) or []
        if self.dose and not self.shown_dose[0]:
            return self.install(position, restore_speed=True) or []
        return []

    def start_quake(self, position, now):
        r, b = self.r, self.boss
        r._cancel_walk_query()
        at, wire = unit_position(b, now)
        packets = r._interrupt_boss_stage(b, now)
        if at != b['spawn_physical']:
            packets.append(self.m.cast(RECENTER, b['actor']))
            at, wire = b['spawn_physical'], b['spawn_wire']
        heading = math.atan2(position[1] - at[1], position[0] - at[0])
        b.update(physical=at, wire=wire, step=None, owned_facing_radians=heading, owned_facing_verified=True,
                 owned_facing_origin='万人屠二阶段回中后的实际朝向')
        self.quake_due, self.fog_after = now + 2, now + 5
        return [*packets, build_npc_stop(b['actor'], wire, heading),
                self.visuals.begin(r, QUAKE, QUAKE, b['actor'], routine=0x21, direction=heading),
                *r._notice('雾满金山。震地重锤，起跳躲避。')]

    def quake(self, position, now):
        from native_dungeon_wanrentu import HammerHit
        if self.quake_due is None:
            return self.start_quake(position, now)
        if now < self.quake_due:
            return []
        r, m = self.r, self.m
        if m.quake_lands(position):
            issued = HammerHit(m, QUAKE, f'wanrentu:{self.token}:mist-quake', m.step)
            before = r.store.state
            m.issued = issued
            try:
                packets = r._attack(position, environment=issued)
            except OSError as error:
                if r.store.state is not before:
                    raise
                r.emit('wanrentu_mist_store_deferred', instance=r.instance, step=issued.receipt, reason=str(error))
                return []
            finally:
                m.issued = None
            if issued.receipt not in r.context['casts'] or not m.active():
                return packets
        else:
            packets = self.install(position, phase=1)
            if packets is None:
                return []
            packets.append(m.cast(QUAKE, self.boss['actor']))
        self.quake_due = None
        return packets + self.visuals.end(QUAKE, 0x400)

    def fog(self, position, now):
        r, m = self.r, self.m
        if self.fog_at is None:
            if self.fog_after is not None and now < self.fog_after:
                return []
            points = jar_layout(m.map_id)[1] | m.oil.coordinates()
            if not self.ground and not take_ground(self, now, points):
                return []
            packets = m.oil.start(position, now)
            if packets is None:
                return []
            self.fog_at = now
            return packets + [self.visuals.begin(r, ROOT, ROOT, self.boss['actor'], routine=0x21),
                    *r._notice('快上桶避免吸入酒雾。')]
        ms = round((now - self.fog_at) * 1000)
        packets = m.oil.poll(position, now)
        if packets is None:
            return []
        if not m.active():
            return packets
        if self.child < len(CHILDREN) and ms >= CHILDREN[self.child][0]:
            packets.append(m.cast(CHILDREN[self.child][1], self.boss['actor']))
            self.child += 1
        def commit_wave(bursts):
            done = bursts == len(WAVES) and self.saved['pulses'] == PULSES
            return self.install(position, bursts=bursts, phase=2 if done else 1)

        waves, committed = self.poll_waves(now, ms, self.saved['bursts'], commit_wave)
        packets.extend(waves)
        if not committed:
            return packets
        if self.saved['phase'] == 2:
            return packets + self.clear_fog(0x400)
        state = self.saved
        first = WAVES[0][0] + FALL_MS
        if not self.fog_shown and state['bursts'] and ms >= first:
            self.fog_shown = True
            self.next_pulse = now
            actor = self.boss['actor']
            packets.append(build_buff_add(actor, FOG, actor, FOG, 0, run_forever=True))
        if self.fog_shown and state['pulses'] < PULSES and now >= self.next_pulse:
            sheltered = m.mounted is not None and m.in_barrel(m.mounted, position)
            dose = self.dose
            expires = state['expires']
            if not sheltered and inside_radius(self.boss['physical'], position, RANGE, height_cm=HEIGHT):
                dose = min(PULSES, dose + 1)
                expires = m.wall_ms() + SOBER_MS
            pulses = state['pulses'] + 1
            done = pulses == PULSES and state['bursts'] == len(WAVES)
            out = self.install(position, dose=dose, expires=expires, pulses=pulses, phase=2 if done else 1)
            if out is not None:
                self.next_pulse = now + PULSE_MS / 1000
                packets.extend(out)
                if done:
                    packets.extend(self.clear_fog(0x400))
        return packets

    def poll(self, position, now):
        if self.saved is None:
            packets = self.install(position)
            if packets is None:
                return []
        else:
            packets = self.update_dose(position)
        if self.saved['phase'] == 0:
            return packets + self.quake(position, now)
        if self.saved['phase'] == 1:
            return packets + self.fog(position, now)
        return packets

    def clear_fog(self, routine):
        packets = self.visuals.end(ROOT, routine) + self.m.oil.cleanup()
        if self.fog_shown:
            actor = self.boss['actor']
            packets.append(build_buff_remove(actor, FOG, FOG))
        self.fog_shown = False
        return packets

    def retire(self):
        return self.visuals.end(QUAKE, 0x200) + self.clear_fog(0x200) + self.retire_jars()

    def cleanup(self):
        return self.retire() + self.sync_dose(clear=True)
