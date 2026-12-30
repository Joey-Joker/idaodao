"""阿筑机制：单Store状态、连续几何及完整时间批次。

Timeline推进调用者的未提交draft，并按顺序提出伤害和地面事件。
公共动作窗口绑定历史来袭批次，Store成功后安装状态和完成回执。
"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,json,math,uuid


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/azhu.json').read_bytes())
    if data['schema']!='offline-document-azhu-v1':raise ValueError('阿筑机制数据版本不符')
    return data


def initial(ground,position,*,generation):
    from native_dungeon_azhu_state import initial as initial_state
    return initial_state(ground,position,generation=generation)


def close(state,reason):
    state.update(closed=True,reason=reason,stacks=0,stacks_until=0)
    for key in('marks','flowers','fans','gold','tokens','flights'):state[key]=[]
    if 'party_gold' in state:state['party_gold']={}


def circle_interval(a,b,center,radius):
    x,y=a[0]-center[0],a[1]-center[1];dx,dy=b[0]-a[0],b[1]-a[1]
    c=x*x+y*y-radius*radius;aa=dx*dx+dy*dy
    if aa==0:return (0.,1.)if c<=0 else None
    bb=2*(x*dx+y*dy);disc=bb*bb-4*aa*c
    if disc<0:return None
    root=math.sqrt(disc);enter=max(0.,(-bb-root)/(2*aa));leave=min(1.,(-bb+root)/(2*aa))
    return (enter,leave)if enter<=leave else None


def first_circle(a,b,center,radius):
    interval=circle_interval(a,b,center,radius)
    return interval[0]if interval is not None else None


def first_cylinder(a,b,radius,height):
    interval=circle_interval(a,b,[0,0],radius)
    if interval is None:return None
    enter,leave=interval;dz=b[2]-a[2]
    if dz==0:return enter if abs(a[2])<=height else None
    low,high=sorted(((-height-a[2])/dz,(height-a[2])/dz));enter=max(enter,low);leave=min(leave,high)
    return enter if enter<=leave else None


def wave_time(index):
    cycle,within=divmod(index,18);part,wave=divmod(within,6)
    return 65000+cycle*100000+(0,14000,28000)[part]+wave*2000


def fan_position(fan,at):
    dt=(at-fan['born'])/1000
    return [fan['origin'][0]+fan['velocity'][0]*dt,fan['origin'][1]+fan['velocity'][1]*dt,*fan['origin'][2:]]


def checked_ground(points,rows):
    """消费已由TerrainBridge验证request/scene/actor/map的实际查询回答。"""
    if len(rows)!=len(points):raise ValueError('阿筑地面回答数量不符')
    keyed={r['key']:r for r in rows};result={}
    if len(keyed)!=len(rows):raise ValueError('阿筑地面回答key重复')
    for point in points:
        row=keyed[point['key']]
        if(row['ok']is not True or any(row[k]!=point[k]for k in('x','y','layer'))
           or type(row['physical_z'])not in(int,float)or not math.isfinite(row['physical_z'])):
            raise ValueError('阿筑地面回答不属于请求坐标或高度无效')
        result[point['key']]=[point['x'],point['y'],row['physical_z'],point['layer']]
    return result


@dataclass(frozen=True)
class Event:
    kind:str
    identity:str
    at:float
    position:tuple=()
    damage:int=0
    points:tuple=()
    text:str=''


class Timeline:
    def __init__(self,draft,*,actor,boss_actor):
        self.draft=draft;self.actor=actor;self.boss_actor=boss_actor
        self.state=draft.travel['instance']['mechanics']['state'];self.spec=resources()['proposal']
        self.complete=False;self.running=False;self.events=[]

    def identity(self,*parts):return ':'.join([self.state['generation'],*map(str,parts)])

    def run_history(self,batch,*,start_ns=None):
        """消费位置历史窗口；插值和伤害请求仍不授予职业结算权限。"""
        from npc_position_history import Batch
        if type(batch)is not Batch or batch.before is None or batch.samples[0]is not batch.before:
            raise ValueError('阿筑推进须使用已锚定的连续位置历史窗口')
        if batch.scope[1:]!=(str(self.actor),self.draft.travel['instance']['map_id']):
            raise ValueError('阿筑位置历史不属于本角色/地图')
        start=batch.samples[0].received_ns if start_ns is None else start_ns
        if not batch.samples[0].received_ns<=start<=batch.after.received_ns:
            raise ValueError('阿筑历史起点不在原位置窗口内')
        if not self.state['started'] or start==batch.after.received_ns:
            self.state['position']=list(batch.after.physical);self.state['sample_sequence']+=1
            self.complete=True;return self.state
        elapsed=self.state['elapsed'];samples=[]
        if start>batch.samples[0].received_ns:
            # 首窗口之前仍处于入场暂停，按原历史插值确定恢复位置。
            self.state['position']=list(batch.position_at(start)['physical'])
            samples.append([elapsed,list(self.state['position'])])
        for row in batch.samples:
            if row.received_ns<start:continue
            at=elapsed+(row.received_ns-start)/1_000_000
            if samples and at==samples[-1][0]:samples[-1]=[at,list(row.physical)]
            else:samples.append([at,list(row.physical)])
        # sample_sequence为机制已消费窗口序号；原来源sequence保留在History.Batch中。
        yield from self.run(samples[-1][0],samples,epoch=self.state['epoch'],
            sample_sequence=self.state['sample_sequence']+1,max_gap_ms=batch.max_gap_ns/1_000_000)

    def _terminal(self):
        if self.draft.powers[0][0]<=0:close(self.state,'player-death')
        elif self.draft.travel['instance']['hp'][str(self.boss_actor)][0]<=0:close(self.state,'boss-death')
        return self.state['closed']

    def _contact(self,kind,identity,at,point,base):
        s=self.state
        if at>=s['stacks_until']:s.update(stacks=0,stacks_until=0)
        damage=base*(1+s['stacks'])if kind=='fan'else base
        event=Event(kind,identity,at,tuple(point),damage);self.events.append(event)
        avoided=yield event
        if type(avoided)is not bool:raise ValueError('阿筑接触须由职业来袭结果明确给出是否完整规避')
        if kind=='fan'and not avoided:s['stacks']+=1;s['stacks_until']=at+5000
        if self._terminal():s['elapsed']=at;s['position']=list(point)

    def _fly(self,start,end,a,b):
        s=self.state;events=[];lanterns=s['ground']['lanterns']
        for fan in s['fans']:
            f0=fan_position(fan,start);f1=fan_position(fan,end)
            collisions=[(q,'pillar')for p in lanterns if(q:=first_circle(f0,f1,p,160+fan['radius']))is not None]
            if not fan['hit']and a[3]==b[3]==f0[3]:
                q=first_cylinder([f0[i]-a[i]for i in range(3)],[f1[i]-b[i]for i in range(3)],40+fan['radius'],180)
                if q is not None:collisions.append((q,'player'))
            if collisions:
                q,kind=min(collisions,key=lambda row:(row[0],row[1]!='pillar'));at=start+(end-start)*q
                if at<fan['until']and(start==end or at<end):events.append((at,fan['id'],kind,fan,q))
        for at,identity,kind,fan,q in sorted(events,key=lambda row:(row[0],row[1])):
            if s['closed']:return
            if kind=='pillar':s['fans'].remove(fan)
            else:
                fan['hit']=True;point=[a[i]+(b[i]-a[i])*q for i in range(3)]+[a[3]]
                yield from self._contact('fan',identity,at,point,30000 if fan['kind']=='summer'else 15000)
                if s['closed']:return
                if any(first_circle(fan_position(fan,at),fan_position(fan,end),p,160+fan['radius'])is not None for p in lanterns):s['fans'].remove(fan)

    def _spawn_wave(self,at):
        s=self.state;cycle,within=divmod(s['wave_index'],18);part,wave=divmod(within,6);center=s['ground']['center']
        if cycle!=s['cycle']:
            s.update(cycle=cycle,gold=[],tokens=[],flights=[]);points=[]
            if 'party_gold' in s:s['party_gold']={}
            for i,pillar in enumerate(s['ground']['lanterns']):
                dx,dy=pillar[0]-center[0],pillar[1]-center[1];length=math.hypot(dx,dy)
                points.append(dict(key=self.identity(cycle,'gold-ground',i),x=math.trunc(pillar[0]+300*dx/length),
                    y=math.trunc(pillar[1]+300*dy/length),layer=pillar[3]))
            rows=yield Event('ground',self.identity(cycle,'gold-ground'),at,points=tuple(points))
            ground=checked_ground(points,rows)
            s['gold']=[dict(id=self.identity(cycle,'gold',i),cycle=cycle,position=ground[p['key']])for i,p in enumerate(points)]
        key=('spring','summer','third')[part];paths=[]
        if part<2:
            for ray in range(8):
                angle=math.radians(ray*45+(22.5 if part==0 and wave%2 else 0))
                paths.append((center,[math.cos(angle)*600,math.sin(angle)*600],2800/600*1000))
        else:
            groups=('90012','90013','90014')if wave%2==0 else('90015','90016','90017')
            for group in groups:
                a,b=[row['point']for row in s['ground']['paths']if row['flock']==group]
                dx,dy=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dy)
                paths.append((a,[dx/length*1000,dy/length*1000],length))
        for ray,(origin,velocity,lifetime)in enumerate(paths):
            s['fans'].append(dict(id=self.identity(cycle,key,wave,ray),kind=key,origin=list(origin),velocity=velocity,
                radius=180 if part==1 else 90,born=at,until=at+min(6000,lifetime),hit=False))
        s['wave_index']+=1

    def _boundary(self,at,point):
        s=self.state
        if at>=s['stacks_until']:s.update(stacks=0,stacks_until=0)
        if s['broken_until']and at>=s['broken_until']:s.update(dp=20000,broken_until=0)
        s['fans']=[f for f in s['fans']if at<f['until']];s['flowers']=[f for f in s['flowers']if at<f['until']]
        if at==s['next_cue']:
            s['next_cue']+=100000
            yield Event('cue',self.identity('cue',at),at,text=self.spec['dance_cycle']['public_cue'])
        if at==wave_time(s['wave_index']):yield from self._spawn_wave(at)
        yield from self._fly(at,at,point,point)
        if s['closed']:return
        if at==s['next_mark']:self._mark(at)
        for mark in list(s['marks']):
            if mark['due']==at:yield from self._land(mark,at,point)
        for flower in s['flowers']:
            if flower['next_tick']==at:
                flower['next_tick']+=100
                if point[3]==flower['center'][3]and abs(point[2]-flower['center'][2])<=180 and math.dist(point[:2],flower['center'][:2])<=250:
                    yield from self._contact('flower',flower['id']+':'+str(at),at,point,5000)
                    if s['closed']:return
        for flight in list(s['flights']):
            if flight['due']==at:
                s['flights'].remove(flight);hp=self.draft.travel['instance']['hp'][str(self.boss_actor)][:]
                event=Event('gold',flight['id'],at,tuple(point),500000);self.events.append(event);yield event
                if self.draft.travel['instance']['hp'][str(self.boss_actor)]!=[max(0,hp[0]-500000),hp[1]]:
                    raise ValueError('阿筑金扇未通过原HP池结算固定500000伤害')
                if self._terminal():return

    def _mark(self,at):
        self.state['marks'].append(dict(id=self.identity('mark',at),target=self.actor,due=at+5000))
        self.state['next_mark']+=30000

    def _land(self,mark,at,point):
        request=dict(key=mark['id'],x=math.trunc(point[0]),y=math.trunc(point[1]),layer=point[3])
        rows=yield Event('ground',mark['id'],at,points=(request,))
        ground=checked_ground((request,),rows)
        self.state['marks'].remove(mark)
        self.state['flowers'].append(dict(id=mark['id'],center=ground[mark['id']],landed=at,until=at+90000,next_tick=at+100))

    def run(self,end_ms,samples,*,epoch,sample_sequence,max_gap_ms=500):
        s=self.state
        if self.running or self.complete:raise ValueError('阿筑时间轴批次不可复用')
        if epoch!=s['epoch']or s['closed']or s['paused']:raise ValueError('阿筑时间轴代际、存活或在线状态不符')
        if type(end_ms)not in(int,float)or not math.isfinite(end_ms)or end_ms<=s['elapsed']:raise ValueError('阿筑须推进正的有效在线时间')
        if(type(sample_sequence)is not int or sample_sequence<=s['sample_sequence']or len(samples)<2
           or samples[0][0]!=s['elapsed']or samples[-1][0]!=end_ms or list(samples[0][1])!=s['position']):raise ValueError('阿筑位置历史起止或消费序号不连续')
        for a,b in zip(samples,samples[1:]):
            if(not 0<b[0]-a[0]<=max_gap_ms or len(a[1])!=4 or len(b[1])!=4
               or not all(type(v)in(int,float)and math.isfinite(v)for v in(*a[1],*b[1]))):raise ValueError('阿筑位置历史缺失或数值无效')
        self.running=True
        for sample_a,sample_b in zip(samples,samples[1:]):
            left,right=sample_a[0],sample_b[0];a,b=sample_a[1],sample_b[1]
            while left<right and not s['closed']:
                times=[right,s['next_mark'],s['next_cue'],wave_time(s['wave_index'])]
                if s['broken_until']:times.append(s['broken_until'])
                times.extend(v['due']for v in s['marks']);times.extend(v['due']for v in s['flights'])
                times.extend(v['next_tick']for v in s['flowers']);times.extend(v['until']for v in s['flowers']);times.extend(v['until']for v in s['fans'])
                end=min(t for t in times if t>left)
                point=lambda t:[a[i]+(b[i]-a[i])*(t-sample_a[0])/(right-sample_a[0])for i in range(3)]+[a[3]]
                p0,p1=point(left),point(end);yield from self._fly(left,end,p0,p1)
                if end==right:p1[3]=b[3]
                if not s['closed']:s['elapsed']=end;s['position']=list(p1);yield from self._boundary(end,p1)
                if s['closed']:break
                left=end
            if s['closed']:break
        if not s['closed']:s['sample_sequence']=sample_sequence
        self.complete=True;self.running=False
        return s


class Azhu:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.mid=str(runtime.context['map_id']);self.source=resources();self.spec=self.source['encounters'][self.mid]
        if(self.boss['row']['boss_id'],self.boss['row']['template_id'])!=(1,self.spec['template_id']):raise ValueError('阿筑必须绑定本图第一首领原NPC')
        self.bound_scope=self.scope();self.query_token=uuid.uuid4().hex;self.target_transition=None;self.finished_serial=-1
        self._initializing=None;self._ready=False;self._window=None;self._previous=None;self._boundary=None;self._disposed=False
        self._history_transitions={}

    @property
    def ready(self):return self._ready

    def begin_initialize(self,*,draft=None,after_store=None):
        if self._initializing is not None or self.ready:raise ValueError('阿筑初始化不能重复')
        r=self.r;history=r.terrain.player_history
        if history is None:history=r.terrain.enable_player_history(r.c.npcs.scene,r.mall.actor,r.context['map_id'])
        if history.cursor is not None or history.pending is not None:raise ValueError('阿筑初始化须新场位置历史，不能跳过已有游标')
        from npc_terrain import HEIGHT_QUERY_SECONDS
        deadline=r.terrain.clock()+HEIGHT_QUERY_SECONDS
        request=r.terrain.request(r.c.npcs.scene,r.mall.actor,r.context['map_id'],self.layout_points(),self.boss['wire'][2])
        if request is None:raise ValueError('阿筑原地面桥尚无发送方')
        self._initializing=dict(before=r.store.state,draft=copy.deepcopy(r.store.state if draft is None else draft),
            after_store=after_store,request=request,deadline=deadline,rows=None,anchor=None)
        return []

    def initializing_request(self,callback,*args):
        init=self._initializing;r=self.r
        if init is None or init['anchor'] is not None:
            raise ValueError('阿筑初始化提交期间不能重入请求')
        before=init['before']
        if r.store.state is not before or self.scope()!=self.bound_scope or r.boss is not self.boss:
            raise ValueError('阿筑初始化原Store/场景已变化')
        try:
            return callback(*args)
        finally:
            if self._initializing is init and r.store.state is not before:
                if (r.document_mechanics is not self or self.scope()!=self.bound_scope or r.boss is not self.boss
                        or r.context!=before.travel['instance']):
                    raise ValueError('阿筑初始化请求改变了原遭遇')
                # 请求前到期也可能已提交，后续请求异常仍须保留这次成功更新。
                draft=copy.deepcopy(r.store.state)
                draft.travel['instance']=copy.deepcopy(init['draft'].travel['instance'])
                init.update(before=r.store.state,draft=draft)

    def poll_initialize(self):
        if self.ready:return []
        init=self._initializing;r=self.r
        if init is None:raise ValueError('阿筑初始化尚未开始')
        if r.store.state is not init['before']or self.scope()!=self.bound_scope or r.boss is not self.boss:
            raise ValueError('阿筑初始化原Store/场景已变化')
        if init['rows']is None:
            result=r.terrain.take(init['request'])
            if result is None and r.terrain.clock()<init['deadline']:return []
            if result is None or result.get('timeout'):
                r.terrain.cancel_height(init['request'])
                raise ValueError('阿筑初始17点地面查询超时')
            init['rows']=self.accept_ground(result['points'])
        history=r.terrain.player_history
        if init['anchor']is None:
            from npc_position_history import HistoryPaused
            try:init['anchor']=history.prepare_anchor()
            except HistoryPaused as exc:
                if exc.reason=='no-sample':return []
                raise
            context=init['draft'].travel['instance'];saved=context.get('mechanics')
            if saved is None:
                context['mechanics']=initial(init['rows'],init['anchor'].after.physical,generation=self.query_token)
            else:
                if saved['kind']!='langke_azhu'or saved['state']['closed']:raise ValueError('阿筑重登须原存活遭遇槽')
                if saved['state']['ground']!=init['rows']:raise ValueError('阿筑重登原地面与当前查询不一致')
                saved['state']['position']=list(init['anchor'].after.physical);saved['state']['paused']=False
        try:history.commit(init['anchor'],lambda:r._commit(init['draft']))
        except OSError:
            if r.store.state is not init['before']:raise
            # 首场尚未发布，写盘失败撤回未提交的首锚；重试继续使用原地面回复。
            with history.lifecycle,history.lock:
                if history.pending is not init['anchor'] or history.cursor is not None:
                    raise ValueError('阿筑初始化失败时原位置首锚已变化')
                history.pending=None
            init['anchor']=None
            raise
        self._ready=True;self._initializing=None
        packets=[] if init['after_store']is None else list(init['after_store']())
        from native_azhu_shared_admission import publish,broadcast
        publish(r)
        packets=broadcast(r,packets)
        from native_azhu_party_history import bind_owner
        bind_owner(r)
        self._capture_window()
        return packets

    def _capture_window(self,*,relay=None):
        from native_entry_runtime import _snapshot
        from native_dungeon_azhu_window import Window
        entry=self.r.c.active[0].entry_skills
        context=_snapshot(self.r,dict(spell=0,flow=0,target=0,observe_only=True))
        self._window=Window(self,entry,context,previous=self._previous,relay=relay)
        return self._window

    def drain_to(self,boundary):
        from native_dungeon_azhu_window import DrainResult
        from npc_position_history import HistoryPaused
        boundary.validate(self)
        if not self.ready:return DrainResult(False,tuple(self.poll_initialize()))
        if self._boundary is not None and boundary is not self._boundary:raise ValueError('阿筑待执行边界不能被后续动作替换')
        self._boundary=boundary;window=self._window or self._capture_window()
        if(boundary.received_ns==window.read.cursor.received_ns==round(window.read.since*1_000_000_000)
           and window.read.batch is None and not window.transcript):
            window.read.validate();self._previous=window;self._window=None;self._boundary=None
            return DrainResult(True,(),window,window.read.cursor)
        if window.read.batch is None:
            try:
                until=boundary.received_ns
                if window.party_hub is not None:
                    until=window.party_hub.limit(window,until)
                    if until<=window.read.cursor.received_ns:return DrainResult(False,window=window)
                batch=window.read.history.prepare_until(until)
                window.bind_history(batch)
            except HistoryPaused as exc:
                if exc.reason in('await-next-sample','await-right-endpoint','azhu-party-await-owner','azhu-party-await-sample'):return DrainResult(False,window=window)
                raise
        if not window.resume():return DrainResult(False,window=window)
        result=window.commit();self._previous=window;self._window=None
        if not self.closed and result.cursor.received_ns<boundary.received_ns:
            self._capture_window()
            return DrainResult(False,result.packets,window,result.cursor)
        self._boundary=None
        return result

    def continue_after_action(self,relay):
        if self._window is not None or self._boundary is not None:raise ValueError('阿筑动作接力不能越过未提交窗口')
        if self.closed:
            relay.validate(self._previous.read,self.r,self.r.c.active[0].entry_skills,relay.snapshot.context)
            return None
        return self._capture_window(relay=relay)

    def cleanup(self,reason='exit'):
        if self._disposed:return []
        actions=self.r.c._azhu_actions
        packets=actions.close()if actions is not None and actions.mechanic is self else []
        batch=(self._window.read.batch if self._window is not None else
               self._initializing['anchor']if self._initializing is not None else None)
        history=self._window.read.history if self._window is not None else self.r.terrain.player_history
        if self._window is not None:self._window.cancel()
        init=self._initializing
        if init is not None:
            with self.r.terrain.lock:
                self.r.terrain.waiting.pop(init['request'],None);self.r.terrain.results.pop(init['request'],None)
        if history is not None and batch is not None:
            with history.lifecycle,history.lock:
                if history.pending is batch:history.pending=None
        self._window=None;self._previous=None;self._initializing=None;self._boundary=None;self._ready=False;self._disposed=True
        return packets

    @property
    def state(self):return self.r.store.state.travel['instance']['mechanics']['state']
    @property
    def token(self):return self.state['generation']
    @property
    def epoch(self):return self.state['epoch']
    @property
    def serial(self):return self.state['serial']
    @property
    def closed(self):return self.state['closed']
    @property
    def round(self):return self.state['cycle']
    @property
    def phase(self):return 1

    def scope(self):return self.r.mall.actor,self.r.context['map_id'],self.r.scene,self.r.c.npcs.scene,self.r.instance
    def active(self):return(self.ready and not self.closed and not self.state['paused']and self.scope()==self.bound_scope and self.r.document_mechanics is self
        and self.r.boss is self.boss and self.r.active()and self.r.store.state.powers[0][0]>0 and self.r.context['hp'][str(self.boss['actor'])][0]>0)

    def check_time(self,at=None):
        boundary=getattr(self.r,'azhu_time_boundary',None)
        if boundary is None:raise ValueError('阿筑真实职业时间边界尚未绑定，禁止以当前防御回填历史')
        return boundary.validate_current(self,self.state['elapsed']if at is None else at)

    def project(self,npc,*,combat=None):
        if npc.kind!='npc'or npc.actor_id!=self.boss['actor']:return npc
        state=self.state if combat is None else combat.state
        return replace(npc,hp_floor=0,dingli_locked=False,dingli=state['dp'],enemy=not state['closed'],visible=True)

    def layout_points(self):
        g=self.source['proposal']['geometry'][self.mid];p=[dict(name='center',x=g['center']['x'],y=g['center']['y'],layer=0)]
        p.extend(dict(name='lantern:'+str(i),x=v['x'],y=v['y'],layer=0)for i,v in enumerate(g['lanterns']))
        p.extend(dict(name='path:'+str(i),x=v['x'],y=v['y'],layer=0)for i,v in enumerate(g['third_dance_path_candidates']))
        return [dict(row,key=self.query_token+':'+row['name'])for row in p]

    def accept_ground(self,rows):
        p=self.layout_points();values=checked_ground(p,rows);g=self.source['proposal']['geometry'][self.mid]
        return dict(center=values[p[0]['key']],lanterns=[values[row['key']]for row in p[1:5]],
            paths=[dict(flock=raw['attributes']['FlockID'],point=values[row['key']])for raw,row in zip(g['third_dance_path_candidates'],p[5:])])

    def public(self):
        s=self.state;now=s['elapsed']
        return dict(generation=s['generation'],epoch=s['epoch'],serial=s['serial'],elapsed=now,closed=s['closed'],paused=s['paused'],reason=s['reason'],
            dance_cycle=s['cycle'],next_dance=wave_time((s['wave_index']//18)*18),
            cue=self.source['proposal']['dance_cycle']['public_cue']if now>=60000 and(now-60000)%100000<5000 else None,
            lanterns=[dict(position=list(p),radius=160)for p in s['ground']['lanterns']],
            fans=[dict(id=v['id'],kind=v['kind'],position=fan_position(v,now),velocity=list(v['velocity']),radius=v['radius'],until=v['until'])for v in s['fans']],
            marks=[dict(v,position=list(s['position']),radius=250)for v in s['marks']],
            flowers=[dict(v,radius=250)for v in s['flowers']],gold=copy.deepcopy(s['gold']),tokens=copy.deepcopy(s['tokens']),
            stacks=s['stacks'],stacks_until=s['stacks_until'])

    def poll(self):
        if self._disposed:return []
        if not self.ready:return self.poll_initialize()
        # 原请求/自主动作边界由Coordinator统一drain；此处不能另取当前clock补历史。
        return []
