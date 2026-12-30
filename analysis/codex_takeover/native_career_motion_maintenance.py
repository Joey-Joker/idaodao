"""帮派每日维护和枭野奖励入库的提交记录，供等待地形的纯位移接续。"""
from collections import deque
from dataclasses import dataclass, replace
import copy
import hashlib
import pickle


@dataclass(frozen=True)
class Maintenance:
    store: object
    producer: object
    before: object
    after: object
    signature: str


def _signature(store, producer, before, after):
    return hashlib.sha256(pickle.dumps((id(store), id(producer), before, after), protocol=5)).hexdigest()


def commit(producer, holder, proposed):
    from native_social import NativeSocial
    from native_purchase_store import _live_stores, commit_family_saves

    if type(producer) is not NativeSocial:
        raise ValueError('帮派后台结算记录必须来自原帮派服务')
    if replace(holder.state, social=proposed.social) != proposed:
        raise ValueError('帮派后台结算提交了额外角色存档变化')
    if holder is producer.mall.store:
        stores = [holder]
    else:
        # 成员触发维护时，原帮派事务同步在线帮主的同一份存档。
        stores = [store for store in _live_stores[holder.path.resolve()]
                  if store.persisted_sha256 == holder.persisted_sha256]
    previous = [(store, copy.deepcopy(store.state), store.persisted_sha256) for store in stores]
    try:
        if holder is producer.mall.store:
            holder._commit(proposed)
        else:
            commit_family_saves(producer.root, [(holder, proposed)])
    finally:
        # 帮派事务的日志持久化就是提交点，之后逐文件安装失败仍保留已提交记录。
        for store, before, digest in previous:
            if store.persisted_sha256 == digest:
                continue
            after = copy.deepcopy(store.state)
            record = Maintenance(store, producer, before, after, _signature(store, producer, before, after))
            rows = getattr(store, '_motion_family_maintenance', None)
            if rows is None:
                rows = deque(maxlen=16)
                store._motion_family_maintenance = rows
            rows.append(record)


def matches(store, before, after, before_powers, after_powers, receipts_changed):
    from native_resource_tick_receipt import matches as resource_ticks_match

    def follows(old, new, old_powers, new_powers):
        return (old_powers == new_powers and receipts_changed(old, new)
                or resource_ticks_match(store, old, new, old_powers, new_powers))

    if follows(before, after, before_powers, after_powers):
        return True
    current, powers = before, before_powers
    for row in getattr(store, '_motion_family_maintenance', ()):
        maintenance_powers = dict(powers)
        maintenance_powers.update(row.before.powers)
        if not follows(current, row.before, powers, maintenance_powers):
            continue
        if (row.store is not store
                or row.signature != _signature(store, row.producer, row.before, row.after)):
            raise ValueError('帮派后台结算提交记录已改变')
        current, powers = row.after, maintenance_powers
        if follows(current, after, powers, after_powers):
            return True
    return False
