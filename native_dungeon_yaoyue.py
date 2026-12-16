"""止戈移花宫大宫主的玉灵残片、原生吸收和玉灵爆发。"""
import copy
from dataclasses import replace
import hashlib
import math

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_damage import DamageRejected, INT32_MAX, POLICY, quote_npc_attack, quote_player_attack
from native_dungeon_packets import append_damage_feedback, build_unit_dead, build_unit_powers
from native_dungeon_units import install_hits, position as npc_position, stage_hits
import native_dungeon_yaoyue_winter as winter
from native_dungeon_yaoyue_cold import RESCUE, BitingCold, validate_saved as validate_cold
from native_dungeon_yaoyue_frost import OPTION as JINDREAM_OPTION, YaoyueFrost
from native_dungeon_yaoyue_link import YaoyueLink, phase_hp as link_phase_hp, validate_saved as validate_link
from native_dungeon_yaoyue_resonance import SUMMON_OPTION, YaoyueResonance, validate_saved as validate_wanji
from native_dungeon_yaoyue_rush import YaoyueRush, validate_saved as validate_rush
from native_skill_cooldowns import build_skill_cooldown
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe, decode_cast_request
from skill_support import build_cast_failure


MAPS = (202581, 202582)
SHARD_NPC = 20260201
ABSORB, BURST = 20260423, 20260424
MINGYU, SHARD, STACK, READY, PICKUP = 57200, 57205, 57206, 57207, 57212
MINGYU_MOVES, MINGYU_RECOVERY = (20260402, 20260403, 20260404), 20260414
MINGYU_HEAL_PERCENT = 1  # 原回复量未见于客户端表，单人按首领最大气血的1%结算。
INNER_BUFF, INNER_LIMIT = 57209, 5
INNER_KEY, INNER_PROFILE = 'inner_strength', '_yaoyue_inner_strength'
INNER_FIGHT = (0, 7, 8, 39)
STACK_PROJECTION = '玉灵汇聚（57206）'
MAX_STACK = 5
BURST_RANGE = 500
COOLDOWNS = {ABSORB: 5000, BURST: 30000}
DEADLINES = {ABSORB: 'absorb_until', BURST: 'burst_until'}
BURST_DAMAGE = {'nodes': {str(BURST): {
    'fields': {'m_eLifeDamageType': 8, 'm_fLifeDamageFactor': 10.0},
    'selection': {'distanceMax': BURST_RANGE},
}}}
# 两图布点 FlockID 90004 取五个环场路点，地面高度由当前场景回报。
POINTS = {'400004': (83736, 72692), '400007': (82400, 71790),
          '400010': (81044, 72710), '400013': (81377, 74310),
          '400016': (82981, 74605)}


def current(runtime):
    mechanic = getattr(runtime, 'document_mechanics', None)
    return mechanic if type(mechanic) is Yaoyue else None


def reset_draft(context):
    prior = context.get('yaoyue')
    if prior:
        winter.discard(context)
    context['yaoyue'] = dict(attempt=1 if prior is None else prior['attempt'] + 1,
                             collected=[], absorb_until=0, burst_until=0)


def saved_inner_layers(context):
    return context.get('yaoyue', {}).get(INNER_KEY, 0) if context else 0


def inner_scope(state):
    context = state.travel['instance']
    layers = saved_inner_layers(context)
    if not layers or context['phase'] != 'active' or state.powers[0][0] <= 0:
        return None
    from native_dungeon_runtime import actor_id
    if actor_id(context['id'], 3) not in context['dead']:
        return context['id'], context['yaoyue']['attempt'], layers
    return None


def project_inner_profile(profile, state):
    scope = inner_scope(state)
    prior = profile.get(INNER_PROFILE)
    if scope == (prior['scope'] if prior else None):
        return profile
    fight = list(profile['fight'])
    powers = list(profile['powers'])
    result = dict(profile, fight=fight, powers=powers)
    if prior:
        for index, value in zip(INNER_FIGHT, prior['base']):
            fight[index] = value
        del result[INNER_PROFILE]
    if scope:
        percent = 100 - 5 * scope[2]
        result[INNER_PROFILE] = dict(scope=scope, base=tuple(fight[i] for i in INNER_FIGHT))
        for index in INNER_FIGHT:
            fight[index] = fight[index] * percent // 100
        fight[0] = max(1, fight[0])
    powers[0] = fight[0]
    return result


def prepare_inner_profile(profile, draft):
    projected = project_inner_profile(profile, draft)
    if projected is profile:
        return None
    maximum = projected['powers'][0]
    draft.powers[0] = min(draft.powers[0][0], maximum), maximum
    return projected


def inner_profile_packets(actor, profile, hp):
    from build_full_attr_cache_probe import build_cache_sync
    return [build_cache_sync(profile.get('primary_cache', profile['primary']), profile['fight']),
            build_unit_powers(actor, hp=hp)]


def validate_saved(context):
    saved = context['yaoyue']
    required = {'attempt', 'collected', 'absorb_until', 'burst_until'}
    if (context['map_id'] not in MAPS or type(saved) is not dict
            or not required <= set(saved) <= required | {'link', 'rush', 'wanji', 'cold', 'winter', INNER_KEY}
            or type(saved['attempt']) is not int or saved['attempt'] < 1
            or any(type(saved[k]) is not int or saved[k] < 0 for k in DEADLINES.values())):
        raise ValueError('大宫主玉灵场次存档不符')
    keys = saved['collected']
    if (type(keys) is not list or any(type(k) is not str or k not in POINTS for k in keys)
            or len(set(keys)) != len(keys)):
        raise ValueError('玉灵残片拾取记录不符')
    if 'winter' in saved:
        winter.validate_saved(saved['winter'], context)
    if 'cold' in saved:
        validate_cold(saved['cold'])
    if 'link' in saved:
        validate_link(saved['link'])
    if 'rush' in saved:
        validate_rush(saved['rush'])
    if 'wanji' in saved:
        validate_wanji(saved['wanji'])
    if INNER_KEY in saved and (type(saved[INNER_KEY]) is not int or not 1 <= saved[INNER_KEY] <= INNER_LIMIT):
        raise ValueError('大宫主明玉内劲层数不符')


def handle_request(coordinator, mid, inner):
    if mid != 0x172 or len(inner) < 38:
        return None
    skill = int.from_bytes(inner[32:36], 'big')
    if skill != RESCUE and skill not in COOLDOWNS:
        return None
    if skill == RESCUE:
        from native_dungeon_heiwugong import Heiwugong
        encounter = getattr(coordinator.dungeon, 'document_mechanics', None)
        if type(encounter) is Heiwugong:
            return encounter.request(inner)
    mechanic = current(coordinator.dungeon)
    if mechanic is None:
        return [build_cast_failure(skill, int.from_bytes(inner[36:38], 'big'))]
    return mechanic.request(inner, skill)


class Yaoyue:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.actor = runtime.mall.actor
        self.shards = {}
        self.height = None
        self.seen = set()
        self.granted = set()
        self.layers_shown = 0
        self.mingyu_shown = False
        self.inner_shown = 0
        self.closed = False
        self.frost = YaoyueFrost(self)
        self.cold = BitingCold(self)
        self.winter = winter.Winter(self)
        self.link = YaoyueLink(self)
        self.rush = YaoyueRush(self)
        self.resonance = YaoyueResonance(self)

    @property
    def saved(self):
        return self.r.context['yaoyue']

    def active(self):
        return (not self.closed and self.r.active() and self.boss['hp'][0] > 0
                and self.r.store.state.powers[0][0] > 0
                and not (self.r.intros and self.r.intros.blocked(3)))

    def phase(self):
        hp, maximum = self.boss['hp']
        if 'rush' in self.saved or hp * 100 < 30 * maximum:
            return 2
        return int('link' in self.saved or link_phase_hp(hp, maximum))

    def collecting(self):
        return self.active() and self.phase() == 0 and len(self.saved['collected']) < MAX_STACK

    def project(self, player):
        if player.actor_id == self.boss['actor']:
            if self.rush.expired():
                return replace(player, hp_floor=player.hp, dingli_locked=True)
            return replace(player, hp_floor=max(player.hp_floor, self.winter.floor()))
        if self.winter.fake and player.actor_id == self.winter.fake['actor']:
            return replace(player, hp_floor=player.hp, dingli_locked=True)
        if player.actor_id != self.actor or STACK_PROJECTION in player.adapter_notes or not self.active():
            return player
        layers = len(self.saved['collected'])
        if not layers:
            return player
        increase = 1 + 0.05 * layers
        stats = replace(player.stats, external_attack=tuple(min(INT32_MAX, a * increase)
                                                            for a in player.stats.external_attack),
                        crit_rate=player.stats.crit_rate * increase)
        return replace(player, stats=stats, hp_damage_multiplier=player.hp_damage_multiplier * (1 - 0.03 * layers),
                       adapter_notes=(*player.adapter_notes, STACK_PROJECTION))

    def nearest(self, point):
        if point is None or not self.collecting():
            return None
        for key, shard in self.shards.items():
            x, y, z, layer = shard['physical']
            if point[3] == layer and abs(point[2] - z) <= 3000 and math.hypot(point[0] - x, point[1] - y) <= 100:
                return key
        return None

    def wall_ms(self):
        return int(self.r.store.wall_clock() * 1000)

    def cooldown(self, skill, now):
        total = COOLDOWNS[skill]
        remaining = min(total, self.saved[DEADLINES[skill]] - now)
        if remaining <= 0:
            return []
        return [build_skill_cooldown(dict(id=skill, cd_id=skill, native_cd_ms=total), remaining_ms=remaining)]

    def sync(self, point):
        layers = len(self.saved['collected']) if self.active() else 0
        wanted = {ABSORB: PICKUP} if self.nearest(point) is not None else {}
        if layers == MAX_STACK:
            wanted[BURST] = READY
        packets = []
        for skill in sorted(self.granted - wanted.keys()):
            buff = PICKUP if skill == ABSORB else READY
            packets += [build_buff_remove(self.actor, buff, buff),
                        build_skill_change(skill, forget=True, source_type=1)]
        if self.layers_shown != layers:
            if self.layers_shown:
                packets.append(build_buff_remove(self.actor, STACK, STACK))
            if layers:
                packets.append(build_buff_add(self.actor, STACK, self.actor, STACK, 0,
                                              layers=layers, run_forever=True))
            self.layers_shown = layers
        for skill in sorted(wanted.keys() - self.granted):
            buff = wanted[skill]
            packets += [build_skill_change(skill, forget=False, source_type=1),
                        build_buff_add(self.actor, buff, self.actor, buff, 0, run_forever=True),
                        *self.cooldown(skill, self.wall_ms())]
        self.granted = set(wanted)
        return packets

    def clear_shards(self):
        if self.height is not None:
            self.r.terrain.cancel_height(self.height)
            self.height = None
        packets = [build_npc_leave(shard['actor']) for shard in self.shards.values()]
        self.shards.clear()
        return packets

    def cleanup(self, *, leave_fake=True):
        self.closed = True
        packets = self.cold.sync() + self.frost.clear() + self.rush.clear() + self.link.clear() + self.clear_shards() + self.sync(None)
        packets.extend(self.sync_inner())
        packets.extend(self.resonance.clear())
        packets.extend(self.winter.clear(leave_fake=leave_fake))
        if self.mingyu_shown:
            packets.append(build_buff_remove(self.boss['actor'], MINGYU, MINGYU))
            self.mingyu_shown = False
        return packets

    def poll(self):
        if not self.active():
            return []
        sample = self.r._sample()
        point = sample[0] if sample is not None else None
        packets = self.rush.poll(point)
        if self.active():
            packets.extend(self.cold.poll())
            packets.extend(self.winter.poll(point))
        if self.active():
            packets.extend(self.frost.poll(point))
        if self.active():
            packets.extend(self.resonance.poll())
        if not self.active():
            return packets
        if not self.mingyu_shown:
            self.mingyu_shown = True
            boss = self.boss['actor']
            packets.append(build_buff_add(boss, MINGYU, boss, MINGYU, 0, run_forever=True))
        if self.collecting() and not self.shards:
            if self.height is None:
                wire = self.boss['spawn_wire']
                sites = [dict(key=k, x=x, y=y, layer=wire[3]) for k, (x, y) in POINTS.items()
                         if k not in self.saved['collected']]
                self.height = self.r.terrain.request(self.r.scene, self.actor, self.r.context['map_id'], sites, wire[2])
            else:
                answer = self.r.terrain.take(self.height)
                if answer is not None:
                    self.height = None
                    if all(p['ok'] and 0 <= p['wire_z'] < 2**24 for p in answer['points']):
                        for p in answer['points']:
                            key = p['key']
                            identity = f'yaoyue:{self.r.instance}:{self.saved["attempt"]}:{key}'
                            actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
                            self.shards[key] = dict(actor=actor, physical=(p['x'], p['y'], p['physical_z'], p['layer']))
                            packets += [build_npc_spawn(NpcSpawn(actor, SHARD_NPC, p['x'], p['y'], p['wire_z'],
                                                               layer=p['layer'], name='玉灵残片', level=155)),
                                        build_buff_add(actor, SHARD, actor, SHARD, 0, run_forever=True)]
        return packets + self.sync(point) + self.sync_inner() + self.link.poll(point)

    def hit_committed(self):
        if self.boss['hp'][0] <= 0:
            return self.cleanup()
        packets = [] if self.collecting() else self.clear_shards() + self.sync(None)
        if not self.link.in_phase():
            packets.extend(self.link.clear())
        return packets

    def stage_boundary(self, draft):
        ctx = draft.travel.get('instance')
        if ctx is None or ctx['id'] != self.r.instance:
            return
        hp = ctx['hp'][str(self.boss['actor'])]
        self.link.stage_boundary(ctx, hp)
        self.rush.stage_boundary(ctx, hp)
        winter.stage(ctx, hp, draft.powers[0][0] > 0)
        if not hp[0] or not draft.powers[0][0]:
            ctx['yaoyue'].pop('wanji', None)
            ctx['yaoyue'].pop('cold', None)

    def open_stage(self, job, position):
        if job['root'] in MINGYU_MOVES:
            job['mingyu_receipt'] = f'yaoyue:{self.r.instance}:{self.saved["attempt"]}:mingyu:{job["root"]}:{self.wall_ms()}'
        return None, []

    def mingyu_reach(self, skill):
        shape = self.r.attack_provider.windup_shape(skill)
        half_width = shape['width'] / 2 if shape['modelType'] == 4 else 0
        return math.hypot(shape['range'], shape['height'], half_width)

    def attack_choices(self, choices, phase):
        choices = [option for option in choices if option['skill_id'] not in MINGYU_MOVES]
        if phase == 0:
            choices.append(JINDREAM_OPTION)
        if self.resonance.ready(rushing=phase == 2):
            choices.append(SUMMON_OPTION)
        nodes = self.r.attack_provider.damage_catalog()['nodes']
        for skill in MINGYU_MOVES:
            node = nodes[str(skill)]
            choices.append(dict(skill_id=skill, minimum_range=0, maximum_range=self.mingyu_reach(skill),
                                cooldown_ms=node['cooldown']['length_ms']))
        return choices

    def inside(self, job, position):
        if job is not None and job['root'] in MINGYU_MOVES:
            return self.r.attack_provider.inside_windup(job['root'], self.boss['physical'], position, job['direction'])
        return None

    def quote(self, skill, caster, defender, **kwargs):
        # 先按原扇形、圆形或长条判定，再让伤害层接受满足原选高的目标。
        original = self.r.attack_provider.damage_catalog()['nodes'][str(skill)]
        selection = original['selection']
        node = dict(original, selection=dict(selection, range=self.mingyu_reach(skill)))
        return quote_npc_attack(skill, caster, defender, catalog_data={'nodes': {str(skill): node}},
                                aggregate_combo=False, **kwargs)

    def stage_mingyu_heal(self, receipt, plan, draft):
        if not plan['hits'][0]['hit'] or plan['damage'] <= 0:
            return None
        ctx = draft.travel['instance']
        key = str(self.boss['actor'])
        current, maximum = ctx['hp'][key]
        if current == 0 or current == maximum:
            return None
        after = min(maximum, current + maximum * MINGYU_HEAL_PERCENT // 100), maximum
        ctx['hp'][key] = list(after)
        ctx['casts'] = (ctx['casts'] + [receipt])[-256:]
        return (current, maximum), after

    def stage_inner_strength(self, receipt, plan, draft):
        if not plan['hits'][0]['hit'] or plan['damage'] <= 0 or draft.powers[0][0] <= 0:
            return None
        ctx = draft.travel['instance']
        saved = ctx['yaoyue']
        layers = saved.get(INNER_KEY, 0)
        if ctx['hp'][str(self.boss['actor'])][0] <= 0:
            return None
        self.cold.stage_hit(saved)
        if receipt not in ctx['casts']:
            ctx['casts'] = (ctx['casts'] + [receipt])[-256:]
        if layers == INNER_LIMIT:
            return None
        saved[INNER_KEY] = layers + 1
        return prepare_inner_profile(self.r.c.profile, draft)

    def sync_inner(self):
        layers = self.saved.get(INNER_KEY, 0) if self.active() else 0
        if layers == self.inner_shown:
            return []
        if layers:
            packet = build_buff_add(self.actor, INNER_BUFF, self.boss['actor'], INNER_BUFF, 0,
                                    layers=layers, run_forever=True)
        else:
            packet = build_buff_remove(self.actor, INNER_BUFF, INNER_BUFF)
        self.inner_shown = layers
        return [packet]

    def restore_inner_strength(self):
        if INNER_KEY not in self.saved:
            return []
        draft = copy.deepcopy(self.r.store.state)
        del draft.travel['instance']['yaoyue'][INNER_KEY]
        profile = prepare_inner_profile(self.r.c.profile, draft)
        packets = self.r._commit(draft)
        if profile is not None:
            packets.extend(self.r.c.install_inner_profile(profile))
        return packets + self.sync_inner()

    def mingyu_heal_packets(self, skill, receipt):
        r, actor = self.r, self.boss['actor']
        hp = tuple(r.context['hp'][str(actor)])
        self.boss['hp'] = hp
        r.flow = (r.flow + 1) & 65535
        r.emit('dungeon_yaoyue_mingyu_heal', spell=skill, receipt=receipt, boss_hp=hp)
        return [build_cast_visual_probe(MINGYU_RECOVERY, actor, r.flow, routine=0x101),
                build_unit_powers(actor, hp=hp)]

    def block(self, job, position, plan):
        return None

    def request(self, inner, skill):
        if int.from_bytes(inner[16:24], 'big') != self.actor:
            return []
        flow = int.from_bytes(inner[36:38], 'big')
        if (skill, flow) in self.seen:
            return []
        failure = [build_cast_failure(skill, flow)]
        try:
            cast = decode_cast_request(inner)
        except ValueError:
            return failure
        now = self.wall_ms()
        if (not self.active() or (skill != RESCUE and (self.frost.bound() or self.cold.frozen()
                or skill not in self.granted or now < self.saved[DEADLINES[skill]]))
                or cast['sequence_id'] not in (0, skill) or cast['target_type'] not in (0, 1, 3, 5, 6)
                or cast['interact_positions'] or not math.isfinite(cast['caster_direction'])
                or not math.isfinite(cast['caster_level_direction'])):
            return failure
        sample = self.r._sample()
        if sample is None:
            return failure
        point = sample[0]
        target = int(cast['target_raw'], 16) if cast['target_type'] in (1, 5) else 0
        draft = copy.deepcopy(self.r.store.state)
        if skill == RESCUE:
            packets = self.cold.rescue(cast, target, now, draft)
            if packets is None:
                return failure
            self.seen.add((skill, flow))
            return packets
        saved = draft.travel['instance']['yaoyue']
        saved[DEADLINES[skill]] = now + COOLDOWNS[skill]
        if skill == ABSORB:
            key = self.nearest(point)
            if key is None or target not in (0, self.actor, self.shards[key]['actor']):
                return failure
            actor = self.shards[key]['actor']
            saved['collected'].append(key)
            packets = self.r._commit(draft)
            self.shards.pop(key)
            packets += [self.visual(cast, actor), build_npc_leave(actor), *self.sync(point)]
            self.r.emit('yaoyue_shard_absorbed', shard=actor, layers=len(saved['collected']))
        else:
            actor = target or cast['selected_target_id']
            if len(saved['collected']) != MAX_STACK or cast['selected_target_id'] not in (0, actor):
                return failure
            packets = self.burst(cast, actor, point, now, draft)
            if packets is None:
                return failure
        self.seen.add((skill, flow))
        return packets + (self.cooldown(skill, now) if skill in self.granted else [])

    def burst(self, cast, actor, point, now, draft):
        if actor != self.boss['actor']:
            routine = self.link.prepare_break(draft, actor, point, now, BURST_RANGE)
            if routine is None:
                return None
            packets = self.r._commit(draft)
            packets += [self.visual(cast, actor), *self.link.finish_break(routine, point, now)]
            self.r.emit('yaoyue_link_broken', clone=actor, serial=self.link.saved['serial'],
                        weak_until=self.link.saved['due'])
            return packets
        at = self.r.clock()
        rng = copy.copy(self.r.rng)
        caster = replace(self.r._player(point), learned_skills=(BURST,))
        boss = replace(self.r._npc(), position=npc_position(self.boss, at)[0])
        try:
            plan = quote_player_attack(BURST, caster, boss, policy=POLICY, rng=rng,
                                       catalog_data=BURST_DAMAGE, now=at)
        except DamageRejected:
            return None
        visual = self.visual(cast, actor)
        if plan['damage']:
            visual = append_damage_feedback(visual, plan['feedback']['event37'])
        quotes = ({'target': actor, 'damage_plan': plan},)
        stage_hits(self.r, draft, quotes, rng, death_at=now // 1000)
        packets = self.r._commit(draft)
        self.r.rng.setstate(rng.getstate())
        packets += [visual, *install_hits(self.r, quotes)]
        if plan['killed']:
            packets.append(build_unit_dead(actor, timestamp=now // 1000))
        self.r.emit('yaoyue_jade_burst', target=actor, damage=plan['damage'], hp=plan['new_hp'][0])
        return packets

    def visual(self, cast, target):
        return build_cast_visual_probe(cast['spell_id'], self.actor, cast['request_flow'], routine=0x101,
                                       caster_direction=cast['caster_direction'], target=target)

    def snapshot(self):
        text = ''
        if self.link.in_phase():
            text = '分身出现后，对分身使用玉灵爆发。'
        elif self.collecting():
            text = '靠近玉灵残片后按 F 吸收，五层后可使用玉灵爆发。'
        return dict(kind='yihua_yaoyue_jade', title='大宫主',
                    text=self.cold.status()+text, operations=[], cold=copy.deepcopy(self.cold.saved),
                    winter=copy.deepcopy(self.winter.saved), geometry=self.winter.geometry(),
                    stacks=len(self.saved['collected']), shards=list(self.shards.values()),
                    link=self.link.saved, clone=self.link.clone, rush=self.rush.snapshot())
