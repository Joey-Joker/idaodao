"""太白醉侠召唤与由实际角色伤害汇总的驻地首领。"""
import copy
from contextlib import nullcontext
import hashlib
import math
import random
from dataclasses import dataclass

import family_dkp
import family_drunk_protocol as wire
import family_drunk_state as state
import family_free_war as free_war
from family_protocol import LOCAL_REJECT
from intro_protocol import build_generic_event
from native_dungeon_packets import build_same_scene_revive
from native_family import HOME_MAP, active_home, formal_home_member
from native_family_npc_combat import strike
from native_purchase_store import Offer, PurchaseError, purchase_save_guard, transaction_lock
from native_social import SocialError
from native_system_chat import build_system_chat
from static.dungeons.designer_event_protocol import actor_membership, full_data
from weekly_calendar_state import week_start

DRUNK_BASIC = 71139
EVENT_ID = 17093
VISIT_UI_EVENT = 70001
START_PANEL = 100


@dataclass(frozen=True)
class BossView:
    token: str
    started: int
    tier: int
    point: dict
    definition: dict
    hp: tuple
    dingli: tuple

    @property
    def key(self):
        return str(self.point['point_id'])


class FamilyDrunk:
    def __init__(self, coordinator, mall, role, emit, *, lingshi=None):
        self.c, self.mall, self.role, self.emit = coordinator, mall, role, emit
        self.store = mall.store
        self.scope = None
        self.next_poll = 0
        self.last_store = None
        self.counter_scope = None
        self.counter_damage = (0, 0)
        self.counter_active = False
        self.counter_ready = 0
        self.counter_flow = 0
        self.counter_rng = random.Random()
        self.recovery_retry_at = 0
        self.shown_free_war_ward = 0
        self.next_award = 0
        self.reward_blocked = None
        self.panel = None
        self.visit_panel = None
        from native_family_drunk_mail import FamilyDrunkMail
        self.mailbox = FamilyDrunkMail(coordinator, mall, role, emit, lingshi=lingshi)

    def _chat(self, message):
        return build_system_chat(message, server_time=int(self.store.wall_clock()))

    def _summon(self, raw):
        family = active_home(self.c)
        if family is None:
            raise SocialError('请进入本帮驻地后召唤太白醉侠。')
        info = self.c.social.family_for(self.mall.actor)
        if info is None or info['leader'] != self.mall.actor:
            raise SocialError('只有帮主可以召唤太白醉侠。')
        previous = self.store.state.social['drunk_challenge']['summon']
        request = hashlib.sha256(self.mall.nonce.encode() + raw).hexdigest()
        if previous is not None and previous['family'] == family and previous['request'] == request:
            return [wire.summon_packet()]
        if info['level'] < state.MIN_FAMILY_LEVEL:
            raise SocialError('帮派达到2级后可召唤太白醉侠。')
        now = int(self.store.wall_clock())
        if not state.summon_allowed(now):
            raise SocialError('太白醉侠可在北京时间每天20:31至23:45召唤。')
        if previous is not None and previous['family'] == family and week_start(previous['started']) == week_start(now):
            raise SocialError('本帮本周已召唤过太白醉侠。')
        if self.c.world_mobs is None:
            raise SocialError('当前驻地战斗服务尚未就绪。')
        total = sum(self.c.social.wine_scores(family).values())
        tier = sum(total >= row['score'] for row in state.resources()['bosses'])
        if tier == 0:
            raise SocialError(f'本帮醉侠积分为 {total} 点，达到 5000 点可开始挑战。')
        proposed = copy.deepcopy(self.store.state)
        proposed.social['drunk_challenge']['summon'] = dict(family=family, started=now, tier=tier,
                                                           level=self.role['level'], request=request)
        self.store._commit(proposed)
        self.next_poll = 0
        self.emit('family_drunk_summoned', actor=self.mall.actor, family=family, tier=tier, score=total)
        return [wire.summon_packet(), self._chat('太白醉侠已现身。前往驻地演武场（511，1335）挑战。')]

    def active_visit(self):
        context = self.c.instances.context
        if (self.c.scene_ready and context is not None and 'drunk_visit' in context
                and context['phase'] == 'active' and self.store.state.travel['pending'] is None):
            if self.c.social.membership(self.mall.actor)['family_id'] == context['drunk_visit']['home']:
                return context
        return None

    def cancel_closed_visit(self):
        travel = self.store.state.travel
        context, pending = travel.get('instance'), travel['pending']
        if context is None or pending is None or 'drunk_visit' not in context or context['admission'] != pending['token']:
            return None
        if 'party' in context['drunk_visit']:
            return None
        with self.c.social.lock, transaction_lock(self.store):
            summon, damage = self.c.social.drunk_encounter(context['id'])
            if (summon is not None and summon['started'] == context['drunk_visit']['started']
                    and state.open_encounter(summon, damage, self.store.wall_clock())):
                return None
            try:
                self.store.assert_current_save()
                packets = self.c.travel.cancel_pending()
            except (OSError, PurchaseError) as error:
                self.emit('family_drunk_visit_cancel_failed', actor=self.mall.actor, reason=str(error))
                return []
        return [*packets, self.mall.money(), self._chat('目标醉侠场次已结束，碎银和挑战次数已退回。')]

    def stage_party_load(self, raw):
        if state.pending_party(self.store.state.travel) is None:
            return False
        return self.c.team.registry.drunk_visits.stage_load(self, raw)

    def _start_visit(self, target, raw):
        from native_raid_team import RaidTeam

        instances = self.c.instances
        if instances._seen(raw):
            return []
        own = formal_home_member(self.c)
        if own is None:
            return [wire.challenge_result(error=-52371)]
        if target == own:
            return [wire.challenge_result(error=-52369)]
        team = self.c.team
        room = None
        if isinstance(team, RaidTeam):
            with team.registry.lock:
                team_id, _ = team.own_membership()
                if team_id:
                    room = team.registry.room_snapshot(team_id)
        if room is not None and room['team_type'] == 2:
            return [wire.challenge_result(error=-52365)]
        if room is not None and room['leader'] != self.mall.actor:
            return [wire.challenge_result(error=-52366)]
        if not self.store.state.powers[0][0] or self.c.world_mobs is None:
            return [wire.challenge_result(error=LOCAL_REJECT)]
        now = int(self.store.wall_clock())
        visits = state.weekly_visits(self.store.state.social['drunk_challenge'], now)
        error = state.admission_error(visits, target, now)
        if error:
            return [wire.challenge_result(error=error)]
        participants = len(room['members']) if room is not None else 1
        if participants > 1:
            progress = self.c.social.drunk_party_progress(own, room['members'])
            if progress is None:
                return [wire.challenge_result(error=-52370)]
            if any(map_id != HOME_MAP or not room['member_readiness'][actor]
                   for actor, map_id, _, _ in room['scopes']):
                return [wire.challenge_result(error=-52371)]
            if any(instance != own for _, _, _, instance in room['scopes']):
                return [wire.challenge_result(error=-52374)]
            for player in progress:
                error = state.admission_error(state.weekly_visits(player, now), target, now)
                if error:
                    return [wire.challenge_result(error=error)]
        summon, damage = self.c.social.drunk_encounter(target)
        if not state.open_encounter(summon, damage, now):
            return [wire.challenge_result(error=LOCAL_REJECT), self._chat('该帮派当前没有开放的醉侠场次。')]
        cost = state.CROSS_COSTS[len(visits)]
        if participants > 1:
            return team.registry.drunk_visits.start(self, room, own, summon, cost, raw, now)
        if isinstance(team, RaidTeam):
            registry = team.registry
            if registry.scene_population(HOME_MAP, target) + registry.drunk_visits.reserved_slots(target) >= state.CROSS_CAPACITY:
                return [wire.challenge_result(error=-52373)]
        return instances.enter_drunk_visit(raw, summon, cost)

    def _leave_visit(self, raw, *, expired=False):
        visit = self.active_visit()
        if visit is None:
            return [] if self.store.state.travel['pending'] else [wire.challenge_quit_result(LOCAL_REJECT)]
        world = self.c.world_mobs
        if not expired and (not self.store.state.powers[0][0] or (world is not None
                and self.counter_scope is not None and self.counter_scope[0] == world.scene
                and world.clock() < self.counter_ready)):
            return [wire.challenge_quit_result(LOCAL_REJECT), self._chat('请先退出战斗状态。')]
        return self.c.instances.leave_drunk_visit(raw)

    def handle_request(self, mid, raw):
        if mid not in (wire.DAMAGE_REQ, wire.SCORE_REQ, wire.SUMMON_REQ, wire.CHALLENGE_LIST_REQ,
                       wire.CHALLENGE_REQ, wire.CHALLENGE_QUIT_REQ):
            return self.mailbox.handle_request(mid, raw)
        try:
            family = wire.check_request(mid, raw, self.mall.actor)
        except ValueError:
            return []
        if mid == wire.CHALLENGE_LIST_REQ:
            own = active_home(self.c)
            now = int(self.store.wall_clock())
            visits = state.weekly_visits(self.store.state.social['drunk_challenge'], now)
            selected = int(visits[0]['encounter'][:16], 16) if visits else 0
            targets = self.c.social.drunk_challenge_targets(own, now, selected) if own else None
            if targets is None:
                return [wire.challenge_list_packet(error=-52371)]
            rows, name = targets
            cost = (*state.CROSS_COSTS, 0)[len(visits)]
            return [wire.challenge_list_packet(cost, rows if cost else (), selected=selected, name=name)]
        if mid in (wire.CHALLENGE_REQ, wire.CHALLENGE_QUIT_REQ):
            try:
                from native_raid_team import RaidTeam

                team = self.c.team
                registry_lock = team.registry.lock if isinstance(team, RaidTeam) else nullcontext()
                with registry_lock, self.c.social.lock, transaction_lock(self.store):
                    self.store.assert_current_save()
                    return self._start_visit(family, raw) if mid == wire.CHALLENGE_REQ else self._leave_visit(raw)
            except (OSError, ValueError) as error:
                failure = (wire.challenge_result(error=LOCAL_REJECT) if mid == wire.CHALLENGE_REQ
                           else wire.challenge_quit_result(LOCAL_REJECT))
                reason = '跨帮挑战记录保存失败。' if isinstance(error, OSError) else str(error)
                return [failure, self._chat(reason)]
        if mid == wire.DAMAGE_REQ:
            board = self.c.social.drunk_damage_board(family, int(self.store.wall_clock()), self.active_visit())
            if board is None:
                return [wire.damage_packet(error=LOCAL_REJECT)]
            family, name, rows, outside, visitor = board
            return [wire.damage_packet(family, name, rows, outside=outside, visitor=visitor)]
        if mid == wire.SCORE_REQ:
            family = self.c.social.membership(self.mall.actor)['family_id']
            return [wire.score_packet(self.c.social.wine_scores(family)) if family else wire.score_packet({}, error=LOCAL_REJECT)]
        try:
            with self.c.social.lock:
                self.c.social._current_save()
                return self._summon(raw)
        except (SocialError, OSError) as error:
            reason = '召唤记录保存失败。' if isinstance(error, OSError) else str(error)
            return [wire.summon_packet(LOCAL_REJECT), self._chat(reason)]

    def _view(self, family, *, now=None):
        if now is None:
            now = self.store.wall_clock()
        summon, damage = self.c.social.drunk_encounter(family)
        if summon is None or not summon['started'] <= now < summon['started'] + state.STAY_SECONDS:
            return None
        point, definition = state.materialize(summon['tier'], summon['level'])
        maximum = definition['hp']
        dingli_max = int(definition['attributes']['nMAX_DINGLI'])
        hp = max(0, maximum - sum(row[0] for row in damage.values()))
        dingli = max(0, dingli_max - sum(row[1] for row in damage.values()))
        return BossView(state.token(summon), summon['started'], summon['tier'], point, definition,
                        (hp, maximum), (dingli, dingli_max))

    def close_scene(self):
        packets = []
        if self.panel is not None:
            packets.append(actor_membership(self.mall.actor, EVENT_ID, leave=True))
        if self.visit_panel is not None:
            packets.append(actor_membership(self.mall.actor, VISIT_UI_EVENT, leave=True))
        self.panel = None
        self.visit_panel = None
        return packets

    def _track(self, world, view):
        if self.active_visit() is not None:
            return []
        if view is None or not view.hp[0]:
            return self.close_scene()
        sample = world._sample()
        from native_world_mob_runtime import VIEW_RADIUS
        p = view.point
        if sample is None:
            return []
        if p['layer'] != sample['position'][3]:
            return self.close_scene()
        x, y, _ = sample['physical_position']
        if (p['x'] - x)**2 + (p['y'] - y)**2 > VIEW_RADIUS**2:
            return self.close_scene()
        tracking = (world.scene, view.token)
        if self.panel == tracking:
            return []
        remaining = max(0, math.ceil(view.started + state.STAY_SECONDS - self.store.wall_clock()))
        packets = self.close_scene() + self.c.family_brewing.close_tracking()
        self.panel = tracking
        return [*packets, full_data(EVENT_ID, view.started, event_ints=(0, remaining + 1, *([0] * 30))),
                actor_membership(self.mall.actor, EVENT_ID), build_generic_event(0, EVENT_ID, START_PANEL)]

    def _settle_award(self):
        now = self.store.mono_clock()
        if not self.c.scene_ready or now < self.next_award:
            return []
        with self.c.social.lock, transaction_lock(self.store), purchase_save_guard:
            progress = self.store.state.social['drunk_challenge']
            pending = sorted(progress['damage'].keys() - set(progress['claimed']))
            if not pending:
                return []
            self.next_award = now + 1
            prize = next(iter(self.c.social.drunk_prizes(pending).items()), None)
            if prize is None:
                return []
            key, (tier, quick, contributors, ended, family) = prize
            boxes = (state.CHALLENGE_BOXES[tier - 1], state.QUICK_BOXES[tier - 1]) if quick else (state.CHALLENGE_BOXES[tier - 1],)
            try:
                self.c.social._current_save()
                proposed = copy.deepcopy(self.store.state)
                for template in boxes:
                    offer = Offer(f'family.drunk.{template}', template, 1, 'points', 0, 1)
                    self.store._offer(offer)
                    self.store._deliver(proposed, offer, 1)
                proposed.social['drunk_challenge']['claimed'].append(key)
                if self.mall.actor in contributors:
                    family_dkp.record(proposed.social, int(key[:16], 16), family_dkp.DRUNK, 1, ended, family=family)
                packets = self.mall.snapshot_packets(proposed)
                self.store._commit(proposed)
            except PurchaseError as error:
                if str(error) != 'Bag is full':
                    raise
                if self.reward_blocked == key:
                    return []
                self.reward_blocked = key
                return [self._chat('背包空间不足。醉侠礼盒将在腾出空间后发放。')]
            except (OSError, SocialError) as error:
                self.emit('family_drunk_award_pending', actor=self.mall.actor, encounter=key, reason=str(error))
                return []
        self.reward_blocked = None
        self.mall._restore()
        self.emit('family_drunk_awarded', actor=self.mall.actor, encounter=key, tier=tier, quick=quick, templates=boxes)
        message = '获得醉侠挑战礼盒和醉侠挑战限时礼盒。' if quick else '获得醉侠挑战礼盒。'
        return [*packets, self._chat(message)]

    def poll(self):
        from native_raid_team import RaidTeam

        team = self.c.team
        packets = team.registry.drunk_visits.poll(self) if isinstance(team, RaidTeam) else []
        packets.extend([*self._revive(), *self.sync_free_war_ward(), *self._settle_award()])
        visit = self.active_visit()
        if visit is not None:
            if self.store.wall_clock() >= visit['created'] + state.STAY_SECONDS:
                try:
                    with self.c.social.lock, transaction_lock(self.store):
                        self.store.assert_current_save()
                        return [*packets, *self._leave_visit(b'drunk-visit-expired', expired=True)]
                except (OSError, PurchaseError) as error:
                    self.emit('family_drunk_visit_return_failed', actor=self.mall.actor, reason=str(error))
                    return packets
            if self.visit_panel != visit['admission']:
                packets.append(actor_membership(self.mall.actor, VISIT_UI_EVENT))
                self.visit_panel = visit['admission']
        world = self.c.world_mobs
        scope = (world.drunk_scope or world.family_scope) if world is not None else None
        if scope is None:
            self.scope = None
            return [*packets, *self.close_scene()]
        family = visit['id'] if visit is not None else active_home(self.c)
        if family != scope[1]:
            self.scope = None
            return [*packets, *self.close_scene(), *world.set_family_drunk(None)]
        now = self.store.mono_clock()
        if scope == self.scope and self.last_store is self.store.state and now < self.next_poll:
            return [*packets, *self._track(world, world.family_drunk)]
        self.scope, self.last_store = scope, self.store.state
        self.next_poll = now + 0.5
        old = world.family_drunk
        view = self._scoped_boss(world)
        packets.extend(world.set_family_drunk(view))
        packets.extend(self._track(world, view))
        if old is not None and old.hp[0] and view is not None and view.token == old.token and not view.hp[0]:
            packets.append(self._chat('太白醉侠已被击败。'))
        return packets

    def _scoped_boss(self, world, *, now=None):
        if now is None:
            now = self.store.wall_clock()
        if world.drunk_scope is None:
            return self._view(world.family_scope[1], now=now)
        visit = self.active_visit()
        if visit is None or now >= visit['created'] + state.STAY_SECONDS:
            return None
        view = self._view(visit['id'], now=now)
        receipt = self.store.state.social['drunk_challenge']['visits'][visit['admission']]
        return view if view is not None and view.token == receipt['encounter'] else None

    def _saved_damage(self, world, key):
        progress = self.store.state.social['drunk_challenge']
        if world.drunk_scope is not None:
            return progress['visits'][self.c.instances.context['admission']]['damage']
        return progress['damage'].get(key)

    def counterattack(self, world, sample):
        view = world.family_drunk
        scope_key = (world.scene, view.token)
        personal = tuple(self._saved_damage(world, view.token) or (0, 0))
        now = world.clock()
        if self.counter_scope != scope_key:
            self.counter_scope, self.counter_damage = scope_key, personal
            self.counter_active, self.counter_ready = False, 0
        elif personal != self.counter_damage:
            self.counter_damage, self.counter_active = personal, True
        if not self.counter_active or not self.store.state.powers[0][0] or now < self.counter_ready:
            return []
        instance = world.entries.get(view.key)
        if instance is None or not instance['alive'] or instance['actor'] not in world.visible:
            return []

        def still_active():
            current = self._scoped_boss(world)
            return current is not None and current.token == view.token and bool(current.hp[0])

        flow = self.counter_flow + 1
        rng = copy.deepcopy(self.counter_rng)
        result = strike(world, sample, instance['actor'], DRUNK_BASIC, now, flow, rng,
                        event='family_drunk', encounter=view.token, confirm=still_active)
        if result is None:
            return []
        packets, self.counter_ready, killed = result
        if packets:
            self.counter_rng, self.counter_flow = rng, flow
        if killed:
            self.counter_active = False
        return packets

    def _revive(self):
        social = self.store.state.social
        at = max(social['drunk_challenge']['revive_at'], social['haihe_revive_at'], social['feitian_revive_at'],
                 social['xiaoye_revive_at'], social['league_revive_at'], social['free_war_revive_at'],
                 social['manor_revive_at'])
        now = self.store.mono_clock()
        if not at or not self.c.scene_ready or self.store.wall_clock() < at or now < self.recovery_retry_at:
            return []
        position = None
        league_defeat = False
        if not self.store.state.powers[0][0]:
            league_defeat = bool(social['league_revive_at'])
            npcs = self.c.npcs
            travel = self.store.state.travel
            scene = travel['instance']
            if (social['manor_revive_at'] and scene and 'manor_match' in scene and scene['phase'] == 'active'
                    and not travel['pending'] and npcs.map_id == scene['map_id']):
                from family_manor_battle import CombatSide, destination
                side = CombatSide.from_context(scene)
                target = destination(side.site, side.side, revive=True)
                position = tuple(target[axis] for axis in ('x', 'y', 'z', 'layer'))
            else:
                if npcs.terrain is None:
                    return []
                sample = npcs.terrain.player_sample(npcs.scene, self.mall.actor, npcs.map_id)
                if (sample is None and league_defeat and scene and 'league_match' in scene
                        and scene['phase'] == 'active' and not travel['pending'] and npcs.map_id == scene['map_id']):
                    sample = npcs.terrain.player_sample(npcs.scene, self.mall.actor, npcs.map_id, fresh=False)
                if sample is None:
                    return []
                position = (*map(round, sample['physical_position']), sample['position'][3])
        try:
            packets = self._finish_recovery(position)
        except OSError as error:
            self.recovery_retry_at = now + 1
            self.emit('family_drunk_recovery_save_failed', actor=self.mall.actor, reason=str(error))
            return []
        if league_defeat and self.c.world_mobs is not None:
            crew = self.c.world_mobs.league_cannons
            if crew is not None:
                return [*crew.release(), *packets]
        return packets

    def recover_login(self):
        social = self.store.state.social
        if (social['drunk_challenge']['revive_at'] or social['haihe_revive_at']
                or social['feitian_revive_at'] or social['xiaoye_revive_at'] or social['league_revive_at']
                or social['free_war_revive_at'] or social['manor_revive_at']):
            self._finish_recovery()

    def sync_free_war_ward(self, *, leaving=False):
        current = 0
        social = self.store.state.social
        if (not leaving and social['free_war_ward'] is not None and self.c.scene_ready
                and not self.c.instance_id and self.store.state.powers[0][0]):
            now_ms = int(self.store.wall_clock()*1000)
            current = free_war.active_ward(social, self.c.npcs.map_id, now_ms)
        previous = self.shown_free_war_ward
        if current == previous:
            return []
        self.shown_free_war_ward = current
        packets = [free_war.ward_packet(self.mall.actor, previous)] if previous else []
        if current:
            packets.append(free_war.ward_packet(self.mall.actor, current, now_ms=now_ms))
        return packets

    def _finish_recovery(self, position=None):
        proposed = copy.deepcopy(self.store.state)
        war_defeat = bool(proposed.social['free_war_revive_at'])
        proposed.social['drunk_challenge']['revive_at'] = 0
        proposed.social['haihe_revive_at'] = 0
        proposed.social['feitian_revive_at'] = 0
        proposed.social['xiaoye_revive_at'] = 0
        proposed.social['league_revive_at'] = 0
        proposed.social['manor_revive_at'] = 0
        proposed.social['free_war_revive_at'] = 0
        proposed.social['free_war_stats']['pending'].clear()
        defeated = not proposed.powers[0][0]
        if defeated:
            for index in (0, 1):
                maximum = proposed.powers[index][1]
                proposed.powers[index] = (maximum, maximum)
            if (war_defeat and position is not None and not self.c.instance_id
                    and (map_id := self.c.npcs.map_id) in free_war.public_maps()):
                proposed.social['free_war_ward'] = free_war.revive_ward(map_id, int(self.store.wall_clock()*1000))
        maximum = max(0, self.c.profile['fight'][62])
        dingli = (maximum, maximum)
        packets = (build_same_scene_revive(self.mall.actor, hp=proposed.powers[0], mp=proposed.powers[1],
                                          dingli=dingli, position=position) if position is not None else [])
        with transaction_lock(self.store):
            self.store.assert_current_save()
            self.store._commit(proposed)
        self.mall._restore()
        if defeated:
            self.c.active[1].bag.effect_handler.powers[3] = dingli
        if packets:
            self.c.movement.sampled = False
        return packets

    def damage_delta(self, owner, world):
        view = owner.family_drunk
        if view is None or world is None:
            return None
        entry = owner.entries.get(view.key)
        if entry is None:
            return None
        actor = entry['actor']
        before = owner.state['mobs'].get(actor)
        after = world['mobs'].get(actor)
        if before is None or after is None or not before['alive']:
            return None
        prior = (before['hp'][0], before['dingli'][0])
        result = (after['hp'][0], after['dingli'][0])
        delta = tuple(max(0, a - b) for a, b in zip(prior, result))
        return (view, (actor, prior, result), delta) if any(delta) else None

    def capture(self, owner, proposed, world):
        candidate = self.damage_delta(owner, world)
        if candidate is None:
            return False
        view, hit, delta = candidate
        now = int(self.store.wall_clock())
        current = self._scoped_boss(owner, now=now)
        if current is None or current.token != view.token or not current.hp[0]:
            return False
        delta = (min(delta[0], current.hp[0]), min(delta[1], current.dingli[0]))
        if not any(delta):
            return False
        progress = proposed.social['drunk_challenge']
        visit_key = self.c.instances.context['admission'] if owner.drunk_scope is not None else None
        if delta[0]:
            state.add_rank_damage(progress, visit_key or view.token, delta[0], now)
        if owner.drunk_scope is not None:
            visit = progress['visits'][visit_key]
            after = [value + change for value, change in zip(visit['damage'], delta)]
            visit['damage'] = after
            if now < current.started + state.QUICK_SECONDS:
                visit['early'] += delta[0]
            world['family_drunk_commit'] = (view.token, hit, tuple(after))
            return True
        damages = progress['damage']
        before = damages.get(view.token, [0, 0])
        after = [value + change for value, change in zip(before, delta)]
        damages[view.token] = after
        contribution = progress['contributions'].setdefault(view.token, [current.tier, current.hp[1], 0])
        if now < current.started + state.QUICK_SECONDS:
            contribution[2] += delta[0]
        world['family_drunk_commit'] = (view.token, hit, tuple(after))
        return True

    def require_captured(self, owner, world):
        candidate = self.damage_delta(owner, world)
        if candidate is None:
            return
        view, hit, delta = candidate
        saved = self._saved_damage(owner, view.token)
        if saved is not None and world.get('family_drunk_commit') == (view.token, hit, tuple(saved)):
            return
        current = self._scoped_boss(owner)
        if (current is not None and current.token == view.token and current.hp[0]
                and (delta[0] or delta[1] and current.dingli[0])):
            raise ValueError('醉侠伤害未与战斗存档一同提交')
