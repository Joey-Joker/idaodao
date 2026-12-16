"""唐门单次原提交的完成凭据，供阿筑调度逐项接力。"""
from dataclasses import dataclass, replace
from weakref import WeakValueDictionary
import copy
import hashlib
import pickle

_SEAL = object()
_ISSUED = WeakValueDictionary()


def _digest(value):
    return hashlib.sha256(pickle.dumps(value, protocol=5)).hexdigest()


def _entry(entry):
    pending = entry.pending
    return (copy.deepcopy(entry.state), entry.scope, entry.generation, entry.serial,
            None if pending is None else (id(pending), id(pending['plan']),
                copy.deepcopy({k: v for k, v in pending.items() if k != 'plan'})),
            tuple((raw, id(row), copy.deepcopy({k: row.get(k) for k in
                ('root', 'flow', 'generation', 'valid', 'done', 'expires', 'cancel_reason')}))
                for raw, row in entry.issued.items()))


def _state(owner):
    entry = owner.c.active[0].entry_skills
    from native_dungeon_units import rows
    targets = (copy.deepcopy(owner.state) if owner is getattr(owner.c, 'world_mobs', None)
               else tuple((actor, copy.deepcopy(node)) for actor, node in rows(owner)))
    return (_entry(entry), copy.deepcopy(vars(owner.store.state)),
            copy.deepcopy(owner.c.active[1].bag.effect_handler.powers),
            targets, owner.rng.getstate(), copy.deepcopy(owner.cooldowns))


def begin(owner, action=None):
    from native_career_action_read import active
    current = active(owner)
    if current is not action:
        raise ValueError('唐门步骤必须绑定当前原动作')
    if action is not None:
        action.before.validate()
        from native_career_lifecycle import runtime_stamp
        if runtime_stamp(action.entry) != action.before.lifecycle_stamp:
            raise ValueError('唐门单次步骤之前已有未认证的职业变更')
        if (action.before.before_store is not owner.store.state
                or action.before.before_state != action.entry.state):
            raise ValueError('唐门单次步骤之前已发生其他提交')
    return owner.store.state, _state(owner)


@dataclass(frozen=True, eq=False)
class Completed:
    seal: object
    kind: str
    owner: object
    producer: object
    action: object
    before_store: object
    after_store: object
    before: tuple
    after: tuple
    proof: object
    detail: tuple
    signature: str

    def __deepcopy__(self, memo):
        return self

    def digest(self):
        evidence = None
        if self.kind == 'image-ack':
            record, ack, proposal = self.proof
            evidence = (record.signature, ack, None if proposal is None else id(proposal.token))
        return _digest((self.kind, id(self.owner), id(self.producer), id(self.action),
            id(self.before_store), id(self.after_store), self.before, self.after,
            id(self.proof), self.detail, evidence))

    @property
    def committed(self):
        return self.after_store is not self.before_store

    def validate(self, action):
        if (self.seal is not _SEAL or _ISSUED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or self.owner.store.state is not self.after_store or _state(self.owner) != self.after):
            raise ValueError('唐门完成凭据或完整安装状态改变')
        if action is not None:
            if (action.owner is not self.owner or action.entry is not self.owner.c.active[0].entry_skills
                    or action.before.before_store is not self.before_store
                    or action.before.before_state != self.before[0][0]):
                raise ValueError('唐门完成凭据属于其他原动作')
        entry = self.owner.c.active[0].entry_skills
        if self.kind == 'puppet':
            from native_career_puppet_bridge import Prepared, _SEAL as seal, _signature
            p = self.proof
            bridge = self.producer.bridge
            if (type(p) is not Prepared or p.seal is not seal or p.signature != _signature(p)
                    or p.bridge is not bridge or p.store_identity is not self.before_store
                    or p.token not in bridge._installed or bridge.lifecycle._ledger != p.plan.after
                    or bridge.lifecycle.shadow.created != p.plan.created_after
                    or self.detail[0] not in bridge.lifecycle._commits
                    or (p.receipt is not None and (p.receipt.write_id in self.producer.receipts
                        or p.receipt.write_id in bridge._sent))):
                raise ValueError('伙伴原提交尚未完整安装')
            if bridge.scope[3] and p.token not in self.after_store.travel['instance']['casts']:
                raise ValueError('伙伴原存档凭据缺失')
            if any(self.after[2].get(k) != v for k, v in self.after_store.powers.items()):
                raise ValueError('伙伴原商城资源恢复未完成')
        elif self.kind == 'puppet-bind':
            bridge = self.producer.bridge
            if (self.committed or self.before != self.after or bridge is not self.proof
                    or bridge is not self.owner.c.puppet_bridge
                    or bridge.lifecycle is not self.owner.c.puppet_owner):
                raise ValueError('伙伴绑定步骤混入其他提交')
        elif self.kind == 'puppet-send':
            from native_career_puppet_bridge import SentReceipt, _SEAL as seal
            receipt = self.proof
            bridge = self.producer.bridge
            if (type(receipt) is not SentReceipt or receipt.seal is not seal
                    or receipt.bridge is not bridge or receipt.connection is not self.producer.connection
                    or bridge._sent.get(receipt.write_id) is not receipt
                    or self.producer.receipts.get(receipt.write_id) is not receipt
                    or self.detail != (receipt.write_id, receipt.packet, receipt.pending_event, receipt.at)
                    or self.committed or self.before != self.after):
                raise ValueError('伙伴发送凭据必须来自原socket成功sendall')
        elif self.kind == 'channel-issue':
            from native_career_tangmen_owned_channel import _signature
            source = self.proof
            if self.committed or (source is not None and source.signature != _signature(source)):
                raise ValueError('暗器发放步骤混入存档提交或原付款来源改变')
            if self.detail != channel_state(self.producer):
                raise ValueError('暗器阶段发放状态改变')
        elif self.kind == 'channel-hit':
            from native_career_phase_bridge import Commit, _SEAL as seal
            p = self.proof
            receipt, raw, ordinal, source_id, epoch, service_state = self.detail
            service = self.producer
            source = service.source
            from native_career_tangmen_owned_channel import _signature
            if (type(p) is not Commit or p.seal is not seal or p.store is not self.after_store
                    or p.phase.owner is not self.owner or p.phase.controller is not entry
                    or p.action.token not in entry._career_action_installed
                    or id(source) != source_id or service.epoch != epoch
                    or source.signature != _signature(source) or channel_state(service) != service_state
                    or ordinal not in service.done or service.pending is not None
                    or service.issued.get(raw) != dict(done=True)):
                raise ValueError('暗器原阶段命中尚未完整安装')
            casts = (self.after_store.travel['instance']['casts'] if source.scope[3]
                     else self.owner.state['receipts'])
            if receipt not in casts:
                raise ValueError('暗器原阶段存档凭据缺失')
        elif self.kind == 'image-ack':
            from native_tangmen_owned_image import KEY, RECEIVED, _committed_signature
            record, ack, proposal = self.proof
            key = record.row['key']
            if (record.signature != _committed_signature(record) or record.entry is not entry
                    or record.owner is not self.owner
                    or key in entry.state.get('status', {}).get(KEY, {})
                    or key in entry._tangmen_owned_image_committed):
                raise ValueError('镜像确认原队列尚未消费')
            if proposal is not None and proposal.token not in entry._career_action_installed:
                raise ValueError('镜像确认收益动作尚未安装')
            if ack is not None:
                expected = dict(accepted=ack['accepted'], damage=ack['plan']['damage'] if ack['accepted'] else 0)
                if entry.state['status'][RECEIVED].get(key) != expected:
                    raise ValueError('镜像确认收益记录缺失')
                team = self.owner.c.team
                with team.registry.lock:
                    peer = team.registry.peers.get(team.lease.token)
                    if peer is not None and key in peer.image_receipts:
                        raise ValueError('镜像原队伍ACK尚未消费')
                if ack['accepted']:
                    frames = getattr(entry, '_remote_image_frames', {})
                    if not any(frame['key'] == key for frame in frames.values()):
                        raise ValueError('镜像确认反馈尚未登记')
        else:
            raise ValueError('未知唐门完成类型')
        return self


def channel_state(service):
    pending = service.pending
    return (id(service.source), tuple(sorted(service.done)), service.next_at, service.owned,
            service.flow, service.epoch, service.generation, service.mode,
            None if pending is None else (id(pending), pending['raw'], pending['ordinal'],
                pending['epoch'], pending['wire_flow'], pending['retry_at'], pending['attempts']),
            tuple((raw, id(row), row.get('done')) for raw, row in service.issued.items()))


def complete(kind, owner, producer, before, proof, detail=(), *, action=None):
    record = Completed(_SEAL, kind, owner, producer, action, before[0], owner.store.state,
                       before[1], _state(owner), proof, detail, '')
    record = replace(record, signature=record.digest())
    _ISSUED[id(record)] = record
    record.validate(action)
    return record
