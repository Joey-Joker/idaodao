"""Jiangyang port map information and the local character's Song money investment."""

from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from native_items import response
from native_system_chat import build_system_chat
import quest_protocol as quest
from skill_protocol import request_body


INFO, INFO_REPLY, INVEST, INVEST_REPLY = 0x7149, 0x714A, 0x714B, 0x714C
REQUESTS = (INFO, INVEST)
SOURCE = Path(__file__).with_name('static') / 'mall/east_sea_jiangyang_investment_original_20261121.json'
SOURCE_SHA256 = '8c37d6071eeb8b90135229decc000f2b7a56e90950c4e57cf801e2e9bd8bff90'
MAX_DEPOSITS = 4096
MONEY = 'native_money_11'
LEGACY_ISLAND_ID = 2


@cache
def source():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('江洋港投资原始配置发生变化')
    return json.loads(raw)


def totals_by_island(deposits):
    totals = {}
    for receipt in deposits.values():
        if type(receipt) is int:
            island, amount = LEGACY_ISLAND_ID, receipt
        else:
            island, amount = receipt['island_id'], receipt['amount']
        totals[island] = totals.get(island, 0) + amount
    return totals


def validate(deposits):
    if type(deposits) is not dict or len(deposits) > MAX_DEPOSITS:
        raise ValueError('航海投资记录无效')
    for token, receipt in deposits.items():
        if type(token) is not str or not re.fullmatch('[a-f0-9]{64}', token):
            raise ValueError('航海投资回执编号无效')
        if type(receipt) is int:
            amount = receipt
        else:
            if type(receipt) is not dict or receipt.keys() != {'island_id', 'amount'}:
                raise ValueError('航海投资回执字段无效')
            island, amount = receipt['island_id'], receipt['amount']
            if type(island) is not int or island != source()['port']['id']:
                raise ValueError('航海投资港口编号无效')
        if type(amount) is not int or not 0 < amount < 2**31:
            raise ValueError('航海投资金额无效')


def build_info(island, amount, *, error=0):
    data = source()
    defaults = data['defaults']
    # Local play has no other investors, advisers or trade activity. The port
    # starts at its original first level and its fund is the recorded deposits.
    level = data['port']['levels'][0]['level'] if not error else 0
    empty = b'\x00\x00\x00\x01\x00'
    body = struct.pack('>iiBiQQQB', error, island, level, 0, amount, amount, 0, 0)
    body += empty + struct.pack('>i', 0) + empty + empty
    body += struct.pack('>QBQQQBii', 0, 0, 0, 0, 0, 0, defaults['sell_tax'], defaults['buy_tax'])
    return response(INFO_REPLY, body)


def build_result(island, amount, *, error=0):
    return response(INVEST_REPLY, struct.pack('>iiQQ', island, error, amount, amount))


def handle(sailing, mid, inner):
    from native_purchase_store import PurchaseError, transaction_lock
    from native_sailing_quests import INVESTMENT, investment_island, investment_target

    store = sailing.mall.store
    try:
        body = request_body(mid, inner)
        if int.from_bytes(inner[16:24], 'big') != store.actor:
            return []
        values = struct.unpack('>i' if mid == INFO else '>ii', body)
    except (ValueError, struct.error):
        return []
    port = source()['port']
    island = values[0]
    if island != port['id']:
        return [build_info(island, 0, error=-120008) if mid == INFO
                else build_result(island, 0, error=-120008)]

    with transaction_lock(store):
        state = store.state
        amount = totals_by_island(state.sailing_investment).get(island, 0)
        if mid == INFO:
            return [build_info(island, amount)]
        token = sha256(sailing.quick.nonce.encode() + inner).hexdigest()
        if token in state.sailing_investment:
            return [build_result(island, amount), sailing.mall.money(), sailing.quick.snapshot(state)]
        charge = values[1]
        try:
            if not sailing._public(state) or sailing.c.npcs.map_id != port['map_id']:
                raise PurchaseError('请在江洋港投资。')
            if charge <= 0:
                raise PurchaseError('投资金额须大于零。')
            funds = state.wallets.get(MONEY, 0)
            if funds < charge:
                raise PurchaseError('宋钱不足，投资未提交。')
            if len(state.sailing_investment) >= MAX_DEPOSITS:
                raise PurchaseError('当前投资记录已满。')
            draft = deepcopy(state)
            draft.wallets[MONEY] = funds - charge
            draft.sailing_investment[token] = {'island_id': island, 'amount': charge}
            row = draft.sailing_quests
            events = []
            if (row.get('quest') == INVESTMENT and not row['bits'] & 1
                    and island == investment_island()
                    and amount + charge >= investment_target()):
                row['bits'] |= 1
                events.append(quest.build_events([(1, (INVESTMENT, 0, 1, None))]))
            store.assert_current_save()
            store._commit(draft)
            return [build_result(island, amount + charge), sailing.mall.money(), *events]
        except (OSError, PurchaseError) as error:
            sailing.quick.emit('sailing_investment_rejected', actor=store.actor, reason=str(error))
            notice = '投资暂时无法保存，宋钱仍在。' if isinstance(error, OSError) else str(error)
            return [build_result(island, amount, error=-120008),
                    build_system_chat(notice, server_time=int(store.wall_clock()))]
