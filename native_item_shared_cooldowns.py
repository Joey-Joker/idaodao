"""鹰飞武尊令原物品CD与技能组0共用同一Session账本。"""
import math

from cooldown_protocol import CooldownRow, build_cooldown_instance
from native_purchase_store import PurchaseError

SOURCE = 10101144
DURATION_MS = 1000
GROUPS = [dict(id=0, duration_ms=1000, factor=1.0)]


class ItemSharedCooldown:
    def __init__(self, manager, actor, clock):
        self.manager = manager
        self.actor = actor
        self.clock = clock

    def check(self):
        if self.manager.clock() < self.manager.cooldowns.get((self.actor, 0), 0):
            raise PurchaseError('item_shared_cooldown')
        # 原两行先编码；live发布只发生在Store成功提交之后。
        build_cooldown_instance([CooldownRow(2, SOURCE, DURATION_MS, DURATION_MS),
                                 CooldownRow(0, 0, DURATION_MS, DURATION_MS)])

    def restore(self, deadline):
        now = self.clock()
        if deadline <= now:
            return
        # 生产共用monotonic；隔离Store时钟则按剩余时长映射，不能混比较时钟域。
        until = (deadline if self.clock is self.manager.clock else
                 self.manager.clock() + deadline - now)
        key = (self.actor, 0)
        if until <= self.manager.cooldowns.get(key, 0):
            return
        self.manager.cooldowns[key] = until
        self.manager.performance_gcd = (self.actor, until, DURATION_MS)
        self.manager.shared_group_sources[key] = (SOURCE, until, DURATION_MS)

    def packets(self, deadline):
        rows = []
        remaining = min(DURATION_MS, math.ceil((deadline - self.clock()) * 1000))
        if remaining > 0:
            rows.append(CooldownRow(2, SOURCE, remaining, DURATION_MS))
        until = self.manager.cooldowns.get((self.actor, 0), 0)
        record = self.manager.performance_gcd_records.get(self.actor)
        if record is not None and record[0] == until:
            remaining = min(record[1], math.ceil((until - self.manager.clock()) * 1000))
            if remaining > 0:
                rows.append(CooldownRow(0, 0, remaining, record[1]))
        return [build_cooldown_instance(rows)] if rows else []
