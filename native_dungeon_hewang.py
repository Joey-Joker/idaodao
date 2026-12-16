"""鹤王六龙头、传球、箭雨与黑墙；原实体和离线几何分别留证。"""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_buff_protocol import build_buff_add
from native_dungeon_packets import build_npc_move,build_npc_stop,build_npc_walk_speed
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe

MAPS=frozenset((16001,16002))
MODES=('顺向相邻龙头','逆向相邻龙头','持续朝向首领','朝外导出')


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/hewang.json').read_bytes())
    if data['schema']!='offline-document-hewang-v1':raise ValueError('鹤王机制数据版本不符')
    return data


def point_segment(p,a,b):
    delta=(b[0]-a[0],b[1]-a[1]);square=sum(v*v for v in delta)
    t=max(0,min(1,sum((p[i]-a[i])*delta[i]for i in(0,1))/square))if square else 0
    return math.hypot(*(p[i]-a[i]-t*delta[i]for i in(0,1)))


def segment_distance(a,b,c,d):
    ab=(b[0]-a[0],b[1]-a[1]);cd=(d[0]-c[0],d[1]-c[1]);ac=(c[0]-a[0],c[1]-a[1])
    cross=ab[0]*cd[1]-ab[1]*cd[0]
    if cross:
        t=(ac[0]*cd[1]-ac[1]*cd[0])/cross;u=(ac[0]*ab[1]-ac[1]*ab[0])/cross
        if 0<=t<=1 and 0<=u<=1:return 0.
    return min(point_segment(a,c,d),point_segment(b,c,d),point_segment(c,a,b),point_segment(d,a,b))


def sweep_entry(a,b,c,d,radius,height):
    """沿球路首次进入水平胶囊且高度差不超过300cm的比例。"""
    velocity=tuple(b[i]-a[i]for i in range(3));low=0.;high=1.
    if velocity[2]:
        limits=sorted(((height-300-a[2])/velocity[2],(height+300-a[2])/velocity[2]))
        low=max(low,limits[0]);high=min(high,limits[1])
    elif abs(a[2]-height)>300:return None
    if low>high:return None
    windows=[];square=velocity[0]**2+velocity[1]**2
    for center in(c,d):
        delta=(a[0]-center[0],a[1]-center[1]);offset=sum(v*v for v in delta)-radius**2
        if not square:
            if offset<=0:windows.append((low,high))
            continue
        dot=sum(delta[i]*velocity[i]for i in(0,1));discriminant=dot*dot-square*offset
        if discriminant>=0:
            root=math.sqrt(discriminant);windows.append(((-dot-root)/square,(-dot+root)/square))
    length=math.dist(c[:2],d[:2])
    if length:
        axis=((d[0]-c[0])/length,(d[1]-c[1])/length);normal=(-axis[1],axis[0]);start=low;end=high
        for vector,bounds in((axis,(0,length)),(normal,(-radius,radius))):
            origin=sum((a[i]-c[i])*vector[i]for i in(0,1));speed=sum(velocity[i]*vector[i]for i in(0,1))
            if speed:
                limits=sorted(((bounds[0]-origin)/speed,(bounds[1]-origin)/speed));start=max(start,limits[0]);end=min(end,limits[1])
            elif not bounds[0]<=origin<=bounds[1]:end=-1;break
        windows.append((start,end))
    entries=[max(low,start)for start,end in windows if max(low,start)<=min(high,end)]
    return min(entries)if entries else None


@dataclass(frozen=True)
class HewangHit(HazardHit):
    kind:str='ball'
    terminal:str|None=None

    @property
    def receipt(self):return f'hewang:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('鹤王来袭来源已变化')
        if self.kind in('rain','rage')and m._cast_locked():raise ValueError('鹤王已受控')
        if not m.hit_inside(self.kind,self.position):raise ValueError('鹤王事件时点或范围已变化')
        if self.kind in('ball','wall')and self.actors!=(m.ball['actor'],):raise ValueError('鹤王球体已变化')
        if self.kind=='ball':
            collision=m._collision()
            if self.terminal!=(collision[1]if collision else None):raise ValueError('鹤王球路终止接触已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        q=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['鹤王文档机制；未公开伤害、运动和碰撞尺寸采用已列明离线规则。']
        return q

    def committed(self):
        m=self.controller;now=m.r.clock()
        if self.receipt not in m.r.context['casts']:raise ValueError('鹤王事件尚未提交')
        m.serial+=1;m.round+=1
        if self.kind=='ball':
            m.ball['next_hit']=now+1;m.ball['checked']=m._point();m.ball['checked_at']=now;m.ball['terminal']=self.terminal
            if m.ball['kind']=='thunder':
                m.electric=min(2,m.electric+1)
                if m.electric==2 and m.thunder_due is None:m.thunder_due=now+2
        elif self.kind=='wall':
            m.ball=None;m.pending=None;m.next_ball=now+12;m.wall_hits+=1
        elif self.kind=='thunder':m.electric=0;m.thunder_due=None;m.thunder_count+=1
        else:m._finished(self.kind)


class Hewang:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.started=None;self.phase=0
        self.pillars=[];self.walls=[];self.ball=None;self.ball_round=0;self.next_ball=0;self.pending=None;self.retry=0
        self.mode='idle';self.due=0;self.origin=None;self.direction=0.;self.last_rain=0;self.rain_count=0;self.warning=None
        self.stacks=0;self.rage_armed=True;self.rage_count=0;self.electric=0;self.thunder_due=None;self.thunder_count=0
        self.relay_count=0;self.safe_exits=0;self.wall_hits=0;self.commands=[]

    def active(self):return self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def _cancel_warning(self):
        if self.warning is None:return []
        skill,flow,direction=self.warning
        packet=build_cast_visual_probe(skill,self.boss['actor'],flow,routine=0x200,caster_direction=direction)
        self.warning=None;return [packet]

    def cleanup(self):
        packets=self._cancel_warning()+[build_npc_leave(n['actor'])for n in self.pillars+self.walls+([self.ball]if self.ball else[])]
        self.pillars=[];self.walls=[];self.ball=None;self.pending=None;self.mode='idle';self.thunder_due=None
        return packets

    def _controlled(self,actor):
        entry=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(entry and entry.controlled(actor,include_npc_suppression=False))

    def _cast_locked(self):
        return self._controlled(self.boss['actor'])or self.r.clock()<npc_shangshan_cast_until(self.boss)

    def _event(self,tag):
        r=self.r;draft=copy.deepcopy(r.store.state);receipt=f'hewang:{self.token}:event:{self.round}:{tag}'
        if receipt in r.context['casts']:raise ValueError('鹤王机关事件已结算')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft);self.round+=1

    def project(self,combatant):
        if not self.active()or combatant.actor_id!=self.boss['actor']or'hewang-document'in combatant.adapter_notes:return combatant
        from dataclasses import replace
        floor=combatant.max_hp*45//100 if not self.pillars else 1 if not self.walls else 0
        return replace(combatant,hp_floor=min(combatant.hp,floor),adapter_notes=(*combatant.adapter_notes,'hewang-document'))

    def cooldown(self):return 90 if not self.stacks else 70 if self.stacks<=2 else 50
    def rage(self):return min(100,50*sum(n['mode']==2 for n in self.pillars))

    def state(self):
        if not self.active()or self.started is None:return None
        now=self.r.clock();sample=self.r._sample();p=sample[0]if sample else None
        text=f'蟠龙之力{self.stacks}层，箭雨间隔{self.cooldown()}秒；怒气{self.rage()}%；感电{self.electric}层。'
        if self.mode!='idle':text+=(' 箭雨：判定时腾空，余'if self.mode=='rain'else' 半场怒技：绕到首领锁定方向背面，余')+f'{max(0,self.due-now):.1f}秒。'
        if self.thunder_due is not None:text+=f' 感电落雷余{max(0,self.thunder_due-now):.1f}秒，请离开队友位置。'
        if self.phase:text+=' 北侧三面黑墙可步行穿过，球撞墙将全屏爆炸。'
        if self.ball:text+=(' 火球'if self.ball['kind']=='fire'else' 雷球')+f'正在传递，余{max(0,self.ball["expires"]-now):.1f}秒。'
        operations=[]
        for i,n in enumerate(self.pillars):
            text+=f' {i+1}号：{MODES[n["mode"]]}。'
            enabled=p is not None and p[3]==n['physical'][3]and math.dist(p[:3],n['physical'][:3])<=600 and now>=n['ready']and not self._controlled(self.r.mall.actor)
            operations.append(dict(id=f'turn:{i}',label=f'转动{i+1}号龙头',enabled=enabled))
        return dict(token=self.token,round=self.round,title='鹤王 · 六龙头与箭雨',text=text,operations=operations)

    def interact(self,operation,token,round_id,command_id):
        if not self.active()or token!=self.token or round_id!=self.round or command_id in self.commands:raise ValueError('鹤王机关指令已过期')
        choices={f'turn:{i}':i for i in range(len(self.pillars))}
        if operation not in choices:raise ValueError('未知龙头')
        n=self.pillars[choices[operation]];sample=self.r._sample();now=self.r.clock()
        if sample is None or sample[0][3]!=n['physical'][3]or math.dist(sample[0][:3],n['physical'][:3])>600:raise ValueError('需走到龙头6米内')
        if now<n['ready']or self._controlled(self.r.mall.actor):raise ValueError('龙头转动尚未就绪')
        mode=(n['mode']+1)%4;target,_=self._destination(choices[operation],mode);angle=math.atan2(target[1]-n['physical'][1],target[0]-n['physical'][0])
        packet=build_npc_stop(n['actor'],n['wire'],angle);self._event('turn:'+command_id)
        n['mode']=mode;n['ready']=now+1;n['direction']=angle;self.commands=(self.commands+[command_id])[-256:]
        if self.rage()<100:self.rage_armed=True
        return [packet,*self.r._notice(f'{choices[operation]+1}号龙头转为{MODES[mode]}。')]

    def _destination(self,index,mode):
        n=self.pillars[index];p=n['physical']
        if mode<2:
            target=(index+(1 if mode==0 else-1))%6
            return self.pillars[target]['physical'],('head',target)
        if mode==2:return self._boss_point(),('boss',None)
        center=tuple(sum(v['physical'][i]for v in self.pillars)/6 for i in(0,1));angle=math.atan2(p[1]-center[1],p[0]-center[0])
        return (p[0]+2500*math.cos(angle),p[1]+2500*math.sin(angle),p[2],p[3]),('out',None)

    def _boss_point(self):
        step=self.boss.get('step')
        if step is None:return self.boss['physical']
        fraction=max(0,min(1,(self.r.clock()-step['begin'])/(step['end_at']-step['begin'])))
        return tuple(step['start'][i]+fraction*(step['end'][i]-step['start'][i])for i in range(3))+(step['start'][3],)

    def _node(self,spec,wire,physical,key,name):
        a=spec['attributes'];actor=(2<<48)|int.from_bytes(hashlib.sha256((self.token+':'+key).encode()).digest()[:6],'big')
        node=dict(actor=actor,wire=wire,physical=physical)
        packets=[build_npc_spawn(NpcSpawn(actor,int(a['dwNpcID']),*wire[:3],layer=wire[3],name=name,level=int(a['nLevel']),
            hp=(int(a['nMAX_HP']),int(a['nMAX_HP'])),camp=int(a['dwGang']),nature=int(a['dwAttitude'])))]
        for i,buff in enumerate(spec['buffs'],1):
            packets.append(build_buff_add(actor,buff['id'],actor,i,buff['ms'],layers=buff['layers'],run_forever=buff['ms']==0))
        return node,packets

    def _request(self,kind):
        if self.pending or self.r.clock()<self.retry:return
        r=self.r;layer=self.boss['physical'][3]
        specs=self.spec['pillars']if kind=='pillars'else self.spec['walls']['points'][:3]
        points=[]
        for i,spec in enumerate(specs):
            p=spec['point']if kind=='pillars'else spec
            points.append(dict(key=f'hewang:{self.token}:{kind}:{i}',x=p['x'],y=p['y'],layer=layer))
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,ticket=ticket,points=points,deadline=r.clock()+2,answer=None)
        else:self.retry=r.clock()+1

    def _ground_poll(self):
        r=self.r;q=self.pending
        if q is None:return []
        now=r.clock()
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')}
        valid=answer is not None and now<=q['deadline']and answer.get('scene',r.scene)==r.scene
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('wire_z','physical_z')):valid=False;break
        if q['kind']=='move':
            n=self.ball
            valid=valid and n is not None and n['actor']==q['actor']and n['step']is None and n['terminal']is None and n['physical']==q['origin']and now<n['expires']
            if valid and n['destination']is None:
                valid=self.pillars[n['head']]['mode']==q['head_mode']and(q['destination'][1][0]!='boss'or self._boss_point()==q['destination'][0])
            height=q['origin'][2]
            if valid:
                for p in q['points']:
                    v=rows[p['key']]
                    if abs(v['physical_z']-height)>80:valid=False;break
                    height=v['physical_z']
        if not valid:self.pending=None;self.retry=now+1;return []
        if q['kind']=='move':
            p=q['points'][-1];v=rows[p['key']];end=(p['x'],p['y'],v['physical_z'],p['layer']);wire=(p['x'],p['y'],round(v['wire_z']),p['layer'])
            length=math.dist(n['physical'][:2],end[:2]);angle=math.atan2(end[1]-n['physical'][1],end[0]-n['physical'][0])
            packets=[build_npc_move(n['actor'],n['wire'],wire,angle,speed=700)]if length>=1 and wire!=n['wire']else[]
            self._event('ball-move');n['destination']=q['destination'];n['step']=dict(begin=now,end_at=now+max(length/700,.001),start=n['physical'],end=end,wire_start=n['wire'],wire_end=wire)
        else:
            nodes=[];packets=[]
            for i,p in enumerate(q['points']):
                v=rows[p['key']];spec=self.spec['pillars'][i]if q['kind']=='pillars'else self.spec['walls']['outer']
                physical=(p['x'],p['y'],v['physical_z'],p['layer']);wire=(p['x'],p['y'],round(v['wire_z']),p['layer'])
                node,birth=self._node(spec,wire,physical,q['kind']+str(i),f'{i+1}号龙头'if q['kind']=='pillars'else f'黑墙{i+1}（离线范围）')
                packets.extend(birth)
                if q['kind']=='pillars':node.update(mode=0,ready=now)
                else:
                    pairs=((5,0),(0,1),(1,2));a,b=(self.pillars[j]['physical']for j in pairs[i]);angle=math.atan2(b[1]-a[1],b[0]-a[0])
                    node['ends']=tuple((physical[0]+sign*600*math.cos(angle),physical[1]+sign*600*math.sin(angle))for sign in(-1,1))
                nodes.append(node)
            if q['kind']=='pillars':
                for i,node in enumerate(nodes):
                    target=nodes[(i+1)%6]['physical'];angle=math.atan2(target[1]-node['physical'][1],target[0]-node['physical'][0])
                    packets.append(build_npc_stop(node['actor'],node['wire'],angle));node['direction']=angle
            self._event('spawn:'+q['kind'])
            if q['kind']=='pillars':self.pillars=nodes;self.next_ball=now+12
            else:self.walls=nodes
        self.pending=None;return packets

    def _spawn_ball(self):
        index=self.ball_round%6;head=self.pillars[index];kind='fire'if self.ball_round%2==0 else'thunder';now=self.r.clock()
        node,packets=self._node(self.spec['projectiles'][kind],head['wire'],head['physical'],f'ball:{self.ball_round}','火龙珠'if kind=='fire'else'雷龙珠')
        packets.append(build_npc_walk_speed(node['actor'],700));self._event('spawn:ball')
        node.update(kind=kind,head=index,step=None,destination=None,expires=now+24,next_hit=now,checked=head['physical'],checked_at=now,terminal=None)
        self.ball=node;self.ball_round+=1;return packets

    def _point(self,at=None):
        n=self.ball;step=n['step']
        if step is None:return n['physical']
        now=self.r.clock()if at is None else at
        fraction=max(0,min(1,(min(now,n['expires'])-step['begin'])/(step['end_at']-step['begin'])))
        return tuple(step['start'][i]+fraction*(step['end'][i]-step['start'][i])for i in range(3))+(step['start'][3],)

    def _request_move(self):
        if self.pending or self.r.clock()<self.retry:return
        r=self.r;n=self.ball;origin=n['physical'];head_mode=self.pillars[n['head']]['mode']
        destination=n['destination']or self._destination(n['head'],head_mode);target=destination[0]
        distance=math.dist(origin[:2],target[:2]);scale=min(1,350/distance)if distance else 0
        end=tuple(origin[i]+(target[i]-origin[i])*scale for i in range(2));points=[]
        for i in range(4):points.append(dict(key=f'hewang:{self.token}:move:{self.round}:{i}',x=round(origin[0]+(end[0]-origin[0])*i/3),y=round(origin[1]+(end[1]-origin[1])*i/3),layer=origin[3]))
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,n['wire'][2])
        if ticket:self.pending=dict(kind='move',ticket=ticket,points=points,deadline=r.clock()+2,answer=None,actor=n['actor'],origin=origin,destination=destination,head_mode=head_mode)
        else:self.retry=r.clock()+1

    def _wall_hit(self):
        collision=self._collision()
        return collision is not None and collision[1]=='wall'

    def _collision(self):
        if self.ball is None or self.r.clock()>=self.ball['expires']:return None
        if self.ball['terminal']is not None:return 0.,self.ball['terminal']
        a=self.ball['checked'];b=self._point();candidates=[]
        for n in self.walls:
            if a[3]!=n['physical'][3]:continue
            entry=sweep_entry(a,b,*n['ends'],100,n['physical'][2])
            if entry is not None:candidates.append((entry,0,'wall'))
        boss=self._boss_point()
        if a[3]==boss[3]:
            entry=sweep_entry(a,b,boss,boss,400,boss[2])
            if entry is not None:candidates.append((entry,1,'boss'))
        if not candidates:return None
        first=min(candidates);return first[0],first[2]

    def _retire(self,reason):
        actor=self.ball['actor'];packet=build_npc_leave(actor);self._event('ball-end:'+reason)
        if reason=='out':self.safe_exits+=1
        if reason=='boss':self.stacks+=1
        self.ball=None
        if self.pending and self.pending['kind']=='move':self.pending=None
        self.next_ball=self.r.clock()+12;return [packet]

    def _ball_poll(self,p):
        if self.ball is None:return []
        n=self.ball;now=self.r.clock();packets=[]
        if now>=n['expires']:return self._retire('expired')
        collision=self._collision()
        if n['terminal']is not None:return self._hit('wall',p)if n['terminal']=='wall'else self._retire('boss')
        if self.hit_inside('ball',p):
            return self._hit('ball',p)
        if collision:return [*packets,*(self._hit('wall',p)if collision[1]=='wall'else self._retire('boss'))]
        step=n['step']
        if step is not None and now>=step['end_at']:
            end=step['end'];destination=n['destination'];arrived=math.dist(end[:2],destination[0][:2])<=2
            self._event('ball-arrive');n['checked']=end;n['checked_at']=now;n['physical']=end;n['wire']=step['wire_end'];n['step']=None
            if arrived:
                kind,index=destination[1]
                if kind=='head':n['head']=index;n['destination']=None;self.relay_count+=1
                else:return [*packets,*self._retire('out'if kind=='out'else'miss')]
        else:n['checked']=self._point();n['checked_at']=now
        if n['step']is None:self._request_move()
        return packets

    def _air(self):
        r=self.r;sample=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if sample is None:return None
        from native_air_fact import project
        return project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),sample).get('original_native_is_air')

    def hit_inside(self,kind,p):
        now=self.r.clock()
        if kind=='wall':return self._wall_hit()
        if kind=='ball':
            n=self.ball
            if n is None or now<n['next_hit']or now>=n['expires']or n['terminal']is not None:return False
            q=self._point()
            if p[3]!=q[3]:return False
            start=self._point(n['next_hit'])if n['next_hit']>n['checked_at']else n['checked']
            entry=sweep_entry(start,q,p,p,180,p[2]);collision=self._collision();length=math.dist(n['checked'][:3],q[:3])
            offset=math.dist(n['checked'][:3],start[:3])/length if length else 0
            return entry is not None and(collision is None or offset+(1-offset)*entry<=collision[0])
        if kind=='thunder':return self.thunder_due is not None and now>=self.thunder_due
        if self.mode!=kind or now<self.due:return False
        if kind=='rain':return self._air()is not True
        delta=(p[0]-self.origin[0],p[1]-self.origin[1]);return p[3]==self.origin[3]and abs(p[2]-self.origin[2])<=300 and math.hypot(*delta)<=4500 and delta[0]*math.cos(self.direction)+delta[1]*math.sin(self.direction)>=0

    def _hit(self,kind,p):
        r=self.r;percent=15 if kind=='ball'and self.ball['kind']=='fire'else 10 if kind=='ball'else 50 if kind=='thunder'else 80 if kind=='rain'else 120
        actor=self.ball['actor']if kind in('ball','wall')else self.boss['actor'];leave=build_npc_leave(actor)if kind=='wall'else None
        visual=build_cast_visual_probe(self.spec['skills'][kind],actor,(r.flow+1)&65535,routine=0x21)if kind=='thunder'else None
        collision=self._collision()if kind=='ball'else None
        before=self.serial;packets=r._attack(p,environment=HewangHit(self,self.serial,(actor,),tuple(p),min(2**31-1,r.store.state.powers[0][1]*percent//100),skill_id=self.spec['skills'][kind],kind=kind,terminal=collision[1]if collision else None))
        if self.serial!=before:
            if leave:packets.append(leave)
            if visual:packets.append(visual)
        return packets

    def _hold(self):
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();step=b['step']
        if step:
            fraction=max(0,min(1,(r.clock()-step['begin'])/(step['end_at']-step['begin'])))
            b['physical']=tuple(step['start'][i]+fraction*(step['end'][i]-step['start'][i])for i in range(3))+(step['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+fraction*(step['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None
        return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians'])]

    def _open(self,kind,p):
        if self._cast_locked():return []
        origin=self._boss_point()
        direction=math.atan2(p[1]-origin[1],p[0]-origin[0])
        flow=(self.r.flow+1)&65535
        visual=build_cast_visual_probe(self.spec['skills'][kind],self.boss['actor'],flow,routine=0x21,caster_direction=direction)
        self._event('open:'+kind);self.mode=kind;self.due=self.r.clock()+(3 if kind=='rain'else 3.6)
        self.r.flow=flow;self.warning=(self.spec['skills'][kind],flow,direction)
        self.origin=origin;self.direction=direction
        if kind=='rage':self.rage_armed=False
        return [*self._hold(),visual,*self.r._notice('箭雨天罚：判定时保持腾空！'if kind=='rain'else'两龙头朝向首领，怒技已锁定前方半场！')]

    def _finished(self,kind):
        self.warning=None;self.mode='idle'
        if kind=='rain':self.last_rain=self.r.clock();self.rain_count+=1
        else:self.rage_count+=1

    def _impact(self,kind,p):
        if self._cast_locked():raise ValueError('鹤王已受控，本招不能完成')
        if self.mode!=kind or self.r.clock()<self.due:raise ValueError('鹤王尚未到判定时间')
        if self.hit_inside(kind,p):return self._hit(kind,p)
        self._event('avoid:'+kind);self.serial+=1;self._finished(kind)
        return self.r._notice('当前原生腾空已避开箭雨。'if kind=='rain'else'已离开怒技锁定的半场。')

    def poll(self):
        packets=self._poll()
        if not self.active():return packets
        boss=self._boss_point()
        for n in self.pillars:
            if n['mode']!=2:continue
            angle=math.atan2(boss[1]-n['physical'][1],boss[0]-n['physical'][0])
            if abs(math.remainder(angle-n['direction'],2*math.pi))>=.02:
                packets.append(build_npc_stop(n['actor'],n['wire'],angle));n['direction']=angle
        return packets

    def _poll(self):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;sample=r._sample()
        if sample is None:return []
        p=sample[0];now=r.clock();packets=[]
        if self.started is None:self.started=now;self.last_rain=now
        if self.mode!='idle'and self._cast_locked():
            kind=self.mode
            self._event('controlled:'+kind);self.mode='idle'
            if kind=='rage':self.rage_armed=True
            return self._cancel_warning()
        if self.pending:
            packets.extend(self._ground_poll())
            if packets:return packets
        if not self.pillars:self._request('pillars');return packets
        if not self.phase and self.boss['hp'][0]*100<=self.boss['hp'][1]*45:self._event('phase:1');self.phase=1
        if self.phase and not self.walls and not self.pending:self._request('walls')
        packets.extend(self._ball_poll(p))
        if packets:return packets
        if not self.active():return packets
        if self.thunder_due is not None and now>=self.thunder_due:return self._hit('thunder',p)
        if not self.active():return packets
        if self.rage()<100:self.rage_armed=True
        if self._controlled(self.boss['actor']):return packets
        if self.mode!='idle':
            if now>=self.due:packets.extend(self._impact(self.mode,p))
            return packets
        if now>=npc_shangshan_cast_until(self.boss):
            if self.rage()==100 and self.rage_armed:return [*packets,*self._open('rage',p)]
            if now>=self.last_rain+self.cooldown():return [*packets,*self._open('rain',p)]
        if self.ball is None and now>=self.next_ball and not self.pending:packets.extend(self._spawn_ball())
        return packets


def attack_options(mid,bid,options):
    if mid not in MAPS or bid!=4:return options
    return [o for o in options if o['skill_id']in resources()['encounters'][str(mid)]['rotation']]
