"""已保存角色活跃的初始化/跨日/余额变化同步。"""
import copy
import time
import actor_activity_state as state
from actor_activity_protocol import build_sync
from native_system_chat import build_system_chat


class ActorActivity:
    def __init__(self, mall, role, emit, *, clock=time.time):
        self.mall, self.role, self.emit, self.clock = mall, role, emit, clock
        self.sent = None
        self.next_poll = 0

    def packet(self, progress):
        # 尚未恢复的赠送/周额外活跃/合服领奖不伪造已得值或可领取状态。
        return build_sync(progress['active'], progress['daily'], progress['updated_at'])

    def initial(self):
        store = self.mall.store
        proposed = copy.deepcopy(store.state)
        progress = state.prepare(proposed, self.role['level'], self.clock())
        packet = self.packet(progress)
        try:
            if progress != store.state.actor_activity:
                store._commit(proposed)
        except OSError as error:
            self.next_poll = self.clock() + 1
            self.emit('actor_activity_save_failed', actor=self.mall.actor, reason=str(error))
            return [build_system_chat('角色活跃保存失败，等待刷新。', server_time=int(self.clock()))]
        self.sent = copy.deepcopy(progress)
        self.next_poll = 0
        return [packet]

    def poll_replies(self):
        now = self.clock()
        if now < self.next_poll:
            return []
        progress = self.mall.store.state.actor_activity
        if progress['level'] != self.role['level'] or progress['day'] != state.day_start(now):
            return self.initial()
        if progress == self.sent:
            return []
        packet = self.packet(progress)
        self.sent = copy.deepcopy(progress)
        return [packet]
