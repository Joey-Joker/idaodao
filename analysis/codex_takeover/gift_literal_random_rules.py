"""完整原物品阈值脚本复用既有零基随机及加权奖励事务。"""
from fractions import Fraction
from math import lcm
from pathlib import Path
import json,re
from gift_catalog import compile_row,reward_grants
from gift_cached_random_rules import compile_cached,CLIENT_POOL_SOURCE,CLIENT_POOL_SHA256
from gift_simple_rules import compile_simple,gift_money_capacity
from hashlib import sha256

ROOT=Path(__file__).resolve().parent
POLICY='Local zero-based LuaRandomInt draw follows the existing Shenbing material convention. Complete literal thresholds and cached weights are combined exactly; no original server RNG algorithm is claimed.'
DEFINITIONS={
    2491225: ('local a = LuaRandomInt(100) if a>=90 then AddGoods(2491220,1,true) elseif a>=70 then AddGoods(2491219,1,true) else AddGoods(2491218,1,true) end', 100, ((10, 'AddGoods(2491220,1,true)'), (20, 'AddGoods(2491219,1,true)'), (70, 'AddGoods(2491218,1,true)'))),
    2491233: ('local a = LuaRandomInt(10000) if a>=9920 then AddGoods(3000423,1,true) elseif a>=9420 then AddGoods(2491219,1,true) elseif a>=9120 then AddGoods(2491220,1,true) else AddGoods(2491218,1,true) end', 10000, ((80, 'AddGoods(3000423,1,true)'), (500, 'AddGoods(2491219,1,true)'), (300, 'AddGoods(2491220,1,true)'), (9120, 'AddGoods(2491218,1,true)'))),
    2491345: ('local a = LuaRandomInt(100) if a>=95 then AddGoods(2491340,1,true) elseif a>=85 then AddGoods(2491339,1,true) else AddGoods(2491338,1,true) end', 100, ((5, 'AddGoods(2491340,1,true)'), (10, 'AddGoods(2491339,1,true)'), (85, 'AddGoods(2491338,1,true)'))),
    2491353: ('local a = LuaRandomInt(10000) if a>=9920 then AddGoods(3000423,1,true) elseif a>=9420 then AddGoods(2491339,1,true) elseif a>=9120 then AddGoods(2491340,1,true) else AddGoods(2491338,1,true) end', 10000, ((80, 'AddGoods(3000423,1,true)'), (500, 'AddGoods(2491339,1,true)'), (300, 'AddGoods(2491340,1,true)'), (9120, 'AddGoods(2491338,1,true)'))),
    2491446: ('local a = LuaRandomInt(100) if a>=95 then AddGoods(2491441,1,true) elseif a>=85 then AddGoods(2491440,1,true) else AddGoods(2491439,1,true) end', 100, ((5, 'AddGoods(2491441,1,true)'), (10, 'AddGoods(2491440,1,true)'), (85, 'AddGoods(2491439,1,true)'))),
    2491454: ('local a = LuaRandomInt(10000) if a>=9920 then AddGoods(3000423,1,true) elseif a>=9420 then AddGoods(2491440,1,true) elseif a>=9120 then AddGoods(2491441,1,true) else AddGoods(2491439,1,true) end', 10000, ((80, 'AddGoods(3000423,1,true)'), (500, 'AddGoods(2491440,1,true)'), (300, 'AddGoods(2491441,1,true)'), (9120, 'AddGoods(2491439,1,true)'))),
    3000425: ('local a = LuaRandomInt(100) if a>=90 then AddGoods(3000419,1,true) elseif a>=70 then AddGoods(3000418,1,true) else AddGoods(3000417,1,true) end', 100, ((10, 'AddGoods(3000419,1,true)'), (20, 'AddGoods(3000418,1,true)'), (70, 'AddGoods(3000417,1,true)'))),
    3000638: ('local a = LuaRandomInt(100) if a>=90 then AddGoods(3000633,1,true) elseif a>=70 then AddGoods(3000632,1,true) else AddGoods(3000631,1,true) end', 100, ((10, 'AddGoods(3000633,1,true)'), (20, 'AddGoods(3000632,1,true)'), (70, 'AddGoods(3000631,1,true)'))),
    3000646: ('local a = LuaRandomInt(10000) if a>=9920 then AddGoods(3000423,1,true) elseif a>=9420 then AddGoods(3000632,1,true) elseif a>=9120 then AddGoods(3000633,1,true) else AddGoods(3000631,1,true) end', 10000, ((80, 'AddGoods(3000423,1,true)'), (500, 'AddGoods(3000632,1,true)'), (300, 'AddGoods(3000633,1,true)'), (9120, 'AddGoods(3000631,1,true)'))),
    1001041: ('local a = LuaRandomInt(1000) if a<=900 then LuaActorUseRandomBox(9516) else LuaActorUseRandomBox(9517) end', 1000, ((901, 'LuaActorUseRandomBox(9516)'), (99, 'LuaActorUseRandomBox(9517)'))),
    1001042: ('local a = LuaRandomInt(1000) if a<=900 then LuaActorUseRandomBox(9517) else LuaActorUseRandomBox(9518) end', 1000, ((901, 'LuaActorUseRandomBox(9517)'), (99, 'LuaActorUseRandomBox(9518)'))),
    1001043: ('local a = LuaRandomInt(1000) if a<=850 then LuaActorUseRandomBox(9517) else LuaActorUseRandomBox(9518) end', 1000, ((851, 'LuaActorUseRandomBox(9517)'), (149, 'LuaActorUseRandomBox(9518)'))),
    1001044: ('local a = LuaRandomInt(1000) if a<=800 then LuaActorUseRandomBox(9517) elseif a<=850 then AddGoods(140102,1,true) else LuaActorUseRandomBox(9518) end', 1000, ((801, 'LuaActorUseRandomBox(9517)'), (50, 'AddGoods(140102,1,true)'), (149, 'LuaActorUseRandomBox(9518)'))),
    1001045: ('local a = LuaRandomInt(1000) if a<=750 then LuaActorUseRandomBox(9517) elseif a<=850 then AddGoods(140102,1,true) else LuaActorUseRandomBox(9518) end', 1000, ((751, 'LuaActorUseRandomBox(9517)'), (100, 'AddGoods(140102,1,true)'), (149, 'LuaActorUseRandomBox(9518)'))),
    1001046: ('local a = LuaRandomInt(1000) if a<=600 then LuaActorUseRandomBox(9516) else LuaActorUseRandomBox(9517) end', 1000, ((601, 'LuaActorUseRandomBox(9516)'), (399, 'LuaActorUseRandomBox(9517)'))),
    1001047: ('local a = LuaRandomInt(1000) if a<=800 then LuaActorUseRandomBox(9517) else LuaActorUseRandomBox(9518) end', 1000, ((801, 'LuaActorUseRandomBox(9517)'), (199, 'LuaActorUseRandomBox(9518)'))),
    1001048: ('local a = LuaRandomInt(1000) if a<=700 then LuaActorUseRandomBox(9517) else LuaActorUseRandomBox(9518) end', 1000, ((701, 'LuaActorUseRandomBox(9517)'), (299, 'LuaActorUseRandomBox(9518)'))),
    1083942: ('local a = LuaRandomInt(99) if a>=66 then AddGoods(1081001,1,true) elseif a>=33 then AddGoods(1081002,1,true) else AddGoods(1081003,1,true) end', 99, ((33, 'AddGoods(1081001,1,true)'), (33, 'AddGoods(1081002,1,true)'), (33, 'AddGoods(1081003,1,true)'))),
    1083943: ('local a = LuaRandomInt(99) if a>=66 then AddGoods(1081601,1,true) elseif a>=33 then AddGoods(1081602,1,true) else AddGoods(1081603,1,true) end', 99, ((33, 'AddGoods(1081601,1,true)'), (33, 'AddGoods(1081602,1,true)'), (33, 'AddGoods(1081603,1,true)'))),
    1083944: ('local a = LuaRandomInt(99) if a>=66 then AddGoods(1081501,1,true) elseif a>=33 then AddGoods(1081502,1,true) else AddGoods(1081503,1,true) end', 99, ((33, 'AddGoods(1081501,1,true)'), (33, 'AddGoods(1081502,1,true)'), (33, 'AddGoods(1081503,1,true)'))),
    1801727: ('local a = LuaRandomInt(100) if a>=50 then AddGoods(8101832,1,2) else AddGoods(8101830,1,2) end', 100, ((50, 'AddGoods(8101832,1,2)'), (50, 'AddGoods(8101830,1,2)'))),
    450013002: ('local a = LuaRandomInt(120) if a>=100 then AddGoods(450012001,1,true) elseif a>=80 then AddGoods(450012002,1,true) elseif a>=60 then AddGoods(450012003,1,true) elseif a>=40 then AddGoods(450012004,1,true) elseif a>=20 then AddGoods(450012005,1,true) else AddGoods(450012006,1,true) end', 120, ((20, 'AddGoods(450012001,1,true)'), (20, 'AddGoods(450012002,1,true)'), (20, 'AddGoods(450012003,1,true)'), (20, 'AddGoods(450012004,1,true)'), (20, 'AddGoods(450012005,1,true)'), (20, 'AddGoods(450012006,1,true)'))),
}
LIFETIME=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')
DATE_REWARD_BOXES=(2491225,2491233,2491345,2491353,2491446,2491454,3000425,3000638,3000646)
TABLE_DEFINITIONS={
    1002152: ('31dd133118ca87b7fa55e39662c2ed97d208b201537fc48ac1d2885b98d00dd7',1099,2),
    10512054: ('95ee25da785b847ea800f0dd907f6045046e44dae6df572012b2f45e87506428',11,0),
}
ALLIANCE_BOXES=(1001904,2490744)
# 这三款缺失有效的奖品编号。只对已核对的原始行按章节恢复质料。
CHAPTER_GIFTS = {
    20251035: (7, '6dc62e297382e366b20d67ed3a0d3d7d62e8674b1a85a4451ea5cf1dcd248817'),
    20251077: (4, '71afa7157a0a7209bdf50c6b4b5a0160c8bbabf68b86a40045e91079725c74ca'),
    20251078: (7, 'ed58b47518e39534124ea9714a28b544f67a27b8ee2df9116e074e0c21632f79'),
}
ALLIANCE_ENTRIES=tuple((weapon,1080000+weapon*100+part,index*50+1,(index+1)*50,25,weapon*100+part)
    for index,(weapon,part)in enumerate((weapon,part)for weapon in range(6,10)for part in range(1,4)))
ALLIANCE_SCRIPT=('local a={\r\n'+''.join('{'+','.join(map(str,entry))+'},\r\n'for entry in ALLIANCE_ENTRIES)
    +'};\r\nb=LuaRandomInt(599)+1 for i = 1, 12 do if b >=a[i][3]  then if b <=a[i][4]  then '
    +'if LuaGetShenbingLv(a[i][1],a[i][6])==16 then LuaAddActorMoney(13,a[i][5],true) '
    +'return else AddGoods(a[i][2],1) return end end end end')


def compile_alliance_chapters(row,items,audit,shenbing):
    from family_league_rewards import VICTORY_GIFT_MODE
    from gift_dynamic_power_rules import NOTICE
    entries=ALLIANCE_ENTRIES
    restored=row['id'] in CHAPTER_GIFTS
    if restored:
        count, expected = CHAPTER_GIFTS[row['id']]
        raw = json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
        if sha256(raw).hexdigest() != expected:
            raise ValueError('神兵礼盒的原始条件或奖励脚本已变化')
        entries=entries[:count]
    elif (row['id']not in ALLIANCE_BOXES or row['other_effect']!=ALLIANCE_SCRIPT
            or (row['min_level'],row['max_level'],row['batch_max'],row['cooldown'],
                row['active_open'],row['extra_type'],row['extra_param'])!=(1,0,1,200,0,0,0)):
        raise ValueError('Original alliance chapter gift script or use limits changed')
    policies=audit['item_policies'];bindings={}
    for tid in(row['id'],*(v[1]for v in entries)):
        policy=policies[str(tid)]
        if (policy['id']!=tid or policy['kind']!='normal' or policy['binding']!=(2 if tid==row['id']else 0)
                or any(policy[f]for f in LIFETIME)):
            raise ValueError('Original alliance chapter item policy changed')
        bindings[tid]=policy['binding']
    for weapon,tid,_,_,_,chapter in entries:
        if shenbing.parents[chapter]!=weapon or (chapter,16)not in shenbing.child_levels:
            raise ValueError('Original alliance chapter ownership changed')
        first=shenbing.child_levels[chapter,1]
        if dict(zip(first['dwCostItemIdArray'],first['m_nCostItemNumArray'],strict=True))[tid]<=0:
            raise ValueError('Original alliance chapter material consumer changed')
    source = dict(row, condition='') if restored else row
    result=compile_row(dict(source,other_effect=';'.join(f'AddGoods({v[1]},1)'for v in entries)),items,bindings)
    choices=[dict(drop_id=0,reward_id=tid,weight=1 if restored else min(last,599)-first+1,grants=[grant])
        for grant,(_,tid,first,last,_,_)in zip(result['grants'],entries,strict=True)]
    result.update(script=row['other_effect'],mode=VICTORY_GIFT_MODE,grants=[],batch_max=1,
        weighted_draws=[dict(control_id=0,batch_scaled=False,total_weight=sum(c['weight']for c in choices),choices=choices)],
        league_victory_chapters={tid:(weapon,chapter,soul)for weapon,tid,_,_,soul,chapter in entries},
        cached_wallets=[dict(currency='shenbing_soul',count=25)],
        wallet_capacity_checks=[gift_money_capacity(audit['money_limits'],13)],
        policy='完整原四盟质料脚本沿用本地LuaRandomInt(n)的0..n-1约定；十二段权重为50×11及49。仅抽中质料对应章节恰好16重时转25神魄，否则发原实物一个；保留省略绑定参数的原绑定继承。')
    if restored:
        condition = row['condition']
        steps = re.findall(r'LuaGetServerTopAvgRecord\(0, 1, 1\) < (\d+) then\s+\w+ = (\d+)', condition)
        result.update(condition=condition, power_gate=dict(
            kind='condition', notice=NOTICE, comparison='>=',
            average_steps=[(int(bound), int(floor)) for bound, floor in steps],
            default_floor=int(re.search(r' = (\d+)', condition)[1])),
            gift_label='神兵质料礼盒',
            policy='达到本周功力门槛后，从本盒所列章节等概率抽取一份绑定质料。仅抽中章节恰好十六重时改发二十五点神魄。')
    return result


def compile_table_random(row,items,audit):
    digest,size,binding=TABLE_DEFINITIONS[row['id']];script=row['other_effect'];policies=audit['item_policies']
    if (sha256(script.encode()).hexdigest()!=digest or row['batch_max']!=1
            or row['condition'] or policies[str(row['id'])]['binding']!=binding):
        raise ValueError('Original literal table random box or binding changed')
    table=re.match(r'local\s+\w+\s*=\s*\{(.*?)\};',script,re.S)[1]
    if row['id']==1002152:
        rows=[list(map(int,re.findall(r'\d+',v)))for v in re.findall(r'\{([^{}]+)\}',table)]
        literals={v[1]for v in rows}
        branches=[(min(last,size)-first+1,tid,count,True)for _,tid,first,last,count,_ in rows]
    else:
        rows=list(map(int,table.split(',')));literals=set(rows)
        branches=[(1,tid,1,None)for tid in rows[:size]]
    required={str(row['id']),*map(str,literals)}
    if any(policies[k][f]for k in required for f in LIFETIME):
        raise ValueError('Unrecovered literal table item lifetime or count limit')
    bindings={int(k):v['binding']for k,v in policies.items()};choices=[];base=None
    for weight,tid,count,bound in branches:
        body=f'AddGoods({tid},{count}'+(')'if bound is None else',true)')
        rule=compile_simple(dict(row,other_effect=body),items,bindings,money_limits=audit['money_limits'])
        if base is None:base=rule
        choices.append(dict(drop_id=0,reward_id=tid,weight=weight,grants=rule['grants']))
    base.update(script=script,mode='native_weighted_normal',grants=[],wallet_grants=[],
        weighted_draws=[dict(control_id=0,batch_scaled=False,total_weight=size,choices=choices)],
        policy=POLICY+' Literal table bounds retain the existing n-exclusive local draw; no unreachable table entry is assigned weight.')
    if row['id']==1002152:base['binding_token_normalization']='numeric_1_to_true_for_original_bind_get_source'
    return base


def compile_literal_random(row,items,audit,*,decoded_pools):
    if row['id']in TABLE_DEFINITIONS:return compile_table_random(row,items,audit)
    script,size,branches=DEFINITIONS[row['id']]
    if row['other_effect']!=script or row['batch_max']!=1:
        raise ValueError('Original literal random box script changed')
    policies=audit['item_policies'];bindings={int(k):v['binding']for k,v in policies.items()}
    probabilities=[];base=None
    for count,body in branches:
        if 'LuaActorUseRandomBox' in body:
            rule=compile_cached(dict(row,other_effect=body),items,audit,decoded_pools=decoded_pools)
            pool,=rule['cached_pools'];group,=pool['groups']
            if (rule['grants'] or rule['wallet_grants'] or group['rounds']!=1
                    or group['probability']!=dict(numerator=1,denominator=1)
                    or any(c.get('wallet_grants')for c in group['choices'])):
                raise ValueError('Original literal branch requires additional reward operations')
            choices=group['choices'];weight=group['total_weight']
        else:
            rule=compile_simple(dict(row,other_effect=body),items,bindings,money_limits=audit['money_limits'])
            if rule['wallet_grants'] or rule['batch_max']!=1:
                raise ValueError('Original literal branch contains additional rewards')
            choices=[dict(weight=1,grants=rule['grants'])];weight=1
        if base is None:base=rule
        probabilities.extend((Fraction(count*c['weight'],size*weight),c['grants'])for c in choices)
    total=lcm(*(p.denominator for p,_ in probabilities))
    choices=[dict(drop_id=0,reward_id=0,weight=int(p*total),grants=grants)for p,grants in probabilities]
    base.pop('cached_pools',None)
    base.update(script=script,mode='native_weighted_normal',grants=[],wallet_grants=[],batch_max=1,
        weighted_draws=[dict(control_id=0,batch_scaled=False,total_weight=total,choices=choices)],policy=POLICY)
    required={str(row['id']),*(str(g['template_id'])for g in reward_grants(base))}
    if row['id'] in DATE_REWARD_BOXES:
        if any(tuple(policies[k][f] for f in LIFETIME) not in ((0,0,0,0,0,0,0),(1,0,0,0,0,0,0)) for k in required):
            raise ValueError('Unrecovered literal DATE reward lifetime or count limit')
        base['date_cutoff_policy']='explicit_instance_deadline_or_unset_local'
    elif any(policies[k][f]for k in required for f in LIFETIME):
        raise ValueError('Unrecovered literal random item lifetime or count limit')
    return base


def apply_rules(doc):
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit['item_policies']=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    raw=CLIENT_POOL_SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=CLIENT_POOL_SHA256:
        raise ValueError('Original literal random cached pools changed')
    pools={p['m_nId']:p for p in json.loads(raw)if p['m_nId']in(9516,9517,9518)}
    for tid in (*DEFINITIONS,*TABLE_DEFINITIONS):
        key=str(tid)
        doc['items'][key]=compile_literal_random(rows[key],items,audit,decoded_pools=pools)
        doc['unsupported'].pop(key,None)
    from native_shenbing_catalog import default_catalog
    shenbing=default_catalog()
    for tid in (*ALLIANCE_BOXES, *CHAPTER_GIFTS):
        key=str(tid)
        doc['items'][key]=compile_alliance_chapters(rows[key],items,audit,shenbing)
        doc['unsupported'].pop(key,None)
    row=rows['2100207']
    if sha256(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()!='cd51df8fdc386c4a1e0665a5a37c57bb80dd52e30890606c8399f7201ffba441':
        raise ValueError('Original caravan popular gift row changed')
    bindings={int(k):v['binding'] for k,v in audit['item_policies'].items()}
    rule=compile_row(dict(row,other_effect='AddGoods(150263,1,true);AddGoods(150245,1,true);AddGoods(150261,1,true)'),items,bindings)
    required=('2100207','150263','150245','150261')
    if any(audit['item_policies'][k][f] for k in required for f in LIFETIME):
        raise ValueError('Original caravan popular gift lifetime or count limit changed')
    rule.update(script=row['other_effect'],mode='native_weighted_normal',grants=[],batch_max=row['batch_max'],
        weighted_draws=[dict(control_id=0,batch_scaled=True,total_weight=1000,choices=[
            dict(drop_id=0,reward_id=grant['template_id'],weight=weight,grants=[grant])
            for grant,weight in zip(rule['grants'],(151,300,549),strict=True)])],policy=POLICY)
    doc['items']['2100207']=rule
    doc['unsupported'].pop('2100207',None)
    from gift_literal_material_rules import apply_rules as apply_material_rules
    apply_material_rules(doc)
    from gift_literal_chapter_rules import apply_rules as apply_chapter_rules
    apply_chapter_rules(doc)
