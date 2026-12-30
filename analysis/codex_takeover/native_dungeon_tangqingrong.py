"""唐青容死印、儡丝、两钉打断与原追踪实体的单人离线调度。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from native_dungeon_hazard import HazardHit
from native_dungeon_control import ESCAPES
from native_dungeon_packets import build_npc_stop,build_npc_move,build_npc_walk_speed
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_buff_protocol import build_buff_add
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe

MAPS=frozenset((10530,10531))


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/tangqingrong.json').read_text(encoding='utf8'))
    if data['schema']!='offline-document-tangqingrong-v1':raise ValueError('唐青容机制数据版本不符')
    return data


@dataclass(frozen=True)
class TangHit(HazardHit):
    kind:str='silk'

    @property
    def receipt(self):return f'tangqingrong:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('唐青容伤害事件来源已变化')
        if not m.hit_inside(self.kind,self.position):raise ValueError('唐青容伤害范围或期限已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        q=super().quote(defender,incoming=incoming,incoming_modifiers=incoming_modifiers)
        q['notes']=['唐青容文档危险规则；持续伤害及全场大招数值为列明离线补充。']
        return q

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('唐青容伤害尚未提交')
        m.serial+=1
        if self.kind=='silk':m.next_silk_tick=m.r.clock()+1
        elif self.kind=='disc':m.next_disc_tick=m.r.clock()+.5
        else:m.mode='idle';m.next_burst=m.r.clock()+m.spec['burst_repeat_seconds'];m.supply=True;m.round+=1


class Tangqingrong:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.started=None;self.failed=False;self.seen={}
        self.mode='idle';self.due=0;self.mark_due=0;self.mark_started=0;self.mark_done=False;self.next_mark=0
        self.silk=False;self.silk_started=0;self.silk_done=False;self.next_silk=0;self.next_silk_tick=0
        self.nails=0;self.supply=True;self.interrupted=False;self.next_burst=0
        self.cast_flows={}
        self.disc=None;self.pending=None;self.retry=0;self.direction=(1.,0.);self.next_retarget=0;self.next_disc_tick=0;self.deflect_ready=0;self.disc_moved=False

    def active(self):
        r=self.r
        return r.active()and r.boss is self.boss and self.boss['hp'][0]>0 and r.store.state.powers[0][0]>0 and not self.failed

    def cleanup(self):
        packets=[build_npc_leave(self.disc['actor'])]if self.disc else []
        for kind in tuple(self.cast_flows):packets.extend(self._end_cast(kind,0x200))
        self.disc=None;self.pending=None;self.mark_due=0;self.silk=False;self.mode='idle'
        return packets

    def _end_cast(self,kind,routine):
        if kind not in self.cast_flows:return []
        flow=self.cast_flows.pop(kind)
        return [build_cast_visual_probe(self.spec[kind],self.boss['actor'],flow,routine=routine)]

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def _distance(self,p,q):return math.dist(p[:3],q[:3])if p[3]==q[3]else math.inf

    def zone(self,kind):
        p=self.boss['spawn_physical'];x,y=(600,0)if kind=='transfer'else(0,800)
        return p[0]+x,p[1]+y,p[2],p[3]

    def project(self,combatant):
        if not self.active()or combatant.actor_id!=self.boss['actor']or 'tangqingrong-document'in combatant.adapter_notes:return combatant
        floor=combatant.max_hp*60//100 if not(self.mark_done and self.silk_done)else combatant.max_hp*40//100 if not self.disc_moved else 1 if not self.interrupted else 0
        return replace(combatant,hp_floor=min(combatant.hp,floor),adapter_notes=(*combatant.adapter_notes,'tangqingrong-document'))

    def _event(self,tag):
        r=self.r;receipt=f'tangqingrong:{self.token}:{tag}'
        if receipt in r.context['casts']:raise ValueError('唐青容本轮事件已经结算')
        draft=copy.deepcopy(r.store.state);draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft)

    def _controlled(self):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(self.r.mall.actor))or self.r.clock()<self.r.document_control.stagger_until

    def state(self):
        if not self.active()or self.started is None:return None
        r=self.r;now=r.clock();sample=r._sample();p=sample[0]if sample else None;free=p is not None and not self._controlled()
        near=lambda q,d:free and self._distance(p,q)<=d
        ops=[dict(id='transfer',label='承印区转移死印（单人）',enabled=bool(self.mark_due and now<self.mark_due and near(self.zone('transfer'),400))),
            dict(id='nails',label='拔出两枚碎骨钉',enabled=bool(r._npc_phase()>=1 and self.supply and near(self.zone('nails'),400))),
            dict(id='throw',label='同时投出两钉打断'if self.mode=='burst'else'投钉（消耗1枚）',enabled=bool(free and(self.nails>=2 and now<self.due and now>=npc_shangshan_cast_until(self.boss) if self.mode=='burst'else self.nails>=1))),
            dict(id='deflect',label='向远离自身方向弹盘',enabled=bool(self.disc and now>=self.deflect_ready and near(self._disc_pose(now)[0],600)))]
        a=self.zone('transfer');b=self.zone('nails');text=f'单人承印区（{round(a[0]/100)}，{round(a[1]/100)}）；拔钉区（{round(b[0]/100)}，{round(b[1]/100)}）。碎骨钉{self.nails}枚。'
        if self.mark_due:text+=f' 死印剩{max(0,self.mark_due-now):.1f}秒：到承印区转移，或唐门自替身。'
        if self.silk:
            d=self._distance(p,self.boss['spawn_physical'])/100 if p else 0
            text+=f' 儡丝连接出生点单人锚点：距离{d:.1f}米，6–14米安全，20米拉断或原解控解除。'
        if self.mode=='burst':text+=f' 八荒俱灭剩{max(0,self.due-now):.1f}秒！两钉同时投出。'
        if self.disc:text+=' 飞盘每5.5秒转向；52米离线方形场界反弹，原墙体待恢复。'
        return dict(token=self.token,round=self.round,title='唐青容 · 生死傀儡与碎骨钉',text=text,operations=ops)

    def interact(self,operation,token,round_id,command_id):
        view=self.state();r=self.r;now=r.clock()
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round:raise ValueError('唐青容机制轮次已变化')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('机关距离、控制、钉数或倒计时条件不符')
        packets=[]
        if operation=='deflect':
            physical,wire=self._disc_pose(now);p=r._sample()[0];n=self.disc;dx=physical[0]-p[0];dy=physical[1]-p[1];length=math.hypot(dx,dy)
            if self._distance(p,physical)>600:raise ValueError('飞盘已离开弹开范围')
            direction=(dx/length,dy/length)if length else(-self.direction[0],-self.direction[1])
            packets=[build_npc_stop(n['actor'],tuple(round(v)for v in wire),math.atan2(direction[1],direction[0]))]
        self._event('interaction:'+command_id);self.round+=1
        if operation=='transfer':self.mark_due=0;self.mark_done=True;return self._end_cast('mark',0x400)+r._notice('死印已传入单人承印区。')
        if operation=='nails':self.nails+=2;self.supply=False;return r._notice('获得两枚碎骨钉，留待八荒俱灭读条。')
        if operation=='throw':
            if self.mode=='burst':
                self.nails-=2;self.mode='idle';self.interrupted=True;self.supply=True;self.next_burst=now+self.spec['burst_repeat_seconds']
                return self._end_cast('burst',0x200)+r._notice('两钉同时命中，八荒俱灭已打断（单人替代双人同时投钉）。')
            self.nails-=1;return r._notice('提前投钉，消耗一枚；本轮不会补回。')
        self.disc.update(physical=physical,wire=wire,step=None);self.pending=None;self.direction=direction;self.next_retarget=now+5.5;self.deflect_ready=now+3
        return [*packets,*r._notice('飞盘已弹向远离你的方向。')]

    def accepted(self,key,cast):
        r=self.r
        if not self.active()or r.casts.get(key)is not cast or not cast['charged']or not cast['accepted']or self.seen.get(key)==id(cast):return []
        if cast['instance']!=r.instance or cast['scene']!=r.scene:return []
        now=r.clock();mark=bool(self.mark_due and now<self.mark_due and cast['created']>=self.mark_started and r.c.profile['id']==4 and key[0]==14111001)
        silk=bool(self.silk and cast['created']>=self.silk_started and key[0]in ESCAPES)
        packets=[]
        if mark or silk:
            self._event(f'paid-escape:{key}:{cast["created"]}')
            if mark:self.mark_due=0;self.mark_done=True;packets.extend(self._end_cast('mark',0x200))
            if silk:self.silk=False;self.silk_done=True;packets.extend(self._end_cast('silk',0x200))
            self.round+=1
        self.seen[key]=id(cast)
        while len(self.seen)>256:del self.seen[next(iter(self.seen))]
        return packets+r._notice('自替身化解死印。'if mark else'原解控已解除儡丝。')if mark or silk else []

    def _halt(self):
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();s=b['step']
        if s:
            f=max(0,min(1,(r.clock()-s['begin'])/(s['end_at']-s['begin'])))
            b['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+f*(s['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None
        return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians'])]

    def _open(self,kind):
        r=self.r;now=r.clock();sid=self.spec[kind]
        if kind=='burst'and now<npc_shangshan_cast_until(self.boss):return []
        flow=(r.flow+1)&65535
        visual=build_cast_visual_probe(sid,self.boss['actor'],flow,routine=0x21)
        self._event(f'open:{kind}:{self.round}');self.round+=1
        r.flow=flow;self.cast_flows[kind]=flow
        if kind=='mark':self.mark_started=now;self.mark_due=now+5;self.next_mark=now+30
        elif kind=='silk':self.silk=True;self.silk_started=now;self.next_silk=now+30;self.next_silk_tick=now+1
        else:self.mode='burst';self.due=now+self.spec['cast_seconds']
        return [*self._halt(),visual,*r._notice({'mark':'生死傀儡：死印5秒！到东侧承印区转移，唐门可用自替身。','silk':'儡丝连体：保持距出生点6–14米，解控或拉至20米断丝。','burst':'八荒俱灭：立即同时投出两枚碎骨钉打断！'}[kind])]

    def hit_inside(self,kind,p):
        now=self.r.clock()
        if kind=='burst':return self.mode=='burst'and now>=self.due and now>=npc_shangshan_cast_until(self.boss)
        if kind=='silk':
            d=self._distance(p,self.boss['spawn_physical']);return self.silk and now>=self.next_silk_tick and(d<600 or 1400<d<2000)
        return bool(self.disc and now>=self.next_disc_tick and self._distance(p,self.disc['physical'])<=300)

    def _hit(self,kind,p):
        percent={'silk':4,'disc':8,'burst':120}[kind];damage=min(2**31-1,self.r.store.state.powers[0][1]*percent//100)
        sid=self.spec['silk'if kind=='silk'else'burst'if kind=='burst'else'nail']
        actors=(self.disc['actor'],)if kind=='disc'else(self.boss['actor'],)
        before=self.serial
        packets=self.r._attack(p,environment=TangHit(self,self.serial,actors,tuple(p),damage,skill_id=sid,kind=kind))
        if self.serial!=before and kind=='burst':packets.extend(self._end_cast(kind,0x400))
        return packets

    def _disc_pose(self,now):
        n=self.disc;s=n['step']
        if s is None:return n['physical'],n['wire']
        f=max(0,min(1,(now-s['begin'])/(s['end_at']-s['begin'])))
        physical=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
        wire=tuple(round(s['wire_start'][i]+f*(s['wire_end'][i]-s['wire_start'][i]))for i in range(3))+(s['wire_start'][3],)
        return physical,wire

    def _advance_disc(self,now):
        if not self.disc or not self.disc['step']:return
        n=self.disc;n['physical'],n['wire']=self._disc_pose(now)
        if now>=n['step']['end_at']:n['step']=None

    def _request_disc(self):
        r=self.r;now=r.clock()
        if self.pending or now<self.retry or self.disc and self.disc['step']:return
        if not self.disc:
            s=self.spec['disc'];xy=[(s['x'],s['y'])];kind='spawn';direction=self.direction
        else:
            p=self.disc['physical'];center=self.boss['spawn_physical'];direction=list(self.direction)
            for i in(0,1):
                if not center[i]-2600<=p[i]+direction[i]*300<=center[i]+2600:direction[i]=-direction[i]
            xy=[(round(p[0]+direction[0]*75*i),round(p[1]+direction[1]*75*i))for i in range(1,5)];kind='move'
        points=[dict(key=f'tang:{self.token}:{kind}:{i}',x=x,y=y,layer=self.boss['wire'][3])for i,(x,y)in enumerate(xy)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.disc['wire'][2]if self.disc else self.boss['wire'][2])
        if ticket:self.pending=dict(ticket=ticket,deadline=now+2,kind=kind,points=points,answer=None,direction=tuple(direction))
        else:self.retry=now+1

    def _poll_disc_ground(self):
        r=self.r;q=self.pending
        if not q:return []
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer'];now=r.clock()
        if answer is None and now<q['deadline']:return []
        rows={p['key']:p for p in(answer or{}).get('points',())if p.get('ok')}
        valid=answer is not None and answer.get('scene',r.scene)==r.scene
        height=self.disc['physical'][2]if self.disc else None
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('physical_z','wire_z')):
                valid=False;break
            if height is not None and abs(v['physical_z']-height)>80:valid=False;break
            height=v['physical_z']
        if not valid:
            self.pending=None;self.retry=now+1
            if self.disc:self.direction=(-self.direction[0],-self.direction[1])
            return []
        p=rows[q['points'][-1]['key']];wire=(p['x'],p['y'],round(p['wire_z']),q['points'][-1]['layer']);physical=(p['x'],p['y'],p['physical_z'],wire[3])
        if q['kind']=='spawn':
            a=self.spec['disc']['attributes'];actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:disc'.encode()).digest()[:6],'big')
            packets=[build_npc_spawn(NpcSpawn(actor,int(a['dwNpcID']),*wire[:3],layer=wire[3],name=a['szName'],level=int(a['nLevel']),camp=int(a['dwGang']),nature=int(a['dwAttitude']))),build_npc_walk_speed(actor,600)]
            packets.extend(build_buff_add(actor,bid,actor,index+1,0,run_forever=True)for index,bid in enumerate(self.spec['disc']['born_buffs']))
            self._event('disc-spawn');self.disc=dict(actor=actor,physical=physical,wire=wire,step=None);self.round+=1
        else:
            n=self.disc;length=math.dist(n['physical'][:2],physical[:2]);direction=q['direction']
            packets=[build_npc_move(n['actor'],n['wire'],wire,math.atan2(direction[1],direction[0]),speed=600)]
            self._event(f'disc-move:{self.serial}');self.serial+=1
            n['step']=dict(start=n['physical'],end=physical,wire_start=n['wire'],wire_end=wire,begin=now,end_at=now+length/600)
            self.direction=direction;self.disc_moved=True
        self.pending=None
        return packets

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;now=r.clock();sample=r._sample()
        if not sample:return []
        p=sample[0];packets=[]
        if self.started is None:self.started=now;self.next_mark=now+3;self.next_silk=now+10
        if self.mark_due and now>=self.mark_due:
            from native_dungeon_failure import fail
            return fail(self,'生死傀儡：5秒内未移除死印')
        if self.silk and self._distance(p,self.boss['spawn_physical'])>=2000:
            self._event(f'silk-break:{self.round}');self.silk=False;self.silk_done=True;self.round+=1;packets.extend(self._end_cast('silk',0x200));packets.extend(r._notice('儡丝已拉断。'))
        if packets:return packets
        if self.hit_inside('silk',p):packets.extend(self._hit('silk',p))
        if packets or not self.active():return packets
        phase=r._npc_phase()
        if phase==0 or not(self.mark_done and self.silk_done):
            if not self.mark_due and now>=self.next_mark:return [*packets,*self._open('mark')]
            if not self.silk and now>=self.next_silk:return [*packets,*self._open('silk')]
        if self.mode=='burst'and now<npc_shangshan_cast_until(self.boss):
            self._event(f'burst-cancel:{self.round}')
            self.mode='idle';self.next_burst=r.clock()+self.spec['burst_repeat_seconds'];self.round+=1
            return [*packets,*self._end_cast('burst',0x200)]
        if phase>=1:
            if not self.next_burst:self.next_burst=now+12
            self._advance_disc(now)
            packets.extend(self._poll_disc_ground())
            if packets:return packets
            if self.disc and now>=self.next_retarget and not self.disc['step']and not self.pending:
                dx=p[0]-self.disc['physical'][0];dy=p[1]-self.disc['physical'][1];length=math.hypot(dx,dy)
                if length:self.direction=(dx/length,dy/length)
                self.next_retarget=now+5.5
            if self.hit_inside('disc',p):packets.extend(self._hit('disc',p))
            if packets or not self.active():return packets
            self._request_disc()
            if self.mode=='burst'and now>=self.due:return [*packets,*self._hit('burst',p)]
            if self.mode=='idle'and now>=self.next_burst:return [*packets,*self._open('burst')]
        return packets


def attack_options(mid,bid,options):
    if mid not in MAPS or bid!=3:return options
    return [o for o in options if o['skill_id']not in(89850,90749,90755,90756,89839,90738,89826,90725)]
