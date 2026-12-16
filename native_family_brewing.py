"""驻地事件70001的原地图采集目标与角色周奖励。"""
import copy
import hashlib
from dataclasses import dataclass

import entity_protocol as wire
import family_brewing_state as state
import weekly_calendar_events
from family_wine_rewards import HELP_GIFT, WINE
from intro_protocol import build_generic_event
from native_family import active_home
from native_purchase_store import Offer, PurchaseError
from native_system_chat import build_system_chat
from skill_protocol import request_body
from static.dungeons.designer_event_protocol import actor_membership, full_data
from weekly_calendar_state import week_start

VIEW_RADIUS = 15000
EVENT_ID = 70001
BOUND_SILVER_PER_ROUND = 500000
TRACKED_TARGETS = {
    '10104529': ('驻地池塘', 681247, 680911),
    '2410003': ('驻地果园', 679781, 680919),
    '2410001': ('渡燕林', 679785, 680923),
    '10140019': ('码头附近', 679789, 680927),
    state.PIRATE: ('驻地广场', 679777, 680915),
}


@dataclass(frozen=True)
class Gathering:
    key: str
    finish_at: float


class FamilyBrewing:
    def __init__(self, coordinator, mall, role, emit):
        self.c, self.mall, self.role, self.emit = coordinator, mall, role, emit
        self.store = mall.store
        self.rules = state.resources()['templates']
        self.points = state.placements()
        self.scope = self.query = self.pending = None
        self.wave = self.tracked = None
        self.early = set()
        self.next_rotation = 0
        self.enrollment_retry = 0
        self.reward_check = None
        self.reward_retry = float('inf')
        self.ground, self.visible = {}, {}
        self.next_query = 0

    def _scope(self):
        family = active_home(self.c)
        if family is None or self.role['level'] < state.MIN_LEVEL:
            return None
        week = week_start(self.store.wall_clock())
        if self.store.state.social['brewing']['week'] > week:
            return None
        return self.c.npcs.scene, family, week

    def _chat(self, message):
        return build_system_chat(message, server_time=int(self.store.wall_clock()))

    def _phase(self, key, phase):
        kind, _ = self.points[key]
        rule = self.rules[kind]
        return wire.build_collect_phase(rule['cast'], self.mall.actor, self.visible[key], phase,
                                        rule['duration_ms'] if phase == 2 else 0)

    def _cancel(self, message=None):
        if self.pending is None:
            return []
        key = self.pending.key
        self.pending = None
        packets = [self._phase(key, 0x200), wire.build_activate_notify(self.visible[key], self.mall.actor, -1)]
        if message:
            packets.append(self._chat(message))
        return packets

    def close_scene(self):
        packets = self._clear_points()
        packets.extend(self.close_tracking())
        self.scope = self.wave = None
        self.early = set()
        self.next_rotation = 0
        self.enrollment_retry = 0
        self.reward_check = None
        return packets

    def _clear_points(self):
        packets = self._cancel()
        packets.extend(wire.build_leave(rid) for rid in self.visible.values())
        self.query = None
        self.ground.clear()
        self.visible.clear()
        self.next_query = 0
        return packets

    def observe_movement(self, movement):
        return self._cancel('移动中断了采集。') if movement.moving else []

    def observe_casts(self, packets):
        if self.pending is None:
            return []
        kind, _ = self.points[self.pending.key]
        cast = self.rules[kind]['cast']
        if any(len(p) >= 24 and int.from_bytes(p[4:8], 'big') == 0x15f
               and int.from_bytes(p[16:24], 'big') == self.mall.actor
               and int.from_bytes(p[12:16], 'big') != cast for p in packets):
            return self._cancel('施展武学中断了采集。')
        return []

    def _near(self, key, sample, radius):
        _, (_, x, y, layer, _) = self.points[key]
        return (sample is not None and key in self.ground and sample['position'][3] == layer
                and sum((a - b) ** 2 for a, b in zip(sample['physical_position'], (x, y, self.ground[key]))) <= radius ** 2)

    def _progress(self):
        progress = self.store.state.social['brewing']
        return progress if progress['week'] == self.scope[2] else state.initial(self.scope[2])

    def close_tracking(self):
        if self.tracked is None:
            return []
        self.tracked = None
        return [actor_membership(self.mall.actor, EVENT_ID, leave=True)]

    def _track(self, progress):
        wave = self.wave
        count = self._count(progress)
        helping = progress['rounds'] >= state.WEEKLY_ROUNDS
        projection = (wave.key, helping, count, wave.finishers, wave.start)
        if projection == self.tracked:
            return []
        slots = (count, *([0] * 39))
        event_ints = (*([0] * 15), wave.finishers, *([0] * 16))
        packets = [full_data(EVENT_ID, wave.start // 1000,
                             actor_progress=(self.mall.actor, slots), event_ints=event_ints)]
        if self.tracked is None:
            packets.append(actor_membership(self.mall.actor, EVENT_ID))
        if self.tracked is None or self.tracked[:2] != projection[:2]:
            _, regular, extra = TRACKED_TARGETS[wave.kind]
            callback = extra if helping else regular
            packets.append(build_generic_event(0, EVENT_ID, callback))
        self.tracked = projection
        return packets

    def _read_rotation(self, now_ms):
        _, family, week = self.scope
        return self.c.social.brewing_rotation(family, week, now_ms)

    def _rotate(self, now_ms):
        mono = self.store.mono_clock()
        if self.wave is not None and now_ms < self.wave.end and mono < self.next_rotation:
            return []
        wave, self.early = self._read_rotation(now_ms)
        self.next_rotation = mono + 1
        if self.wave is not None and self.wave.key == wave.key:
            self.wave = wave
            return []
        packets = self._clear_points()
        self.wave = wave
        world = self.c.world_mobs
        if world is not None and world.family_scope == self.scope[:2]:
            packets.extend(world.set_family_wave(wave.key))
        label, _, _ = TRACKED_TARGETS[wave.kind]
        rule = state.pirates() if wave.kind == state.PIRATE else self.rules[wave.kind]
        x, y = rule['center']
        rounds = self._progress()['rounds']
        objective = '击败入侵海盗' if wave.kind == state.PIRATE else f"采集{rule['name']}"
        packets.append(self._chat(f'珍露酿琼华：前往{label}（{round(x / 100)}，{round(y / 100)}）{objective}。'
                                  f'本周已领 {rounds}/{state.WEEKLY_ROUNDS} 瓶。'))
        return packets

    def _count(self, progress):
        row = progress['rotation']['rounds'].get(self.wave.key)
        return row[0] if row is not None else 0

    def _ready(self, progress):
        key = progress['rotation']['ready_round']
        return progress['ready_at'] if key in ('', self.wave.key) else {}

    def _award_round(self, proposed, progress, now_ms):
        offer = Offer('family.brewing.wine', WINE, 1, 'points', 0, 1)
        self.store._offer(offer)
        self.store._deliver(proposed, offer, 1)
        proposed.wallets['bound_silver'] = proposed.wallets.get('bound_silver', 0) + BOUND_SILVER_PER_ROUND
        weekly_calendar_events.record(proposed, 4294, BOUND_SILVER_PER_ROUND, self.role['level'], now_ms / 1000)
        progress['rounds'] += 1

    def _reward_updates(self, progress, earned):
        self.mall._restore()
        message = (f"获得丹樨葡萄酿 {earned} 瓶和 {50 * earned} 金碎银。"
                   f"本周已获得 {progress['rounds']}/{state.WEEKLY_ROUNDS} 瓶。")
        return [self.mall.money(), *self.c.calendar.weekly.packets(self.store.state.weekly_calendar), self._chat(message)]

    def pirate_availability(self):
        if self.wave is None or self.wave.kind != state.PIRATE:
            return False, {}
        progress = self._progress()
        return self._can_progress(progress), {key: until for key, until in self._ready(progress).items()
                                               if key in state.pirate_points()}

    def pirate_credit_open(self, now_ms):
        if (self.wave is None or self.wave.kind != state.PIRATE or now_ms >= self.wave.end
                or self._scope() != self.scope):
            return False
        wave, _ = self._read_rotation(now_ms)
        return wave.key == self.wave.key

    def _can_progress(self, progress):
        return self.wave.key in progress['rotation']['rounds'] and self._count(progress) < state.ROUND_SIZE

    def _enroll(self, now_ms):
        progress = self._progress()
        if self.wave.key in progress['rotation']['rounds']:
            return
        mono = self.store.mono_clock()
        if mono < self.enrollment_retry:
            return
        try:
            with self.c.social.lock:
                self.c.social._current_save()
                wave, _ = self._read_rotation(now_ms)
                if wave.key != self.wave.key:
                    self.next_rotation = 0
                    return
                proposed = copy.deepcopy(self.store.state)
                enrolled = proposed.social['brewing']
                if enrolled['week'] != self.scope[2]:
                    enrolled = state.initial(self.scope[2])
                enrolled['rotation']['rounds'][wave.key] = [0, 0, False]
                proposed.social['brewing'] = enrolled
                self.store._commit(proposed)
        except OSError as error:
            self.enrollment_retry = mono + 1
            self.emit('family_brewing_enrollment_pending', actor=self.mall.actor, reason=str(error))

    def _credit(self, proposed, amount, receipts, now_ms):
        wave = self.wave
        week = self.scope[2]
        progress = proposed.social['brewing']
        if progress['week'] != week:
            progress = state.initial(week)
        rotation = progress['rotation']
        if rotation['ready_round'] != wave.key:
            progress['ready_at'] = dict(self._ready(progress))
            rotation['ready_round'] = wave.key
        count, completed, claimed = rotation['rounds'].get(wave.key, (0, 0, False))
        if not count:
            carried = progress['counts'].get(wave.kind, 0)
            if carried < state.ROUND_SIZE:
                count = carried
                progress['counts'].pop(wave.kind, None)
        if not completed:
            count = min(state.ROUND_SIZE, count + amount)
            completed = now_ms if count == state.ROUND_SIZE else 0
            rotation['rounds'][wave.key] = [count, completed, claimed]
        progress['ready_at'].update(receipts)
        proposed.social['brewing'] = progress
        self.next_rotation = 0
        return count

    def capture_pirates(self, proposed, keys):
        now_ms = int(self.store.wall_clock() * 1000)
        if not self.pirate_credit_open(now_ms):
            self.next_rotation = 0
            return False
        self._credit(proposed, len(keys), dict.fromkeys(keys, state.wave_end(now_ms)), now_ms)
        return True

    def _settle_rewards(self):
        now = self.store.mono_clock()
        if (self.reward_check is not None and self.reward_check[0] is self.store.state
                and self.reward_check[1] == self.early and now < self.reward_retry):
            return []
        self.reward_check = (self.store.state, self.early)
        self.reward_retry = float('inf')
        progress = self._progress()
        helping = progress['rounds'] >= state.WEEKLY_ROUNDS
        legacy = progress['counts'].get(state.PIRATE, 0)
        key = next((key for key, (_, completed, claimed) in progress['rotation']['rounds'].items()
                    if not claimed and (completed or not helping and key in self.early)), None)
        if key is None and (helping or legacy < state.ROUND_SIZE):
            return []
        try:
            with self.c.social.lock:
                self.c.social._current_save()
                proposed = copy.deepcopy(self.store.state)
                progress = proposed.social['brewing']
                if helping:
                    offer = Offer('family.brewing.help', HELP_GIFT, 1, 'points', 0, 1)
                    self.store._offer(offer)
                    self.store._deliver(proposed, offer, 1)
                else:
                    self._award_round(proposed, progress, int(self.store.wall_clock() * 1000))
                if key is not None:
                    progress['rotation']['rounds'][key][2] = True
                elif legacy > state.ROUND_SIZE:
                    progress['counts'][state.PIRATE] -= state.ROUND_SIZE
                else:
                    progress['counts'].pop(state.PIRATE)
                packets = self.mall.snapshot_packets(proposed)
                self.store._commit(proposed)
        except PurchaseError as error:
            if str(error) != 'Bag is full':
                raise
            return [self._chat('背包已满，腾出空间后将发放驻地奖励。')]
        except OSError as error:
            self.reward_retry = now + 1
            self.emit('family_brewing_reward_pending', actor=self.mall.actor, reason=str(error))
            return [self._chat('驻地进度已保存，奖励稍后发放。')]
        if helping:
            self.mall._restore()
            return [*packets, self._chat('完成驻地助战，获得帮派嘉奖礼盒。')]
        return [*packets, *self._reward_updates(progress, 1)]

    def _finish(self, key):
        family = self.scope[1]
        kind, (_, _, _, _, respawn) = self.points[key]
        with self.c.social.lock:
            self.c.social._current_save()
            if self._scope() != self.scope:
                raise PurchaseError('活动场景已变化，采集已中断。')
            now_ms = int(self.store.wall_clock() * 1000)
            wave, _ = self._read_rotation(now_ms)
            progress = self._progress()
            if wave.key != self.wave.key or wave.kind != kind or not self._can_progress(progress):
                raise PurchaseError('本轮目标已结束。')
            if self._ready(progress).get(key, 0) > now_ms:
                raise PurchaseError('采集点仍在恢复。')
            proposed = copy.deepcopy(self.store.state)
            count = self._credit(proposed, 1, {key: now_ms + respawn * 1000}, now_ms)
            self.store._commit(proposed)
        self.emit('family_brewing_gathered', actor=self.mall.actor, family=family, point=int(key), completed=count == state.ROUND_SIZE)
        return [self._chat(f"{self.rules[kind]['name']}：{count}/{state.ROUND_SIZE}。")]

    def handle_request(self, mid, inner):
        if self.scope is None or mid not in (wire.ACTIVATE_REQ, 0x17c):
            return None
        try:
            if mid == 0x17c:
                if self.pending is None:
                    return None
                if int.from_bytes(inner[16:24], 'big') != self.mall.actor or request_body(mid, inner) != b'\0':
                    raise ValueError('采集取消请求角色或字段不符')
                return self._cancel('已停止采集。')
            entities = wire.decode_activate(inner, self.mall.actor)
        except ValueError as error:
            self.emit('family_brewing_request_rejected', actor=self.mall.actor, reason=str(error))
            return []
        key = next((key for key, rid in self.visible.items() if rid in entities), None)
        if key is None:
            return None
        kind, _ = self.points[key]
        rule = self.rules[kind]
        if (len(entities) != 1 or self._scope() != self.scope or self.store.state.powers[0][0] <= 0
                or not self._near(key, self._sample(), rule['radius'])):
            return [wire.build_activate_notify(self.visible[key], self.mall.actor, -1), self._chat('请靠近目标后采集。')]
        if kind != self.wave.kind or int(self.store.wall_clock() * 1000) >= self.wave.end or not self._can_progress(self._progress()):
            return [wire.build_activate_notify(self.visible[key], self.mall.actor, -1)]
        if self.pending is not None and self.pending.key == key:
            return []
        packets = self._cancel()
        self.pending = Gathering(key, self.store.mono_clock() + rule['duration_ms'] / 1000)
        return [*packets, self._phase(key, 2), self._chat(rule['prompt'])]

    def _sample(self):
        terrain = self.c.npcs.terrain
        return terrain.player_sample(self.scope[0], self.mall.actor, 250014) if terrain is not None else None

    def poll(self):
        scope = self._scope()
        packets = []
        if scope != self.scope:
            packets = self.close_scene()
            self.scope = scope
        if scope is None:
            return packets
        now_ms = int(self.store.wall_clock() * 1000)
        packets.extend(self._rotate(now_ms))
        self._enroll(now_ms)
        sample = self._sample()
        if self.pending is not None:
            key = self.pending.key
            kind, _ = self.points[key]
            if not self._near(key, sample, self.rules[kind]['radius']) or self.store.state.powers[0][0] <= 0:
                packets.extend(self._cancel('采集已中断。'))
            elif self.store.mono_clock() >= self.pending.finish_at:
                try:
                    updates = self._finish(key)
                except (ValueError, OSError) as error:
                    self.emit('family_brewing_failed', actor=self.mall.actor, point=int(key), reason=str(error))
                    detail = ('保存失败，请重新采集。' if isinstance(error, OSError) else
                              '背包空间不足，请清理后重新采集。' if str(error) == 'Bag is full' else str(error))
                    packets.extend(self._cancel(detail))
                else:
                    self.pending = None
                    rid = self.visible[key]
                    packets.extend([self._phase(key, 0x400), wire.build_activate_notify(rid, self.mall.actor, 0), *updates])
                    now_ms = int(self.store.wall_clock() * 1000)
                    packets.extend(self._rotate(now_ms))
                    self._enroll(now_ms)
        packets.extend(self._settle_rewards())
        progress = self._progress()
        if self.wave.key in progress['rotation']['rounds'] and self.c.family_drunk.panel is None:
            packets.extend(self._track(progress))
        open_to_collect = self.wave.kind != state.PIRATE and self._can_progress(progress)
        ready = self._ready(progress)
        terrain = self.c.npcs.terrain
        if self.query is not None:
            result = terrain.take(self.query)
            if result is not None:
                self.query = None
                if result.get('scene') == scope[0]:
                    self.ground.update((row['key'], round(row['physical_z'])) for row in result['points'] if row['ok'])
                self.next_query = self.store.mono_clock() + 0.5
        for key in list(self.visible):
            if not open_to_collect or ready.get(key, 0) > now_ms or not self._near(key, sample, VIEW_RADIUS):
                if self.pending is not None and self.pending.key == key:
                    packets.extend(self._cancel())
                packets.append(wire.build_leave(self.visible.pop(key)))
        if sample is None or not open_to_collect:
            return packets
        needed = []
        px, py, _, player_layer = sample['position']
        for key, (kind, (point, x, y, layer, _)) in self.points.items():
            distance = (px - x) ** 2 + (py - y) ** 2
            if kind != self.wave.kind or player_layer != layer or distance > VIEW_RADIUS ** 2 or ready.get(key, 0) > now_ms:
                continue
            if key not in self.ground:
                needed.append((distance, dict(key=key, x=x, y=y, layer=layer)))
            elif key not in self.visible and self._near(key, sample, VIEW_RADIUS):
                seed = f'family-brewing:{scope}:{self.wave.key}:{self.mall.actor}:{point}:{ready.get(key, 0)}'.encode()
                rid = (3 << 48) | int.from_bytes(hashlib.sha256(seed).digest()[:6], 'big')
                packets.append(wire.build_enter(wire.InteractEntity(int(kind), rid, point, x, y, self.ground[key],
                    pos_type=0, layer=layer, name=self.rules[kind]['name'], owners=(self.mall.actor,))))
                self.visible[key] = rid
        if needed and self.query is None and self.store.mono_clock() >= self.next_query:
            needed.sort(key=lambda row: row[0])
            self.query = terrain.request(scope[0], self.mall.actor, 250014, [row for _, row in needed[:64]], sample['position'][2])
            if self.query is None:
                self.next_query = self.store.mono_clock() + 0.5
        return packets
