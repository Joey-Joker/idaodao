"""原好友烟花、许愿牌和墨宝的完整技能/动作事件。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,re

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/gifts/offline_social_skills_20261208.json'
SOURCE_SHA256='11b471d6da6540a00c4d0dd3cd15c70ca0cdd0f9fdaba361413f01bbacb152c4'
SOURCE_IDS=(2400080,2400082,2400097,2410203,2410217,2410060,2410061)
FRIEND_IDS=frozenset(SOURCE_IDS[:5])


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:raise ValueError('Original social item skills changed')
    return json.loads(raw)


def apply_rules(doc):
    from gift_catalog import compile_row
    data=resources();bindings={int(k):v['binding']for k,v in data['policies'].items()}
    original=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    for tid in SOURCE_IDS:
        key=str(tid);row=data['sources'][key]
        if tid in FRIEND_IDS and original[key]!=row:raise ValueError('Original friend item changed:'+key)
        if row['use_num']!=1 or row['batch_max']!=1 or data['policies'][key]['count_limit_id']:
            raise ValueError('Original social source controls changed:'+key)
        rule=compile_row(dict(row,condition='',skill=0,preprocess=0,other_effect=f'AddGoods({tid},1)'),data['items'],bindings)
        rule.update(script=row['other_effect'],condition=row['condition'],grants=[],batch_max=1,social_item_skill=row['skill'])
        if tid in FRIEND_IDS:
            match=re.fullmatch(r'AddFriendlyValueByGift\((\d+)\);?',row['other_effect'])
            if match is None or row['preprocess']!=2:raise ValueError('Original friend skill source changed')
            rule.update(friendship_amount=int(match[1]),preprocess=2)
        elif row['condition']or row['other_effect']or row['preprocess']:
            raise ValueError('Original ink source has additional effects')
        for model in range(3):plan(tid,model)
        if key in doc['items']:raise ValueError('Social skill source already has consumer:'+key)
        doc['items'][key]=rule;doc['unsupported'].pop(key,None)


@cache
def statuses(buff):
    row=resources()['buffs'][str(buff)]['row']['fields']
    functions={k:v for k,v in row.items()if k.endswith('Func')}
    if any(v['kind']!='None'for k,v in functions.items()if k not in(('PersistFunc','SkillOutFunc')if buff==1011 else('PersistFunc',))):
        raise ValueError('Unimplemented original social Buff callback')
    if buff==1002:
        commands=functions['PersistFunc']['commands']
        if len(commands)!=1 or commands[0]['mCondition']:
            raise ValueError('Original bind Buff condition changed')
        op,=commands[0]['mAction']
        if op['mName']!='ModifyStatus'or[p['mValue']for p in op['mParams']]!=['StatusBind','1']:
            raise ValueError('Original bind Buff operation changed')
        return((12,1),)
    if buff==1011:
        command,=functions['PersistFunc']['commands']
        expected=[('IsPlayer',['EventTarget']),('IsNPCType',['EventTarget','Boss']),('Or',[]),
            ('IsNPCType',['EventTarget','Elite']),('Or',[]),('Not',[])]
        if[(v['mName'],[p['mValue']for p in v['mParams']])for v in command['mCondition']]!=expected:
            raise ValueError('Original monster-only bind changed')
        outgoing,=functions['SkillOutFunc']['commands']
        prefix=[(name,[p.replace('EventTarget','EventSource')for p in args])for name,args in expected]
        actual=[(v['mName'],[p['mValue']for p in v['mParams']])for v in outgoing['mCondition']]
        if actual[:6]!=prefix or any(name=='Or'for name,_ in actual[6:]):
            raise ValueError('Original monster-only outgoing restriction changed')
        if[(v['mName'],[p['mValue']for p in v['mParams']])for v in outgoing['mAction']]!=[('BlockEvent',['All'])]:
            raise ValueError('Original monster-only outgoing operation changed')
        # 此动作的Buff接收者是玩家，原Not(IsPlayer or Boss or Elite)为false。
        return()
    if functions['PersistFunc']['kind']!='None':raise ValueError('Unknown social item persistent operation')
    return()


@cache
def plan(tid,model):
    from native_fybattle_cast_plan import VISUAL_SETS,milliseconds
    data=resources();source=data['sources'][str(tid)];sid=source['skill']
    fields=data['logical'][str(sid)]['row']['fields'];action=data['actions'][str(fields['m_nBehaviorID'])]['row']
    if fields['m_kSubSkillsArray']:raise ValueError('Social item has original child skills')
    events=[];battle=False
    for name,value in fields.items():
        if not name.endswith('Func')or value is None:continue
        if name=='NeedsStatusFunc':
            expected=[('IsInStatus',['EventSource','StatusBattle'])]
            for frame in value['frames']:
                if[(v['operation_name'],[p['value']for p in v['arguments']])for v in frame['conditions']]!=expected:
                    raise ValueError('Unknown original social skill status condition')
                if[(v['operation_name'],[p['value']for p in v['arguments']])for v in frame['operations']]!=[('ErrorMsg',['25006']),('BlockEvent',['All'])]:
                    raise ValueError('Original social skill status outcome changed')
                battle=True
        elif name=='LogicFunc':
            for frame in value['frames']:
                if any(v['operation_name']!='None'for v in frame['conditions']):raise ValueError('Conditional social skill logic not covered')
                for operation in frame['operations']:
                    args=[p['value']for p in operation['arguments']]
                    if(operation['operation_name']!='AddBuff'or len(args)!=8 or args[0]!='EventSource'
                        or args[1]not in('EventSource','EventTarget')or args[4:]!=['1','0','1','None']):
                        raise ValueError('Original social item logic not covered')
                    bid=int(args[2]);lifetime=int(args[3])
                    if not 0<lifetime<=10000:raise ValueError('Original social item needs explicit positive duration')
                    statuses(bid);events.append((args[1],0,bid,lifetime))
        else:raise ValueError('Unknown original social skill callback:'+name)
    for element in action['mBehaviorElements']:
        if element['mPuppetInfos']:raise ValueError('Original social puppet effect not covered')
        for info in element['mAttackerInfos']:
            for case in info['mBehaviorCases']:
                if case['enSex']not in(0,model+1):continue
                if not all(case[k]for k in('bSizeSmall','bSizeMedian','bSizeLarge')):
                    raise ValueError('Original social action size restriction not covered')
                for name,values in case['mBehaviorAtom'].items():
                    if not isinstance(values,list):continue
                    enabled=[v for v in values if v['mEnable']]
                    if not enabled or name in VISUAL_SETS:continue
                    if name=='m_vecBuffBehaviorSet':
                        for v in enabled:
                            bid=v['m_nBuffID'];lifetime=milliseconds(v['m_fTime']);statuses(bid)
                            if not lifetime:raise ValueError('Original action Buff duration missing')
                            events.append(('EventSource',milliseconds(v['m_fLeftTime']),bid,lifetime))
                    elif name=='m_kAdjustPosBehaviorSet':
                        if any(v['mAdjustToInteractPos']or v['mAdjustToFollowPos']for v in enabled):
                            raise ValueError('Original social item position displacement not covered')
                    elif name=='m_kAdjustDirBehaviorSet':
                        if any(v['mRefTarget']!=3 or v['mRefAngle']or v['mAdjustPitch']or v['mAdjustYaw']for v in enabled):
                            raise ValueError('Unknown original social item direction adjustment')
                    else:raise ValueError('Original social action not covered:'+name)
        # 原被影响者分支中的特效交给客户端；其中不能藏服务端Buff或位移。
        for info in element['mAffectedInfos']:
            for case in info['mBehaviorCases']:
                if any(v['mEnable']for name,values in case['mBehaviorAtom'].items()if isinstance(values,list)and name not in VISUAL_SETS for v in values):
                    raise ValueError('Original target action has additional gameplay')
    return dict(skill=sid,behavior=fields['m_nBehaviorID'],battle_gate=battle,events=tuple(events),
        distance_min=fields['m_nNeedsDistanceMin'],distance_max=fields['m_nNeedsDistanceMax'])
