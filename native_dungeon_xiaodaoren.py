"""笑道人原机关实体，文档22秒补卦/20秒追球/第三离渊与离线单人规则。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from native_dungeon_hazard import HazardHit
from native_dungeon_packets import build_npc_stop,build_npc_move,build_npc_walk_speed
from native_buff_protocol import build_buff_add
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_zhenwu_visual_resources import npc_shangshan_cast_until, npc_shangshan_skill_out
from skill_protocol import build_cast_visual_probe

MAPS=frozenset((10530,10531))


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/xiaodaoren.json').read_text(encoding='utf8'))
    if data['schema']!='offline-document-xiaodaoren-v1':raise ValueError('笑道人机制数据版本不符')
    return data


@dataclass(frozen=True)
class DaoHit(HazardHit):
    kind:str='guixuan'
    wrong_eye:int=-1

    @property
    def receipt(self):return f'xiaodaoren:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('笑道人伤害来源已变化')
        if self.kind=='array_failure'and self.wrong_eye>=0:
            if m.mode!='array'or not 0<=self.wrong_eye<len(m.eyes)or self.wrong_eye==m.eye_index or m.r.clock()>=m.due or m._distance(self.position,m.eyes[self.wrong_eye]['physical'])>350:raise ValueError('笑道人错卦来源已变化')
        elif not m.hit_inside(self.kind,self.position,self.actors):raise ValueError('笑道人事件时机或范围已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        q=super().quote(defender,incoming=incoming,incoming_modifiers=incoming_modifiers)
        q['notes']=['笑道人文档危险机制；未公开伤害按本地明确比例补齐。']
        return q

    def committed(self):
        m=self.controller;now=m.r.clock()
        if self.receipt not in m.r.context['casts']:raise ValueError('笑道人伤害尚未提交')
        m.serial+=1
        if self.kind in('guixuan','ball','liyuan'):
            for actor in self.actors:m.hazards[actor]['next_tick']=now+1
        elif self.kind=='mine':
            for actor in self.actors:m.hazards[actor]['spent']=True
        elif self.kind=='share':m.warning=None;m.mode='idle';m.share_done=True;m.next_share=now+25;m.round+=1
        else:m.warning=None;m.mode='idle';m.array_error=None;m.next_array=now+30;m.round+=1


class Xiaodaoren:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.failed=False;self.started=None
        self.mode='idle';self.due=0;self.pending=None;self.retry=0;self.spawn_serial=0;self.hazards={};self.eyes=[]
        self.guixuan_count=0;self.mine_count=0;self.share_done=False;self.share_armed=False;self.share_point=None
        self.array_done=False;self.array_error=None;self.eye_index=0;self.phantom=None;self.warning=None
        self.ball_done=False;self.liyuan_count=0;self.next_guixuan=0;self.next_mines=0;self.next_share=0;self.next_array=0;self.next_ball=0;self.next_liyuan=0

    def active(self):
        r=self.r
        return r.active()and r.boss is self.boss and self.boss['hp'][0]>0 and r.store.state.powers[0][0]>0 and not self.failed

    def _cancel_warning(self):
        warning,self.warning=self.warning,None
        if warning is None:return []
        skill,flow=warning
        return [build_cast_visual_probe(skill,self.boss['actor'],flow,routine=0x200)]

    def cleanup(self):
        packets=self._cancel_warning()+[build_npc_leave(n['actor'])for n in [*self.hazards.values(),*self.eyes,*([self.phantom]if self.phantom else[])]]
        self.hazards={};self.eyes=[];self.phantom=None;self.pending=None;self.mode='idle'
        return packets

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def _distance(self,p,q):return math.dist(p[:3],q[:3])if p[3]==q[3]else math.inf

    def project(self,combatant):
        if not self.active()or combatant.actor_id!=self.boss['actor']or 'xiaodaoren-document'in combatant.adapter_notes:return combatant
        floor=combatant.max_hp*80//100 if not(self.guixuan_count and self.mine_count and self.share_done)else combatant.max_hp*30//100 if not(self.array_done and self.ball_done)else 1 if not self.liyuan_count else 0
        return replace(combatant,hp_floor=min(combatant.hp,floor),adapter_notes=(*combatant.adapter_notes,'xiaodaoren-document'))

    def _event(self,tag):
        r=self.r;receipt=f'xiaodaoren:{self.token}:{tag}'
        if receipt in r.context['casts']:raise ValueError('笑道人机关事件已结算')
        draft=copy.deepcopy(r.store.state);draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft)

    def _controlled(self):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(self.r.mall.actor))or self.r.clock()<self.r.document_control.stagger_until

    def state(self):
        if not self.active()or self.started is None:return None
        r=self.r;sample=r._sample();p=sample[0]if sample else None;now=r.clock();free=p is not None and not self._controlled()
        text='归玄应放到边缘；地雷绕行。单人机关分摊和预填卦位为离线替代。';ops=[]
        if self.mode=='share':
            q=self.share_point;text+=f' 和光同尘{max(0,self.due-now):.1f}秒，至（{round(q[0]/100)}，{round(q[1]/100)}）借阵分摊，保持4米内。'
            ops.append(dict(id='share',label='借阵分摊（单人）',enabled=bool(free and now<self.due and not self.share_armed and self._distance(p,q)<=400)))
        if self.mode=='array'and self.eyes:
            q=self.eyes[self.eye_index];name=q['spec']['label'];text+=f' {name}待补，22秒剩{max(0,self.due-now):.1f}秒：走向（{round(q["physical"][0]/100)}，{round(q["physical"][1]/100)}），绕开同卦残影。'
            if self.phantom:text+=f' 残影位于（{round(self.phantom["physical"][0]/100)}，{round(self.phantom["physical"][1]/100)}），避开3米。'
            for i,n in enumerate(self.eyes):
                ops.append(dict(id='eye:'+str(i),label='补入'+n['spec']['label'],enabled=bool(free and now<self.due and not self.array_error and self._distance(p,n['physical'])<=350)))
        if self.mode in('guixuan','mines','ball','liyuan'):text+=' '+{'guixuan':'归玄落点点名，去边缘','mines':'地雷即将出现','ball':'三魂聚魄即将追击','liyuan':f'第{self.liyuan_count+1}次离渊即将落地'}[self.mode]+f'（{max(0,self.due-now):.1f}秒）'
        balls=[n for n in self.hazards.values()if n['kind']=='ball']
        if balls:text+=f' 黑球追击剩{max(0,balls[0]["expires"]-now):.1f}秒。'
        text+=f' 已落离渊{self.liyuan_count}/3。'
        return dict(token=self.token,round=self.round,title='笑道人 · 四象与三魂聚魄',text=text,operations=ops)

    def interact(self,operation,token,round_id,command_id):
        view=self.state();r=self.r
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round:raise ValueError('笑道人机关轮次已变化')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('请走到当前机关范围并在倒计时结束前操作')
        if operation=='share':
            self._event('share:'+command_id);self.share_armed=True;self.round+=1;return r._notice('已借阵分摊，保持在标记4米内直到冲击。')
        index=int(operation.split(':')[1]);p=r._sample()[0]
        if index!=self.eye_index:return self._hit('array_failure',p,wrong_eye=index)
        if self.phantom and self._distance(p,self.phantom['physical'])<=300:return self._hit('array_failure',p)
        packets=self._close_array_packets();self._event('array-fill:'+command_id);packets.extend(self._cancel_warning())
        self.array_done=True;self.mode='idle';self.next_array=r.clock()+35;self.eyes=[];self.phantom=None;self.round+=1
        return [*packets,*r._notice('四象补卦完成；其余三位是单人预填，本轮阵法结束。')]

    def _hold(self):
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();s=b['step']
        if s:
            f=max(0,min(1,(r.clock()-s['begin'])/(s['end_at']-s['begin'])))
            b['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+f*(s['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None
        return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians'])]

    def _cast_blocked(self,kind):
        r=self.r;now=r.clock()
        return now<npc_shangshan_cast_until(self.boss)and npc_shangshan_skill_out(
            self.boss,r._npc_data()['nodes'][str(self.spec['skills'][kind])],now)[0]=='All'

    def _open(self,kind):
        if self._cast_blocked(kind):return []
        r=self.r;p=r._sample()[0];now=r.clock();packet=build_cast_visual_probe(self.spec['skills'][kind],self.boss['actor'],(r.flow+1)&65535,routine=0x21)
        self._event(f'open:{kind}:{self.round}');self.warning=(self.spec['skills'][kind],(r.flow+1)&65535);self.mode=kind;self.round+=1;self.due=now+({'share':4,'liyuan':2}.get(kind,3))
        if kind=='share':self.share_point=tuple(p);self.share_armed=False
        return [*self._hold(),packet,*r._notice({'guixuan':'归玄点名：3秒后按你的位置落地，去场地边缘！','mines':'地雷即将布下，留意脚下！','share':'和光同尘：4秒内在标记处借阵分摊，并保持站位！','array':'四象补卦，场地确认后开始22秒计时。','ball':'三魂聚魄：黑球即将追击20秒！','liyuan':f'离渊第{self.liyuan_count+1}次：引至边缘，第三次落地即本轮失败！'}[kind])]

    def _spawn_packet(self,n):
        a=n['spec']['attributes'];w=n['wire'];actor=n['actor']
        packets=[build_npc_spawn(NpcSpawn(actor,int(a['dwNpcID']),*w[:3],layer=w[3],name=n['spec']['label'],level=int(a['nLevel']),camp=int(a['dwGang']),nature=int(a['dwAttitude'])))]
        packets.extend(build_buff_add(actor,bid,actor,i+1,0,run_forever=True)for i,bid in enumerate(n['spec']['buffs']))
        packets.extend(build_cast_visual_probe(sid,actor,0,routine=0x101)for sid in n['spec']['born_skills'])
        if n['kind']=='ball':packets.append(build_npc_walk_speed(actor,350))
        return packets

    def _request(self,kind,p):
        if self.pending or self.r.clock()<self.retry:return
        r=self.r;b=self.boss;now=r.clock();specs=[]
        if kind=='array':
            # 只留一个待补眼；取本轮角色最近阵眼保证22秒内可步行完成。
            index=min(range(4),key=lambda i:math.dist(p[:2],(self.spec['eyes'][i]['x'],self.spec['eyes'][i]['y'])))
            specs=[dict(spec=s,x=s['x'],y=s['y'],kind='eye')for s in self.spec['eyes']]
            q=specs[index];x=(p[0]+q['x'])/2;y=(p[1]+q['y'])/2
            if math.hypot(q['x']-p[0],q['y']-p[1])<1200:
                angle=math.atan2(q['y']-p[1],q['x']-p[0])+math.pi/2;x+=700*math.cos(angle);y+=700*math.sin(angle)
            specs.append(dict(spec=dict(q['spec'],label=q['spec']['label']+'同卦残影'),x=round(x),y=round(y),kind='phantom'))
        elif kind=='mines':
            angle=(int(self.token[:8],16)+self.spawn_serial)%360*math.pi/180
            specs=[dict(spec=self.spec['mine'],x=round(p[0]+700*math.cos(angle+i*2*math.pi/3)),y=round(p[1]+700*math.sin(angle+i*2*math.pi/3)),kind='mine')for i in range(3)]
        elif kind=='move':
            n=next(n for n in self.hazards.values()if n['kind']=='ball');start=n['physical'];d=self._distance(start,p)
            if d<=1 or not math.isfinite(d):return
            distance=min(350*.5,d);specs=[dict(x=round(start[0]+(p[0]-start[0])*distance/d*i/4),y=round(start[1]+(p[1]-start[1])*distance/d*i/4))for i in range(1,5)]
        else:
            # 黑球在首领出生点出现；归玄/离渊在点名结束时锁定角色位置。
            q=b['spawn_physical']if kind=='ball'else p
            specs=[dict(spec=self.spec[kind],x=round(q[0]),y=round(q[1]),kind=kind)]
        points=[dict(key=f'dao:{self.token}:{self.spawn_serial}:{kind}:{i}',x=s['x'],y=s['y'],layer=b['wire'][3])for i,s in enumerate(specs)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,b['wire'][2])
        if ticket:self.pending=dict(kind=kind,points=points,specs=specs,ticket=ticket,answer=None,deadline=now+3,index=index if kind=='array'else None)
        else:self.retry=now+1

    def _ground_poll(self):
        r=self.r;q=self.pending
        if q is None:return []
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer'];now=r.clock()
        if answer is None and now<q['deadline']:return []
        rows={p['key']:p for p in(answer or{}).get('points',())if p.get('ok')};valid=answer is not None and answer.get('scene',r.scene)==r.scene
        balls=[n for n in self.hazards.values()if n['kind']=='ball']
        height=balls[0]['physical'][2]if q['kind']=='move'and balls else None
        if q['kind']=='move'and(not balls or now>=balls[0]['expires']):self.pending=None;return []
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('wire_z','physical_z')):
                valid=False;break
            if height is not None and abs(v['physical_z']-height)>80:valid=False;break
            height=v['physical_z']if q['kind']=='move'else None
        if not valid:self.pending=None;self.retry=now+1;return []
        if q['kind']=='move':
            n=balls[0];v=rows[q['points'][-1]['key']];end=(v['x'],v['y'],v['physical_z'],n['physical'][3]);wire=(v['x'],v['y'],round(v['wire_z']),end[3]);length=math.dist(n['physical'][:2],end[:2])
            if length<1:self.pending=None;return []
            packet=build_npc_move(n['actor'],n['wire'],wire,math.atan2(end[1]-n['physical'][1],end[0]-n['physical'][0]),speed=350)
            self._event(f'ball-move:{self.serial}');self.serial+=1;n['step']=dict(start=n['physical'],end=end,wire_start=n['wire'],wire_end=wire,begin=now,end_at=now+length/350)
            self.pending=None;return [packet]
        nodes=[];packets=[]
        for i,(p,s)in enumerate(zip(q['points'],q['specs'])):
            v=rows[p['key']];actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{self.spawn_serial}:{i}'.encode()).digest()[:6],'big')
            kind=s['kind'];n=dict(actor=actor,spec=s['spec'],kind=kind,wire=(p['x'],p['y'],round(v['wire_z']),p['layer']),physical=(p['x'],p['y'],v['physical_z'],p['layer']),
                step=None,next_tick=now+1,armed=now+2 if kind=='mine'else now,expires=now+20 if kind=='ball'else now+60 if kind in('guixuan','mine')else math.inf,
                radius=650 if kind=='guixuan'else 300 if kind in('ball','mine')else 1000+600*self.liyuan_count,spent=False)
            nodes.append(n);packets.extend(self._spawn_packet(n))
        self._event(f'spawn:{q["kind"]}:{self.spawn_serial}');self.spawn_serial+=1;self.pending=None;self.round+=1
        if q['kind']=='array':
            self.eyes=nodes[:4];self.phantom=nodes[4];self.eye_index=q['index'];self.due=now+22;self.array_error=None
            return [*packets,*r._notice('四象阵22秒开始；三眼预填，只补导航指明的一眼。绕开途中同卦残影，翻滚本身不自动判失败。')]
        self.hazards.update({n['actor']:n for n in nodes});self.mode='idle';self.warning=None
        if q['kind']=='guixuan':self.guixuan_count+=1;self.next_guixuan=now+25
        elif q['kind']=='mines':self.mine_count+=1;self.next_mines=now+20
        elif q['kind']=='ball':self.next_ball=now+35
        else:
            self.liyuan_count+=1;self.next_liyuan=now+15
            if self.liyuan_count>=3:
                from native_dungeon_failure import fail
                return [*packets,*fail(self,'第三次离渊落地，按文档本轮挑战失败')]
        return packets

    def _ball_pose(self,n,now):
        s=n['step']
        if s is None:return n['physical'],n['wire']
        f=max(0,min(1,(now-s['begin'])/(s['end_at']-s['begin'])))
        p=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
        w=tuple(round(s['wire_start'][i]+f*(s['wire_end'][i]-s['wire_start'][i]))for i in range(3))+(s['wire_start'][3],)
        return p,w

    def _advance(self):
        now=self.r.clock()
        for n in self.hazards.values():
            if n['kind']=='ball'and n['step']:
                n['physical'],n['wire']=self._ball_pose(n,now)
                if now>=n['step']['end_at']:n['step']=None

    def contacts(self,kind,p):
        now=self.r.clock()
        return tuple(sorted(a for a,n in self.hazards.items()if n['kind']==kind and not n['spent']and now>=n['armed']and now<n['expires']and now>=n['next_tick']and self._distance(p,self._ball_pose(n,now)[0]if kind=='ball'else n['physical'])<=n['radius']))

    def hit_inside(self,kind,p,actors=()):
        if kind=='share':return self.mode=='share'and self.r.clock()>=self.due
        if kind=='array_failure':return self.mode=='array'and bool(self.eyes)and(bool(self.array_error)or self.r.clock()>=self.due or self.phantom is not None and self._distance(p,self.phantom['physical'])<=300)
        return bool(actors)and self.contacts(kind,p)==actors

    def _close_array_packets(self):return [build_npc_leave(n['actor'])for n in [*self.eyes,*([self.phantom]if self.phantom else[])]]

    def _hit(self,kind,p,*,wrong_eye=-1):
        r=self.r;actors=self.contacts(kind,p)if kind in('guixuan','mine','ball','liyuan')else(self.boss['actor'],)
        percent={'guixuan':10,'mine':40,'ball':8,'liyuan':12,'share':30 if self.share_armed and self._distance(p,self.share_point)<=400 else 120,'array_failure':60 if r.context['map_id']==10530 else 80}[kind]
        damage=min(2**31-1,r.store.state.powers[0][1]*percent*len(actors)//100);serial=self.serial
        close=self._close_array_packets()if kind=='array_failure'else[]
        packets=r._attack(p,environment=DaoHit(self,serial,actors,tuple(p),damage,skill_id=self.spec['skills']['mines'if kind=='mine'else'array'if kind=='array_failure'else kind],kind=kind,wrong_eye=wrong_eye))
        if self.serial!=serial:
            if kind=='array_failure':packets.extend(close);self.eyes=[];self.phantom=None
            elif kind=='mine':
                packets.extend(build_npc_leave(a)for a in actors)
                for a in actors:self.hazards.pop(a)
        return packets

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        if self.liyuan_count>=3:
            from native_dungeon_failure import fail
            return fail(self,'第三次离渊落地，按文档本轮挑战失败')
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None:return []
        p=sample[0];packets=[]
        if self.started is None:self.started=now;self.next_guixuan=now+3;self.next_mines=now+8;self.next_share=now+13
        self._advance()
        expired=[n for n in self.hazards.values()if now>=n['expires']]
        if expired:
            drops=[build_npc_leave(n['actor'])for n in expired];self._event(f'expire:{self.serial}');self.serial+=1
            for n in expired:
                if n['kind']=='ball':self.ball_done=True
                self.hazards.pop(n['actor'])
            return drops
        if self.mode!='idle'and self._cast_blocked(self.mode):
            kind=self.mode
            self._event(f'cast-cancel:{self.round}')
            if self.pending and self.pending['kind']==kind:self.pending=None
            self.mode='idle';self.round+=1
            return [*packets,*self._cancel_warning()]
        if self.mode=='array'and self.hit_inside('array_failure',p):return [*packets,*self._hit('array_failure',p)]
        if self.pending:
            packets.extend(self._ground_poll())
            if packets:return packets
        if not self.active():return packets
        for kind in('guixuan','mine','ball','liyuan'):
            if self.contacts(kind,p):packets.extend(self._hit(kind,p))
            if packets or not self.active():return packets
        if self.mode=='share':return [*packets,*self._hit('share',p)]if now>=self.due else packets
        if self.mode=='array':
            if not self.eyes:self._request('array',p)
            return packets
        if self.mode!='idle':
            if now>=self.due:self._request(self.mode,p)
            return packets
        phase=r._npc_phase()
        if phase==0 or not(self.guixuan_count and self.mine_count and self.share_done):
            for kind,ready in(('guixuan',self.next_guixuan),('mines',self.next_mines),('share',self.next_share)):
                if now>=ready and not self._cast_blocked(kind):return [*packets,*self._open(kind)]
        elif phase==1 or not(self.array_done and self.ball_done):
            if not self.array_done and now>=self.next_array:return [*packets,*self._open('array')]
            if not any(n['kind']=='ball'for n in self.hazards.values())and now>=self.next_ball and not self._cast_blocked('ball'):return [*packets,*self._open('ball')]
            if self.array_done and self.ball_done and now>=self.next_array:return [*packets,*self._open('array')]
        elif now>=self.next_liyuan:return [*packets,*self._open('liyuan')]
        if not self.pending and any(n['kind']=='ball'and n['step']is None for n in self.hazards.values()):self._request('move',p)
        return packets


def attack_options(mid,bid,options):
    if mid not in MAPS or bid!=4:return options
    return [o for o in options if o['skill_id']in(89520,89530,89440)]
