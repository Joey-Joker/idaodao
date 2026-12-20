"""Legacy Xinfa type1 node advancement on original 640+ topology.

Wire channel is heart bag position (225B450); physical topology comes from
XinFaTuPo ID/cycle. Current active-node wire records retain channel,node,level.
"""
import copy,json
from pathlib import Path
from functools import lru_cache
from decimal import Decimal
from xinfa_catalog import awakening_row,cycle_row,array,integer,use_reset_credit
from xinfa_protocol import bag_update,reset_credit_update
from jingmai_catalog import node_tables
from jingmai_protocol import build_upgrade,build_batch_upgrade

@lru_cache(None)
def topology():
    data=json.loads((Path(__file__).resolve().parent/'static/jingmai/resource_tables.json').read_text('utf-8'))
    source=next(t for t in data if t['source']['name'].endswith('AcupointChannelTable'))
    result={}
    for entry in source['rows']:
        row=entry['attributes']
        if 'm_nChannelID' not in row:continue
        key=(int(row['m_nChannelID']),int(row['m_nPosID']))
        if key in result:raise ValueError('心法原拓扑节点重复')
        result[key]=row
    return result

def selected_topology(row):
    cycle=row.get('cycle',0)
    if row.get('is_awake',0):
        source=awakening_row(row['id'],cycle=cycle+1,level=row.get('awake_level',0)+1)
        if source is None:raise ValueError('缺少心法当前觉醒盘的原配置')
    else:
        source=cycle_row(row['id'],cycle)
    ids=array(source,'m_nTopologyID')
    if len(ids)!=1:raise ValueError('尚未核验的多盘心法')
    return ids[0]

def full_current_topology(row):
    tid=selected_topology(row);levels=node_tables()[0];saved=row.get('node_levels',{})
    configured=[(node,p) for (t,node),p in topology().items() if t==tid]
    if not configured:return False
    for node,place in configured:
        if place.get('m_eTopologyType')!='AcupointTopology_Normal':return False
        group=integer(place,'m_nAcupointGroup');maximum=max((level for g,level in levels if g==group),default=0)
        if not maximum or saved.get(f'{tid}:{node}',0)!=maximum:return False
    return True

def quote(role,progress,request,wall_now):
    if request['type']!=1 or request['cost_bag'] or request['cost_position']:raise ValueError('未核验的心法道具冲穴方式')
    pos=request['channel'];node=request['position'];new=copy.deepcopy(progress)
    row=new.get('bag',{}).get(str(pos))
    if row is None:raise ValueError('该位置没有心法')
    tid=selected_topology(row);place=topology().get((tid,node))
    if place is None or place.get('m_eTopologyType')!='AcupointTopology_Normal':raise ValueError('当前心法没有该普通节点')
    if integer(place,'m_nMistID') or integer(place,'m_nActivePoint'):raise ValueError('心法迷雾/冲穴点规则尚待核验')
    saved=row.setdefault('node_levels',{});key=f'{tid}:{node}';level=saved.get(key,0)
    levels=node_tables()[0];target=levels.get((integer(place,'m_nAcupointGroup'),level+1))
    if target is None:raise ValueError('心法节点已满级')
    if role['level']<integer(target,'m_nLevelCond'):raise ValueError('角色等级未满足心法冲穴条件')
    if row.get('level',0)<integer(target,'m_nPreXinfaLevel'):raise ValueError('心法等级不足')
    if Decimal(target.get('fCDLength','0')):raise ValueError('该心法节点冷却尚待核验')
    if not level and place.get('m_bDefault')!='true':
        linked=[f"{integer(place,f'm_nConnectID{i}')}:{integer(place,f'm_nConnectPos{i}')}" for i in range(1,13)]
        if not any(saved.get(link,0)>0 for link in linked):raise ValueError('请先激活相邻心法节点')
    pre=integer(target,'m_nPreGroupID');required=integer(target,'m_nPreGroupLevel')
    if pre:
        achieved=max((v for k,v in saved.items() if integer(topology().get(tuple(map(int,k.split(':'))),{}),'m_nAcupointGroup')==pre),default=0)
        if achieved<required:raise ValueError('前置心法穴位未达到要求')
    cost=integer(target,'m_nExp')
    if cost<0:raise ValueError('非法原冲穴费用')
    saved[key]=level+1
    # 3019C42..CE0 restores current topology using active.node and active.level.
    row['active']=[{'channel':pos,'position':int(k.split(':')[1]),'level':v} for k,v in sorted(saved.items()) if int(k.split(':')[0])==tid and v]
    point=role.get('jingmai_point')
    if type(point) is not int or point<0:raise ValueError('缺少共享经脉点余额，拒绝覆盖客户端余额')
    # Original 303F901 and 301D63C combine retained Xinfa credit with ordinary xiuwei for paid heart nodes.
    used=use_reset_credit(new,cost)
    notices=[bag_update(pos,row,0)]
    if used:notices.append(reset_credit_update(new['reset_xiuwei']))
    return dict(progress=new,costs={'xiuwei':cost-used} if cost>used else {},materials=[],grants=[],skills=[],
        notifications=notices,response=build_upgrade(request,error=0,node_id=integer(target,'m_nAcupointID'),point_left=point),
        source={'topology':tid,'group':integer(place,'m_nAcupointGroup'),'node_id':integer(target,'m_nAcupointID'),'level':level+1})

def quote_batch(role,progress,request,wall_now):
    items=request.get('items',())
    if not items:raise ValueError('一键冲穴列表为空')
    cur=progress;total_xiuwei=0;xiuwei_avail=role.get('wallets',{}).get('xiuwei')
    start_credit=progress.get('reset_xiuwei',0)
    updated_positions=[];step_responses=[];done=0
    for item in items:
        try:
            step=quote(role,cur,item,wall_now)
        except ValueError:
            if done:break
            raise
        step_cost=step['costs'].get('xiuwei',0)
        if xiuwei_avail is not None and total_xiuwei+step_cost>xiuwei_avail:
            if done:break
            raise ValueError('修为不足')
        cur=step['progress'];total_xiuwei+=step_cost;done+=1
        step_responses.append(step['response'])
        pos=item['channel']
        if pos not in updated_positions:updated_positions.append(pos)
    notices=[bag_update(pos,cur['bag'][str(pos)],0) for pos in updated_positions]
    if cur.get('reset_xiuwei',0)!=start_credit:
        notices.append(reset_credit_update(cur['reset_xiuwei']))
    notices.extend(step_responses)
    return dict(progress=cur,costs={'xiuwei':total_xiuwei} if total_xiuwei else {},materials=[],grants=[],skills=[],
        notifications=notices,response=build_batch_upgrade(error=0))

def attributes_for_row(row,*,current_only=True):
    """Exact original node values; current level replaces earlier same-node levels."""
    levels=node_tables()[0];result={}
    for key,level in row.get('node_levels',{}).items():
        if current_only and int(key.split(':')[0])!=selected_topology(row):continue
        place=topology().get(tuple(map(int,key.split(':'))))
        if not place:raise ValueError('未知已保存心法节点')
        source=levels.get((integer(place,'m_nAcupointGroup'),level))
        if not source:raise ValueError('未知已保存心法节点等级')
        for name,value in source.items():
            if name.startswith(('m_nWaigong','m_nNeigong')) or name in ('m_nHpMax','m_nMpMax','m_nLidao','m_nQijin','m_nGengu','m_nDongcha','m_nShenfa','m_nRenjin','m_nGongli','m_nPoding','m_nShouding','m_nDingliMax','m_fHitPCT','m_fDodgePCT','m_fCritPCT','m_fCritDamage','m_fCritResistancePCT'):
                result[name]=result.get(name,Decimal(0))+Decimal(value)
    return {k:str(v) for k,v in result.items() if v}
