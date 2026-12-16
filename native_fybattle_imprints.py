"""馥郁战场72枚印记的本地配置账本与可闭合属性投影。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

from native_purchase_store import PurchaseError, transaction_lock

SOURCE=Path(__file__).parent/'static/gifts/fybattle_scope50_20261207/imprints72.json'
SOURCE_SHA256='38e3bfe15c1dd7d3d256e700bb8b81bf4cf4b5de0630280c5b4f11fbb4ae96ea'
POLICY=SOURCE.with_name('imprints72_local_policy.json')
POLICY_SHA256='1d586ff2438c48de2283413f4a69162179a055db46a07d9f14871b1b25cf03a7'
MEDICINE_HEAL={1:'0.10',2:'0.15',3:'0.20'}
RECEIVED_HEAL={10:'0.075',11:'0.10',12:'0.125'}
OUTGOING_DAMAGE={37:'0.0225',38:'0.03',39:'0.0375'}
RESONANCE_BUFFS={1:21000810,10:21000820,19:21000830,28:21000840,37:21000850,46:21000860,55:21000870,64:21000880}
DIRECT_RESONANCES=frozenset((19,37,55,64))

@cache
def resources():
    raw=SOURCE.read_bytes()
    policy_raw=POLICY.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256 or sha256(policy_raw).hexdigest()!=POLICY_SHA256:
        raise ValueError('馥郁72枚印记原资源改变')
    data=json.loads(raw)
    policy=json.loads(policy_raw)
    if data['schema']!='fybattle-imprints72-original-v1' or len(data['rows'])!=72:
        raise ValueError('馥郁印记原表范围改变')
    if policy['schema']!='fybattle-imprints72-local-policy-v1':
        raise ValueError('馥郁印记离线配置规则改变')
    rows={int(row['id']):row for row in data['rows']}
    if len(rows)!=72 or {row['belongGroupId'] for row in data['rows']}!={str(i) for i in (1,10,19,28,37,46,55,64)}:
        raise ValueError('馥郁印记组或编号改变')
    return dict(rows=rows,buffs=data['buff_definitions'])

def empty():
    return dict(version=1,selected=[])

def validate(value):
    if (type(value) is not dict or set(value)!={'version','selected'} or value['version']!=1
            or type(value['selected']) is not list or len(value['selected'])>24
            or any(type(i)is not int or i not in resources()['rows'] for i in value['selected'])
            or value['selected']!=sorted(set(value['selected']))):
        raise PurchaseError('馥郁印记配置无效')
    occupied=set()
    for imprint_id in value['selected']:
        row=resources()['rows'][imprint_id]
        slot=(row['belongGroupId'],row['belongPartId'])
        if slot in occupied:
            raise PurchaseError('同一印记部位只能配置一枚')
        occupied.add(slot)

def active_resonances(loadout):
    validate(loadout)
    selected=[resources()['rows'][i] for i in loadout['selected']]
    active={}
    for group_id in RESONANCE_BUFFS:
        members=[row for row in selected if int(row['belongGroupId'])==group_id]
        parts={row['belongPartId'] for row in resources()['rows'].values() if int(row['belongGroupId'])==group_id}
        if {row['belongPartId'] for row in members}==parts:
            active[group_id]=dict(quality=min(int(row['quality']) for row in members),
                                  imprint_ids=tuple(sorted(int(row['id']) for row in members)))
    return active

def validate_receipt(command,response,state):
    if (set(command)!={'operation','instance_id','ids'} or command['operation']!='fy_imprint_select'
            or set(response)!={'at','before','selected'} or type(response['at'])is not int
            or response['at']<state['started_at']):
        raise PurchaseError('馥郁印记配置回执结构无效')
    validate(dict(version=1,selected=response['before']))
    validate(dict(version=1,selected=response['selected']))
    if command['ids']!=response['selected']:
        raise PurchaseError('馥郁印记配置回执与账本不符')

def property_sources(loadout):
    from additional_attributes import definitions
    from native_attribute_units import wire_precision
    from decimal import Decimal
    defs=definitions();by_name={row['m_eAttrName']:row for row in defs.values()}
    enums={'MaxHP':'E_RES_ATTR_MAX_HP','NeigongDef':'E_RES_ATTR_NEIGONG_DEF',
        'WaigongDef':'E_RES_ATTR_WAIGONG_DEF','NeigongAtkMin':'E_RES_ATTR_NEIGONG_ATK_MIN',
        'NeigongAtkMax':'E_RES_ATTR_NEIGONG_ATK_MAX','WaigongAtkMin':'E_RES_ATTR_WAIGONG_ATK_MIN',
        'WaigongAtkMax':'E_RES_ATTR_WAIGONG_ATK_MAX','WaigongAvoidDmgLvl':'E_RES_ATTR_WAIGONG_AVOID_DMG_LVL',
        'NeigongAvoidDmgLvl':'E_RES_ATTR_NEIGONG_AVOID_DMG_LVL','HitRate':'E_RES_ATTR_HIT_RATE',
        'CritRate':'E_RES_ATTR_CRIT_RATE','EvadeRate':'E_RES_ATTR_EVADE_RATE',
        'SpeedWalk':'E_RES_ATTR_SPEED_WALK','FengMangAtk':'E_RES_ATTR_FENGMANG_ATK'}
    sources=[];multipliers={};pending=[]
    selected_effects=[]
    for imprint_id in loadout['selected']:
        row=resources()['rows'][imprint_id]
        selected_effects.append((imprint_id,row['addBuffId'],'fybattle_imprint:'+str(imprint_id),(imprint_id,)))
    resonances=active_resonances(loadout)
    for group_id,entry in resonances.items():
        buff_id=str(RESONANCE_BUFFS[group_id])
        if buff_id in resources()['buffs']:
            selected_effects.append((entry['imprint_ids'][0],buff_id,
                'fybattle_resonance:'+str(group_id),entry['imprint_ids']))
        elif group_id not in DIRECT_RESONANCES:
            pending.extend(entry['imprint_ids'])
    for imprint_id,buff_id,source_key,pending_ids in selected_effects:
        buff=resources()['buffs'][buff_id]
        persist=buff['PersistFunc']
        if persist['kind']!='EmbeddedObj' or len(persist['commands'])!=1 or persist['commands'][0]['mCondition']:
            if source_key.startswith('fybattle_resonance:'):
                group_id=int(source_key.rsplit(':',1)[1])
                if group_id not in DIRECT_RESONANCES:pending.extend(pending_ids)
            elif imprint_id not in MEDICINE_HEAL and imprint_id not in RECEIVED_HEAL and imprint_id not in OUTGOING_DAMAGE:
                pending.extend(pending_ids)
            continue
        source=dict(source_key=source_key,primary=[0]*6,fight=[0]*169)
        for action in persist['commands'][0]['mAction']:
            params=[p['mValue'] for p in action['mParams']]
            if action['mName']=='ModifyPrimeProperty' and params[0]=='RenJin' and params[1]=='Add':
                source['primary'][5]+=int(Decimal(params[2]));continue
            if action['mName']!='ModifyProperty' or params[0] not in enums:
                pending.extend(pending_ids);break
            definition=by_name[enums[params[0]]];index=int(definition['Id'])-1
            value=Decimal(params[2])
            if params[1]=='Add':
                precision=Decimal(str(wire_precision(index,definition['m_fPrecision'])))
                source['fight'][index]+=int(value/precision)
            elif params[1]=='Mul':
                multipliers[index]=multipliers.get(index,Decimal(0))+value
            else:
                raise PurchaseError('馥郁印记属性操作未恢复: '+params[1])
        else:
            if any(source['primary']) or any(source['fight']):sources.append(source)
    return sources,multipliers,sorted(set(pending))

def resonance_effects(loadout):
    from decimal import Decimal
    active=active_resonances(loadout)
    return dict(outgoing_player=Decimal('0.18') if 64 in active else Decimal(0),
                incoming_player=Decimal('0.18') if 19 in active else Decimal(0),
                double_fivefold=37 in active)

def effect_status(imprint_id):
    if imprint_id in MEDICINE_HEAL or imprint_id in RECEIVED_HEAL:
        return 'active_local_event'
    if imprint_id in OUTGOING_DAMAGE:
        return 'active_local_combat'
    return 'pending_gameplay' if property_sources(dict(version=1,selected=[imprint_id]))[2] else 'projected_attributes'


def damage_bonus(loadout):
    from decimal import Decimal
    validate(loadout)
    return sum((Decimal(OUTGOING_DAMAGE[i]) for i in loadout['selected'] if i in OUTGOING_DAMAGE),Decimal(0))

def received_heal_amount(session,amount,*,consumable=False):
    from decimal import Decimal
    if type(amount)is not int or amount<0:
        raise ValueError('治疗量必须为非负整数')
    mall=session.active[2];state=mall.store.state;context=state.travel['instance']
    from native_fybattle_lifecycle import is_context
    if (not is_context(context) or context['phase']!='active' or state.travel['pending'] is not None):
        return amount
    local=state.identity['activities'].get('fybattle')
    if (local is None or local['phase']!='running' or local['instance_id']!=context['id']):
        return amount
    selected=local.get('imprints',empty())['selected']
    rate=sum((Decimal(RECEIVED_HEAL[i]) for i in selected if i in RECEIVED_HEAL),Decimal(0))
    if consumable:
        rate+=sum((Decimal(MEDICINE_HEAL[i]) for i in selected if i in MEDICINE_HEAL),Decimal(0))
    return int(Decimal(amount)*(1+rate))

def validate_command_ids(ids):
    if type(ids)is not list or len(ids)>24 or any(type(i)is not int or i not in resources()['rows'] for i in ids):
        raise PurchaseError('请选择不超过24枚原印记')
    selected=sorted(ids)
    validate(dict(version=1,selected=selected))
    return selected

class Imprints:
    def __init__(self,service):
        self.service=service;self.backend=service.backend

    def select(self,command,token):
        from native_fybattle_backend import SECTION,validate_state
        from native_fybattle_packets import require_context,initial
        from native_system_chat import build_system_chat
        store=self.backend.store
        if set(command)!={'operation','instance_id','ids'} or command['operation']!='fy_imprint_select':
            raise PurchaseError('馥郁印记配置命令无效')
        with transaction_lock(store):
            store.assert_current_save();original=self.backend._state()
            require_context(store.state.travel,original,self.service.c.session_nonce)
            previous=original['receipts'].get(token)
            if previous is not None:
                if previous['command']!=command:raise PurchaseError('馥郁印记配置回执冲突')
                self.backend.last_packets=initial(original['containers'])
                return deepcopy(previous['response'])
            if original['phase']!='running' or original['instance_id']!=command['instance_id']:
                raise PurchaseError('馥郁实例尚未开始或已经结束')
            if len(original['receipts'])>=4096:raise PurchaseError('馥郁回执已满')
            selected=validate_command_ids(command['ids'])
            proposed=deepcopy(store.state);state=proposed.identity['activities'][SECTION]
            before=deepcopy(state.get('imprints',empty())['selected'])
            state['imprints']=dict(version=1,selected=selected)
            now=int(store.wall_clock());response=dict(at=now,before=before,selected=selected)
            state['receipts'][token]=dict(command=deepcopy(command),response=deepcopy(response))
            validate_state(state);prepared=self.service.prepare_profile(proposed)
            self.backend._commit(proposed,extra_packets=[build_system_chat('馥郁印记配置已保存。',server_time=now),*(prepared[1] if prepared else [])])
            self.service.install_profile(prepared)
            return response
