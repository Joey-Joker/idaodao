"""商城原购买在阿筑动作边界内完成后，认证订单及背包安装。"""
import copy
import hashlib
from dataclasses import dataclass
from weakref import WeakValueDictionary

from native_career_event_read import _hash

_SEAL = object()
_COMPLETED = WeakValueDictionary()


@dataclass(frozen=True, eq=False)
class CompletedPurchase:
    seal: object
    action: object
    mall: object
    request: bytes
    before: object
    after: object
    after_hash: str
    token: str

    @property
    def committed(self):
        return self.after is not self.before

    def validate(self, action):
        mall = self.mall
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or mall is not action.owner.mall
                or mall is not action.owner.c.active[2]
                or self.before is not action.before.before_store
                or mall.store.state is not self.after or _hash(self.after) != self.after_hash
                or self.token != mall.nonce + ':' + hashlib.sha256(self.request).hexdigest()
                or self.token not in self.after.receipts):
            raise ValueError('商城完成凭据不属于本次原购买')
        action.boundary.validate_request(action.owner.c, 0x3a6b, self.request)
        allowed = {'items', 'next_guid', 'wallets', 'receipts', 'membership', 'social', 'achievements'}
        for key, value in vars(self.before).items():
            if key not in allowed and getattr(self.after, key) != value:
                raise ValueError('商城购买改变了订单之外的存档字段')
        from family_rebate import SPENDING
        if ({k: v for k, v in self.before.social.items() if k != SPENDING}
                != {k: v for k, v in self.after.social.items() if k != SPENDING}):
            raise ValueError('商城购买改变了返利之外的社交状态')
        expected_receipts = dict(self.before.receipts)
        expected_receipts[self.token] = self.after.receipts[self.token]
        if self.after.receipts != expected_receipts:
            raise ValueError('商城购买混入了其他订单')
        if self.committed:
            if self.token in self.before.receipts:
                raise ValueError('商城重复订单不能再次提交')
            wallets = dict(self.before.wallets)
            for line in mall.store._receipt_lines(self.after.receipts[self.token]):
                wallets[line['currency']] -= line['quantity'] * line['unit_price']
            if wallets != self.after.wallets:
                raise ValueError('商城扣款与原订单不符')
        if mall.items.bag.items != {(i.container, i.position): i for i in self.after.items}:
            raise ValueError('商城背包尚未安装')
        expected = copy.copy(action.before)
        expected.before_store = self.after
        expected.store_sha = self.after_hash
        expected.validate()
        from native_career_lifecycle import runtime_stamp
        if runtime_stamp(action.entry) != action.before.lifecycle_stamp:
            raise ValueError('商城购买改变了原职业阶段')
        return self


def handle(mall, inner, action):
    action.validate()
    action.before.validate()
    before = mall.store.state
    packets = mall.handle_request(0x3a6b, inner, raise_io_errors=True)
    token = mall.nonce + ':' + hashlib.sha256(inner).hexdigest()
    if token in mall.store.state.receipts:
        receipt = CompletedPurchase(_SEAL, action, mall, inner, before,
            mall.store.state, _hash(mall.store.state), token)
        _COMPLETED[id(receipt)] = receipt
        action.record_mall_purchase(receipt)
    return packets
