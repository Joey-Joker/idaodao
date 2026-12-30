"""无缺之境。传送只改变角色在当前独立话本中的落点。"""
import copy
from dataclasses import dataclass, replace
from functools import lru_cache
import hashlib
import json
import math

from fashion_skill_protocol import build_skill_change
from literal_skill_books import NATIVE_STATUSES
from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_damage import POLICY, quote_npc_attack
from native_dungeon_packets import build_npc_stop, build_unit_powers
from native_skill_cooldowns import build_skill_cooldown
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import decode_cast_request
from skill_support import build_cast_failure
from static.travel.position_correction import build_physical_correction


KEY = 'huawuque_realm'
TELEPORT, HIDE_CAST, REALM_CAST, REVEAL_CAST = 20261572, 20261563, 20261564, 20261565
FLUTE_PICK, FLUTE_OPEN, FLUTE_CLOSE = 20261574, 20261583, 20261584
STAR_PICK, STAR_USE = 20261568, 20261566
RAIN, BLACK_WARNING, BLACK = 20261576, 20261580, 20261585
HIDDEN, REVEALED, STUN = 58563, 58564, 58581
FLUTE_NEAR, FLUTE_HELD, FLUTE_PLAYING, SHELTER, STAR_HELD = 58572, 58579, 58580, 58574, 58567
YES_BUFF = {FLUTE_PICK: FLUTE_NEAR, FLUTE_OPEN: FLUTE_HELD, FLUTE_CLOSE: FLUTE_PLAYING, STAR_USE: STAR_HELD}
COOLDOWNS = {FLUTE_PICK: 500, FLUTE_OPEN: 500, FLUTE_CLOSE: 500, STAR_PICK: 500, STAR_USE: 1000}
FLUTES = ('115', '116')
LANDINGS = {'a': (58800, 139500), 'b': (60300, 138200)}
STARS = tuple(map(str, range(118, 128)))
CIRCLES = tuple(map(str, range(147, 163)))
TIMERS = {202581: '166', 202582: '203'}
RAIN_POINT = '117'
ENTER_MS, HIDE_MS, FIELD_MS, DEADLINE_MS, REVEAL_MS = 7000, 6500, 13000, 120000, 6000
# 原图保留星光 11 秒、黑圈预告 2 秒及 7 秒退场。本地按点位轮转和每秒结算雨伤。
STAR_LIFE, STAR_WAVE, BLACK_LEAD, BLACK_WAVE, RAIN_TICK, STUN_MS = 11000, 12000, 2000, 7000, 1000, 3000
BIND_LABEL = '小魔星撞击眩晕'
DAMAGE = {'nodes': {
    str(RAIN): {'fields': {'m_eLifeDamageType': 1, 'm_fLifeDamageFactor': 1.0},
                'selection': {'range': math.hypot(4000, 2000)}},
    str(BLACK): {'fields': {'m_eLifeDamageType': 1, 'm_fLifeDamageFactor': 10.0},
                 'selection': {'range': math.hypot(500, 5000)}},
}}


def stage_draft(context, hp, now):
    if 0 < hp[0] * 100 <= hp[1] * 40:
        context.setdefault(KEY, dict(entered=now, landing='', arrived=0, flute=0, carry=False,
                                     star_wave=0, star_mask=0, ready={}, reveal=0))
    else:
        context.pop(KEY, None)


def validate_saved(context):
    s = context[KEY]
    numbers = {'entered', 'arrived', 'flute', 'star_wave', 'star_mask', 'reveal'}
    if (context['map_id'] not in TIMERS or 'huawuque' in context or type(s) is not dict
            or set(s) - {'final'} != numbers | {'landing', 'carry', 'ready'}
            or any(type(s[k]) is not int or s[k] < 0 for k in numbers)
            or not s['entered'] or s['landing'] not in ('', *LANDINGS)
            or s['arrived'] and (not s['landing'] or s['arrived'] < s['entered'] + ENTER_MS)
            or s['flute'] not in (0, FLUTE_OPEN, FLUTE_CLOSE) or s['star_mask'] >= 1 << len(STARS)
            or type(s['carry']) is not bool or type(s['ready']) is not dict
            or any(k not in map(str, COOLDOWNS) or type(at) is not int or at < s['arrived']
                   for k, at in s['ready'].items())
            or not s['arrived'] and any(s[k] for k in ('flute', 'carry', 'star_wave', 'star_mask', 'ready', 'reveal'))
            or s['reveal'] and not s['arrived'] + FIELD_MS <= s['reveal'] < s['arrived'] + DEADLINE_MS):
        raise ValueError('无缺之境入境、道具或破隐存档不符')
    if 'final' in s:
        from native_dungeon_huawuque_final import validate_saved as validate_final
        validate_final(s)


@lru_cache(maxsize=2)
def anchors(map_id):
    from native_dungeon_huawuque import PLACEMENTS
    points = json.loads(PLACEMENTS.read_bytes())[str(map_id)]['points']
    keys = {*FLUTES, *STARS, *CIRCLES, RAIN_POINT, TIMERS[map_id]}
    return {**LANDINGS, 'center': (59700, 139065 if map_id == 202581 else 139068),
            **{p['InstanceID']: (int(p['PosX']), int(p['PosY'])) for p in points if p['InstanceID'] in keys}}


@lru_cache(maxsize=1)
def definitions():
    from native_dungeon_huawuque import PLACEMENTS
    from xml.etree import ElementTree
    fragment = PLACEMENTS.parents[2] / 'all_sources/all_npc_20260321_2256480719.fragment.xml'
    black = ElementTree.fromstring(fragment.read_bytes().split(b'>', 1)[0] + b'/>').attrib
    # 原表流星雨 2256471354 与小魔星的等级及伤害属性一致。
    return {20260317: dict(black, szName='星光', dwAttitude='2'), 20260319: dict(black, szName='玉笛'),
            20260320: dict(black, szName='流星雨'), 20260321: dict(black, szName='小魔星撞击'),
            20260332: dict(black, szName='天地醉心')}


def near(origin, point, radius, height):
    return origin[3] == point[3] and abs(origin[2] - point[2]) <= height and math.dist(origin[:2], point[:2]) <= radius


@dataclass(frozen=True)
class RealmHit:
    controller: object
    source: dict
    skill_id: int
    receipt: str
    direction: float | None = None

    @property
    def ordinary_skill(self):
        return self.skill_id

    @property
    def actors(self):
        return (self.source['actor'],)

    def validate(self):
        c = self.controller
        if c.issued is not self or c.r.document_mechanics is not c.m or not c.owns_source(self.source):
            raise ValueError('无缺公子来袭已离开本场结算范围')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        caster = replace(r._npc(self.source), learned_skills=(self.skill_id,))
        plan = quote_npc_attack(self.skill_id, caster, defender, policy=POLICY, rng=r.rng, catalog_data=self.controller.damage,
                               aggregate_combo=False, incoming=incoming, incoming_modifiers=incoming_modifiers,
                               now=r.clock())
        return dict(plan, document_receipt=self.receipt, hazard_actors=self.actors)

    def control(self, owner, plan, incoming, entry):
        from native_dungeon_control import HitControl, incoming_control_prevented
        r = self.controller.r
        rule = self.controller.control_rules.get(self.skill_id)
        if (rule is not None and not plan['killed'] and any(h['hit'] for h in plan['hits'])
                and not incoming_control_prevented(r, entry, incoming, r.clock())):
            duration, label = rule
            return HitControl(owner, (r.instance, id(r.boss), self.skill_id, r.flow), 0, duration / 1000, label=label)
        return None

    def stage(self, draft, control):
        self.controller.stage_hit(draft, self, control)

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('无缺之境来袭缺少同次写入的结算记录')


class WuqueRealm:
    control_rules = {BLACK: (STUN_MS, BIND_LABEL)}
    damage = DAMAGE

    def __init__(self, mechanic):
        self.m, self.r = mechanic, mechanic.r
        self.actor, self.boss = mechanic.actor, mechanic.boss
        self.ground = {}
        self.height = None
        self.sent = None
        self.confirmed = False
        self.entered = False
        self.hiding = False
        self.hidden = False
        self.field_shown = False
        self.revealed = False
        self.nodes = {}
        self.skills = {}
        self.status = set()
        self.last_black = -1
        self.issued = None

    @property
    def saved(self):
        return self.r.context.get(KEY)

    def owns_source(self, source):
        return self.m.active() and any(node is source for node in self.nodes.values())

    def stage_hit(self, draft, hit, control):
        if control is not None and self.saved['flute'] == FLUTE_CLOSE:
            draft.travel['instance'][KEY]['flute'] = FLUTE_OPEN

    def holding(self):
        s = self.saved
        return s is not None and (not s['reveal'] or self.m.wall_ms() < s['reveal'] + REVEAL_MS)

    def project(self, combatant):
        if self.holding():
            return replace(combatant, hp_floor=combatant.hp, dingli_locked=True, visible=not self.hidden)
        return combatant

    def hidden_slot(self):
        seed = f'{self.r.instance}:{self.saved["entered"]}:hidden'.encode()
        return STARS[int.from_bytes(hashlib.sha256(seed).digest()[:2], 'big') % len(STARS)]

    def draft(self):
        draft = copy.deepcopy(self.r.store.state)
        return draft, draft.travel['instance'][KEY]

    def travel(self, now, record):
        if record is None or now < self.saved['entered'] + ENTER_MS:
            return []
        payload = record['sample']
        seq = payload.get('placement_sequence')
        point = (*payload['physical_position'], payload['position'][3])
        s = self.saved
        landing = s['landing'] or min(LANDINGS, key=lambda key: math.dist(point[:2], self.ground[key][0][:2]))
        ground = self.ground[landing][0]
        if self.sent is not None:
            sent_at, sent_seq = self.sent
            if (record['received_at'] > sent_at and (seq is None or sent_seq is None or seq > sent_seq)
                    and near(ground, point, 200, 300)):
                draft, after = self.draft()
                after['arrived'] = s['arrived'] or now
                packets = self.r._commit(draft)
                self.confirmed = True
                self.r.emit('huawuque_realm_arrived', instance=self.r.instance, landing=landing, position=point)
                return packets + self.r._notice('已进入无缺之境。拾取玉笛，开启离渊抵挡流星雨。')
            if self.r.terrain.clock() < sent_at + 1:
                return []
        correction = build_physical_correction(self.actor, *map(round, ground))
        packets = []
        if not s['landing']:
            draft, after = self.draft()
            after['landing'] = landing
            packets.extend(self.r._commit(draft))
        if self.sent is None:
            packets.append(self.m.cast_visual(TELEPORT, self.boss['actor'], target=self.actor))
        self.sent = self.r.terrain.clock(), seq
        return [*packets, correction]

    def spawn(self, key, template, lifetime):
        slot, wave = key
        seed = f'huawuque:{self.r.instance}:{self.saved["entered"]}:realm:{slot}:{wave}'.encode()
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(seed).digest()[:6], 'big')
        physical, wire = self.ground[slot]
        attrs = definitions()[template]
        hp = (int(attrs['nMAX_HP']),) * 2
        dingli = int(attrs['nINIT_DINGLI']), int(attrs['nMAX_DINGLI'])
        row = dict(self.boss['row'], name=attrs['szName'], template_id=template, level=int(attrs['nLevel']),
                   original_definition=dict(attributes=attrs))
        packets = [build_npc_spawn(NpcSpawn(actor, template, *wire[:3], layer=wire[3], name=row['name'],
                    level=row['level'], hp=hp, camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
                   build_buff_add(actor, 1016, actor, 1016, lifetime)]
        self.nodes[key] = dict(actor=actor, row=row, physical=physical, wire=wire, hp=hp, dingli=dingli, skill_index=0)
        buff = {20260317: 58565, 20260319: 58571, 20260320: 58575, 20260332: 58599}.get(template)
        if buff:
            packets.append(build_buff_add(actor, buff, actor, buff, lifetime))
        if template == 20260321:
            packets.append(self.m.cast_visual(BLACK_WARNING, actor, routine=0x21))
        return packets

    def targets(self, now):
        s = self.saved
        left = s['arrived'] + DEADLINE_MS - now
        specs = {(slot, 0): (20260319, left) for slot in FLUTES}
        specs[TIMERS[self.m.mid], 0] = 20260332, left
        elapsed = now - s['arrived'] - FIELD_MS
        if elapsed >= 0:
            specs[RAIN_POINT, 0] = 20260320, left
            stars, age = divmod(elapsed, STAR_WAVE)
            if age < STAR_LIFE:
                mask = s['star_mask'] if s['star_wave'] == stars else 0
                specs.update({(slot, stars): (20260317, STAR_LIFE - age) for i, slot in enumerate(STARS)
                              if not mask & (1 << i)})
            cycle, age = divmod(elapsed, BLACK_WAVE)
            specs.update({(slot, cycle): (20260321, BLACK_WAVE - age) for slot in CIRCLES[cycle % 4::4]})
        return specs

    def scene(self, now):
        desired = self.targets(now)
        packets = [build_npc_leave(self.nodes.pop(key)['actor']) for key in self.nodes.keys() - desired.keys()]
        for key, (template, lifetime) in desired.items():
            if key not in self.nodes:
                packets.extend(self.spawn(key, template, lifetime))
        return packets

    def closest(self, point, template, target=0, radius=500, height=300):
        matches = ((key, n) for key, n in self.nodes.items() if n['row']['template_id'] == template
                   and target in (0, n['actor']) and near(n['physical'], point, radius, height))
        return min(matches, key=lambda pair: math.dist(pair[1]['physical'][:2], point[:2]), default=None)

    def player_flags(self, point):
        s = self.saved if self.confirmed else None
        desired, flags, packets = {}, set(), []
        if s is not None and not s['reveal']:
            if s['flute']:
                desired[s['flute']] = self.actor
                if s['flute'] == FLUTE_CLOSE:
                    flags.add(SHELTER)
            elif point is not None and (match := self.closest(point, 20260319)) is not None:
                desired[FLUTE_PICK] = match[1]['actor']
            if s['carry']:
                desired[STAR_USE] = self.actor
            elif point is not None and (match := self.closest(point, 20260317, radius=500)) is not None:
                desired[STAR_PICK] = match[1]['actor']
            control = self.r.document_control
            if control.label == BIND_LABEL and self.r.clock() < control.stagger_until:
                flags.add(STUN)
        for skill, source in self.skills.items():
            if desired.get(skill) != source:
                packets.append(build_skill_change(skill, forget=True, source_type=1))
                if skill in YES_BUFF:
                    buff = YES_BUFF[skill]
                    packets.append(build_buff_remove(self.actor, buff, buff))
        for skill, source in desired.items():
            if self.skills.get(skill) != source:
                if skill in YES_BUFF:
                    buff = YES_BUFF[skill]
                    packets.append(build_buff_add(self.actor, buff, source, buff, 0, run_forever=True))
                packets.append(build_skill_change(skill, forget=False, source_type=1))
        for buff in self.status - flags:
            packets.append(build_buff_remove(self.actor, buff, buff))
        for buff in flags - self.status:
            stunned = buff == STUN
            packets.append(build_buff_add(self.actor, buff, self.boss['actor'] if stunned else self.actor, buff,
                max(1, round((self.r.document_control.stagger_until - self.r.clock()) * 1000)) if stunned else 0,
                statuses=((NATIVE_STATUSES['StatusBind'], 1),) if stunned else (), run_forever=not stunned))
        self.skills, self.status = desired, flags
        return packets

    def phase_visuals(self, now):
        boss, packets = self.boss, []
        actor = boss['actor']
        elapsed = now - self.saved['arrived']
        if not self.hiding and elapsed >= HIDE_MS:
            self.hiding = True
            boss['physical'], boss['wire'] = self.ground['center']
            packets.extend([self.m.cast_visual(20261559, actor),
                            build_npc_stop(actor, boss['wire'], boss['owned_facing_radians']),
                            self.m.cast_visual(HIDE_CAST, actor, routine=0x21)])
        if not self.hidden and elapsed >= HIDE_MS + 3000:
            self.hidden = True
            boss['visible'] = False
            boss['physical'], boss['wire'] = self.ground[self.hidden_slot()]
            packets.extend([build_buff_add(actor, HIDDEN, actor, HIDDEN, 0, run_forever=True), build_npc_leave(actor)])
        if not self.field_shown and elapsed >= FIELD_MS:
            self.field_shown = True
            packets.append(self.m.cast_visual(REALM_CAST, actor))
            packets.extend(self.r._notice('拾取星光，在无缺公子潜藏的位置附近使用。'))
        return packets

    def hazards(self, now, point):
        elapsed = now - self.saved['arrived'] - FIELD_MS
        if point is None or elapsed < 0:
            return []
        start = now - elapsed
        wave, age = divmod(elapsed, BLACK_WAVE)
        if age >= BLACK_LEAD and self.last_black < wave:
            circle = self.closest(point, 20260321, radius=500, height=5000) if age < BLACK_LEAD + 500 else None
            if circle is not None:
                packets = self.hit(circle[1], BLACK, start + wave * BLACK_WAVE + BLACK_LEAD, point)
                if packets:
                    self.last_black = wave
                    return packets
            self.last_black = wave if circle is None else self.last_black
        rain = self.nodes[RAIN_POINT, 0]
        if self.saved['flute'] != FLUTE_CLOSE and near(rain['physical'], point, 4000, 2000):
            return self.hit(rain, RAIN, now - elapsed % RAIN_TICK, point)
        return []

    def hit(self, node, spell, due, point):
        receipt = f'huawuque:{self.r.instance}:{self.saved["entered"]}:realm:{spell}:{due}'
        hit = RealmHit(self, node, spell, receipt)
        if hit.receipt in self.r.context['casts']:
            return []
        self.issued = hit
        try:
            return self.r._attack(point, environment=hit)
        finally:
            self.issued = None

    def show_reveal(self):
        if self.revealed:
            return []
        self.revealed = True
        b, packets = self.boss, self.clear()
        row = b['row']
        attrs = row['original_definition']['attributes']
        b['physical'], b['wire'] = self.ground[self.hidden_slot()]
        if not self.hidden:
            packets.append(build_npc_leave(b['actor']))
        self.hidden = False
        b['visible'] = True
        identity = self.r.intros.spawn_identity(row) if self.r.intros else row['boss_id']
        packets.extend([build_npc_spawn(NpcSpawn(b['actor'], row['template_id'], *b['wire'][:3],
            layer=b['wire'][3], name=row['name'], level=row['level'], instance_id=identity,
            hp=b['hp'], camp=int(attrs.get('dwGang', 9)), nature=int(attrs.get('dwAttitude', 3)))),
            build_unit_powers(b['actor'], hp=b['hp'], dingli=b['dingli']),
            build_buff_add(b['actor'], REVEALED, self.actor, REVEALED, REVEAL_MS),
            self.m.cast_visual(REVEAL_CAST, b['actor'])])
        self.r.emit('huawuque_realm_revealed', instance=self.r.instance, slot=self.hidden_slot())
        return packets

    def poll(self, *, position_ready):
        s, now = self.saved, self.m.wall_ms()
        if s['reveal'] and (self.revealed or not self.holding()):
            return []
        if not s['reveal'] and s['arrived'] and now >= s['arrived'] + DEADLINE_MS:
            draft, _ = self.draft()
            draft.powers[0] = 0, draft.powers[0][1]
            packets = self.r._commit(draft)
            self.r.effect.powers[0] = draft.powers[0]
            return [*packets, build_unit_powers(self.actor, hp=draft.powers[0]),
                    *self.r._notice('无缺之境倒计时结束。'), *self.r._player_defeated()]
        if not self.entered:
            self.entered = True
            self.r._cancel_walk_query()
            self.boss['step'] = None
            return self.r._interrupt_boss_stage(self.boss, self.r.clock())
        if not self.ground:
            points = anchors(self.m.mid)
            if self.height is None:
                self.height = self.m.terrain(points)
            else:
                ground = self.m.take_ground(self.height)
                if ground is not None:
                    self.height = None
                    if ground.keys() == points.keys() and all(0 <= ground[key][0][2] <= 0xffffff for key in LANDINGS):
                        self.ground = ground
            if not self.ground:
                return []
        if s['reveal']:
            return self.show_reveal()
        if not self.confirmed:
            record = self.r.terrain.player_sample_record(self.r.scene, self.actor, self.m.mid) if position_ready else None
            return self.travel(now, record)
        sample = self.r._sample() if position_ready else None
        point = sample[0] if sample is not None else None
        packets = self.phase_visuals(now) + self.scene(now)
        packets.extend(self.hazards(now, point))
        return packets + self.player_flags(point)

    def request(self, inner, spell, flow):
        if int.from_bytes(inner[16:24], 'big') != self.actor:
            return []
        fail = [build_cast_failure(spell, flow)]
        s, now = self.saved, self.m.wall_ms()
        if s is None or not self.m.active():
            return fail
        receipt = f'huawuque:{self.r.instance}:{s["entered"]}:realm:cast:{spell}:{flow}'
        if receipt in self.r.context['casts']:
            return []
        if (not self.confirmed or s['reveal'] or now >= s['arrived'] + DEADLINE_MS or spell not in self.skills
                or now < s['ready'].get(str(spell), 0) or self.r.document_control.reject_cast(spell)
                or self.m.controlled()):
            return fail
        try:
            req = decode_cast_request(inner)
        except ValueError:
            return fail
        if (req['target_type'] not in (0, 1, 3, 5, 6) or req['sequence_id'] not in (0, spell)
                or req['interact_positions'] or not math.isfinite(req['caster_direction'])
                or not math.isfinite(req['caster_level_direction'])):
            return fail
        raw = int(req['target_raw'], 16) if req['target_type'] in (1, 5) else 0
        if raw and req['selected_target_id'] not in (0, raw):
            return fail
        target = raw or req['selected_target_id']
        sample = self.r._sample()
        if sample is None:
            return fail
        point = sample[0]
        draft, after = self.draft()
        if spell in (FLUTE_PICK, STAR_PICK):
            flute = spell == FLUTE_PICK
            src = self.closest(point, 20260319 if flute else 20260317, target=target, radius=500 if flute else 300)
            if src is None or (src[0] not in self.targets(now)):
                return fail
            target = src[1]['actor']
            if flute:
                after['flute'] = FLUTE_OPEN
            else:
                slot, wave = src[0]
                mask = s['star_mask'] if s['star_wave'] == wave else 0
                after.update(carry=True, star_wave=wave, star_mask=mask | (1 << STARS.index(slot)))
        else:
            if target not in (0, self.actor):
                return fail
            target = self.actor
            if spell == STAR_USE:
                after['carry'] = False
                if self.hidden and near(self.boss['physical'], point, 750, 300):
                    after['reveal'] = now
            else:
                after['flute'] = FLUTE_CLOSE if spell == FLUTE_OPEN else FLUTE_OPEN
        cd = COOLDOWNS[spell]
        after['ready'][str(spell)] = now + cd
        ctx = draft.travel['instance']
        ctx['casts'] = (ctx['casts'] + [receipt])[-256:]
        packets = self.r._commit(draft)
        packets.extend([self.m.cast_visual(spell, self.actor, flow=flow, target=target,
                                           direction=req['caster_direction']),
                        build_skill_cooldown(dict(id=spell, cd_id=spell, native_cd_ms=cd), remaining_ms=cd)])
        if after['reveal']:
            return packets + self.show_reveal()
        return packets + self.scene(now) + self.player_flags(point)

    def clear(self):
        if self.height is not None:
            self.r.terrain.cancel_height(self.height)
            self.height = None
        self.confirmed = False
        packets = self.player_flags(None)
        packets.extend(build_npc_leave(n['actor']) for n in self.nodes.values())
        self.nodes.clear()
        if self.r.document_control.label == BIND_LABEL:
            self.r.document_control.clear()
        return packets
