"""阿筑范围技能的本地命中已提交，每个队友镜像回执独立保存。"""
from contextlib import contextmanager
from dataclasses import dataclass
from weakref import WeakKeyDictionary

from native_action_observation import capture
from native_azhu_scheduler import Step
from native_career_action_read import active
from native_career_image_area import KEY
from native_career_image_owner import _hash
import native_career_image_transfer as transfer


_issued = WeakKeyDictionary()


@dataclass(frozen=True, eq=False)
class Request:
    row: object
    ack: object
    boundary: object

    def signature(self):
        return _hash((id(self.row), self.row.signature, self.ack, id(self.boundary)))

    def validate(self, action):
        p = self.row
        if (_issued.get(self) != self.signature() or action.boundary is not self.boundary
                or action.owner is not p.owner or action.entry is not p.entry
                or transfer._signature(p) != p.signature or p.entry.issued.get(p.raw) is not p.phase):
            raise ValueError('队友镜像回执与原请求、阶段或动作不符')
        cast = p.owner.casts[p.phase['root'], p.phase['flow']]
        receipt = f"entry:{cast['entry_prefix']}:{p.phase['ordinal']}:{p.phase['skill']}"
        if receipt not in p.owner.context['casts'] or receipt not in p.entry.state['status'][KEY]:
            raise ValueError('队友镜像的本地范围命中尚未保存')


def _mixed(e):
    first = transfer._pending(e)
    return first is not None and first.offer.get('transfer_kind') in ('mixed_area', 'sister_coattack')


def _next(e, boundary):
    for row in transfer._all_pending(e):
        ack = transfer._ack(row)
        if ack is not None:
            break
    else:
        row = transfer._pending(e)
        if boundary is not None or e.clock() < row.offer['until'] and row.phase['valid']:
            return None
        ack = None
    if boundary is None:
        boundary = row.owner.c._request_source.poll()
    request = Request(row, ack, boundary)
    _issued[request] = request.signature()
    return request


@contextmanager
def before_cast(c, boundary):
    """原技能请求先收已提交回执。无回执时持同一把锁到新施放决定是否撤销旧命中。"""
    e = c.active[0].entry_skills
    if not _mixed(e):
        yield None
        return
    with c.team.registry.lock:
        yield _next(e, boundary)


def steps(c):
    e = c.active[0].entry_skills
    if not _mixed(e):
        return True
    with c.team.registry.lock:
        request = _next(e, None)
        if request is None:
            return False
        boundary = request.boundary
    yield Step('entry_image', args=(request,), boundary=boundary,
               observation=capture(c.dungeon, boundary))
    return False


@dataclass(frozen=True)
class Completed:
    request: Request
    store: object

    def validate(self, action):
        self.request.validate(action)
        p = self.request.row
        key = p.offer['key']
        status = p.entry.state['status']
        if (self.store is action.before.before_store or p.owner.store.state is not self.store
                or key in status[transfer.OUT] or any(q is p for q in transfer._all_pending(p.entry))
                or transfer._ack(p) is not None):
            raise ValueError('队友镜像回执尚未完成存档与出队')
        if self.request.ack and self.request.ack['accepted'] and key not in status[transfer.DONE]:
            raise ValueError('队友镜像命中结果未安装')


def poll(c, request):
    action = active(c.dungeon)
    request.validate(action)
    p, ack = request.row, request.ack
    with c.team.registry.lock:
        if not any(row is p for row in transfer._all_pending(p.entry)):
            return []
        if transfer._ack(p) != ack:
            return []
        if ack is None:
            if action.at < p.offer['until'] and p.phase['valid']:
                raise ValueError('队友镜像阶段尚未到期')
            packets = transfer.expire(p)
        else:
            packets = transfer.settle(p, ack)
        action.record_image(Completed(request, p.owner.store.state))
    return c.accepted_combat(packets)
