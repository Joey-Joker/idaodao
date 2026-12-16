"""馥郁50来源的本地事务后端；入口与旅行状态由原生会话统一提交。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re
from native_purchase_store import PurchaseError, transaction_lock
from native_fybattle_inventory import CAPACITIES, pack as pack_slots, move as move_slots, validate_slots, container_names_valid
from native_fybattle_identify import resources as identify_resources, validate_row as validate_identified_row
from native_fybattle_packets import changes as native_changes, initial as native_initial, discard_on_exit, require_context
ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/fybattle_scope50_20261207/original_sources_and_pools.json'
SOURCE_SHA256 = 'db3890a8053e074a34f97f65602750ed91fe12008679e099e69cba3c5695cb93'
POLICY = ROOT / 'static/gifts/fybattle_scope50_20261207/offline_runtime_policy.json'
POLICY_SHA256 = '075226e21e5eec3681bf7f5a8c05921020ca9d3048ed85d579ed62bf4d431a32'
SECTION = 'fybattle'
MAX_MONEY = 2 ** 63 - 1
MAX_RECEIPTS = 4096
DAY_SECONDS = 600

@cache
def resources():
    raw = SOURCE.read_bytes()
    proposal_raw = POLICY.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256 or sha256(proposal_raw).hexdigest() != POLICY_SHA256:
        raise ValueError('馥郁原资源或已采用本地规则发生变化')
    data = json.loads(raw)
    proposal = json.loads(proposal_raw)
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    if len(data['sources']) != 50 or len(data['pools']) != 43 or proposal['enabled'] is not True:
        raise ValueError('馥郁运行范围或本地规则状态改变')
    if sorted(int(k) for k, v in data['item_policies'].items() if v['expire_type'] == 1) != proposal['date_item_ids']:
        raise ValueError('馥郁DATE范围改变')
    for key, entry in data['sources'].items():
        row = entry['row']
        if row != rows[key]:
            raise ValueError('馥郁原来源改变: ' + key)
        if row['use_num'] != 1 or row['batch_max'] != 1 or row['other_batch_effect'] or any((row[k] for k in ('preprocess', 'skill', 'quest', 'extra_type', 'extra_param', 'cost_item', 'cost_item_id', 'reward_id', 'gift_drop_ctrl'))):
            raise ValueError('馥郁来源包含未实现的附加操作: ' + key)
        if row['other_effect'] != f"LuaActorUseFybattleRandomBox({entry['reward_pool']})":
            raise ValueError('馥郁Use调用改变: ' + key)
        simple = f"""if LuaCanActorUseFybattleRandomBox({entry['check_pool']}) then return true else  LuaSendNotice("行囊空间不足") return false end"""
        extended = f"""if LuaCanActorUseFybattleRandomBox({entry['check_pool']}) then if CheckBuffLayerNum(301371,1) then LuaSendNotice("离开馥郁之战后方可使用") return false elseif LuaActorInFybattlePrepare() then LuaSendNotice("准备状态无法使用") return false else return true end else  LuaSendNotice("行囊空间不足") return false end """
        expected = simple if entry['condition_family'] == 'can_only' else extended
        if row['condition'] != expected:
            raise ValueError('馥郁Can/Buff/prepare顺序改变: ' + key)
    identified = identify_resources()
    for key, entry in identified['wrappers'].items():
        if rows[key] != entry['row']:
            raise ValueError('馥郁原鉴定来源改变: ' + key)
    data['item_catalog'].update({key: value['catalog'] for key, value in identified['targets'].items()})
    from native_fybattle_bounties import resources as bounty_resources
    data['item_catalog'].update({key: value['catalog'] for key, value in bounty_resources()['special_items'].items()})
    from native_fybattle_crafting import resources as craft_resources
    data['item_catalog'].update({key: value['catalog'] for key,value in craft_resources()['items'].items()})
    data['item_policies'].update({key: value['policy'] for key,value in craft_resources()['items'].items()})
    return data

@cache
def pools():
    data = resources()
    compiled = {}
    for key, entry in data['pools'].items():
        pool = entry['original']
        root = {k: v for k, v in pool.items() if k not in ('m_nId', 'm_vecNpcDropParcels')}
        allowed = dict(m_eGroupType=0, m_fPosibility=1.0, m_enDispatchMode=0, m_fDispatchParam1=1.0, m_fDispatchParam2=1.0, m_bBound=True, m_iBoundSvrLevel=0, m_iBoundSealLevel=0, m_ePracticePlayType=-1, m_iActivityArray=[], is_limitplay=0, m_training_nodrop=False, m_bNeedCheckPickCondion=False)
        direct = dict(allowed, m_fDispatchParam1=0.0, m_fDispatchParam2=0.0)
        controlled = dict(allowed, m_fDispatchParam1=0.0, m_bBound=False, m_iBoundSealLevel=672233494, is_limitplay=106203752)
        if root not in (allowed, direct, controlled) or pool['m_nId'] != int(key):
            raise ValueError('未覆盖的馥郁根控制: ' + key)
        groups = []
        for pi, parcel in enumerate(pool['m_vecNpcDropParcels']):
            if parcel['m_eDurationType'] != 0 or parcel['m_fPosibility'] != 1.0 or parcel['m_enParcelType'] != 0 or parcel['m_nItemGroupListId']:
                raise ValueError('未覆盖的馥郁包裹: ' + key)
            for gi, group in enumerate(parcel['m_vecNpcDropItemGroups']):
                if group['m_bBound'] is not True or group['m_fPosibility'] != 1.0 or group['m_nRound'] != 1 or any((group[k] for k in ('m_nItemListId', 'm_iBoundSvrLevel', 'm_iBoundSealLevel', 'm_bPracticePlayDeco', 'm_nDropCtrlId', 'm_iMinSvrLevel', 'm_iMaxSvrLevel'))):
                    raise ValueError('未覆盖的馥郁奖励组: ' + key)
                choices = []
                for ni, node in enumerate(group['m_vecNpcDropItems']):
                    if node['m_nWeight'] <= 0 or not 0 < node['m_nCount'] < 2 ** 31 or any((node[k] for k in ('m_nExtCount', 'm_nIndepDropCtrlId', 'm_nValueLevelMin', 'm_nValueLevelMax', 'm_eEquipPosition', 'm_eEquipType'))):
                        raise ValueError('未覆盖的馥郁节点: ' + key)
                    if node['m_enType'] == 2:
                        if node['m_enMoneyType'] != 15:
                            raise ValueError('未覆盖的馥郁货币: ' + key)
                        grant = dict(currency=15, count=node['m_nCount'])
                    else:
                        tid = node['m_nItemId']
                        kind = {0: 'normal', 1: 'equipment'}[node['m_enType']]
                        if data['item_catalog'][str(tid)]['kind'] != kind:
                            raise ValueError('馥郁奖励种类改变: ' + key)
                        grant = dict(template_id=tid, count=node['m_nCount'], bound=True, expire_time=0, kind=kind)
                    choices.append(dict(index=ni, weight=node['m_nWeight'], grant=grant))
                groups.append(dict(parcel=pi, group=gi, choices=choices, total=sum((c['weight'] for c in choices))))
        if not groups:
            raise ValueError('馥郁奖池为空: ' + key)
        compiled[int(key)] = groups
    return compiled

def pack(rows, grants, capacity, allocate):
    return pack_slots(rows, grants, capacity, allocate, resources()['item_catalog'])

def materialize(grant, expiry_by_template, at):
    grant = deepcopy(grant)
    if 'currency' not in grant:
        policy = resources()['item_policies'][str(grant['template_id'])]
        if policy['expire_type'] == 1:
            deadline = expiry_by_template.get(grant['template_id'])
            if deadline is None:
                deadline = 0
            if type(deadline) is not int or not (deadline == 0 or at < deadline < 2 ** 32):
                raise PurchaseError('馥郁DATE奖励明确截止无效或已到期')
            grant['expire_time'] = deadline
    return grant

def can_fit(rows, money, pool_id, *, resolve=lambda grant: grant):
    """遍历并合并所有可达容量状态；不把不同奖励的最坏值相加。"""
    states = [(deepcopy(rows), dict(money))]
    for group in pools()[pool_id]:
        next_states = {}
        for rows, wallets in states:
            for choice in group['choices']:
                bag, coins = (deepcopy(rows), dict(wallets))
                try:
                    grant = resolve(choice['grant'])
                    pack(bag, [grant], CAPACITIES['bag'], lambda: 0)
                    if 'currency' in grant:
                        key = str(grant['currency'])
                        coins[key] = coins.get(key, 0) + grant['count']
                        if coins[key] > MAX_MONEY:
                            return False
                except PurchaseError:
                    return False
                signature = (tuple(sorted(((r['template_id'], r['bound'], r['expire_time'], r['kind'], r['count']) for r in bag))), tuple(sorted(coins.items())))
                next_states[signature] = (bag, coins)
        states = list(next_states.values())
    return True

def draw(pool_id, randbelow):
    grants, outcomes = ([], [])
    for group in pools()[pool_id]:
        ticket = randbelow(group['total'])
        for choice in group['choices']:
            if ticket < choice['weight']:
                break
            ticket -= choice['weight']
        grants.append(deepcopy(choice['grant']))
        outcomes.append(dict(pool_id=pool_id, parcel=group['parcel'], group=group['group'], index=choice['index']))
    return (grants, outcomes)

def validate_state(state):
    data = resources()
    required = {'version', 'policy_sha256', 'instance_id', 'map_id', 'plane_id', 'started_at', 'phase', 'buff_layers', 'containers', 'wallets', 'last_bell_cycle', 'cooldowns', 'receipts'}
    if type(state) is dict and state.get('version') == 3:
        required.add('combat')
    if type(state) is dict and 'progress' in state:
        from native_fybattle_crafting import validate_progress
        required.add('progress')
        validate_progress(state['progress'])
    if type(state) is dict and 'talents' in state:
        from native_fybattle_talents import validate as validate_talents
        required.add('talents')
        validate_talents(state['talents'])
    if type(state) is dict and 'imprints' in state:
        from native_fybattle_imprints import validate as validate_imprints
        required.add('imprints')
        validate_imprints(state['imprints'])
    if type(state) is dict and 'talent_entry' in state:
        required.add('talent_entry')
        from native_fybattle_talents import entry_money
        entry=state['talent_entry']
        if (type(entry) is not dict or set(entry)!={'version','money'} or entry['version']!=1
                or type(entry['money']) is not int or entry['money'] not in (0,4000,8000,10000)
                or entry['money']>entry_money(state) or state['phase']=='prepare'):
            raise PurchaseError('馥郁天赋入场招财回执无效')
    if type(state) is not dict or set(state) != required or state['version'] not in (2, 3) or (state['policy_sha256'] != POLICY_SHA256) or (state['map_id'] != {501418: 260009, 501419: 260010}.get(state['plane_id'])) or (state['plane_id'] not in (501418, 501419)) or (state['phase'] not in ('prepare', 'running', 'ended')) or (type(state['started_at']) is not int) or (state['started_at'] <= 0) or (type(state['instance_id']) is not int) or (not 0 < state['instance_id'] < 2 ** 64) or (type(state['last_bell_cycle']) is not int) or (state['last_bell_cycle'] < -1) or (not container_names_valid(state['containers'])) or (set(state['buff_layers']) != {'301371'}) or (type(state['buff_layers']['301371']) is not int) or (state['buff_layers']['301371'] < 0):
        raise PurchaseError('馥郁状态无效')
    if state['version'] == 3:
        from native_fybattle_combat import validate as validate_combat
        validate_combat(state['combat'])
        if state['phase'] == 'ended' and (state['combat']['buffs'] or state['combat']['pending'] is not None):
            raise PurchaseError('已结束的馥郁实例仍有活动技能')
    guids = set()
    for name, rows in state['containers'].items():
        validate_slots(rows, CAPACITIES[name])
        if name == 'equipment':
            from native_fybattle_equipment import validate_equipped
            validate_equipped(rows)
        for row in rows:
            validate_identified_row(row)
            key = str(row['template_id'])
            if key not in data['item_catalog']:
                raise PurchaseError('馥郁物品未冻结')
            item = data['item_catalog'][key]
            limit = item['stack_limit'] if item['kind'] == 'normal' else 1
            if type(row['guid']) is not int or not 0 < row['guid'] < 2 ** 64 or row['guid'] in guids or (type(row['template_id']) is not int) or (type(row['count']) is not int) or (not 0 < row['count'] <= limit) or (row['kind'] != item['kind']) or (type(row['bound']) is not bool) or (type(row['expire_time']) is not int) or (not 0 <= row['expire_time'] < 2 ** 32):
                raise PurchaseError('馥郁物品状态无效')
            guids.add(row['guid'])
    if not state['wallets'].keys() <= {'15','31'} or any((type(v) is not int or not 0 <= v <= MAX_MONEY for v in state['wallets'].values())) or (not state['cooldowns'].keys() <= data['sources'].keys() | identify_resources()['wrappers'].keys()) or any((type(v) is not int or v < 0 for v in state['cooldowns'].values())) or (type(state['receipts']) is not dict) or (len(state['receipts']) > MAX_RECEIPTS):
        raise PurchaseError('馥郁账本或回执状态无效')
    bounty_slots = set()
    for key, receipt in state['receipts'].items():
        if re.fullmatch('[0-9a-f]{64}', key) is None or type(receipt) is not dict or set(receipt) != {'command', 'response'}:
            raise PurchaseError('馥郁回执无效')
        command, response = (receipt['command'], receipt['response'])
        if type(command) is not dict or type(response) is not dict or command.get('instance_id') != state['instance_id'] or (command.get('operation') not in ('transfer', 'sell', 'equip', 'bounty','fy_craft','fy_buy','fy_exchange','fy_learn','fy_imprint_select') and ((type(command.get('source_guid')) is not int) or (not 0 < command['source_guid'] < 2 ** 64))):
            raise PurchaseError('馥郁回执命令无效')
        if command.get('operation') == 'open':
            source_id = response.get('source_id')
            if set(command) != {'operation', 'instance_id', 'source_guid'} or type(source_id) is not int or str(source_id) not in data['sources'] or (response.get('source_guid') != command['source_guid']) or (type(response.get('at')) is not int) or (response['at'] < state['started_at']):
                raise PurchaseError('馥郁开箱回执无效')
            entry = data['sources'][str(source_id)]
            groups = pools()[entry['reward_pool']]
            outcomes = response.get('outcomes')
            if type(outcomes) is not list or len(outcomes) != len(groups):
                raise PurchaseError('馥郁开箱抽样回执无效')
            grants = []
            for group, outcome in zip(groups, outcomes, strict=True):
                if type(outcome) is not dict or set(outcome) != {'pool_id', 'parcel', 'group', 'index'} or outcome['pool_id'] != entry['reward_pool'] or (outcome['parcel'] != group['parcel']) or (outcome['group'] != group['group']) or (type(outcome['index']) is not int) or (not 0 <= outcome['index'] < len(group['choices'])):
                    raise PurchaseError('馥郁开箱抽样坐标无效')
                grant = deepcopy(group['choices'][outcome['index']]['grant'])
                if 'currency' not in grant and data['item_policies'][str(grant['template_id'])]['expire_type'] == 1:
                    actual = response['grants'][len(grants)] if type(response.get('grants')) is list and len(response['grants']) > len(grants) else {}
                    deadline = actual.get('expire_time')
                    if type(deadline) is not int or not (deadline == 0 or response['at'] < deadline < 2 ** 32):
                        raise PurchaseError('馥郁DATE奖励回执缺少明确截止')
                    grant['expire_time'] = deadline
                grants.append(grant)
            bell = str(source_id) in data['blockers']['battle_day_and_lifecycle']['sources']
            expected_fields = {'source_id', 'source_guid', 'grants', 'outcomes', 'at'} | ({'bell_cycle'} if bell else set())
            if set(response) != expected_fields or response['grants'] != grants or (bell and response['bell_cycle'] != (response['at'] - state['started_at']) // DAY_SECONDS):
                raise PurchaseError('馥郁开箱回执奖励与原池不符')
        elif command.get('operation') == 'transfer':
            request = command.get('request')
            fields = {'action', 'source', 'source_slot', 'destination', 'destination_slot', 'count', 'callback'}
            if (set(command) != {'operation', 'instance_id', 'request'} or type(request) is not dict
                    or set(request) != fields or any(type(v) is not int for v in request.values())
                    or request['action'] != 1 or request['source'] not in (2, 41, 42, 43)
                    or request['destination'] not in (41, 42, 43)
                    or not 0 <= request['source_slot'] <= 65535 or not 0 <= request['destination_slot'] <= 65535
                    or not 1 <= request['count'] <= 65535 or not -2**31 <= request['callback'] < 2**31
                    or set(response) != {'source_id', 'operation'}
                    or str(response['source_id']) not in data['item_catalog']
                    or response['operation'] not in ('move', 'split', 'merge', 'swap')):
                raise PurchaseError('馥郁原生移动回执无效')
        elif command.get('operation') == 'equip':
            from native_fybattle_equipment import validate_receipt
            validate_receipt(command, response)
        elif command.get('operation') == 'identify':
            from native_fybattle_identify import validate_receipt
            validate_receipt(command, response, state)
        elif command.get('operation') in ('fy_craft','fy_buy','fy_exchange'):
            from native_fybattle_crafting import validate_receipt
            validate_receipt(command,response,state)
        elif command.get('operation')=='fy_learn':
            from native_fybattle_talents import validate_receipt
            validate_receipt(command,response,state)
        elif command.get('operation')=='fy_imprint_select':
            from native_fybattle_imprints import validate_receipt
            validate_receipt(command,response,state)
        elif command.get('operation') == 'bounty':
            from native_fybattle_bounties import validate_receipt
            validate_receipt(command, response, state)
            stamp = (command['day'], command['progress'], command['shop'])
            if stamp in bounty_slots:
                raise PurchaseError('馥郁同一悬赏栏位重复领取')
            bounty_slots.add(stamp)
        elif command.get('operation') in ('money', 'sell'):
            from native_fybattle_item_uses import validate_receipt
            validate_receipt(command, response, state)
        elif command.get('operation') == 'move':
            if set(command) != {'operation', 'instance_id', 'source_guid', 'source_container', 'target_container'} or command['source_container'] not in CAPACITIES or command['target_container'] not in CAPACITIES or (command['source_container'] == command['target_container']) or (response != dict(guid=command['source_guid'], source_container=command['source_container'], target_container=command['target_container'])):
                raise PurchaseError('馥郁容器移动回执无效')
        else:
            raise PurchaseError('馥郁回执操作未实现')

class Backend:
    """馥郁独立物品、账本及回执的同Store事务后端。"""

    def __init__(self, store, randbelow, *, expiry_by_template):
        self.store = store
        self.randbelow = randbelow
        self.expiry_by_template = dict(expiry_by_template)
        self.last_packets = []

    def _commit(self, proposed, *, extra_packets=()):
        previous = self.store.state.identity['activities'].get(SECTION)
        current = proposed.identity['activities'][SECTION]
        before = {name: [] for name in CAPACITIES} if previous is None else previous['containers']
        packets = [*extra_packets, *native_changes(before, current['containers'])]
        self.store._commit(proposed)
        self.last_packets = packets

    def _state(self, proposed=None):
        state = (self.store.state if proposed is None else proposed).identity['activities'].get(SECTION)
        if state is None:
            raise PurchaseError('缺少已初始化的馥郁实例')
        validate_state(state)
        if state['version'] == 3 and state['combat']['actor'] != self.store.actor:
            raise PurchaseError('馥郁技能账本不属于本人')
        return state

    def _allocate(self, proposed):
        state = proposed.identity['activities'][SECTION]
        used = self.store.inventory_guids(proposed) | {row['guid'] for rows in state['containers'].values() for row in rows}
        return self.store.allocate_guid(proposed, used)

    def open(self, *, instance_id, source_guid, token, role):
        if type(token) is not str or re.fullmatch('[0-9a-f]{64}', token) is None:
            raise PurchaseError('馥郁请求标识无效')
        command = dict(operation='open', instance_id=instance_id, source_guid=source_guid)
        with transaction_lock(self.store):
            self.store.assert_current_save()
            original = self._state()
            previous = original['receipts'].get(token)
            if previous is not None:
                if previous['command'] != command:
                    raise PurchaseError('馥郁请求标识被用于不同操作')
                self.last_packets = native_initial(original['containers'])
                return deepcopy(previous['response'])
            if len(original['receipts']) >= MAX_RECEIPTS:
                raise PurchaseError('馥郁回执已满')
            if original['phase'] == 'ended':
                raise PurchaseError('馥郁实例已结束')
            if original['instance_id'] != instance_id:
                raise PurchaseError('不在该馥郁实例')
            proposed = deepcopy(self.store.state)
            state = self._state(proposed)
            bag = state['containers']['bag']
            source = next((r for r in bag if r['guid'] == source_guid), None)
            if source is None:
                raise PurchaseError('馥郁行囊中没有该物品')
            entry = resources()['sources'].get(str(source['template_id']))
            if entry is None:
                raise PurchaseError('不是本批馥郁来源')
            row = entry['row']
            now = int(self.store.wall_clock())
            if source['expire_time'] and now >= source['expire_time']:
                raise PurchaseError('馥郁物品已到期')
            if role['level'] < row['min_level'] or (row['max_level'] and role['level'] > row['max_level']) or role['sex'] not in row['sex'] or (-1 not in row['careers'] and role['career'] not in row['careers']):
                raise PurchaseError('不满足馥郁物品原等级/性别/职业条件')
            if now * 1000 < state['cooldowns'].get(str(row['id']), 0):
                raise PurchaseError('馥郁物品尚在原冷却中')
            if not can_fit(bag, state['wallets'], entry['check_pool'], resolve=lambda grant: materialize(grant, self.expiry_by_template, now)):
                raise PurchaseError('行囊空间不足')
            if entry['condition_family'] == 'can_buff_prepare':
                if state['buff_layers']['301371'] >= 1:
                    raise PurchaseError('离开馥郁之战后方可使用')
                if state['phase'] == 'prepare':
                    raise PurchaseError('准备状态无法使用')
            cycle = (now - state['started_at']) // DAY_SECONDS
            bell = str(row['id']) in resources()['blockers']['battle_day_and_lifecycle']['sources']
            if bell and cycle <= state['last_bell_cycle']:
                raise PurchaseError('本昼夜已成功摇动璇玑铃')
            grants, outcomes = draw(entry['reward_pool'], self.randbelow)
            grants = [materialize(grant, self.expiry_by_template, now) for grant in grants]
            source['count'] -= 1
            if source['count'] == 0:
                bag.remove(source)
            pack(bag, grants, CAPACITIES['bag'], lambda: self._allocate(proposed))
            for grant in grants:
                if 'currency' in grant:
                    key = str(grant['currency'])
                    total = state['wallets'].get(key, 0) + grant['count']
                    if total > MAX_MONEY:
                        raise PurchaseError('馥郁货币超过本地上限')
                    state['wallets'][key] = total
            if bell:
                state['last_bell_cycle'] = cycle
            state['cooldowns'][str(row['id'])] = now * 1000 + row['cooldown']
            response = dict(source_id=row['id'], source_guid=source_guid, grants=grants, outcomes=outcomes, at=now, bell_cycle=cycle if bell else None)
            if not bell:
                response.pop('bell_cycle')
            state['receipts'][token] = dict(command=command, response=deepcopy(response))
            validate_state(state)
            self._commit(proposed)
            return response

    def move(self, *, instance_id, source_guid, source_container, target_container, token):
        if source_container not in CAPACITIES or target_container not in CAPACITIES or 'equipment' in (source_container, target_container) or source_container == target_container or (type(token) is not str) or (re.fullmatch('[0-9a-f]{64}', token) is None):
            raise PurchaseError('馥郁容器请求无效')
        command = dict(operation='move', instance_id=instance_id, source_guid=source_guid, source_container=source_container, target_container=target_container)
        with transaction_lock(self.store):
            self.store.assert_current_save()
            state = self._state()
            previous = state['receipts'].get(token)
            if previous is not None:
                if previous['command'] != command:
                    raise PurchaseError('馥郁请求标识被用于不同操作')
                self.last_packets = native_initial(state['containers'])
                return deepcopy(previous['response'])
            if state['phase'] == 'ended':
                raise PurchaseError('馥郁实例已结束')
            if state['instance_id'] != instance_id or len(state['receipts']) >= MAX_RECEIPTS:
                raise PurchaseError('馥郁实例或回执条件不满足')
            proposed = deepcopy(self.store.state)
            state = self._state(proposed)
            rows = state['containers'][source_container]
            target = state['containers'][target_container]
            move_slots(rows, target, source_guid, CAPACITIES[target_container])
            response = dict(guid=source_guid, source_container=source_container, target_container=target_container)
            state['receipts'][token] = dict(command=command, response=deepcopy(response))
            validate_state(state)
            self._commit(proposed)
            return response

    def finish(self, *, instance_id):
        with transaction_lock(self.store):
            self.store.assert_current_save()
            original = self._state()
            if original['instance_id'] != instance_id:
                raise PurchaseError('不在该馥郁实例')
            if original['phase'] == 'ended':
                self.last_packets = native_initial(original['containers'])
                return []
            proposed = deepcopy(self.store.state)
            state = self._state(proposed)
            state['containers'], removed = discard_on_exit(state['containers'])
            state['phase'] = 'ended'
            packets = []
            if state['version'] == 3:
                from native_fybattle_combat import clear
                packets = clear(state['combat'], self.store.actor)
            validate_state(state)
            self._commit(proposed, extra_packets=packets)
            return removed

class LiveBackend(Backend):
    """使用、移动及重放都在事务锁内核对同一Store真实场景和会话。"""

    def __init__(self, store, randbelow, *, expiry_by_template, nonce):
        super().__init__(store, randbelow, expiry_by_template=expiry_by_template)
        self.nonce = nonce

    def _state(self, proposed=None):
        state = super()._state(proposed)
        value = self.store.state if proposed is None else proposed
        require_context(value.travel, state, self.nonce)
        return state
