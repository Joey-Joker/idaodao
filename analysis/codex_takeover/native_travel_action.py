"""入本落地点沿原旅行保存流程提交，再交接到下一个动作。"""
import copy
import uuid
from dataclasses import dataclass
from weakref import WeakValueDictionary

from native_career_event_read import _hash
from native_career_lifecycle import runtime_stamp

_SEAL = object()
_COMPLETED = WeakValueDictionary()


@dataclass(frozen=True, eq=False)
class CompletedGround:
    seal: object
    action: object
    travel: object
    destination: dict
    ground: dict
    proposal: object
    after: object
    signature: str

    @property
    def committed(self):
        return True

    def digest(self):
        return _hash((id(self.action), id(self.travel), self.destination,
                      self.ground, self.proposal, self.after))

    def validate(self, action):
        owner = action.owner
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.travel is not owner.c.travel
                or self.signature != self.digest() or owner.store.state is not self.after
                or self.after is action.before.before_store
                or self.travel.location != self.destination or self.travel.ground_pending
                or self.travel.ground != self.ground):
            raise ValueError('旅行落点完成凭据与原动作或已安装位置不符')
        if ({key: value for key, value in vars(self.after).items() if key != 'achievements'}
                != {key: value for key, value in vars(self.proposal).items() if key != 'achievements'}):
            raise ValueError('旅行落点保存偏离原位置草稿')
        expected = copy.copy(action.before)
        expected.before_store = self.after
        expected.store_sha = _hash(self.after)
        expected.validate()
        if runtime_stamp(action.entry) != action.before.lifecycle_stamp:
            raise ValueError('旅行落点保存改变了职业生命周期')
        from native_dungeon_units import rows
        current = dict(rows(owner))
        if (current.keys() != action.before.targets.keys()
                or any(current[actor] is not node or node != state
                       for actor, (node, state) in action.before.targets.items())):
            raise ValueError('旅行落点保存改变了战斗目标')
        return self


def save_ground(travel, sample, action):
    from native_purchase_store import transaction_lock
    from native_travel import Travel

    action.validate()
    action.before.validate()
    owner = action.owner
    if (type(travel) is not Travel or travel is not owner.c.travel
            or travel.mall is not owner.mall or not travel.ground_pending
            or sample != action.sample(travel.scene, travel.actor, travel.location['map_id'])
            or abs(sample['physical_position'][2] - travel.ground['physical_z']) > 30):
        raise ValueError('旅行落点必须来自原动作位置及原地面查询')
    destination = dict(travel.location)
    destination.update(zip(('x', 'y', 'z', 'layer'), sample['position']))
    proposal = copy.deepcopy(owner.store.state)
    proposal.travel['instance']['location'] = copy.deepcopy(destination)
    planned = copy.deepcopy(proposal)
    with transaction_lock(owner.store):
        action.before.validate()
        owner.store.assert_current_save()
        travel._commit(proposal, uuid.uuid4().hex)
    travel.location = destination
    travel.ground_pending = False
    receipt = CompletedGround(_SEAL, action, travel, copy.deepcopy(destination),
        copy.deepcopy(travel.ground), planned, owner.store.state, '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    action.record_travel_ground(receipt)
