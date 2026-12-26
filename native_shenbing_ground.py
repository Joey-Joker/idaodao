"""Original Peacock ground cast from the group shortcut or owned rank."""

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import time

from cooldown_protocol import CooldownRow, build_cooldown_instance
from native_air_fact import project as project_air
from native_buff_protocol import build_buff_add
from native_shenbing_active import GROUP as TARGET_GROUP, ROOTS as TARGET_ROOTS, material
from native_shenbing_profile import resources
from native_skill_target_point import decode as decode_point
from native_system_chat import build_system_chat
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe, decode_cast_request, response
from skill_support import build_cast_failure

GROUP = 122501901
CAST_IDS = frozenset((GROUP, *range(122501908, 122501917),
                      20266011, 20266021, 20266031, 20266101, 20266111, 20266121,
                      20266131, 20266201, 20266211, 20266221, 20266231, 20266301,
                      20266311, 20266321, 20266331, 20266401))
NPC_SOURCE = 'static/npc/npc_xml_definitions.json'
NPC_SHA = 'e2de4db867531a27d6a9bf9c5ac0a4b2bcebe2cfbac96f75ec8c2abf208614a5'
DAMAGE_SOURCE = 'static/shenbing/fe4c9651857b4d26aafdbcab8ef79566_peacock_pulse_behaviors.json'
DAMAGE_SHA = 'c4fa8f2fa3540ec21ea557fb395583a79feb2ca555b551ad4b11344f7b998036'
CD_SOURCE = 'static/shenbing/409ac2036fb24ec89cd9a4a85f6b0855_peacock_cd_capture.json'
CD_SHA = '93593f25ec34d2475f99d012da909b5a8fa5e9b7b0b9d3c94c88974e3d5d10d7'
HERE = Path(__file__).resolve().parent
# 用户指定的离线范围主动规则：在各级原伤害窗口内结算十轮。
# 每轮继续使用原独立伤害叶，不把总伤害数字乘十或改动单体贯虹。
PULSE_COUNT = 10


@dataclass(frozen=True)
class GroundRank:
    root: int
    npc: int
    name: str
    level: int
    warning: int
    lifetime: int
    visual: int
    followup_buff: int
    followup_lifetime: int
    damage_lifetime: int
    delay: int
    reach: int
    cooldown: int
    target_root: int | None
    ground_only: bool
    excluded_buffs: tuple
    damage_id: int
    damage_words: tuple
    radius: float


def _cells(cells):
    return [(cell['operation_name'], tuple(a['value'] for a in cell['arguments']))
            for cell in cells]


def _targeted_visual(skill, source, targets, flow, direction):
    packet = build_cast_visual_probe(skill, source, flow, routine=0x101,
                                     caster_direction=direction)
    return response(0x15f, packet[12:32]+bytes([len(targets)])+
                    struct.pack('>'+'Q'*len(targets), *targets)+packet[33:])

@lru_cache(maxsize=1)
def cooldown_bindings():
    raw = (HERE / CD_SOURCE).read_bytes()
    if sha256(raw).hexdigest() != CD_SHA:
        raise ValueError('Peacock original cooldown source changed')
    capture = json.loads(raw)['cooldowns']
    if capture['missing'] or capture['truncated']:
        raise ValueError('Incomplete original Peacock cooldown bindings')
    return {row['id']: row for row in capture['rows']}


@lru_cache(maxsize=1)
def ground_ranks():
    source = material()['source']
    capture = json.loads((HERE / source['path']).read_bytes())
    skills = {row['id']: row for row in capture['active']['rows']}
    damage_source = (HERE / DAMAGE_SOURCE).read_bytes()
    if sha256(damage_source).hexdigest() != DAMAGE_SHA:
        raise ValueError('Peacock original damage source changed')
    pulses = json.loads(damage_source)['active']
    if not pulses['capture_complete']:
        raise ValueError('Incomplete original Peacock damage rows')
    damage_rows = {row['id']: row for row in pulses['rows']}
    raw_npcs = (HERE / NPC_SOURCE).read_bytes()
    if sha256(raw_npcs).hexdigest() != NPC_SHA:
        raise ValueError('Peacock original NPC catalog changed')
    names = {}
    for row in json.loads(raw_npcs)['rows']:
        attrs = row['attributes']
        if attrs.get('dwNpcID') in ('20161041', '20266101', '20266102'):
            if attrs.get('iAvatarID') != '90003095':
                raise ValueError('Peacock original avatar changed')
            names[int(attrs['dwNpcID'])] = attrs
    catalog = resources()[0]
    bindings = cooldown_bindings()
    ranks = {}
    for rank in range(8, 33):
        root, *target = catalog.levels[13, rank]['m_nSkillIdArray']
        row = skills[root]
        summon, start = _cells(row['functions']['LogicFunc']['frames'][0]['operations'])
        npc, *args = summon[1]
        router = int(start[1][2])
        phase = skills[router]['functions']['LogicFunc']['frames'][0]
        visual, follow = _cells(phase['operations'])
        visual_id = int(visual[1][2])
        follow_id = int(follow[1][2])
        buff, = _cells(skills[follow_id]['functions']['LogicFunc']['frames'][0]['operations'])
        if (row['group_at8'] != GROUP or row['byte_at28'] != rank
            or row['cdLength'] != 300000 or row['costMP'] != 0
            or row['selection']['method'] != 3 or row['selection']['distanceMax'] != 2500
            or summon[0] != 'CallPendantMonster' or args[8:] != ['EventSource','0','0','EventTarget','0']
            or start != ('CastSkill', ('EventSource','EventSource',str(router),'0','0'))
            or visual != ('CastSkill', ('EventSource','EventTag',str(visual_id),'0','0'))
            or follow != ('CastSkill', ('EventSource','EventTag',str(follow_id),'1200','0'))
            or not skills[visual_id]['behaviorID']
            or buff[0] != 'AddBuff' or buff[1][:2] != ('EventSource','EventTag')
            or buff[1][4:] != ('1','0','1','None')):
            raise ValueError('Peacock original ground route changed')
        blocked = []
        for check in row['functions']['NeedsStatusFunc']['frames']:
            condition, = _cells(check['conditions'])
            if (condition[0] != 'IsHaveBuff' or condition[1][:2] != ('EventSource','ID')
                or _cells(check['operations']) != [('BlockEvent', ('All',))]):
                raise ValueError('Peacock original cast gate changed')
            blocked.append(int(condition[1][2]))
        template = names[int(npc)]
        damage = damage_rows[follow_id + 1]
        radius = damage['selection']['range']
        if (damage['words'][0] != follow_id + 1 or damage['words'][24] != 5
                or damage['words'][25] <= 0 or not damage['behaviorID']
                or damage['selection']['modelType'] != 2 or not 0 < radius <= 2500):
            raise ValueError('Peacock original damage family changed')
        # 淬羽之光's current client tooltip gives 1.5/2.5/3.5s after the chant.
        # The original silent trigger Buff remains active 500ms longer.
        damage_lifetime = 1500 if rank < 12 else 2500 if rank < 16 else 3500
        if int(buff[1][3]) != damage_lifetime+500:
            raise ValueError('Peacock original follow-up lifetime changed')
        for skill in (root, *target):
            if bindings[skill]['native_cd_ms'] != int(row['cdLength']):
                raise ValueError('Peacock original cooldown duration changed')
        if target and any(not any(g['id']==120 and g['duration_ms']==row['cdLength'] for g in bindings[skill]['groups'])
                          for skill in (root, *target)):
            raise ValueError('Peacock original shared cooldown group changed')
        ranks[rank] = GroundRank(root, int(npc), template['szName'], int(template['nLevel']),
                                 int(args[6]), int(args[7]), visual_id, int(buff[1][2]),
                                 int(buff[1][3]), damage_lifetime, int(follow[1][3]), 2500, int(row['cdLength']),
                                 target[0] if target else None,
                                 rank < 20, tuple(blocked), damage['id'], tuple(damage['words']), radius)
    if {plan.root for plan in ranks.values()} | {GROUP} != CAST_IDS:
        raise ValueError('Peacock original request IDs changed')
    return ranks


class GroundCast:
    """One ground query and summon per socket. All replies use the normal poll."""

    def __init__(self, coordinator, terrain, emit, *, clock=time.monotonic):
        self.c = coordinator
        self.terrain = terrain
        self.emit = emit
        self.clock = clock
        self.pending = None
        self.summon = None
        self.cooldowns = {}
        self.seen = {}
        self.serial = 0

    def _scope(self):
        c = self.c
        if not c.scene_ready or not c.role or not c.npcs or len(c.active) < 3:
            return None
        return c.role['actor_id'], c.npcs.map_id, c.npcs.scene, c.instance_id

    def _sample(self, scope):
        return self.terrain.player_sample(scope[2], scope[0], scope[1]) if self.terrain else None

    def _owned_rank(self):
        state = self.c.active[2].store.state
        rank = state.shenbing['rows'].get(13, {}).get('level', 0)
        plan = ground_ranks().get(rank) if 8 <= rank <= 32 else None
        return plan if plan and plan.root in self.c.profile.get('_shenbing_skills', ()) else None

    def _rank(self):
        state = self.c.active[2].store.state
        plan = self._owned_rank()
        if plan is None:
            raise ValueError('孔雀翎地面招式尚未解锁')
        if state.powers[0][0] <= 0:
            raise ValueError('角色已重伤')
        if state.travel.get('pending') is not None:
            raise ValueError('正在切换地图')
        return plan

    def effective_cooldown_ms(self, plan):
        try:
            ov = self.c.active[2].store.state.travel.get('skill_cd_overrides', {}).get('peacock')
        except Exception:
            ov = None
        if type(ov) is int and ov >= 0:
            return ov * 1000
        return plan.cooldown

    def cooldown_update(self, plan, remaining, total=None):
        bindings = cooldown_bindings()
        ids = [GROUP, plan.root]
        if plan.target_root is not None:
            if TARGET_GROUP != plan.target_root and TARGET_GROUP not in ids:
                ids.append(TARGET_GROUP)
            if plan.target_root not in ids:
                ids.append(plan.target_root)
        tot = plan.cooldown if total is None else max(remaining, total if total > 0 else plan.cooldown)
        return build_cooldown_instance(CooldownRow(1, bindings[sid]['cd_id'], remaining, tot)
                                       for sid in ids)

    def _sync_active_cooldowns(self, cd_ms):
        for owner in (getattr(self.c, 'dungeon', None), getattr(self.c, 'world_mobs', None)):
            cds = getattr(owner, 'cooldowns', None)
            if cds is None:
                continue
            keys = (('shenbing-active-group', 120), *TARGET_ROOTS.values())
            if cd_ms <= 0:
                for key in keys:
                    cds.pop(key, None)
            else:
                cap = owner.clock() + cd_ms / 1000
                for key in keys:
                    if cds.get(key, 0) > cap:
                        cds[key] = cap

    def clear_cooldown(self, actor):
        self.cooldowns.pop(actor, None)
        self._sync_active_cooldowns(0)
        plan = self._owned_rank()
        return [self.cooldown_update(plan, 0)] if plan else []

    def apply_cd_override(self, actor):
        plan = self._owned_rank()
        if not plan:
            return []
        cd_ms = self.effective_cooldown_ms(plan)
        self._sync_active_cooldowns(cd_ms)
        if cd_ms <= 0:
            self.cooldowns.pop(actor, None)
            return [self.cooldown_update(plan, 0)]
        now = self.clock()
        rem_ms = math.ceil((self.cooldowns.get(actor, 0) - now) * 1000)
        if rem_ms > cd_ms:
            self.cooldowns[actor] = now + cd_ms / 1000
            return [self.cooldown_update(plan, cd_ms, total=cd_ms)]
        if rem_ms > 0:
            return [self.cooldown_update(plan, rem_ms, total=max(cd_ms, rem_ms))]
        return [self.cooldown_update(plan, 0)]

    def sync_cooldown(self):
        scope = self._scope()
        if scope is None:
            return []
        remaining = math.ceil((self.cooldowns.get(scope[0], 0) - self.clock()) * 1000)
        if remaining <= 0:
            return []
        plan = self._owned_rank()
        return [self.cooldown_update(plan, min(remaining,plan.cooldown))] if plan else []

    def _check_point(self, scope, plan, point):
        sample = self._sample(scope)
        if not sample or point['terrain_layer'] != sample['position'][3]:
            raise ValueError('无法确认当前地面位置')
        if math.hypot(point['x'] - sample['physical_position'][0],
                      point['y'] - sample['physical_position'][1]) > plan.reach:
            raise ValueError('目标落点超出施放距离')
        if plan.ground_only:
            air = project_air({'scope': scope}, sample).get('original_native_is_air')
            facts = self.c.skill_facts
            height = facts.height(scope, sample) if air is None and facts else None
            if air is True or height is not None and height > 60:
                raise ValueError('请在地面施放孔雀翎')
        entry = self.c.active[0].entry_skills
        if entry and entry.state and entry.scope == scope and any(
                entry._buff(entry.state, scope[0], bid, self.clock()) for bid in plan.excluded_buffs):
            raise ValueError('当前状态无法施放孔雀翎')
        return sample

    def _reject(self, spell, flow, reason):
        self.emit('shenbing_ground_rejected', spell=spell, flow=flow, reason=str(reason))
        return [build_cast_failure(spell, flow),
                build_system_chat('【孔雀翎】' + str(reason), server_time=int(time.time()))]

    def handle(self, mid, packet):
        if mid != 0x172 or len(packet) < 39:
            return None
        spell = int.from_bytes(packet[32:36], 'big')
        # Type2 is the original explicit ground point. The independent rank
        # 28+ unit-target skills continue through the regular Entry owner.
        if packet[38] != 2 or spell not in CAST_IDS:
            return None
        scope = self._scope()
        if scope is None or int.from_bytes(packet[16:24], 'big') != scope[0]:
            return []
        flow = int.from_bytes(packet[36:38], 'big')
        key = scope, flow
        if key in self.seen or self.pending and self.pending['key'] == key:
            return []
        try:
            request = decode_cast_request(packet)
            plan = self._rank()
            if spell not in (GROUP, plan.root):
                raise ValueError('快捷栏里的孔雀翎等级已变更，请重新放置技能')
            if self.pending:
                raise ValueError('孔雀翎正在确认落点')
            rem = self.cooldowns.get(scope[0], 0) - self.clock()
            if rem > 0:
                return [*self._reject(spell, flow, f'孔雀翎尚在冷却（剩余{math.ceil(rem)}秒）'),
                        self.cooldown_update(plan, min(math.ceil(rem * 1000), plan.cooldown))]
            if not math.isfinite(request['caster_direction']):
                raise ValueError('施放方向无效')
            point = decode_point(request)
            sample = self._check_point(scope, plan, point)
            terrain_point = dict(key='peacock', x=point['x'], y=point['y'], layer=point['terrain_layer'])
            ticket = self.terrain.request(scope[2], scope[0], scope[1], [terrain_point], sample['position'][2])
            if ticket is None:
                raise ValueError('暂时无法读取技能落点')
        except ValueError as error:
            return self._reject(spell, flow, error)
        self.pending = dict(key=key, spell=spell, request=request, plan=plan, point=point,
                            ticket=ticket, scope=scope)
        return []

    def poll(self):
        if not self.pending and not self.summon:
            return []
        scope = self._scope()
        now = self.clock()
        packets = []
        if self.summon:
            summon = self.summon
            if scope != summon['scope']:
                self.summon = None
            elif now >= summon['expires']:
                packets.append(build_npc_leave(summon['actor']))
                self.summon = None
            elif now >= summon['follow_at']:
                if summon['follow'] is not None:
                    packets.append(summon['follow'])
                    summon['follow'] = None
                while (summon['pulse'] < PULSE_COUNT and now >= summon['pulse_at']
                       and now < summon['damage_until']):
                    from native_shenbing_ground_damage import pulse
                    try:
                        packets.extend(pulse(self.c, summon))
                    except OSError as error:
                        self.emit('shenbing_ground_damage_retry', actor=summon['actor'], reason=str(error))
                        summon['pulse_at'] = now+.25
                        break
                    else:
                        summon['pulse'] += 1
                        interval = summon['plan'].damage_lifetime / 1000 / PULSE_COUNT
                        summon['pulse_at'] = summon['follow_at']+summon['pulse']*interval
        job = self.pending
        if not job:
            return packets
        if scope != job['scope']:
            self.pending = None
            return packets
        answer = self.terrain.take(job['ticket'])
        if answer is None:
            return packets
        self.pending = None
        spell, flow = job['spell'], job['request']['request_flow']
        try:
            plan = self._rank()
            if plan != job['plan']:
                raise ValueError('孔雀翎等级已变更')
            sample = self._check_point(scope, plan, job['point'])
            ground = answer['points'][0] if answer.get('points') else {}
            if not ground.get('ok'):
                raise ValueError('所选位置没有可用地面')
            if math.dist(sample['physical_position'],
                         (job['point']['x'], job['point']['y'], ground['physical_z'])) > plan.reach:
                raise ValueError('目标落点超出施放距离')
            packets.extend(self._cast(job, ground, now))
        except ValueError as error:
            packets.extend(self._reject(spell, flow, error))
        return packets

    def _cast(self, job, ground, now):
        plan, scope, request = job['plan'], job['scope'], job['request']
        flow = request['request_flow']
        self.serial += 1
        key = f"peacock:{self.c.session_nonce}:{self.serial}".encode()
        actor = (2 << 48) | int.from_bytes(sha256(key).digest()[:6], 'big')
        point = job['point']
        direction = request['caster_direction']
        # Dynamic summons use the default native NPC placement ID. The local
        # 64-bit dungeon ID stays in scope for cast, follow-up and cleanup.
        spawn = build_npc_spawn(NpcSpawn(actor, plan.npc, point['x'], point['y'],
            ground['wire_z'], layer=point['terrain_layer'], name=plan.name, direction=direction,
            level=plan.level))
        ack = build_cast_visual_probe(job['spell'], scope[0], flow, routine=1,
                                      caster_direction=direction)
        # The original CastSkill targets EventTag, the placed summon, from
        # EventSource. Native attacker animation belongs to the player;
        # defender effects belong to the placed summon.
        visual = _targeted_visual(plan.visual, scope[0], (actor,), flow, direction)
        warning = build_buff_add(actor, plan.warning, scope[0], 1, plan.lifetime)
        follow = build_buff_add(actor, plan.followup_buff, scope[0], 2, plan.followup_lifetime)
        cd_ms = self.effective_cooldown_ms(plan)
        cooldown = self.cooldown_update(plan, cd_ms, total=cd_ms if cd_ms > 0 else plan.cooldown)
        if cd_ms > 0:
            self.cooldowns[scope[0]] = now + cd_ms / 1000
        else:
            self.cooldowns.pop(scope[0], None)
        self.seen[job['key']] = True
        if len(self.seen) > 256:
            self.seen.pop(next(iter(self.seen)))
        follow_at = now + plan.delay / 1000
        self.summon = dict(scope=scope, actor=actor, expires=now + plan.lifetime / 1000,
                           follow_at=follow_at, follow=follow, plan=plan, flow=flow, direction=direction,
                           position=(point['x'],point['y'],ground['physical_z'],point['terrain_layer']),
                           pulse=0, pulse_at=follow_at, damage_until=follow_at+plan.damage_lifetime/1000)
        self.emit('shenbing_ground_cast_committed', spell=job['spell'], root=plan.root, flow=flow,
                  template=plan.npc, target=[point['x'],point['y'],ground['wire_z']],
                  visual=plan.visual, delay_ms=plan.delay, damage_duration_ms=plan.damage_lifetime,
                  damage_radius=plan.radius, damage_hits=PULSE_COUNT, cooldown_ms=cd_ms)
        return [ack, spawn, warning, visual, cooldown]
