"""原队伍/区域/背包条件；奖物与当前本地会话条件共用提交边界。"""
from contextlib import nullcontext
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,re

from native_purchase_store import PurchaseError

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/gifts/offline_context_items_20261208.json'
SOURCE_SHA256='b15b2817b377b3c1961ea50126175586d692c85f016cee04f2348cb7770ab273'
SOURCE_IDS=(2400150,4000030,10501034,10514007,10514008)


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:raise ValueError('Frozen original context items changed')
    data=json.loads(raw)
    if data['schema']!='offline-original-context-items-v1':raise ValueError('Context items schema')
    return data


def apply_rules(doc):
    from gift_simple_rules import compile_simple
    from gift_decoded_cached_rules import compile_pool
    from gift_catalog import compile_row
    data=resources();rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=data['items'];policies=data['policies'];bindings={int(k):v['binding']for k,v in policies.items()}
    for tid in SOURCE_IDS:
        key=str(tid);row=data['sources'][key]
        if rows[key]!=row:raise ValueError('Original context source changed:'+key)
        notices=[];checks=[]
        if tid in(2400150,4000030,10501034):
            notices=re.findall(r'LuaSendNotice\("([^"]*)"\)',row['condition'])
            checks=[dict(kind='team_total',value=2,notice=notices[0]),
                    dict(kind='team_near',value=2,notice=notices[1]),
                    dict(kind='team_gender',value=1,notice=notices[2])]
        if tid==2400150:
            fixed='LuaAddActorMoney(1,100000);AddGoods(150019,20,true);AddGoods(10601011,10,true);'
            if row['other_effect']!=fixed+'if ActorGenderIsMatching(0) then LuaActorUseRandomBox(9716) else LuaActorUseRandomBox(9717) end':
                raise ValueError('Original rose gender script changed')
            branches={}
            for gender in range(3):
                pool=compile_pool(data['pools'][str(9716 if gender==0 else 9717)],items,policies)
                group,=pool['groups'];choice,=group['choices'];grant,=choice['grants']
                if(group['rounds']!=1 or group['probability']!=dict(numerator=1,denominator=1)
                    or choice.get('wallet_grants')):raise ValueError('Original rose gender pool changed')
                script=fixed+f'AddGoods({grant["template_id"]},{grant["count"]},{str(grant["bound"]).lower()})'
                rule=compile_simple(dict(row,condition='',other_effect=script),items,bindings,money_limits=data['money_limits'])
                branches[gender]=rule['grants']
            rule.update(mode='native_gender',gender_grants=branches,grants=[])
        elif tid==10514008:
            if row['condition']!='return CheckNpcType(10114111,0)'or row['other_effect']!='LuaSendNotice("你喂虚弱的岑千里喝下湖水")':
                raise ValueError('Original water target use changed')
            rule=compile_row(dict(row,condition='',preprocess=0,other_effect=f'AddGoods({tid},1)'),items,bindings)
            rule.update(grants=[],context_use=True,npc_gift_target=10114111,npc_gift_notice='请选中虚弱的岑千里。',preprocess=3,
                presentation=[dict(kind='notice',text='你喂虚弱的岑千里喝下湖水')])
        else:
            script=row['other_effect']
            if tid==10514007:
                if script!='AddGoods(10514008,1,true);LuaSendNotice("你在湖里取了一些水")':raise ValueError('Original water source script changed')
                script='AddGoods(10514008,1,true)'
            rule=compile_simple(dict(row,condition='',other_effect=script),items,bindings,money_limits=data['money_limits'])
            if tid==10514007:rule['presentation']=[dict(kind='notice',text='你在湖里取了一些水')]
        if tid in(2400150,4000030):
            checks.append(dict(kind='region',map_id=10012,area_id=80328 if tid==2400150 else 80362,notice=notices[3]))
        elif tid==10501034:
            # 原脚本是有空格时return false，不能因常识反转它。
            checks.append(dict(kind='free_bag',value=False,notice='当前背包空位不满足原天香笺使用条件。'))
        elif tid==10514007:
            checks=[dict(kind='free_bag',value=True,notice='请至少留出一个包裹空间位置'),
                    dict(kind='region',map_id=10003,area_id=80176,notice='请到附近湖边取水')]
        rule.update(script=row['other_effect'],condition=row['condition'],batch_max=1)
        if checks:rule['context_checks']=checks
        doc['items'][key]=rule;doc['unsupported'].pop(key,None)


def team_guard(gifts,row):
    context=gifts.region_context
    return(context.team.registry.lock if any(c['kind'].startswith('team_')for c in row.get('context_checks',[]))
        and context is not None and context.team is not None else nullcontext())


def check(gifts,row,state,request):
    from native_raid_team import TeamRejected,_pet_show_scope,_pet_show_visible
    from identity_fishing_regions import contains_row,plane_eligible
    context=gifts.region_context;peers=None;own=None
    with team_guard(gifts,row):
        for condition in row.get('context_checks',[]):
            kind=condition['kind'];allowed=False
            if kind=='team_total':
                if context is not None and context.team is not None:
                    team=context.team
                    try:
                        team._publish();team_id,_=team.own_membership()
                        own=team.registry._peer(team.lease,owner=True)
                        room=team.registry.rooms.get(team_id)
                        peers=tuple(team.registry._peer(lease)for lease in room.members)if room else()
                    except TeamRejected as error:raise PurchaseError(condition['notice'])from error
                    allowed=len(peers)==condition['value']
            elif kind=='team_near':
                allowed=own.ready and 1+sum(_pet_show_visible(own,p,_pet_show_scope(own))for p in peers)==condition['value']
            elif kind=='team_gender':allowed=sum(p.member['gender']==0 for p in peers)==condition['value']
            elif kind=='free_bag':
                free=state.bag_slots-sum(i.container==2 and i.position<state.bag_slots for i in state.items)
                allowed=(free>=1)==condition['value']
            elif kind=='region':
                if context is not None and context.scene_ready:
                    travel=context.travel
                    if(travel is not None and travel.deadline is None and travel.terrain is not None
                        and state.travel['pending']is None and travel.location['map_id']==condition['map_id']
                        and plane_eligible(0,context.instance_id)):
                        sample=travel.terrain.player_sample(context.npcs.scene,gifts.mall.actor,condition['map_id'])
                        if sample is not None:
                            areas=resources()['regions'][f"{condition['map_id']}:{condition['area_id']}"]
                            allowed=any(contains_row(area,sample['position'][:2])for area in areas)
            else:raise ValueError('Unknown frozen context condition:'+kind)
            if not allowed:raise PurchaseError(condition['notice'])
        if row.get('context_use'):
            from gift_targeted_npc_rules import check_target
            check_target(context,request,row)
