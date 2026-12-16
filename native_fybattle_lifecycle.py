"""馥郁入场、加载确认、退出与取消均由同一旅行事务提交。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

from native_fybattle_backend import CAPACITIES, SECTION, POLICY_SHA256, validate_state
from native_fybattle_packets import changes, initial, discard_on_exit
from native_purchase_store import PurchaseError

SCENES = Path(__file__).resolve().parent / 'static/gifts/fybattle_scope50_20261207/scene_contracts.json'


@cache
def scenes():
    from native_fybattle_backend import POLICY
    policy = json.loads(POLICY.read_bytes())
    raw = SCENES.read_bytes()
    if sha256(raw).hexdigest() != policy['scene_contracts_sha256']:
        raise ValueError('馥郁原地图及落点契约改变')
    return json.loads(raw)['scenes']


def is_context(context):
    return context is not None and (context['plane_id'], context['map_id']) in ((501418, 260009), (501419, 260010))


def initialize(proposed, context):
    if not is_context(context) or context['phase'] != 'loading':
        raise PurchaseError('馥郁入场必须由真实加载预约初始化')
    previous = proposed.identity['activities'].get(SECTION)
    if previous is not None:
        validate_state(previous)
        if previous['phase'] != 'ended':
            raise PurchaseError('请先退出原馥郁实例')
    pending = proposed.travel['pending']
    if pending is None or pending['scope'] != 'instance_enter':
        raise PurchaseError('缺少馥郁入场事务')
    pending['fybattle_previous'] = deepcopy(previous)
    state = dict(version=2, policy_sha256=POLICY_SHA256,
        instance_id=context['id'], map_id=context['map_id'], plane_id=context['plane_id'],
        started_at=context['created'], phase='prepare', buff_layers={'301371': 0},
        containers={name: [] for name in CAPACITIES}, wallets={}, last_bell_cycle=-1,
        cooldowns={}, receipts={})
    if previous is not None:
        state['containers'] = deepcopy(previous['containers'])
        state['wallets'] = dict(previous['wallets'])
        from native_fybattle_crafting import progress
        state['progress'] = progress(previous)
        if 'talents'in previous:
            state['talents']=deepcopy(previous['talents'])
        if 'imprints'in previous:
            state['imprints']=deepcopy(previous['imprints'])
    validate_state(state)
    initial(state['containers'])
    proposed.identity['activities'][SECTION] = state


def restore_entry(proposed, pending):
    if 'fybattle_previous' not in pending:
        return
    previous = pending['fybattle_previous']
    if previous is None:
        proposed.identity['activities'].pop(SECTION, None)
    else:
        validate_state(previous)
        proposed.identity['activities'][SECTION] = deepcopy(previous)


def prepare_transition(previous, proposed):
    old, new = previous.travel, proposed.travel
    old_context = old['instance']
    pending_context = old['pending'].get('previous_instance') if old['pending'] is not None else None
    if not any(is_context(c) for c in (old_context, pending_context, new['instance'])):
        return []
    state = proposed.identity['activities'].get(SECTION)
    if state is None:
        return []
    validate_state(state)
    context = new['instance']
    if is_context(context):
        if (state['instance_id'], state['plane_id'], state['map_id']) != (context['id'], context['plane_id'], context['map_id']):
            raise PurchaseError('馥郁物品实例与加载场景不一致')
        if context['phase'] == 'active' and new['pending'] is None and state['phase'] == 'prepare':
            state['phase'] = 'running'
            if 'talents'in state:
                from native_fybattle_talents import entry_money
                from native_fybattle_backend import MAX_MONEY
                amount=entry_money(state)
                if state['wallets'].get('15',0)+amount>MAX_MONEY:
                    raise PurchaseError('馥郁入场招财超过本地余额上限')
                if amount:state['wallets']['15']=state['wallets'].get('15',0)+amount
                state['talent_entry']=dict(version=1,money=amount)
            validate_state(state)
            return initial(state['containers'])
        return []
    departing = old_context if is_context(old_context) else pending_context
    if new['pending'] is not None or not is_context(departing) or state['instance_id'] != departing['id']:
        return []
    if state['phase'] == 'ended':
        return []
    before = deepcopy(state['containers'])
    state['containers'], removed = discard_on_exit(before)
    state['phase'] = 'ended'
    packets = []
    if state['version'] == 3:
        from native_fybattle_combat import clear
        packets = clear(state['combat'], state['combat']['actor'])
    validate_state(state)
    # 离场隐藏整个专用物品缓存；152种非临时模板仍保存在独立容器中。
    return [*packets, *changes(before, {name: [] for name in CAPACITIES})]
