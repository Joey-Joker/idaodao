"""六指琴魔三轮锁血与五音；单人取代多人部分分别列于来源数据。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,time,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_unit_dead
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from native_dungeon_damage import quote_npc_attack,POLICY
from skill_protocol import build_cast_visual_probe


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/qinmo.json').read_bytes())
    if data['schema']!='offline-document-qinmo-v1':raise ValueError('琴魔机制数据版本不符')
    return data


@dataclass(frozen=True)
class QinmoHit(HazardHit):
    kind:str='basic'

    @property
    def receipt(self):return f'qinmo:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('琴魔来袭来源已变化')
        if self.actors!=(m.boss['actor'],)or m._controlled(m.boss['actor']):raise ValueError('琴魔来源不符或已受控')
        if self.kind=='basic':
            if m.basic is None or self.skill_id!=m.basic['skill']or not m.basic_inside(self.position):raise ValueError('琴魔普攻时点或锁定范围已变化')
        elif self.kind!='relay'or not m.relay_due():raise ValueError('琴魔接力尚未触发')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();r=self.controller.r
        if self.kind=='basic':
            q=quote_npc_attack(self.skill_id,r._npc(),defender,policy=POLICY,rng=r.rng,catalog_data=r._npc_data(),
                aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            q.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors);return q
        q=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['琴魔第三轮点到本人时施加1.2秒晕眩，不扣气血。由该席替补接手，报音继续。'];return q

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('琴魔来袭尚未提交')
        m.serial+=1;m.round+=1
        if self.kind=='basic':m._finish_basic()
        else:m.begin_relay()


class Qinmo:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters']['16004'];self.rules=resources()['offline_rules']
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.started=None;self.locked=False;self.locks=3;self.phase=0;self.failed=False
        self.mode='warmup';self.due=0;self.next_event=0;self.pending=None;self.retry=0;self.spawn_serial=0
        self.pianos=[];self.kids={};self.commands=[];self.repairs=[]
        self.basic=None;self.basic_count=0;self.next_basic=0;self.maze_rounds=0;self.flight=None
        self.casts={}
        self.sequence=[];self.revealed=0;self.played=0;self.next_note=0;self.next_input=0;self.seat=None
        self.relay_after=None;self.relay_until=0;self.relay_done=False;self.substituting=False
        saved=runtime.context.get('qinmo')
        if saved is not None:
            self.locks=saved['locks'];self.basic_count=saved['basic']
            self.phase=min(2,3-self.locks);self.maze_rounds=3-self.locks
            self.locked=bool(self.locks);self.started=runtime.clock()-.5
            self.boss['aggro']=True
            if not self.locks:self.mode='complete'

    @property
    def listen_piano(self):return self.repairs[0][0]

    @property
    def listen_note(self):return self.repairs[0][1]

    def performer(self,beat):
        return (self.seat+beat)%4

    def begin_relay(self):
        self.mode='relay'
        self.relay_until=self.r.clock()+self.rules['p3_relay_seconds']

    def active(self):return self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0 and not self.failed
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def _distance(self,p,q):return math.dist(p[:3],q[:3])if p[3]==q[3]else math.inf
    def note(self,number):return self.spec['notes'][number-1]['name']

    def _controlled(self,actor):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(actor))or actor==self.r.mall.actor and self.r.clock()<self.r.document_control.stagger_until

    def accepted(self,key,cast):
        if self.started is None and self.boss['aggro']and cast['charged']and cast['accepted']:self.started=self.r.clock()
        return []

    def _event(self,tag,draft=None,*,advance=True):
        r=self.r;receipt=f'qinmo:{self.token}:event:{self.round}:{tag}'
        if receipt in r.context['casts']:raise ValueError('琴魔机关事件已结算')
        if draft is None:draft=copy.deepcopy(r.store.state)
        ctx=draft.travel['instance']
        ctx['casts']=(ctx['casts']+[receipt])[-256:]
        if tag in ('lock','round-clear','basic-miss') and self.locks:
            ctx['qinmo']=dict(locks=self.locks-int(tag=='round-clear'),basic=self.basic_count+int(tag=='basic-miss'))
        r._commit(draft)
        if advance:self.round+=1

    def _visual(self,kind,skill,actor=None,direction=0.):
        actor=actor or self.boss['actor'];self.r.flow=(self.r.flow+1)&65535
        self.casts[kind]=(skill,actor,self.r.flow,direction)
        return build_cast_visual_probe(skill,actor,self.r.flow,routine=0x21,caster_direction=direction)

    def _end_cast(self,kind,routine):
        if kind not in self.casts:return []
        skill,actor,flow,direction=self.casts.pop(kind)
        return [build_cast_visual_probe(skill,actor,flow,routine=routine,caster_direction=direction)]

    def cleanup(self,*,send_leave=True):
        if self.pending and self.pending['answer'] is None:
            self.r.terrain.cancel_height(self.pending['ticket'])
        packets=[build_npc_leave(n['actor'])for n in self.pianos if n['visible']]
        if send_leave:packets.extend(build_npc_leave(n['actor'])for n in self.kids.values()if n['visible'])
        for kind in tuple(self.casts):packets.extend(self._end_cast(kind,0x200))
        for n in[*self.pianos,*self.kids.values()]:n['visible']=False
        self.pianos=[];self.kids={};self.pending=None;self.flight=None;self.basic=None;self.mode='warmup';return packets

    def project(self,c):
        if not self.active()or'qinmo-document'in c.adapter_notes:return c
        if c.actor_id==self.boss['actor']:
            locked=self.locks>0 and self.started is not None and self.r.clock()>=self.started+.5
            return replace(c,hp_damage_multiplier=0. if locked else c.hp_damage_multiplier,adapter_notes=(*c.adapter_notes,'qinmo-document'))
        n=self.kids.get(c.actor_id)
        if n is not None:
            blocked=n['kind']=='cross'or self.mode=='maze'and self.r.clock()>=self.due
            return replace(c,hp_damage_multiplier=0. if blocked else c.hp_damage_multiplier,adapter_notes=(*c.adapter_notes,'qinmo-document'))
        return c

    def state(self):
        if not self.active()or self.started is None:return None
        r=self.r;now=r.clock();s=r._sample();p=s[0]if s else None;free=p is not None and not self._controlled(r.mall.actor);ops=[]
        near=[i for i,n in enumerate(self.pianos)if p is not None and self._distance(p,n['physical'])<=self.rules['piano_interaction_cm']]
        text=f'第{self.phase+1}轮，锁血剩{self.locks}层，普攻累计{self.basic_count}次。'
        cue=None
        if self.mode=='listen':
            text+=f' 第{self.listen_piano+1}琴缺{self.note(self.listen_note)}，还需补{len(self.repairs)}根弦，剩{max(0,self.due-now):.1f}秒。'
            cue=self.listen_note
            for i in range(len(self.pianos)):
                for note in range(1,6):ops.append(dict(id=f'repair:{i}:{note}',label=f'{i+1}琴补{self.note(note)}',enabled=bool(free and i in near)))
        elif self.mode=='wait_maze':text+=f' 已补弦，第{(self.maze_rounds+1)*9}次普攻后召出琴童。'
        elif self.mode=='maze':
            text+=f' 五音迷阵剩{max(0,self.due-now):.1f}秒，打{self.note(self.phase+1)}字琴童，在琴旁给叉童投同音。'
            for i,n in enumerate(self.kids.values()):
                if n['kind']!='cross'or n['hp'][0]<=0:continue
                for note in range(1,6):ops.append(dict(id=f'feed:{i}:{note}',label=f'投{self.note(note)}音给{n["name"]}',enabled=bool(free and near and self.flight is None)))
            if self.flight:text+=f' {self.note(self.flight["note"])}音球还需{max(0,self.flight["due"]-now):.1f}秒。'
        elif self.mode=='concert_ready':
            text+=f' 准备{self.rules["concert_notes"][self.phase]}重奏。到任一把琴旁就座，从该席起依次轮奏。'
            ops=[dict(id=f'sit:{i}',label=f'在{i+1}琴就座',enabled=bool(free and i in near))for i in range(len(self.pianos))]
        elif self.mode in ('concert','relay'):
            if self.revealed:cue=self.sequence[self.revealed-1]
            if self.mode=='relay':
                text+=f' 第{self.performer(self.relay_after)+1}席晕眩，{max(0,self.relay_until-now):.1f}秒内让同席替补接手！'
                ops=[dict(id=f'relay:{i}',label=f'{"QWER"[i]} · {i+1}席替补',enabled=self.seat in near) for i in range(4)]
            elif self.played<len(self.sequence):
                if self.substituting:text+=f' 第{self.performer(self.relay_after)+1}席替补演奏中。'
                text+=f' 已弹{self.played}/{len(self.sequence)}，'
                if self.played<self.revealed:
                    text+=f'轮到第{self.performer(self.played)+1}席弹{self.note(self.sequence[self.played])}。'
                else:text+='请等下一音。'
                # 接力时由琴边替补演奏，受控的本体不能借此移动、施法或操作其他机关。
                available=free or (self.substituting and self.performer(self.relay_after)==self.seat)
                ops=[dict(id=f'note:{n}',label=f'{n} · {self.note(n)}',enabled=bool(available and self.seat in near)) for n in range(1,6)]
            if self.revealed==len(self.sequence):text+=f' 末音后剩{max(0,self.due-now):.1f}秒。'
        elif self.mode=='complete':text+=' 三轮全部完成，锁血已解除，可以击杀。'
        result=dict(token=self.token,round=self.round,title='六指琴魔 · 三轮五音',text=text,operations=ops)
        if self.pianos and self.mode!='complete':
            result['geometry']=self.geometry(p,near,now,cue)
        return result

    def geometry(self,player,near,now,cue):
        sites=[]
        for i,n in enumerate(self.pianos):
            role='琴'
            if self.mode=='listen' and i==self.listen_piano:role='缺'+self.note(self.listen_note)
            if self.mode in ('relay','concert'):
                role='本人' if i==self.seat else '琴师'
                if (self.mode=='relay' or self.substituting) and i==self.performer(self.relay_after):
                    role='晕眩' if self.mode=='relay' else '替补'
            sites.append(dict(position=n['physical'],label=f'{i+1}·{role}',kind='piano',active=i in near))
        for n in self.kids.values():
            if n['hp'][0]>0:sites.append(dict(position=n['physical'],label=n['name'],kind=n['kind']))
        if self.flight:
            end=self.kids[self.flight['actor']]['physical']
            fraction=min(1,max(0,1-(self.flight['due']-now)/self.rules['ball_flight_seconds']))
            point=[x+(y-x)*fraction for x,y in zip(self.flight['origin'][:3],end[:3])]
            sites.append(dict(position=point,label=self.note(self.flight['note']),kind='ball'))
        notes=[dict(seat=self.performer(i)+1,name=self.note(note)) for i,note in enumerate(self.sequence[:self.revealed])]
        return dict(kind='qinmo',mode=self.mode,phase=self.phase,sites=sites,player=player,center=self.boss['physical'],
                    near=near,cue=cue,repairs=len(self.repairs),notes=notes,played=self.played,
                    wait=max(0,self.next_input-now),relay=self.performer(self.relay_after) if self.mode=='relay' else None)

    def _fail(self,reason):
        from native_dungeon_failure import fail
        return fail(self,reason)

    def interact(self,operation,token,round_id,command_id):
        view=self.state()
        if view is None or token!=self.token or round_id!=self.round or command_id in self.commands:raise ValueError('琴魔机关指令已过期')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('须靠近对应琴且未受控')
        now=self.r.clock();parts=operation.split(':');action=parts[0];index=int(parts[1])
        if self.mode=='relay' and now>=self.relay_until:return self._fail('晕眩后无人接手，琴音中断')
        if self.mode in('listen','maze','concert','relay')and now>=self.due:return self._fail('琴魔机关超时')
        if action=='repair':
            note=int(parts[2])
            if(index,note)!=(self.listen_piano,self.listen_note):return self._fail('补错琴或音弦')
            self._event(operation)
            self.repairs.pop(0)
            if self.repairs:
                packets=self.r._notice(f'补弦正确。下一把是第{self.listen_piano+1}琴，缺{self.note(self.listen_note)}。')
            else:
                self.mode='wait_maze'
                packets=self.r._notice(f'补弦完毕，第{(self.maze_rounds+1)*9}次普攻后进入五音迷阵。')
                packets.extend(self._end_cast('listen',0x400))
        elif action=='feed':
            n=list(self.kids.values())[index];note=int(parts[2])
            if note!=n['note']:return self._fail('音球与叉童缺音不符')
            p=self.r._sample()[0];piano=min(self.pianos,key=lambda v:self._distance(p,v['physical']))
            self._event(operation);self.flight=dict(actor=n['actor'],due=now+self.rules['ball_flight_seconds'],note=note,origin=piano['physical'])
            packets=[self._visual('flight',self.spec['skills']['maze'][self.phase],piano['actor']),*self.r._notice('投音已发出，2秒后到达。')]
        elif action=='sit':
            self._event(operation)
            self.sequence=[self.r.rng.randrange(5)+1 for _ in range(self.rules['concert_notes'][self.phase])]
            triggers=self.rules['p3_relay_after_cue']
            self.relay_after=triggers[self.r.rng.randrange(len(triggers))] if self.phase==2 else None
            self.revealed=0;self.played=0;self.seat=index;self.next_note=now;self.next_input=now
            packets=[self._visual('concert',self.spec['skills']['concert'][self.phase]),*self.r._notice('重奏开始：随报音跟弹，错音或抢拍失败。')]
            self.mode='concert';self.due=math.inf;self.relay_done=False
        elif action=='note':
            if self.played>=self.revealed or now<self.next_input:return self._fail('重奏抢拍或弹了尚未公布的音')
            if index!=self.sequence[self.played]:return self._fail('重奏弹错音')
            seat=self.performer(self.played)
            player='替补' if self.substituting and seat==self.performer(self.relay_after) else '琴师'
            packets=self.r._notice(f'第{seat+1}席{player}已弹{self.note(index)}。')
            self._event(f'{operation}:seat:{seat}:{player}');self.played+=1;self.next_input=now+self.rules['note_minimum_input_interval_seconds']
        else:
            if index!=self.performer(self.relay_after):return self._fail('替补接错琴席，琴音中断')
            self._event(operation)
            self.mode='concert';self.relay_done=True;self.substituting=True
            packets=self.r._notice(f'第{index+1}席替补已接手，按原节拍继续。')
        self.commands=(self.commands+[command_id])[-256:];return packets

    def _request(self,kind):
        if self.pending or self.r.clock()<self.retry:return
        layout=self.spec['pianos']if kind=='pianos'else self.spec['kid_points'][:self.spec['kid_counts'][self.phase]]
        points=[dict(key=f'qinmo:{self.token}:{self.spawn_serial}:{i}',x=p['x'],y=p['y'],layer=self.boss['spawn_physical'][3])for i,p in enumerate(layout)]
        r=self.r;ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,points=points,layout=layout,ticket=ticket,answer=None,deadline=r.clock()+2,phase=self.phase)
        else:self.retry=r.clock()+1

    def _ground_poll(self):
        r=self.r;q=self.pending;now=r.clock()
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')}
        valid=answer is not None and now<=q['deadline']and answer.get('scene',r.scene)==r.scene and q['phase']==self.phase
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('wire_z','physical_z')):valid=False;break
        if not valid:
            if answer is None:r.terrain.cancel_height(q['ticket'])
            self.pending=None;self.retry=now+1;return []
        nodes=[];packets=[];draft=copy.deepcopy(r.store.state)
        for i,(p,original)in enumerate(zip(q['points'],q['layout'])):
            a=self.spec['npcs'][str(original['npc_id'])]['attributes'];v=rows[p['key']]
            actor=(2<<48)|int.from_bytes(hashlib.sha256(p['key'].encode()).digest()[:6],'big');wire=(p['x'],p['y'],round(v['wire_z']),p['layer']);physical=(p['x'],p['y'],v['physical_z'],p['layer'])
            kind='piano'if q['kind']=='pianos'else'word'if i%2==0 else'cross';note=self.phase+1 if kind=='word'else(self.phase+i)%5+1
            name=f'{i+1}号琴'if kind=='piano'else('字·'if kind=='word'else'叉·')+self.note(note)+f'琴童{i+1}'
            hp=int(a['nMAX_HP']);dp=int(a['nMAX_DINGLI']);row=dict(boss_id=1,template_id=int(a['dwNpcID']),name=name,level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
            n=dict(row=row,name=name,kind=kind,note=note,actor=actor,hp=(hp,hp),dingli=(dp,dp),wire=wire,physical=physical,spawn_wire=wire,spawn_physical=physical,
                step=None,aggro=True,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=now,target_is_boss=False,enemy=True,visible=True,service=False,
                owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='server-authored original Qinmo layout')
            packets.append(build_npc_spawn(NpcSpawn(actor,row['template_id'],*wire[:3],layer=wire[3],name=name,level=row['level'],hp=n['hp'],camp=int(a['dwGang']),nature=int(a['dwAttitude']))))
            if kind!='piano':
                packets.append(build_unit_powers(actor,hp=n['hp'],dingli=n['dingli']));draft.travel['instance']['hp'][str(actor)]=list(n['hp'])
            nodes.append(n)
        packets.extend(r._notice('四琴已落地。'if q['kind']=='pianos'else'五音迷阵：20秒内打同字、投同音，漏童即失败。'))
        self._event('spawn:'+q['kind'],draft)
        if q['kind']=='pianos':self.pianos=nodes
        else:
            self.kids={n['actor']:n for n in nodes};r.dungeon_units.update(self.kids);self.mode='maze';self.due=now+self.rules['maze_seconds'];self.maze_rounds+=1;self.basic=None
            packets.extend(self._end_cast('basic',0x200))
        self.pending=None;self.spawn_serial+=1;return packets

    def _listen(self):
        self._event('listen')
        # 沿原场地相邻的琴顺次补弦，单人同一15秒内走完一至三处。
        ring=(0,1,3,2)
        start=self.r.rng.randrange(4)
        self.repairs=[(ring[(start+i)%4],self.r.rng.randrange(5)+1) for i in range(self.rules['repairs_per_round'][self.phase])]
        self.mode='listen';self.due=self.r.clock()+self.rules['listen_seconds']
        return [self._visual('listen',self.spec['skills']['listen'][self.phase]),
                *self.r._notice(f'听音。15秒内补{len(self.repairs)}根弦，先到第{self.listen_piano+1}琴补{self.note(self.listen_note)}。')]

    def _flight_poll(self):
        r=self.r;f=self.flight;n=self.kids[f['actor']];draft=copy.deepcopy(r.store.state)
        from native_dungeon_units import prepare_death
        draft.travel['instance']['hp'][str(n['actor'])]=[0,n['hp'][1]];prepare_death(r,draft,n,r.rng)
        packets=[build_unit_powers(n['actor'],hp=(0,n['hp'][1])),build_unit_dead(n['actor'],timestamp=int(time.time())),build_npc_leave(n['actor'])]
        self._event('feed-arrival',draft);n['hp']=(0,n['hp'][1]);n['visible']=False;self.flight=None;return [*packets,*self._end_cast('flight',0x400)]

    def _maze_clear(self):
        packets=[build_npc_leave(n['actor'])for n in self.kids.values()if n['visible']]
        packets.extend(self.r._notice('琴童全部解决，走到琴旁准备重奏。'));draft=copy.deepcopy(self.r.store.state)
        for actor in self.kids:draft.travel['instance']['hp'].pop(str(actor))
        draft.travel['instance']['dead']=[actor for actor in draft.travel['instance']['dead']if actor not in self.kids]
        self._event('maze-clear',draft)
        for actor in self.kids:self.r.dungeon_units.pop(actor)
        self.kids={};self.mode='concert_ready';self.flight=None;return packets

    def _round_clear(self):
        r=self.r;hp=max(1,self.boss['hp'][0]-self.boss['hp'][1]//10);pair=(hp,self.boss['hp'][1]);draft=copy.deepcopy(r.store.state)
        draft.travel['instance']['hp'][str(self.boss['actor'])]=list(pair)
        packets=[build_unit_powers(self.boss['actor'],hp=pair),*r._notice('本轮五音完成，扣10%最大血量并解一层锁血。')]
        self._event('round-clear',draft);self.boss['hp']=pair;self.locks-=1;self.phase=min(2,3-self.locks);self.mode='listen_wait'if self.locks else'complete'
        self.next_event=r.clock()+5;self.locked=bool(self.locks);self.sequence=[];self.basic=None;self.seat=None;self.substituting=False;return [*packets,*self._end_cast('concert',0x400)]

    def basic_inside(self,p):
        b=self.basic
        return b is not None and self.r.clock()>=b['due']and self.r.attack_provider.inside_windup(b['skill'],b['origin'],p,b['direction'])

    def _finish_basic(self):
        self.basic_count+=1;self.basic=None;self.next_basic=self.r.clock()+3

    def _basic_poll(self,p):
        r=self.r;now=r.clock()
        shangshan=now<npc_shangshan_cast_until(self.boss)
        if shangshan or self._controlled(self.boss['actor']):
            if self.basic:
                job=self.basic
                self._event('basic-cancel');self.basic=None;self.next_basic=now+1
                return [*self._end_cast('basic',0x200),*r._notice('琴魔普攻被打断，不计入第九下。')]
            return []
        if self.basic:
            if now<self.basic['due']:return []
            if not self.basic_inside(p):
                packets=r._notice('已横移避开琴魔普攻。');self._event('basic-miss');self._finish_basic();self.serial+=1;return [*packets,*self._end_cast('basic',0x400)]
            sid=self.basic['skill']
            packets=r._attack(p,environment=QinmoHit(self,self.serial,(self.boss['actor'],),tuple(p),0,skill_id=sid,ordinary_skill=sid))
            if self.basic is None:packets.extend(self._end_cast('basic',0x400))
            return packets
        if now<self.next_basic or self._distance(p,self.boss['physical'])>2500:return []
        sid=self.spec['skills']['basic'][self.basic_count%2];origin=self.boss['physical'];direction=math.atan2(p[1]-origin[1],p[0]-origin[0])
        self._event('basic-open');self.basic=dict(skill=sid,origin=origin,direction=direction,due=r.clock()+1)
        return [self._visual('basic',sid,direction=direction)]

    def relay_due(self):
        return self.mode=='concert' and self.phase==2 and self.revealed>=self.relay_after and not self.relay_done

    def _concert_poll(self,now,p):
        if self.mode=='relay' and now>=self.relay_until:return self._fail('晕眩后无人接手，琴音中断')
        if self.played==len(self.sequence):return self._round_clear()
        if now>=self.due:return self._fail('琴魔重奏超时')
        # 点到本人需等真实位置才能施加控制，等待期间仍要报音并开启末音倒计时。
        if self.relay_due() and (p is not None or self.performer(self.relay_after)!=self.seat):
            if self._controlled(self.boss['actor']):return []
            seat=self.performer(self.relay_after)
            if seat==self.seat:
                r=self.r
                packets=r._attack(p,environment=QinmoHit(self,self.serial,(self.boss['actor'],),tuple(p),0,
                    skill_id=self.spec['skills']['concert'][2],kind='relay'))
                if self.mode!='relay':return packets
            else:
                self._event(f'stun:{seat}')
                self.begin_relay()
                packets=[]
            return packets+self.r._notice(f'第{seat+1}席晕眩，立刻指挥该席替补接手！')
        packets=[]
        if self.revealed<len(self.sequence) and now>=self.next_note:
            number=self.sequence[self.revealed]
            seat=self.performer(self.revealed)
            packets=self.r._notice(f'第{self.revealed+1}音由第{seat+1}席弹'+self.note(number))
            # 新报音排在尚未输入的音后面，不使在途的首音或接力指令失效。
            self._event(f'reveal:{self.revealed}',advance=self.mode!='relay' and self.played==self.revealed)
            self.revealed+=1;self.next_note=now+self.rules['note_interval_seconds']
            if self.revealed==len(self.sequence):self.due=now+self.rules['concert_tail_seconds'][self.phase]
        if self.substituting and now>=self.relay_until and self.played>self.relay_after:
            self.substituting=False
            packets.extend(self.r._notice(f'第{self.performer(self.relay_after)+1}席琴师已醒，换回原琴师。'))
        return packets

    def poll(self,*,position_ready=True):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;now=r.clock()
        s=r._sample() if position_ready else None
        p=s[0] if s else None
        if self.mode=='listen' and now>=self.due:return self._fail('琴魔机关超时')
        if self.mode=='maze':
            if self.flight and self.flight['due']<self.due and now>=self.flight['due']:return self._flight_poll()
            if all(n['hp'][0]<=0 for n in self.kids.values()):return self._maze_clear()
            if now>=self.due:return self._fail('五音迷阵未在20秒内清完')
            return []
        if self.mode in ('concert','relay'):return self._concert_poll(now,p)
        if self.mode=='concert_ready':return []
        if p is None:return []
        if self.started is None:self.started=now
        if self.locks and not self.locked and now>=self.started+.5:
            packets=r._notice('琴魔三层锁血生效；依次完成听音、五音迷阵和重奏。');self._event('lock');self.locked=True;return packets
        if not self.locked and self.locks:return self._basic_poll(p)
        if self.mode=='complete':return self._basic_poll(p)
        if self.pending:return self._ground_poll()
        if not self.pianos:
            self._request('pianos');return []
        if self.mode=='warmup'or self.mode=='listen_wait'and now>=self.next_event:return self._listen()
        if self.basic_count//9>self.maze_rounds:
            if self.mode=='wait_maze':self._request('kids')
            return []
        return self._basic_poll(p)


def attack_options(mid,bid,options):
    if(mid,bid)!=(16004,1):return options
    return [o for o in options if o['skill_id']in resources()['encounters']['16004']['skills']['basic']]
