"""Durability repair for the original portable shop."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
import hashlib
import json
from math import ceil
from pathlib import Path
import struct

from identity_state import remaining_receipt_capacity
from native_items import EquipmentItem, NormalItem, build_update
from native_purchase_store import PurchaseError, transaction_lock
from native_system_chat import build_system_chat
from npc_protocol import build_npc_shop_repair_response, decode_npc_shop_repair_request


SOURCE = Path(__file__).resolve().parent / 'static/identity/pet_shop_material_repair_rules_20261120.json'
SOURCE_SHA = 'a592a00a6093ccfd1ad9b5bff8915a4b9134559e987c82d76c3b1ac618941833'


@lru_cache(maxsize=1)
def rules():
    data = SOURCE.read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA:
        raise ValueError('随身商店原版耐久修理数据已变化')
    source = json.loads(data)
    rows = {int(template): (maximum, rate, ()) for template, (maximum, rate) in source['ordinary_rows'].items()}
    rows.update({int(template): values for template, values in source['material_rows'].items()})
    return rows


def float32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def quote(item, maximum, rate):
    ratio = float32(float32(item.durability) / float32(maximum))
    missing = float32(1.0 - ratio)
    return int(max(1.0, float32(missing * float32(rate))))


def body_equipment(item):
    # 32DE7C0 visits internal slots 0..50 (container 1) and 910..925 (container 8).
    return item.container == 1 and item.position < 51 or item.container == 8 and item.position < 16


def repair(shop, inner):
    host = shop.host
    mall = host.mall
    store = mall.store
    try:
        action, npc, _, command = decode_npc_shop_repair_request(inner, mall.actor)
    except ValueError:
        return []

    operation = 'pet_shop_repair_single' if action == 5 else 'pet_shop_repair_body'
    try:
        with transaction_lock(store):
            if shop.opened is None or shop.opened != shop._scope() or not shop.open_attribute():
                raise PurchaseError('请先通过已启用的宠物技能打开随身商店。')
            store.assert_current_save()
            previous = host.tx.previous(operation, command, inner)
            if previous is not None:
                equipped = [item for item in store.state.equipped if body_equipment(item)]
                return [*previous, *mall.snapshot_packets(), build_update(equipped), mall.money()]

            proposed = deepcopy(store.state)
            history = proposed.identity['history']
            if remaining_receipt_capacity(proposed.identity) < 1:
                raise PurchaseError('身份交易记录已满。')
            if action == 5:
                container, position = command['container'], command['position']
                collection = proposed.items if container == 2 else proposed.equipped
                candidates = [item for item in collection if type(item) is EquipmentItem
                              and (item.container, item.position) == (container, position)
                              and (container == 2 or body_equipment(item))]
            else:
                collection = proposed.equipped
                candidates = [item for item in collection if body_equipment(item)]

            catalog = rules()
            quoted = []
            materials = Counter()
            now = int(host.clock())
            for item in candidates:
                if item.expire_time and item.expire_time <= now:
                    continue
                rule = catalog.get(item.template_id)
                if rule is None or item.durability >= rule[0]:
                    continue
                maximum, rate, ingredients = rule
                # The single and body previews round each equipment's material
                # requirement upwards before the body preview adds them.
                for tid, units in ingredients:
                    materials[tid] += ceil(float32(float32(maximum - item.durability) / units))
                quoted.append((item, maximum, quote(item, maximum, rate), ingredients))

            if not quoted:
                raise PurchaseError('没有可修理的受损装备。')
            material_stacks = {}
            if materials:
                available = Counter()
                for stack in proposed.items:
                    if type(stack) is NormalItem and stack.subtype == 0 and stack.template_id in materials:
                        material_stacks[stack.position] = stack
                        available[stack.template_id] += stack.count
                if any(available[tid] < amount for tid, amount in materials.items()):
                    if action == 5:
                        raise PurchaseError('装备修理所需材料不足。')
                    quoted = [entry for entry in quoted if not entry[3]]
                    if not quoted:
                        raise PurchaseError('装备修理所需材料不足。')
                    materials.clear()
                    material_stacks.clear()

            cost = sum(fee for _, _, fee, _ in quoted)
            bound = proposed.wallets.get('bound_silver', 0)
            silver = proposed.wallets.get('silver', 0)
            if bound + silver < cost:
                raise PurchaseError('修理所需银两不足。')
            bound_cost = min(cost, bound)
            proposed.wallets['bound_silver'] = bound - bound_cost
            proposed.wallets['silver'] = silver - (cost - bound_cost)
            changed = []
            for item, maximum, _, _ in quoted:
                repaired = replace(item, durability=maximum)
                collection[collection.index(item)] = repaired
                changed.append(repaired)
            for tid, amount in materials.items():
                store._consume_exchange_items(proposed, tid, amount)
            remaining = {stack.position: stack for stack in proposed.items if stack.position in material_stacks}
            clear = [(2, pos) for pos in material_stacks.keys() - remaining.keys()]
            inventory = build_update([*changed, *(stack for pos, stack in remaining.items()
                                                if stack != material_stacks[pos])], clear=clear)
            reply = build_npc_shop_repair_response(action, npc, error=0, cost=cost, materials=materials)
            history[host.tx.token(operation, inner)] = {
                'operation': operation, 'command': command, 'response': [reply.hex()],
            }
            store._commit(proposed)
    except (ValueError, OSError) as error:
        message = str(error) if isinstance(error, ValueError) else '修理存档写入失败，请重试。'
        host.emit('pet_shop_repair_rejected', action=action, reason=str(error))
        return [build_npc_shop_repair_response(action, npc, error=-1),
                build_system_chat(message, server_time=int(host.clock()))]

    mall._restore()
    host.emit('pet_shop_repair', action=action, cost=cost, equipment=len(changed))
    return [reply, inventory, mall.money()]
