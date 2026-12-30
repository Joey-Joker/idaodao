"""切磋与庄园胜利待领取事件和角色存档共用一个持久提交点。"""
from base64 import b64decode, b64encode
import json
import math
import os
import re

OUTBOX_FILE = 'offline_achievement_duel.outbox.json'
JOURNAL_FILE = 'offline_achievement_duel.pending.json'
MAX_PENDING = 4096
_MANOR_EVENTS = (200251, 200261)
_MANOR_ROW = 'manor'


def _save_name(name):
    from native_purchase_store import PurchaseError
    reserved = {OUTBOX_FILE, JOURNAL_FILE, 'offline_roles.json',
                'offline_family_leadership.pending.json'}
    if (type(name) is not str or not name or name in ('.', '..') or os.path.isreserved(name)
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) is not None
            or os.path.normcase(name) in reserved):
        raise PurchaseError('切磋角色存档文件名错误')
    return os.path.normcase(name)


def _decode_outbox(raw):
    from native_purchase_store import MAX_BYTES, PurchaseError
    from native_inventory_store import no_duplicate_keys
    if raw is None:
        return []
    if len(raw) > MAX_BYTES:
        raise PurchaseError('切磋待领取事件超出存档容量')
    rows = json.loads(raw, object_pairs_hook=no_duplicate_keys)
    if type(rows) is not list or len(rows) > MAX_PENDING:
        raise PurchaseError('切磋待领取事件数量错误')
    tokens = set()
    for row in rows:
        if (type(row) is not list or len(row) not in (4, 5)
                or type(row[0]) is not str or re.fullmatch('[0-9a-f]{32}', row[0]) is None
                or type(row[1]) is not int or not 0 < row[1] < 2**64
                or type(row[2]) is not int or not 0 < row[2] < 2**64
                or (len(row) == 5 and (row[4] != _MANOR_ROW or row[2] not in _MANOR_EVENTS))
                or row[0] in tokens):
            raise PurchaseError('切磋待领取事件内容错误')
        _save_name(row[3])
        tokens.add(row[0])
    return rows


def has_pending(root, actor, save_name=None):
    from native_purchase_store import _read_purchase_bytes
    return any(row[1] == actor and (save_name is None or os.path.normcase(row[3]) == os.path.normcase(save_name))
               for row in _decode_outbox(_read_purchase_bytes(root / OUTBOX_FILE)))


def prepare(path, actor, proposed, duel_victory, *, consume, manor_victory=None, consume_manor=False):
    from achievement_events import record, record_player_duel_result
    from native_purchase_store import MAX_BYTES, PurchaseError, _read_purchase_bytes

    if duel_victory is not None and manor_victory is not None:
        raise PurchaseError('同一次结算不能同时登记切磋与庄园胜利')
    raw = _read_purchase_bytes(path.parent / OUTBOX_FILE)
    rows = _decode_outbox(raw)
    save_name = os.path.normcase(path.name)
    pending, remaining = [], []
    for row in rows:
        eligible = consume if len(row) == 4 else consume_manor
        if eligible and row[1] == actor and os.path.normcase(row[3]) == save_name:
            pending.append(row)
        else:
            remaining.append(row)
    victory = manor_victory if manor_victory is not None else duel_victory
    if not pending and victory is None:
        return None
    for row in pending:
        if len(row) == 4:
            record_player_duel_result(proposed, True, row[2])
        else:
            record(proposed, 212, (row[2],))
    if victory is not None:
        event_id, winner, value, winner_file = victory
        kind = '庄园' if manor_victory is not None else '切磋'
        _save_name(winner_file)
        if (type(event_id) is not str or re.fullmatch('[0-9a-f]{32}', event_id) is None
                or type(winner) is not int or not 0 < winner < 2**64 or winner == actor):
            raise PurchaseError(f'{kind}结算事件错误')
        if any(row[0] == event_id for row in rows):
            raise PurchaseError(f'{kind}结算事件已提交，禁止再次结算')
        if manor_victory is not None:
            if type(value) is not int or value not in _MANOR_EVENTS:
                raise PurchaseError('庄园结算事件错误')
            remaining.append([event_id, winner, value, winner_file, _MANOR_ROW])
        else:
            if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value < 2**64:
                raise PurchaseError('切磋结算事件错误')
            record_player_duel_result(proposed, False, value)
            remaining.append([event_id, winner, max(1, math.ceil(value)), winner_file])
    if len(remaining) > MAX_PENDING:
        raise PurchaseError('切磋待领取事件已满，请先保存胜方进度')
    data = json.dumps(remaining, separators=(',', ':')).encode('ascii')
    if len(data) > MAX_BYTES:
        raise PurchaseError('切磋待领取事件超出存档容量')
    return raw, data


def begin(path, before, data, outbox):
    from native_purchase_store import _replace_purchase_bytes, _save_digest
    _save_name(path.name)
    rows = [[path.name, before, _save_digest(data), b64encode(data).decode('ascii')],
            [OUTBOX_FILE, _save_digest(outbox[0]), _save_digest(outbox[1]),
             b64encode(outbox[1]).decode('ascii')]]
    _replace_purchase_bytes(path.parent / JOURNAL_FILE,
                            json.dumps(rows, separators=(',', ':')).encode('ascii'))
    return rows


def finish(root, rows):
    from native_purchase_store import PurchaseError, _read_purchase_bytes, _replace_purchase_bytes, _save_digest
    pending = []
    for name, before, after, encoded in rows:
        path = root / name
        data = b64decode(encoded, validate=True)
        current = _save_digest(_read_purchase_bytes(path))
        if current != after:
            if current != before:
                raise PurchaseError('切磋结算期间存档已被其他写入者修改')
            pending.append((path, data))
    for path, data in pending:
        _replace_purchase_bytes(path, data)
    (root / JOURNAL_FILE).unlink()


def recover(root):
    from native_purchase_store import MAX_BYTES, SCHEMA, PurchaseError, _read_purchase_bytes, _save_digest
    import native_inventory_store as legacy
    from native_inventory_store import no_duplicate_keys
    try:
        with (root / JOURNAL_FILE).open('rb') as stream:
            raw = stream.read(3 * MAX_BYTES + 1)
    except FileNotFoundError:
        return
    if len(raw) > 3 * MAX_BYTES:
        raise PurchaseError('切磋结算事务超出存档容量')
    rows = json.loads(raw, object_pairs_hook=no_duplicate_keys)
    if type(rows) is not list or len(rows) != 2:
        raise PurchaseError('切磋结算事务字段错误')
    for row in rows:
        if (type(row) is not list or len(row) != 4 or type(row[0]) is not str
                or not row[0] or row[0] in ('.', '..') or any(c in row[0] for c in '/\\:')
                or row[0] == JOURNAL_FILE
                or row[1] is not None and (type(row[1]) is not str or re.fullmatch('[0-9a-f]{64}', row[1]) is None)
                or type(row[2]) is not str or re.fullmatch('[0-9a-f]{64}', row[2]) is None
                or type(row[3]) is not str):
            raise PurchaseError('切磋结算事务记录错误')
        data = b64decode(row[3], validate=True)
        if len(data) > MAX_BYTES or _save_digest(data) != row[2]:
            raise PurchaseError('切磋结算事务内容校验失败')
    if rows[1][0] != OUTBOX_FILE or rows[0][0] == OUTBOX_FILE:
        raise PurchaseError('切磋结算事务路径错误')
    _save_name(rows[0][0])
    role = json.loads(b64decode(rows[0][3], validate=True), object_pairs_hook=no_duplicate_keys)
    if (type(role) is not dict or role.get('schema') != SCHEMA
            or type(role.get('actor_id')) is not int or not 0 < role['actor_id'] < 2**64):
        raise PurchaseError('切磋结算事务缺少角色存档身份')
    previous = _read_purchase_bytes(root / rows[0][0])
    if previous is not None and _save_digest(previous) == rows[0][1]:
        old_role = json.loads(previous, object_pairs_hook=no_duplicate_keys)
        if (type(old_role) is not dict or old_role.get('schema') not in (SCHEMA, legacy.SCHEMA)
                or type(old_role.get('actor_id')) is not int or old_role['actor_id'] != role['actor_id']):
            raise PurchaseError('切磋结算事务角色身份不匹配')
    _decode_outbox(b64decode(rows[1][3], validate=True))
    finish(root, rows)
