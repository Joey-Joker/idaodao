"""Original city resources and explicitly approved main-scene work policy.

No original plot/quest/AI completion is invented. Connected-work settlement and
initial energy are local reconstruction; original UI establishes minute units.
Currency99001 remains inside each script-role record.
"""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import hashlib,json,re,xml.etree.ElementTree as E
from cultivation_state import validate_json
import identity_city_protocol as wire

HERE=Path(__file__).resolve().parent;POLICY='offline-shijing-main-scene-v1'
UNIT_SECONDS=60;SCRIPT=260001;MAP=202618;MONEY=99001
def _n(v,name,lo=0,hi=2**31-1):
    if type(v)is not int or not lo<=v<=hi:raise ValueError('city invalid '+name)
    return v
def _id(v,name):
    if type(v)is not str or not 1<=len(v)<=128:raise ValueError('city invalid '+name)
    return v
def _values(text):return [int(v)for v in text.split(';')if v]
def _parse(raw):return E.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw))

class CityCatalog:
    def __init__(self):
        doc=json.loads((HERE/'static/identity/city_sources.json').read_text('utf8'));tables={}
        wanted=('ShiJingBasicTable','ShiJingJubenTable','ShiJingJubenCosplayTable','ShiJingNpcWorkTable','ShiJingNpcWorkHandsOffTable','ShiJingItemTable')
        for row in doc['tables']:
            name=row['name'].rsplit('.',1)[-1]
            if name not in wanted:continue
            raw=(HERE/'static/identity/assassination_resources'/row['file']).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=row['sha256']:raise ValueError('city original resource SHA')
            decoded=[dict(attributes=dict(e.attrib),arrays={ch.tag:[x.attrib for x in ch]for ch in e})for e in _parse(raw).iter()
                if e.tag in('m_Items','m_items')and e.attrib and 'IsStaticArray'not in e.attrib]
            if decoded!=row['rows']:raise ValueError('city original normalized resource mismatch')
            tables[name]=[r['attributes']for r in decoded]
        if set(tables)!=set(wanted):raise ValueError('city original table missing')
        self.basic=tables['ShiJingBasicTable'][0];self.script=next(r for r in tables['ShiJingJubenTable']if int(r['juben_id'])==SCRIPT)
        self.roles={int(r['npc_id']):r for r in tables['ShiJingJubenCosplayTable']}
        self.work={int(r['work_id']):r for r in tables['ShiJingNpcWorkTable']}
        self.ranks={(int(r['work_id']),int(r['work_leve'])):r for r in tables['ShiJingNpcWorkHandsOffTable']}
        self.items={int(r['item_id']):r for r in tables['ShiJingItemTable']}
        self.defaults=_values(self.basic['default_unlock_work_id'])
        if(int(self.script['plane_id'])!=MAP or self.basic['work_money_item_id']!=str(MONEY)
            or self.basic['energy_max']!='300'or self.basic['energy_recover_time']!='6'or self.basic['energy_recover_value']!='1'):
            raise ValueError('city approved original constants changed')
        scenes=json.loads((HERE/'static/identity/city_scene_sources.json').read_text('utf8'))
        plane=[r for r in scenes['planes']if int(r['attributes']['dwPlaneId'])==MAP]
        transfer=[r for r in scenes['transfers']if int(r['attributes']['TransferId'])==MAP]
        if len(plane)!=1 or len(transfer)!=1:raise ValueError('city original main scene mapping')
        for r,key,value in((plane[0],'dwPlaneId',MAP),(transfer[0],'TransferId',MAP)):
            src=r['source'];raw=(HERE/'static/dungeons'/src['file']).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=src['sha256']:raise ValueError('city original scene SHA')
            matches=[e.attrib for e in _parse(raw).iter()if e.get(key)==str(value)]
            if matches!=[r['attributes']]:raise ValueError('city original scene row mismatch')
        self.plane=plane[0]['attributes'];self.transfer=transfer[0]['attributes']
        if self.plane['dwMapId']!=str(MAP)or self.plane['dwPlaneType']!='E_PLANETYPE_SINGLE':raise ValueError('city original private scene')
    def role(self,npc):
        r=self.roles.get(npc)
        if r is None or npc not in _values(self.script['cosplay_npc_id']):raise ValueError('unknown original city role')
        if r.get('unlocked')!='1'or r['lock_state']!='E_SHI_JING_COSPLAY_NPC_LOCK_TYPE_UNLOCK':raise ValueError('此原市井角色尚未开放')
        return deepcopy(r)
    def job(self,work_id):
        r=self.work.get(work_id);rank=self.ranks.get((work_id,1))
        if work_id not in self.defaults or not r or not rank:raise ValueError('原市井工作未解锁')
        if r['work_type']!='E_SHI_JING_WORK_TYPE_HANG_UP':raise ValueError('答题工作尚未恢复原结算')
        # Literal796s00 and undefined0,0 are not repaired into guessed places.
        if any(not r[k].isascii()or not r[k].isdecimal()or int(r[k])<=0 for k in('posX','posY','posZ','check_range')):
            raise ValueError('原工作坐标缺失或格式异常，未猜测位置')
        if rank['unit_time']!='1'or rank['min_cost_time']!='5'or rank['energy_cost']!='1':raise ValueError('city original work cost/time changed')
        return dict(original=deepcopy(r),rank=deepcopy(rank),point=dict(key='work',x=int(r['posX']),y=int(r['posY']),layer=0))

@lru_cache(maxsize=1)
def catalog():return CityCatalog()
def key(npc):return f'{SCRIPT}:{npc}'
def initial_state():return dict(version=1,policy=POLICY,selected=0,roles={},history={})
def _new_role(now):
    return dict(energy=300,recovery_at=now,attributes=[0]*4,items={},
        skills={str(w):dict(level=1,points=0)for w in catalog().defaults},job={})
def validate_state(state):
    validate_json(state);c=catalog()
    if type(state)is not dict or set(state)!=set(initial_state())or type(state['version'])is not int or state['version']!=1 or state['policy']!=POLICY:
        raise ValueError('city state schema')
    _n(state['selected'],'selected role')
    if type(state['roles'])is not dict or len(state['roles'])>2 or type(state['history'])is not dict or len(state['history'])>4096:raise ValueError('city state count bounds')
    if state['selected']and key(state['selected'])not in state['roles']:raise ValueError('city selected role missing')
    running=0
    for k,r in state['roles'].items():
        parts=k.split(':')
        if len(parts)!=2 or parts[0]!=str(SCRIPT)or not parts[1].isascii()or not parts[1].isdecimal():raise ValueError('city role key')
        npc=int(parts[1]);resource=c.role(npc)
        if k!=key(npc)or type(r)is not dict or set(r)!={'energy','recovery_at','attributes','items','skills','job'}:raise ValueError('city role schema')
        _n(r['energy'],'energy',0,300);_n(r['recovery_at'],'energy time')
        attrs=r['attributes'];limits=_values(resource['attr_max_value'])
        if type(attrs)is not list or len(attrs)!=4 or any(type(v)is not int or not 0<=v<=limits[i]for i,v in enumerate(attrs))or sum(attrs)not in(0,15):
            raise ValueError('city original attribute plan')
        if type(r['items'])is not dict or set(r['items'])-{str(MONEY)}:raise ValueError('city private currency domain')
        for amount in r['items'].values():_n(amount,'private city currency')
        if type(r['skills'])is not dict or set(r['skills'])!={str(w)for w in c.defaults}:raise ValueError('city original default works')
        for sk in r['skills'].values():
            if type(sk)is not dict or set(sk)!={'level','points'}or sk['level']!=1:raise ValueError('city unimplemented work upgrade')
            _n(sk['points'],'work skill points')
        j=r['job']
        if j:
            fields={'token','owner','scene','session','map_id','work_id','requested','completed','started','finished','status'}
            if type(j)is not dict or set(j)!=fields or j['status']not in('running','claimable'):raise ValueError('city work state schema')
            for f in('token','scene','session'):_id(j[f],f)
            _n(j['owner'],'owner',1,2**64-1)
            if ((j['owner']>>48)&15)!=1 or j['map_id']!=MAP:raise ValueError('city work owned scene')
            c.job(j['work_id']);_n(j['requested'],'requested units',5,300);_n(j['completed'],'completed units',0,j['requested'])
            _n(j['started'],'started');_n(j['finished'],'finished')
            if j['status']=='running':
                running+=1
                if state['selected']!=npc or j['finished']!=0 or j['completed']>=j['requested']:raise ValueError('city active work status')
            elif j['completed']<5 or j['finished']<j['started']:raise ValueError('city claimable work status')
            if j['token']in state['history']:raise ValueError('city settled work active')
        elif type(j)is not dict:raise ValueError('city job map')
    if running>1:raise ValueError('one active city work')
    for token,r in state['history'].items():
        _id(token,'receipt');_n(r['at'],'receipt time');_n(r['completed'],'receipt units',0,300)
        if set(r)!={'at','completed','outcome'}or r['outcome']not in('rewarded','cancelled'):raise ValueError('city work receipt')
    return deepcopy(state)

def advance(state,now):
    out=validate_state(state);_n(now,'time')
    for r in out['roles'].values():
        if now<r['recovery_at']:raise ValueError('city energy clock rollback')
        if r['job'].get('status')=='running':continue
        if r['energy']==300:r['recovery_at']=now;continue
        steps=(now-r['recovery_at'])//6
        if steps:
            r['energy']=min(300,r['energy']+steps);r['recovery_at']=now if r['energy']==300 else r['recovery_at']+steps*6
    return out
def select(state,npc,now):
    c=catalog();c.role(npc);out=advance(state,now)
    if any(r['job'].get('status')=='running'for r in out['roles'].values()):raise ValueError('请先停止当前市井工作')
    out['roles'].setdefault(key(npc),_new_role(now));out['selected']=npc;return validate_state(out)
def attributes(state,npc,values,now):
    out=select(state,npc,now);out['roles'][key(npc)]['attributes']=list(values)
    if sum(values)!=15:raise ValueError('请按原规则分配全部15点属性')
    return validate_state(out)
def current(state):
    validate_state(state)
    if not state['selected']:raise ValueError('请先选择市井剧本角色')
    return state['roles'][key(state['selected'])]

def start(state,work_id,units,now,*,owner,scene,session,token):
    out=advance(state,now);r=current(out);source=catalog().job(work_id);_n(units,'work units',5,300)
    if sum(r['attributes'])!=15:raise ValueError('市井属性未按原规则分配完成')
    if r['job']:raise ValueError('请先领取或停止上次工作')
    if len(out['history'])>=4096:raise ValueError('city durable work history full')
    if r['energy']<units*int(source['rank']['energy_cost']):raise ValueError('市井独立精力不足')
    r['job']=dict(token=token,owner=owner,scene=scene,session=session,map_id=MAP,work_id=work_id,requested=units,
        completed=0,started=now,finished=0,status='running');r['recovery_at']=now
    return validate_state(out)
def accrue(state,token,units,now):
    out=validate_state(state);r=current(out);j=r['job'];_n(units,'completed unit increment',1,300);_n(now,'time')
    if not j or j['token']!=token or j['status']!='running' or now<j['started']:raise ValueError('city stale active work')
    if units>j['requested']-j['completed']:raise ValueError('city completed units exceed requested work')
    source=catalog().job(j['work_id']);cost=units*int(source['rank']['energy_cost'])
    if r['energy']<cost:raise ValueError('city work energy depleted')
    r['energy']-=cost;j['completed']+=units;r['recovery_at']=now
    if j['completed']==j['requested']:j.update(status='claimable',finished=now)
    return validate_state(out)
def stop(state,now):
    out=validate_state(state);r=current(out);j=r['job'];_n(now,'time')
    if not j:return out
    if j['status']=='claimable':return out
    if now<j['started']:raise ValueError('city work stop clock rollback')
    if j['completed']>=5:j.update(status='claimable',finished=now)
    else:
        out['history'][j['token']]=dict(at=now,completed=j['completed'],outcome='cancelled');r['job']={}
    r['recovery_at']=now;return validate_state(out)
def reward(state,work_id,now):
    out=advance(state,now);r=current(out);j=r['job'];_n(now,'time')
    if not j or j['work_id']!=work_id or j['status']!='claimable'or j['completed']<5:raise ValueError('尚无已完成的原市井工作报酬')
    source=catalog().job(work_id);units=j['completed'];money=units*int(source['rank']['money_income']);points=units*int(source['rank']['skill_point'])
    r['items'][str(MONEY)]=_n(r['items'].get(str(MONEY),0)+money,'private city currency')
    r['skills'][str(work_id)]['points']=_n(r['skills'][str(work_id)]['points']+points,'work points')
    out['history'][j['token']]=dict(at=now,completed=units,outcome='rewarded');r['job']={}
    return dict(state_after=validate_state(out),private_currency=dict(item_id=MONEY,count=money),skill_points=points,
        metadata=dict(policy=POLICY,unit_seconds=UNIT_SECONDS,extras='not-invented',main_wallet_grant=False))

def work_row(r):
    j=r['job'];rank=catalog().job(j['work_id'])['rank']if j else{};units=j.get('completed',0)
    return dict(energy=r['energy'],recovery_at=r['recovery_at'],skills=[dict(id=int(k),level=s['level'],points=s['points'])for k,s in sorted(r['skills'].items())],
        work_state=1 if j.get('status')=='running'else 0,work_id=j.get('work_id',0),start=j.get('started',0),
        end=j.get('started',0)+j.get('requested',0)*UNIT_SECONDS if j else 0,reward_at=0,
        energy_cost=units*int(rank.get('energy_cost',0)),skill_point=units*int(rank.get('skill_point',0)),money=units*int(rank.get('money_income',0)))
def packets(state):
    s=validate_state(state);rows=[]
    for k,r in sorted(s['roles'].items()):
        rows.append(dict(juben_id=SCRIPT,npc_id=int(k.split(':')[1]),attributes=r['attributes'],
            items=[dict(id=int(t),count=n)for t,n in sorted(r['items'].items())],work=work_row(r)))
    selected=s['selected'];skills=[dict(id=int(k),level=r['level'])for k,r in current(s)['skills'].items()]if selected else[]
    out=[wire.snapshot(SCRIPT if selected else 0,selected,rows,work_skills=skills)]
    if selected:out.append(wire.work_info(SCRIPT,selected,work_row(current(s))))
    return out
