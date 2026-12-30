"""Bounded offline original-price ShangGu system trade.

Original server-wide activity/market and ServerTopAvgRecord are unavailable.
POLICY explicitly substitutes one local daily batch, last local period's real
rank as today's frozen quote, fixed gold-price600000 and dynamic Gongli18000.
No fabricated other players, surprise payout, activity coins or P2P market.
"""
from copy import deepcopy
import re
from cultivation_state import validate_json
from identity_merchant_catalog import catalog
from identity_catalog import IdentityCatalog
import identity_merchant_protocol as wire

POLICY='offline-shanggu-daily-remote-three-city-v1'
LOCAL_GOLD_PRICE=600000
LOCAL_GONGLI=18000
MAX_COUNT=360 #600000*30*(1+100%)/original100000

def _n(value,name,lo=0,hi=2**63-1):
    if type(value)is not int or not lo<=value<=hi:raise ValueError('商贾参数无效：'+name)
    return value
def day(now):return (_n(now,'时间',0,2**31-1)+28800)//86400
def midnight(d):return _n(d,'日',0)*86400-28800
def _counts(v):
    if type(v)is not list or len(v)!=3:raise ValueError('原商贾需三种货物')
    for x in v:_n(x,'货物数量',0,MAX_COUNT)
def _matrix(v):
    if type(v)is not list or len(v)!=3:raise ValueError('原商贾需三个城市')
    for row in v:_counts(row)
def sums(v):return [sum(row[i]for row in v)for i in range(3)]
def empty_matrix():return [[0,0,0]for _ in range(3)]
def initial_state():return dict(version=1,purchase_day=-1,last_ranks=[],last_settlement={},batch={})
def stable_rank():return [dict(city_id=c,item_type=i)for c in range(3)for i in range(3)]
def actual_rank(matrix):
    _matrix(matrix)
    return sorted(stable_rank(),key=lambda r:(matrix[r['city_id']][r['item_type']],r['city_id'],r['item_type']))
def prices_for(ranks):
    ranks=ranks or stable_rank();result=[0]*9
    for rank,r in enumerate(ranks):result[r['city_id']*3+r['item_type']]=catalog().prices[rank]
    return result
def _prices(values):
    if type(values)is not list or any(type(v)is not int for v in values)or sorted(values)!=sorted(catalog().prices):
        raise ValueError('商贾报价必须保留原九档货价')
def _ranks(rows):
    if type(rows)is not list or len(rows)not in(0,9):raise ValueError('商贾上期行情数量')
    if rows and (any(type(r)is not dict or set(r)!={'city_id','item_type'}or any(type(r[k])is not int or r[k]not in range(3)for k in r)for r in rows)
        or len({(r['city_id'],r['item_type'])for r in rows})!=9):raise ValueError('商贾原城市货物编号')
def validate_state(value):
    validate_json(value)
    if type(value)is not dict or set(value)!=set(initial_state())or type(value['version'])is not int or value['version']!=1:
        raise ValueError('商贾保存结构无效')
    _n(value['purchase_day'],'购买日期',-1);_ranks(value['last_ranks'])
    last=value['last_settlement'];b=value['batch']
    if type(last)is not dict or type(b)is not dict:raise ValueError('商贾账目结构无效')
    if last:
        if set(last)!={'day','time','token','spent','allocation','prices','sale_money','sale_wallet','refund','gongli','policy'}or last['policy']!=POLICY:
            raise ValueError('商贾结算收据字段')
        _n(last['day'],'结算日期');_n(last['time'],'结算时间',0,2**31-1);_matrix(last['allocation']);_prices(last['prices'])
        for k in('spent','sale_money','refund','gongli'):_n(last[k],k)
        _token(last['token'])
        expected=sum(last['allocation'][c][i]*last['prices'][c*3+i]for c in range(3)for i in range(3))
        if last['sale_money']!=expected or last['sale_wallet']!=('silver'if last['gongli']>=LOCAL_GONGLI else'bound_silver'):
            raise ValueError('商贾结算金额或功力币种不符')
        if last['time']<midnight(last['day'])+82860 or last['spent']<sum(sums(last['allocation']))*catalog().buy_price:
            raise ValueError('商贾结算时段或原本金不符')
        if not 10*catalog().buy_price<=last['spent']<=budget(100)or last['spent']%catalog().buy_price:
            raise ValueError('商贾结算本金超出原可购货域')
        if last['refund']!=(last['spent']-sum(sums(last['allocation']))*catalog().buy_price)*9//10:
            raise ValueError('商贾到期本金返还不符')
        if sum(sums(last['allocation']))and value['last_ranks']!=actual_rank(last['allocation']):
            raise ValueError('商贾上期行情未来自实际投放')
    elif value['last_ranks']:raise ValueError('商贾首期不能伪造历史行情')
    if b:
        if set(b)!={'token','day','started','map_id','counts','allocation','prices','spent','refunded','bonus_percent','policy'}or b['policy']!=POLICY:
            raise ValueError('商贾货物字段')
        _token(b['token']);_n(b['day'],'货物日期');_n(b['started'],'购买时间',0,2**31-1)
        _counts(b['counts']);_matrix(b['allocation']);_prices(b['prices']);_n(b['bonus_percent'],'原天赋额度',0,100)
        if type(b['refunded'])is not bool or b['map_id']not in catalog().brokers:raise ValueError('商贾原商人或退款状态')
        if b['day']!=day(b['started'])or not 60<=b['started']-midnight(b['day'])<82800 or value['purchase_day']!=b['day']:
            raise ValueError('商贾货物日期范围')
        if not 10<=sum(b['counts'])<=budget(b['bonus_percent'])//catalog().buy_price or b['spent']!=sum(b['counts'])*catalog().buy_price:
            raise ValueError('商贾原购货价格或额度')
        if any(a>n for a,n in zip(sums(b['allocation']),b['counts']))or 0<sum(sums(b['allocation']))<10:
            raise ValueError('商贾投放数量超过原货物或少于十份')
        if b['prices']!=prices_for(value['last_ranks']):raise ValueError('商贾冻结报价未来自上期真实行情')
        if last and last['day']>=b['day']:raise ValueError('商贾已结算日期重复持货')
    return deepcopy(value)
def _token(token):
    if type(token)is not str or re.fullmatch('[a-zA-Z0-9_:-]{16,128}',token)is None:raise ValueError('商贾收据标识')
def budget(bonus_percent):
    _n(bonus_percent,'原天赋购货额度',0,100)
    # All possible configured integer percentages produce an exact multiple of
    #10000 with this explicit local600000 base; no unknown native round guess.
    return LOCAL_GOLD_PRICE*30*(100+bonus_percent)//100
def require_merchant(role,core):
    IdentityCatalog().require_identity(6,role['level'],role['gender'])
    if not any(r['identity_id']==6 and r['identity_state']==2 for r in core['identities']):raise ValueError('请先选择原商贾身份')
def bonus(core):
    c=IdentityCatalog();return c.attributes(core['identities'])[c.attribute_indices['ITAE_XING_SHANG_SYS_MONEY_LIMIT']]
def buy(state,counts,now,*,role,core,token,map_id,silver):
    state=validate_state(state);require_merchant(role,core);_counts(counts);_token(token);d=day(now)
    if not 60<=now-midnight(d)<82800:raise ValueError('原购货时段为每天00:01至23:00')
    if state['batch']:raise ValueError('请等待上一批行商货物结算')
    if state['purchase_day']>=d:raise ValueError('离线行商每天只允许一批购货')
    if map_id not in catalog().brokers:raise ValueError('请在原行商接引人处购货')
    percent=bonus(core);cost=sum(counts)*catalog().buy_price
    if sum(counts)<10:raise ValueError('原行商货物投放总量不得少于十份')
    if cost>budget(percent):raise ValueError('超过原公式及原天赋的每日购货额度')
    if _n(silver,'实际银两')<cost:raise ValueError('行商购货需要足额银两，碎银不能代付')
    state['purchase_day']=d;state['batch']=dict(token=token,day=d,started=now,map_id=map_id,counts=list(counts),
        allocation=empty_matrix(),prices=prices_for(state['last_ranks']),spent=cost,refunded=False,bonus_percent=percent,policy=POLICY)
    validate_state(state)
    return dict(state_after=state,costs={'silver':cost},wallet_grants={},metadata=dict(policy=POLICY,local_gold_price=LOCAL_GOLD_PRICE,original_nine_prices=True,other_players_fabricated=False))
def allocate(state,rows,now,*,role,core):
    state=validate_state(state);require_merchant(role,core);b=state['batch'];day(now)
    # Native dynamic rows can be short; absent tail entries are actual zeroes.
    if type(rows)is not list or len(rows)!=3 or any(type(r)is not list or len(r)>3 for r in rows):raise ValueError('原三城投放字段')
    matrix=[r+[0]*(3-len(r))for r in rows];_matrix(matrix)
    if not b or now<b['started']or now>=midnight(b['day'])+82800:raise ValueError('没有本期可投放货物或已过23:00')
    if sum(sums(matrix))<catalog().minimum_allocation:raise ValueError('原投放总量不得少于十份')
    if any(n>have for n,have in zip(sums(matrix),b['counts'])):raise ValueError('原货物数量不足，不能超额投放')
    b['allocation']=matrix;validate_state(state)
    return dict(state_after=state,costs={},wallet_grants={},metadata=dict(policy=POLICY,remote_three_city_original=True))
def due(state,now,*,gongli):
    state=validate_state(state);day(now);_n(gongli,'实际功力');b=state['batch']
    if not b:return None
    expiry=midnight(b['day'])+82800;settle=expiry+60
    if now<expiry:return None
    allocated=sum(sums(b['allocation']));refund=(sum(b['counts'])-allocated)*catalog().buy_price*9//10
    if now<settle:
        if b['refunded']:return None
        b['refunded']=True;validate_state(state)
        return dict(state_after=state,costs={},wallet_grants={'silver':refund}if refund else{},operation='expire',
            token=b['token'],metadata=dict(policy=POLICY,refund=refund,expires=expiry))
    wallet='silver'if gongli>=LOCAL_GONGLI else'bound_silver'
    sale=sum(b['allocation'][c][i]*b['prices'][c*3+i]for c in range(3)for i in range(3))
    grants={wallet:sale}if sale else{}
    if not b['refunded']and refund:grants['silver']=grants.get('silver',0)+refund
    state['last_settlement']=dict(day=b['day'],time=now,token=b['token'],spent=b['spent'],allocation=deepcopy(b['allocation']),
        prices=list(b['prices']),sale_money=sale,sale_wallet=wallet,refund=refund,gongli=gongli,policy=POLICY)
    if allocated:state['last_ranks']=actual_rank(b['allocation'])
    state['batch']={};validate_state(state)
    return dict(state_after=state,costs={},wallet_grants=grants,operation='settle',token=b['token'],
        metadata=dict(policy=POLICY,sale_money=sale,refund=refund,gongli=gongli,local_dynamic_gongli=LOCAL_GONGLI,extra_reward_disabled=True,surprise_disabled=True))
def snapshot(state,actor,now):
    state=validate_state(state);d=day(now);b=state['batch'];last=state['last_settlement']
    allocation=b['allocation']if b else(last['allocation']if last else empty_matrix())
    available=[0,0,0]
    if b and now<midnight(b['day'])+82800:available=[n-a for n,a in zip(b['counts'],sums(b['allocation']))]
    basic=dict(has_xing_xia_count=0,latest_xing_xia_time=0,sys_buy_money_cost=b['spent']if b and b['day']==d else(last['spent']if last and last['day']==d else 0),
        latest_sys_buy_time=b['started']if b else 0,avg_gongli=LOCAL_GONGLI,avg_gongli_status=0,latest_update_avg_gongli_time=now,
        items=[dict(count=n,expire_time=midnight(b['day'])+82800 if b and n else 0)for n in available],
        cached_sys_practice_count=0,cached_sys_practice_time=0)
    trade=dict(avg_gongli_status=0,total_cost_money=sum(sums(allocation))*catalog().buy_price,cities=allocation,
        update_time=b['started']if b else(last['time']-1 if last else 0))
    settlement=dict(sell_total_money=last['sale_money']if last else 0,extra_reward_count=0,time=last['time']if last else 0)
    return wire.snapshot(actor,extra_item_price=LOCAL_GOLD_PRICE,last_ranks=state['last_ranks'],basic=basic,trade=trade,settlement=settlement)
def current_prices(state,now):
    state=validate_state(state);d=day(now);seconds=now-midnight(d);b=state['batch']
    if not 75600<=seconds<82800:return wire.current_prices([],0)
    allocation=b['allocation']if b and b['day']==d else empty_matrix()
    rows=[dict(r,place_count=allocation[r['city_id']][r['item_type']])for r in stable_rank()]
    return wire.current_prices(rows,now)
