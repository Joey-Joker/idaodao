"""准备稿 m0381，挑战雷藏P4的60秒限时与原硬失败结算。"""

from native_career_action_read import now as action_now


MAP_ID = 11618
P4_PERCENT = 30
LIMIT_SECONDS = 60


class LeizangFinal:
    def __init__(self, mechanic):
        self.m = mechanic
        self.entered_at = None
        self.deadline = None
        resume = mechanic.r._leizang_final_timing
        if resume is not None and resume[:2] == (mechanic.r.instance, mechanic.token):
            self.entered_at, self.deadline = resume[2:]
        else:
            mechanic.r._leizang_final_timing = None

    def prepare_store(self, proposed, at):
        """在原writer前检查截止并计算真实跨入P4的两个时间值。"""
        m = self.m
        if m.mid != MAP_ID:
            return
        if m.r.shared_npc is None:
            if not m.active():
                return
        else:
            from native_leizang_shared_final import bind
            shared = bind(m.r.shared_npc)
            if shared is None or shared.final is not self or not shared.active():
                return
        before = m.r.context
        after = proposed.travel['instance']
        if after is None or after['id'] != before['id']:
            return
        actor = str(m.boss['actor'])
        old_hp, old_maximum = before['hp'][actor]
        hp, maximum = after['hp'][actor]
        if self.deadline is not None and at >= self.deadline and hp < old_hp:
            raise ValueError('枭者狂60秒已截止，不能再提交首领伤害')
        if (self.deadline is None and after['phase'] == 'active'
                and old_hp * 100 > old_maximum * P4_PERCENT
                and 0 < hp * 100 <= maximum * P4_PERCENT):
            return at, at + LIMIT_SECONDS

    def poll(self):
        m = self.m
        if m.r.shared_npc is not None:
            from native_leizang_shared_final import poll
            return poll(m.r.shared_npc)
        if self.deadline is None or not m.active():
            return []
        at = action_now(m.r)
        if at < self.deadline:
            return []
        from native_dungeon_failure import fail
        packets = fail(m, '枭者狂60秒内未击败雾隐雷藏')
        if packets:
            # 沿原五秒复起期限，采用与本次失败相同的逻辑时刻。
            m.r.dead_at = at + 5
        return packets
