"""巨魔人偶文档炮台、冰甲和虚弱循环；原件与离线补值另存。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_buff_protocol import build_buff_add
from native_dungeon_packets import build_npc_move,build_npc_stop
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe

MAPS=frozenset((16001,16002))
COLORS={'fire':'火','ice':'冰'}


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/jumorenou.json').read_bytes())
    if data['schema']!='offline-document-jumorenou-v1':raise ValueError('巨魔人偶机制数据版本不符')
    return data


@dataclass(frozen=True)
class JumorenouHit(HazardHit):
    kind:str='rain'

    @property
    def receipt(self):return f'jumorenou:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('巨魔来袭来源已变化')
        if self.actors!=(m.boss['actor'],)or m._cast_locked():raise ValueError('巨魔已受控或来源不符')
        if not m.hit_inside(self.kind,self.position):raise ValueError('巨魔事件时点或范围已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        plan=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        plan['notes']=['巨魔文档机制；炮色、几何、伤害及未公开时序采用明确离线规则。']
        return plan

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('巨魔事件尚未提交')
        m.serial+=1;m.round+=1
        if self.kind=='link':m.linked=True
        else:m._finish(self.kind,False)


class Jumorenou:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.started=None;self.phase=0;self.cycle=0
        self.mode='idle';self.cannons=[];self.zones=[];self.pending=None;self.retry=0;self.spawn_serial=0
        self.cast=None
        self.color='fire';self.color_due=0;self.rage=0;self.shots=set();self.commands=[]
        self.rain_success=False;self.rain_count=0;self.rage_count=0;self.charge_count=0;self.weak_count=0
        self.quiet_until=0;self.weak_until=0;self.next_special=0;self.next_kind='rain'
        self.due=0;self.origin=None;self.target=None;self.direction=0.;self.linked=False;self.released=False

    def active(self):return self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def cleanup(self):
        packets=[build_npc_leave(n['actor'])for n in self.cannons+self.zones]
        packets.extend(self._end_cast(0x200))
        self.cannons=[];self.zones=[];self.pending=None;self.mode='idle';self.weak_until=0;self.quiet_until=0
        return packets

    def _end_cast(self,routine):
        if self.cast is None:return []
        sid,flow,direction=self.cast;self.cast=None
        return [build_cast_visual_probe(sid,self.boss['actor'],flow,routine=routine,caster_direction=direction)]

    def _controlled(self,actor):
        entry=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(entry and entry.controlled(actor,include_npc_suppression=False))

    def _cast_locked(self):
        return self._controlled(self.boss['actor'])or self.r.clock()<npc_shangshan_cast_until(self.boss)

    def _event(self,tag):
        r=self.r;draft=copy.deepcopy(r.store.state);receipt=f'jumorenou:{self.token}:event:{self.round}:{tag}'
        if receipt in r.context['casts']:raise ValueError('巨魔机关事件已结算')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft);self.round+=1

    def _boss_pose(self):
        b=self.boss;s=b['step']
        if s is None:return b['physical'],b['wire']
        f=max(0,min(1,(self.r.clock()-s['begin'])/(s['end_at']-s['begin'])))
        p=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
        w=s.get('wire_start',b['wire']);wire=tuple(round(w[i]+f*(s['wire_end'][i]-w[i]))for i in range(3))+(w[3],)
        return p,wire

    def _hold(self):
        r=self.r;physical,wire=self._boss_pose();packets=r._interrupt_boss_stage(self.boss,r.clock());r._cancel_walk_query()
        self.boss['physical']=physical;self.boss['wire']=wire;self.boss['step']=None
        return [*packets,build_npc_stop(self.boss['actor'],tuple(round(v)for v in wire),self.boss['owned_facing_radians'])]

    def project(self,combatant):
        if not self.active()or combatant.actor_id!=self.boss['actor']or'jumorenou-document'in combatant.adapter_notes:return combatant
        if self.r.clock()<self.weak_until:floor=0
        elif self.phase==2:floor=1
        elif not self.cannons or len(self.shots)<2:floor=combatant.max_hp*70//100
        elif not self.rain_success:floor=combatant.max_hp*40//100
        else:floor=1
        return replace(combatant,hp_floor=min(combatant.hp,floor),adapter_notes=(*combatant.adapter_notes,'jumorenou-document'))

    def state(self):
        if not self.active()or self.started is None:return None
        now=self.r.clock();sample=self.r._sample();p=sample[0]if sample else None
        text=f'首领{COLORS[self.color]}色；怒气{self.rage}/100。冰火炮本轮已操作{len(self.shots)}/2种。'
        if now<self.weak_until:text+=f' 完全停手窗口余{self.weak_until-now:.1f}秒。'
        elif now<self.quiet_until:text+=f' 仅普攻窗口余{self.quiet_until-now:.1f}秒。'
        if self.mode=='rain' and self.zones:
            ice=self.zones[1];text+=f' 冰甲({round(ice["physical"][0])},{round(ice["physical"][1])})，4米内成型后避雨，成型余{max(0,ice["active_at"]-now):.1f}秒；落雨余{max(0,self.due-now):.1f}秒。'
        elif self.mode in('line','charge_ground','charge_move'):text+=' 连线冲撞：挣脱后仍须离开已锁定直线。'
        elif self.mode=='rage':text+=f' 怒技余{max(0,self.due-now):.1f}秒；首领背面月牙安全区，或离开45米。'
        busy=self.mode!='idle'or now<max(self.quiet_until,self.weak_until)or self._controlled(self.r.mall.actor)
        operations=[dict(id=f'fire:{i}',label=f'{i+1}号{COLORS[n["color"]]}炮',enabled=not busy and p is not None and p[3]==n['physical'][3]and math.dist(p[:3],n['physical'][:3])<=600 and now>=n['ready'])for i,n in enumerate(self.cannons)]
        operations.append(dict(id='break',label='挣脱连线',enabled=self.mode=='line'and not self.released and now<self.due))
        return dict(token=self.token,round=self.round,title='巨魔人偶 · 冰火炮与冰甲',text=text,operations=operations)

    def interact(self,operation,token,round_id,command_id):
        if not self.active()or token!=self.token or round_id!=self.round or command_id in self.commands:raise ValueError('巨魔机关指令已过期')
        now=self.r.clock()
        if operation=='break':
            if self.mode!='line'or self.released or now>=self.due:raise ValueError('当前没有可挣脱连线')
            packets=self.r._notice('已挣脱连线，仍须离开原冲撞直线。');self._event('break:'+command_id)
            self.released=True;control=self.r.document_control
            if control.actor==self.boss['actor']and control.label=='巨魔连线':control.stagger_until=0
        else:
            choices={f'fire:{i}':i for i in range(len(self.cannons))}
            if operation not in choices:raise ValueError('未知炮台')
            n=self.cannons[choices[operation]];sample=self.r._sample()
            if sample is None or sample[0][3]!=n['physical'][3]or math.dist(sample[0][:3],n['physical'][:3])>600:raise ValueError('需走到炮台6米内')
            if self.mode!='idle'or now<max(self.quiet_until,self.weak_until)or now<n['ready']or self._controlled(self.r.mall.actor):raise ValueError('当前炮台不可操作')
            change=25 if n['color']==self.color else-25;rage=max(0,min(100,self.rage+change))
            packets=self.r._notice(f'{COLORS[n["color"]]}炮命中，怒气{self.rage}→{rage}。');self._event('fire:'+command_id)
            self.rage=rage;n['ready']=now+3;self.shots.add(n['color'])
        self.commands=(self.commands+[command_id])[-256:];return packets

    def _request(self,kind,points):
        if self.pending or self.r.clock()<self.retry:return
        r=self.r;origin,wire=self._boss_pose();layer=self.target[3]if kind=='rain'else origin[3]
        queries=[dict(key=f'jumorenou:{self.token}:{self.spawn_serial}:{kind}:{i}',x=round(x),y=round(y),layer=layer)for i,(x,y)in enumerate(points)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],queries,wire[2])
        if ticket:self.pending=dict(kind=kind,ticket=ticket,points=queries,deadline=r.clock()+2,answer=None,origin=origin)
        else:self.retry=r.clock()+1

    def _request_cannons(self):self._request('cannons',[(n['point']['x'],n['point']['y'])for n in self.spec['cannons']])

    def _request_rain(self):
        p=self.target;self._request('rain',[(p[0],p[1]),(p[0]-400*math.sin(self.direction),p[1]+400*math.cos(self.direction))])

    def _request_dash(self):
        length=math.dist(self.origin[:2],self.target[:2])
        if self._boss_pose()[0]!=self.origin or length<1:
            packets=self.r._notice('本次冲撞没有有效的锁定直线，已取消。');self._event('dash-path-invalid')
            self.pending=None;self.mode='idle';self.next_kind='rain';self.next_special=self.r.clock()+5;return packets+self._end_cast(0x200)
        p=self.origin;q=self.target;fraction=min(1,3000/length)
        end=tuple(p[i]+fraction*(q[i]-p[i])for i in(0,1));count=max(1,math.ceil(min(length,3000)/150))
        self._request('dash',[(p[0]+(end[0]-p[0])*i/count,p[1]+(end[1]-p[1])*i/count)for i in range(count+1)])
        return []

    def _node(self,spec,wire,physical,index,name):
        a=spec['attributes'];actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{self.spawn_serial}:{index}'.encode()).digest()[:6],'big')
        node=dict(actor=actor,wire=wire,physical=physical)
        packets=[build_npc_spawn(NpcSpawn(actor,int(a['dwNpcID']),*wire[:3],layer=wire[3],name=name,level=int(a['nLevel']),hp=(int(a['nMAX_HP']),int(a['nMAX_HP'])),camp=int(a['dwGang']),nature=int(a['dwAttitude'])))]
        packets.extend(build_buff_add(actor,b['id'],actor,i+1,b['ms'],layers=b['layers'],run_forever=b['ms']==0)for i,b in enumerate(spec['buffs']))
        return node,packets

    def _ground_poll(self):
        q=self.pending;r=self.r;now=r.clock()
        if q is None:return []
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')}
        valid=answer is not None and now<=q['deadline']and answer.get('scene',r.scene)==r.scene
        if q['kind']in('rain','dash'):valid=valid and self.mode==('rain_ground'if q['kind']=='rain'else'charge_ground')and not self._cast_locked()
        if q['kind']=='dash':valid=valid and self._boss_pose()[0]==q['origin']==self.origin
        height=q['origin'][2]
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('wire_z','physical_z')):valid=False;break
            if q['kind']=='dash'and abs(v['physical_z']-height)>80:valid=False;break
            height=v['physical_z']
        if not valid:self.pending=None;self.retry=now+1;return []
        if q['kind']=='dash':
            p=q['points'][-1];v=rows[p['key']];end=(p['x'],p['y'],v['physical_z'],p['layer']);wire=(p['x'],p['y'],round(v['wire_z']),p['layer'])
            origin,start_wire=self._boss_pose();duration=max(.001,math.dist(origin[:2],end[:2])/1800)
            packets=[build_npc_move(self.boss['actor'],tuple(round(v)for v in start_wire),wire,self.direction,speed=1800)]
            self._event('dash');self.target=end;self.mode='charge_move';self.due=now+duration
            self.boss['step']=dict(start=origin,end=end,wire_start=start_wire,wire_end=wire,begin=now,end_at=self.due)
        else:
            nodes=[];packets=[]
            for i,p in enumerate(q['points']):
                v=rows[p['key']];wire=(p['x'],p['y'],round(v['wire_z']),p['layer']);physical=(p['x'],p['y'],v['physical_z'],p['layer'])
                spec=self.spec['cannons'][i]if q['kind']=='cannons'else self.spec['fields']['fire'if i==0 else'ice']
                node,birth=self._node(spec,wire,physical,i,f'{i+1}号{COLORS[spec["color"]]}炮'if q['kind']=='cannons'else'火雨落点'if i==0 else'冰甲圈')
                if q['kind']=='cannons':node.update(color=spec['color'],ready=now)
                else:node.update(active_at=now+2)
                nodes.append(node);packets.extend(birth)
            self._event('spawn:'+q['kind']);self.spawn_serial+=1
            if q['kind']=='cannons':self.cannons=nodes
            else:self.zones=nodes;self.mode='rain';self.due=now+3
        self.pending=None;return packets

    def _open(self,kind,p):
        if self._cast_locked():return []
        origin,_=self._boss_pose();direction=math.atan2(p[1]-origin[1],p[0]-origin[0])
        sid=self.spec['skills'][kind];flow=(self.r.flow+1)&65535
        visual=build_cast_visual_probe(sid,self.boss['actor'],flow,routine=0x21,caster_direction=direction)
        self._event('open:'+kind);self.origin=origin;self.target=tuple(p);self.direction=direction;self.linked=False;self.released=False
        self.r.flow=flow;self.cast=(sid,flow,direction)
        self.mode={'rain':'rain_ground','charge':'line','rage':'rage'}[kind];self.due=self.r.clock()+(2.8 if kind=='rage'else 3)
        return [*self._hold(),visual,*self.r._notice({'rain':'火雨点名：冰甲落地2秒后成型，再进入4米范围避雨。','charge':'巨魔连线：挣脱后离开锁定直线！','rage':'满怒横扫：首领背面月牙区域安全，或退至45米外。'}[kind])]

    def _ice_safe(self,p):
        if len(self.zones)!=2:return False
        n=self.zones[1];return self.r.clock()>=n['active_at']and p[3]==n['physical'][3]and math.dist(p[:3],n['physical'][:3])<=400

    def hit_inside(self,kind,p):
        now=self.r.clock()
        if kind=='link':return self.mode=='line'and not self.linked and not self.released and now<self.due
        if self.mode!=('charge_move'if kind=='charge'else kind)or now<self.due:return False
        if kind=='rain':
            fire=self.zones[0]['physical']
            return p[3]==fire[3]and abs(p[2]-fire[2])<=300 and not self._ice_safe(p)and math.dist(p[:2],fire[:2])<=600
        if p[3]!=self.origin[3]or abs(p[2]-self.origin[2])>300:return False
        dx=p[0]-self.origin[0];dy=p[1]-self.origin[1]
        if kind=='charge':
            along=dx*math.cos(self.direction)+dy*math.sin(self.direction);side=dy*math.cos(self.direction)-dx*math.sin(self.direction)
            return 0<=along<=math.dist(self.origin[:2],self.target[:2])+300 and abs(side)<=250
        radius=math.hypot(dx,dy);shifted=math.hypot(dx-1000*math.cos(self.direction),dy-1000*math.sin(self.direction))
        return radius<=4500 and not(radius<=2500 and shifted>2500)

    def _finish(self,kind,safe):
        now=self.r.clock();self.mode='idle';self.pending=None
        if kind=='rain':
            self.zones=[];self.rain_count+=1;self.rain_success=self.rain_success or safe
            if safe:self.quiet_until=now+30
            self.next_kind='charge';self.next_special=now+(30 if safe else 5)
        elif kind=='charge':
            physical,wire=self._boss_pose();self.boss['physical']=physical;self.boss['wire']=wire;self.boss['step']=None
            self.charge_count+=1;self.next_kind='rain';self.next_special=now+5
        else:self.rage=0;self.rage_count+=1;self.next_special=max(self.next_special,now+3)

    def _end_packets(self,kind):
        if kind=='rain':return [build_npc_leave(n['actor'])for n in self.zones]
        if kind=='charge':return [build_npc_stop(self.boss['actor'],tuple(round(v)for v in self._boss_pose()[1]),self.direction)]
        return []

    def _hit(self,kind,p):
        amount=0 if kind=='link'else 60 if kind=='charge'else 120;sid=self.spec['skills']['charge'if kind=='link'else kind]
        end=self._end_packets(kind);before=self.serial
        packets=self.r._attack(p,environment=JumorenouHit(self,self.serial,(self.boss['actor'],),tuple(p),min(2**31-1,self.r.store.state.powers[0][1]*amount//100),skill_id=sid,kind=kind))
        if self.serial!=before:
            if kind!='link':packets.extend(self._end_cast(0x400))
            packets.extend(end)
        return packets

    def _impact(self,kind,p):
        if self._cast_locked():raise ValueError('巨魔已受控，当前招式不能完成')
        if self.mode!=('charge_move'if kind=='charge'else kind)or self.r.clock()<self.due:raise ValueError('巨魔招式尚未到判定时间')
        if self.hit_inside(kind,p):return self._hit(kind,p)
        safe=kind=='rain'and self._ice_safe(p);packets=self._end_packets(kind)
        packets.extend(self.r._notice('冰甲成功挡住火雨，30秒内只有普攻。'if safe else'已避开本次巨魔攻击。'))
        self._event('avoid:'+kind);self.serial+=1;self._finish(kind,safe);return packets+self._end_cast(0x400)

    def _weak(self):
        packets=[build_npc_leave(n['actor'])for n in self.zones];packets.extend(self.r._notice('巨魔进入60秒完全停手窗口。'))
        self._event('weak');self.phase=2;self.weak_until=self.r.clock()+60;self.quiet_until=0;self.weak_count+=1;self.mode='idle';self.pending=None;self.zones=[]
        return [*packets,*self._end_cast(0x200),*self._hold()]

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None:return []
        p=sample[0]
        if self.started is None:self.started=now;self.color_due=now+15
        if now<self.weak_until:return []
        if self.weak_until:
            packets=r._notice('停手窗口结束，重新完成冰火炮与冰甲循环。');self._event('weak-ended')
            self.weak_until=0;self.cycle=0;self.shots=set();self.rain_success=False;self.rage=0;self.color='fire';self.color_due=now+15;return packets
        if self.rain_success and self.boss['hp'][0]*100<=self.boss['hp'][1]*40:return self._weak()
        if self.mode!='idle'and self._cast_locked():
            kind={'rain_ground':'rain','rain':'rain','line':'charge','charge_ground':'charge','charge_move':'charge','rage':'rage'}[self.mode]
            packets=[build_npc_leave(n['actor'])for n in self.zones]
            self._event('cancel:'+self.mode)
            control=r.document_control
            if kind=='charge'and control.actor==self.boss['actor']and control.label=='巨魔连线':control.stagger_until=0
            self.mode='idle';self.pending=None;self.zones=[];self.next_special=now+5
            return [*packets,*self._hold(),*self._end_cast(0x200)]
        if self._controlled(self.boss['actor']):return []
        if self.pending:
            packets=self._ground_poll()
            if packets:return packets
        if not self.cannons:self._request_cannons();return []
        if self.mode=='rain_ground':self._request_rain();return []
        if self.mode=='charge_ground':return self._request_dash()
        if self.mode=='line':
            if now>=self.due:self._event('line-ended');self.mode='charge_ground';return self._request_dash()
            if not self.linked and not self.released:return self._hit('link',p)
            return []
        if self.mode in('rain','charge_move','rage'):
            return self._impact('charge'if self.mode=='charge_move'else self.mode,p)if now>=self.due else[]
        if now<max(self.quiet_until,npc_shangshan_cast_until(self.boss)):return []
        if self.rage>=100:return self._open('rage',p)
        if now>=self.color_due:
            steps=int((now-self.color_due)//15)+1;color=self.color if steps%2==0 else'ice'if self.color=='fire'else'fire'
            packets=r._notice(f'巨魔现为{COLORS[color]}色，同色炮加怒，异色炮泄怒。');self._event('color');self.color=color;self.color_due+=steps*15;return packets
        if self.cycle==0 and len(self.shots)==2 and self.boss['hp'][0]*100<=self.boss['hp'][1]*70:
            self._event('cycle-rain');self.cycle=1;self.phase=max(1,self.phase);self.next_kind='rain';self.next_special=now
        if self.cycle==1 and now>=self.next_special:return self._open(self.next_kind,p)
        return []


def attack_options(mid,bid,options):
    if mid not in MAPS or bid!=3:return options
    return [o for o in options if o['skill_id']in resources()['encounters'][str(mid)]['rotation']]
