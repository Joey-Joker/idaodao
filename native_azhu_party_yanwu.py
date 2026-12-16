"""多人燕无的点名与落地纯规则，输入由共享场次和本人位置批次提供。

Path 只核对计算输入的角色/scene/epoch和覆盖区间。授权、原 pending
身份及 Store 提交仍由接线方的本人 owner 持有。
"""
from dataclasses import dataclass
import math

from native_dungeon_azhu import checked_ground, resources
from npc_position_history import Batch, HistoryPaused


@dataclass(frozen=True, order=True)
class Participant:
    actor: int
    lease_token: str
    scene: str
    epoch: int


@dataclass(frozen=True)
class Path:
    participant: Participant
    batch: Batch
    origin_ns: int
    origin_ms: float

    def __post_init__(self):
        batch = self.batch
        participant = self.participant
        if (type(batch) is not Batch or batch.before is None
                or batch.scope[:2] != (participant.scene, str(participant.actor))
                or batch.before.epoch != participant.epoch
                or batch.after.epoch != participant.epoch):
            raise ValueError('多人阿筑位置批次的原角色/scene/epoch不符')

    def nanoseconds(self, elapsed_ms):
        return self.origin_ns + round((elapsed_ms - self.origin_ms) * 1000000)

    def elapsed(self, received_ns):
        return self.origin_ms + (received_ns - self.origin_ns) / 1000000

    def position_at(self, elapsed_ms):
        return self.batch.position_at(self.nanoseconds(elapsed_ms))['physical']


def mark_round(map_id, generation, at_ms, participants, *, previous_actor=None):
    """本轮原时刻的存活在线名单，按actor递增循环选取文档人数。"""
    proposal = resources()['proposal']['yanwu']
    first, period = proposal['first_mark_ms'], proposal['interval_ms']
    if at_ms < first or (at_ms - first) % period:
        raise ValueError('燕无点名须位于原20秒/30秒循环边界')
    ordered = sorted(participants)
    if len({row.actor for row in ordered}) != len(ordered):
        raise ValueError('燕无真实名单存在重复角色')
    count = min(resources()['encounters'][str(map_id)]['document_yanwu_targets'], len(ordered))
    if not count:
        return (), previous_actor
    first_index = 0
    if previous_actor is not None:
        first_index = next((index for index, row in enumerate(ordered)
                            if row.actor > previous_actor), 0)
    selected = (ordered[first_index:] + ordered[:first_index])[:count]
    marks = tuple(dict(
        id=f'{generation}:mark:{int(at_ms)}:{row.actor}', map_id=map_id,
        target=row.actor, lease_token=row.lease_token, scene=row.scene, epoch=row.epoch,
        due=at_ms + proposal['mark_ms']) for row in selected)
    return marks, selected[-1].actor


def target_of(mark):
    return Participant(mark['target'], mark['lease_token'], mark['scene'], mark['epoch'])


def landing_requests(marks, at_ms, live, paths):
    """落地前已死/退场的原生命取消；活着却缺历史时等待真实右端。"""
    due = tuple(mark for mark in marks if mark['due'] == at_ms)
    selected = tuple(mark for mark in due if target_of(mark) in live)
    requests = []
    for mark in selected:
        target = target_of(mark)
        if target not in paths:
            raise HistoryPaused('azhu-mark-await-member-history', actor=target.actor, at=at_ms)
        path = paths[target]
        if path.participant != target or path.batch.scope[2] != mark['map_id']:
            raise ValueError('燕无落地批次与本轮原目标不符')
        position = path.position_at(at_ms)
        requests.append(dict(key=mark['id'], x=math.trunc(position[0]),
                             y=math.trunc(position[1]), layer=position[3]))
    return selected, tuple(requests)


def landed_flowers(selected, requests, rows):
    """rows来自对应TerrainBridge原query的完整take结果，交调用方缓存。"""
    if len(selected) != len(requests) or any(
            mark['id'] != request['key'] for mark, request in zip(selected, requests)):
        raise ValueError('燕无地面结果与原点名请求不符')
    ground = checked_ground(requests, rows)
    rule = resources()['proposal']['yanwu']
    return tuple(dict(id=mark['id'], center=ground[mark['id']], landed=mark['due'],
                      until=mark['due'] + rule['flower_lifetime_ms'],
                      next_tick=mark['due'] + rule['flower_tick_ms']) for mark in selected)
