"""保留原轮询顺序，在单个 Actions 动作完成后恢复 generator。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    # None 只等待已经入队的原请求。新增 owner 应各自注册 autonomous 名称。
    kind: str | None = None
    args: tuple = ()
    boundary: object = None
    observation: object = None


class Scheduler:
    def __init__(self, coordinator, actions):
        self.coordinator = coordinator
        self.actions = actions
        self.iterator = None

    def close(self):
        if self.iterator is not None:
            self.iterator.close()
            self.iterator = None

    def current(self):
        c = self.coordinator
        return (c.dungeon is not None
                and c.dungeon.document_mechanics is self.actions.mechanic
                and c._azhu_actions is self.actions
                and not self.actions.closed)

    def replies(self):
        c = self.coordinator
        if not self.current():
            self.close()
            return
        # 原地面回复可在等待历史期间到达，只收集观测，不安装 Entry。
        if c.skill_facts is not None:
            yield from c.skill_facts.poll(observe_only=True)
        yield from c._request_source.paid_replies(self.actions.poll)
        if not self.current():
            self.close()
            return
        if self.actions.pending or self.actions.failure is not None:
            return
        if self.iterator is None:
            self.iterator = c._iter_native_replies(self)
        while self.current():
            try:
                item = next(self.iterator)
            except StopIteration:
                self.iterator = None
                return
            if type(item) is not Step:
                yield item
                continue
            # generator 已停在这个 owner 之前，只有 Actions 的完整安装和
            # continue_after_action 成功后，才可 next 到后续 owner。
            if item.kind is None:
                yield from c._request_source.paid_replies(self.actions.poll)
            else:
                yield from self.actions.autonomous(item.kind, args=item.args,
                    boundary=item.boundary, observation=item.observation)
            if self.actions.pending or self.actions.failure is not None:
                return
        self.close()


def for_coordinator(c):
    from native_azhu_actions import Actions
    from native_azhu_party_receiver import is_mechanic

    previous = c._azhu_scheduler
    mechanic = c.dungeon.document_mechanics if c.dungeon is not None else None
    if (not is_mechanic(mechanic) or not mechanic.ready or mechanic.closed
            or not c.scene_ready):
        if previous is not None:
            previous.close()
            c._azhu_scheduler = None
        return None
    actions = c._azhu_actions
    if actions is None or actions.mechanic is not mechanic:
        actions = Actions(mechanic)
        c._azhu_actions = actions
    if actions.closed:
        if previous is not None:
            previous.close()
            c._azhu_scheduler = None
        return None
    if c._request_source is None:
        raise ValueError('阿筑自主调度须绑定本连接的原请求来源')
    if previous is None or previous.actions is not actions:
        if previous is not None:
            previous.close()
        c._azhu_scheduler = Scheduler(c, actions)
    return c._azhu_scheduler
