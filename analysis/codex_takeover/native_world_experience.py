"""真实死亡回执提交后统一发阅历，失败保留待结算记录，不重打怪发奖。"""
import copy
import time
import actor_experience_state
from actor_experience_rewards import commit_reward, ExperienceDeliveryError, KIND
from gm_online_level import xp_thresholds
from native_system_chat import build_system_chat
from world_experience_state import settlement_key, MAX_HISTORY, POLICY


class WorldExperience:
    def __init__(self, coordinator, emit):
        self.c, self.emit = coordinator, emit
        self.next_poll = 0

    @property
    def pending(self):
        return bool(self.c.active[2].store.state.world_experience['pending'])

    def responses(self, token):
        c = self.c
        state = c.active[2].store.state
        amount = state.world_experience['history'][token]
        packets = [actor_experience_state.packet(state, c.role), *c.calendar.daily.packets(state.daily_calendar)]
        if c.calendar.weekly.available():
            packets.extend(c.calendar.weekly.packets(state.weekly_calendar))
        if amount:
            packets.append(build_system_chat(f'获得{amount}点怪物阅历。', server_time=int(c.active[2].store.wall_clock())))
        return packets

    def settle(self):
        c = self.c
        if not c.scene_ready or not self.pending:
            return []
        mall, role = c.active[2], c.role
        proposed = copy.deepcopy(mall.store.state)
        progress = proposed.world_experience
        token = settlement_key(progress['pending'])
        daily = c.calendar.daily.prepare(proposed)
        value = actor_experience_state.view(proposed, role)
        thresholds = xp_thresholds()
        capacity = sum(thresholds[(role['career'], level)] for level in range(role['level'], 201)) - value['current'] - 1
        amount = min(sum(row['base'] for row in progress['pending']), daily['exp_pool'][0], max(0, capacity))
        if amount:
            actor_experience_state.credit(proposed, role, amount)
            daily['exp_pool'][0] -= amount
            from weekly_calendar_events import record
            record(proposed, 7088, amount, role['level'], mall.store.wall_clock())
        progress['pending'] = []
        progress['history'][token] = amount
        pinned = {row['command']['token'] for row in proposed.gm_history.values()
                  if row['result'].get('_kind') == KIND and row['command']['source'] == 'world'}
        pinned.add(token)
        for old in list(progress['history']):
            if len(progress['history']) <= MAX_HISTORY:
                break
            if old not in pinned:
                del progress['history'][old]
        if len(progress['history']) > MAX_HISTORY:
            raise ValueError('野怪阅历升级回执已满，待结算奖励保留')
        updates = commit_reward(mall, role, proposed, 'world', token, c.experience)
        self.next_poll = 0
        self.emit('world_experience_committed', actor=mall.actor, amount=amount, token=token, policy=POLICY)
        return [*updates, *self.responses(token)]

    def poll(self):
        if not self.pending or time.monotonic() < self.next_poll:
            return []
        try:
            return self.settle()
        except (ValueError, OSError, ExperienceDeliveryError) as error:
            self.next_poll = time.monotonic() + 1
            self.emit('world_experience_pending', actor=self.c.role['actor_id'], reason=str(error))
            return []
