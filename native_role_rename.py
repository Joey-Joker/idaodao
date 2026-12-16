"""Native role name prelock and one durable rename-and-item transaction."""

import copy
import hashlib
from pathlib import Path
from weakref import WeakKeyDictionary

from native_role_protocol import (
    RENAME_CONFIRM, RENAME_PRELOCK, build_rename_confirm, build_rename_prelock,
    decode_rename_request, role_used_name,
)
from native_role_store import encode_roles, load_roles
from native_items import NormalItem
from native_purchase_store import PurchaseError, RoleEditPending, commit_role_edit, purchase_save_guard, transaction_lock
from native_system_chat import build_system_chat


ITEM = 2490082
MIN_LEVEL = 30
COOLDOWN = 604800  # RoleRuntimeCfgTable.nResetNameCdTime
RESERVATION_SECONDS = 60
REJECTED = -120008
_reserved = WeakKeyDictionary()


class RoleRename:
    def __init__(self, path, emit):
        self.path = Path(path).resolve()
        self.emit = emit
        self.delivery = None

    def clear(self):
        with purchase_save_guard:
            _reserved.pop(self, None)
            self.delivery = None

    def _qualify(self, current, now):
        if current['level'] < MIN_LEVEL:
            raise PurchaseError('达到30级后才可使用改名符。')
        history = current.get('name_history')
        if history and now < history['last'] + COOLDOWN:
            raise PurchaseError('改名后7天内无法再次改名。')

    def _publish(self, role, updated, mall, tail):
        changed = role['name'] != updated['name']
        role.update(name=updated['name'], name_history=updated['name_history'])
        mall._restore()
        self.delivery = None
        if changed:self.emit('local_role_renamed', actor=mall.actor, name=role['name'])
        return [build_rename_confirm(role['name'].encode('utf-8'), role_used_name(role), 0, 1, tail),
                *mall.snapshot_packets()]

    def poll(self, role, mall):
        if self.delivery is None:
            return []
        updated, tail = self.delivery
        if role['actor_id'] != updated['actor_id']:
            self.delivery = None
            return []
        try:
            # Reading either store completes the ready transaction before publishing.
            load_roles(self.path)
        except RoleEditPending:
            return []
        return self._publish(role, updated, mall, tail)

    def handle(self, mid, inner, role, uid, mall):
        if not role or int.from_bytes(inner[16:24], 'big') not in (0, role['actor_id']):
            return []
        try:
            request = decode_rename_request(mid, inner)
        except ValueError:
            return []
        actor, tail, store = role['actor_id'], request['tail'], mall.store
        if mid == RENAME_PRELOCK and (request['actor'] != actor or request['uid'] != uid):
            return []
        with transaction_lock(store), purchase_save_guard:
            try:
                roles = load_roles(self.path) or ()
                current = next((r for r in roles if r['actor_id'] == actor), None)
                if current is None:
                    raise PurchaseError('角色已不存在。')
                now = int(store.wall_clock())
                if mid == RENAME_PRELOCK:
                    name = request['name']
                    _reserved.pop(self, None)
                    self._qualify(current, now)
                    if not name.strip() or not name.isprintable() or any(r['name'] == name for r in roles):
                        raise PurchaseError('该角色名称无效或已被使用。')
                    if any(reservation[1] == name and reservation[3]() < reservation[2]
                           for owner, reservation in _reserved.items() if owner.path == self.path):
                        raise PurchaseError('该角色名称正在被确认。')
                    if not any(type(item) is NormalItem and item.template_id == ITEM and item.subtype == 0
                               for item in store.state.items):
                        raise PurchaseError('缺少改名符。')
                    _reserved[self] = actor, name, store.mono_clock()+RESERVATION_SECONDS, store.mono_clock
                    return [build_rename_prelock(actor, name.encode('utf-8'), 0, tail)]

                if not request['commit']:
                    _reserved.pop(self, None)
                    return [build_rename_confirm(current['name'].encode('utf-8'), role_used_name(current), 0, 0, tail)]
                if request['item'] != ITEM:
                    raise PurchaseError('请选择原改名符。')
                token = hashlib.sha256((mall.nonce+':').encode() + inner).hexdigest()
                history = current.get('name_history')
                if history and history['request'] == token:
                    return self._publish(role, current, mall, tail)
                reserved = _reserved.get(self)
                if reserved is None or reserved[0] != actor or reserved[3]() >= reserved[2]:
                    raise PurchaseError('名称预占已失效，请重新确认。')
                name = reserved[1]
                self._qualify(current, now)
                if any(r['name'] == name for r in roles):
                    raise PurchaseError('该角色名称已被使用。')
                initial = history['initial'] if history else current['name']
                previous = [current['name'], *history['previous']] if history else []
                previous = list(dict.fromkeys(n for n in previous if n not in (initial, name)))[:2]
                updated = dict(current, name=name, name_history=dict(initial=initial, previous=previous, last=now, request=token))
                proposed = copy.deepcopy(store.state)
                store._consume_exchange_items(proposed, ITEM, 1)
                encoded = encode_roles([updated if r['actor_id'] == actor else r for r in roles])
                try:
                    commit_role_edit(store, proposed, encoded)
                except RoleEditPending:
                    self.delivery = updated, tail
                    _reserved.pop(self, None)
                    raise
                _reserved.pop(self, None)
                return self._publish(role, updated, mall, tail)
            except RoleEditPending as error:
                return [build_system_chat(str(error), server_time=int(store.wall_clock()))]
            except (OSError, ValueError) as error:
                message = '角色改名暂时无法保存。' if isinstance(error, OSError) else str(error)
                if message == 'Insufficient exchange items':message = '缺少改名符。'
                notice = build_system_chat(message, server_time=int(store.wall_clock()))
                if mid == RENAME_PRELOCK:
                    return [build_rename_prelock(actor, request['name'].encode('utf-8'), REJECTED, tail), notice]
                return [build_rename_confirm(b'', (0, (), b''), REJECTED, request['commit'], tail), notice]
