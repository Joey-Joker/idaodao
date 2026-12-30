"""原势力日历分配列表；任务接取、完成和发奖由实际玩法另行推进。"""
import copy
import time

from daily_calendar_state import day_start, DAY_SECONDS
from force_calendar_protocol import build_tasks, build_info
import force_calendar_state
import force_reputation
from native_system_chat import build_system_chat


class ForceCalendar:
    def __init__(self, mall, role, emit, *, clock=time.time):
        self.mall, self.role, self.emit, self.clock = mall, role, emit, clock
        self.next_poll = 0
        self.sent_forces = None

    def packets(self, progress):
        return [build_tasks(progress['day'] + DAY_SECONDS,
                            [(int(key), row['expires']) for key, row in sorted(progress['tasks'].items(), key=lambda r: int(r[0]))]),
                self.reputation_packet(progress)]

    def reputation_packet(self, progress, *, updated=False):
        return build_info(force_reputation.rows(self.mall.store.state.wallets), progress['day'] + DAY_SECONDS,
                          updated=updated, refreshed_at=progress['day'],
                          tasks=[(int(key), 1, row['expires']) for key, row in sorted(progress['tasks'].items(), key=lambda r: int(r[0]))])

    def initial(self):
        try:
            store = self.mall.store
            proposed = copy.deepcopy(store.state)
            progress = force_calendar_state.prepare(proposed, self.mall.actor, self.role['level'], self.clock())
            packets = self.packets(progress)
            if progress != store.state.force_calendar:
                store._commit(proposed)
                self.emit('force_calendar_assigned', actor=self.mall.actor, day=progress['day'],
                          tasks=sorted(map(int, progress['tasks'])), policy=force_calendar_state.POLICY)
            self.next_poll = 0
            self.sent_forces = force_reputation.rows(store.state.wallets)
            return packets
        except OSError as error:
            self.next_poll = self.clock() + 1
            self.emit('force_calendar_assignment_failed', actor=self.mall.actor, error=str(error))
            return [build_system_chat('势力任务分配未保存，等待刷新。', server_time=int(self.clock()))]

    def poll_replies(self):
        progress = self.mall.store.state.force_calendar
        now = self.clock()
        if now < self.next_poll:
            return []
        if progress['day'] != day_start(now) or progress['level'] != self.role['level'] or self.sent_forces is None:
            return self.initial()
        rows = force_reputation.rows(self.mall.store.state.wallets)
        if rows == self.sent_forces:
            return []
        packet = self.reputation_packet(progress, updated=True)
        self.sent_forces = rows
        return [packet]
