"""释楼云文档连线、十秒空窗、锁链双笼与全屏；单人载体明确留证。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_npc_stop
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe

MAPS=frozenset((16001,16002))


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/shilouyun.json').read_bytes())
    if data['schema']!='offline-document-shilouyun-v1':raise ValueError('释楼云机制数据版本不符')
    return data


@dataclass(frozen=True)
class ShilouyunHit(HazardHit):
    kind:str='line'

    @property
    def receipt(self):return f'shilouyun:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('释楼云来袭来源已变化')
        if self.kind in('pull','burst','aoe')and m._boss_controlled(self.kind):raise ValueError('释楼云已受控，本招不能完成')
        if not m.hit_inside(self.kind,self.position):raise ValueError('释楼云事件时间或范围已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        q=HazardHit.quote(replace(self,ordinary_skill=0),defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['释楼云文档的离线距离/时间/最大HP比例；原职业保护沿统一来袭事务。']
        if self.kind=='pull':
            if incoming_modifiers is not None:
                from native_career_damage_modifiers import validate_incoming_quote
                validate_incoming_quote(incoming_modifiers,self.skill_id,self.controller.r._npc(),defender)
            block=incoming_modifiers.block_chance_override if incoming_modifiers is not None else 0.
            q['environmental']=False;q['hits'][0].update(block_chance=block,blocked=block>=1)
        return q

    def committed(self):
        m=self.controller;now=m.r.clock()
        if self.receipt not in m.r.context['casts']:raise ValueError('释楼云事件尚未提交')
        m.serial+=1
        if self.kind=='line':m.pair['next_tick']=now+1
        elif self.kind=='circle':m.pair['finished']=True;m.next_pair=now+18;m.pair_round+=1;m.round+=1
        elif self.kind=='pull':m.mode='burst';m.due=now+1.5;m.need_cages=True;m.round+=1
        else:
            if self.kind=='aoe':m.aoe_done=True
            m.mode='idle';m.next_pull=now+25;m.round+=1


class Shilouyun:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.started=None;self.phase=0;self.mode='idle';self.due=0
        self.pair=None;self.pair_round=0;self.pair_done=set();self.next_pair=0
        self.pause_until=None;self.pause_done=False;self.next_pull=0;self.need_cages=False;self.cage_round=0;self.cages={};self.rescue_done=False
        self.aoe_done=False;self.pending=None;self.retry=0
        self.cast=None
        self.boss.setdefault('attack_facts',{})[str(self.spec['skills']['pull'])]=dict(attack_has_control=True,counterable=True)

    def active(self):
        return self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0

    def cleanup(self):
        packets=[build_npc_leave(self.pair['actor'])]if self.pair is not None else[]
        packets.extend(self._end_cast(0x200))
        self.pair=None;self.pending=None;self.cages={};self.mode='idle';return packets

    def _end_cast(self,routine):
        if self.cast is None:return []
        sid,flow=self.cast;self.cast=None
        return [build_cast_visual_probe(sid,self.boss['actor'],flow,routine=routine)]

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def _distance(self,p,q):return math.dist(p[:3],q[:3])if p[3]==q[3]else math.inf

    def _boss_controlled(self,kind):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return (bool(e and e.controlled(self.boss['actor'],include_npc_suppression=False))
                or kind in ('burst','aoe') and self.r.clock()<npc_shangshan_cast_until(self.boss))

    def _event(self,tag,draft=None):
        r=self.r;receipt=f'shilouyun:{self.token}:{tag}'
        if receipt in r.context['casts']:raise ValueError('释楼云机关事件已结算')
        if draft is None:draft=copy.deepcopy(r.store.state)
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft)

    def project(self,combatant):
        if not self.active()or combatant.actor_id!=self.boss['actor']or'shilouyun-document'in combatant.adapter_notes:return combatant
        floor=combatant.max_hp*85//100 if len(self.pair_done)<2 else combatant.max_hp*70//100 if not self.rescue_done else combatant.max_hp*40//100 if not self.aoe_done else 0
        return replace(combatant,hp_floor=min(combatant.hp,floor),adapter_notes=(*combatant.adapter_notes,'shilouyun-document'))

    def state(self):
        if not self.active()or self.started is None:return None
        now=self.r.clock();text='单人同伴投影：同性拉开12米解线，异性6秒内靠近4米。'
        if self.pair is not None and not self.pair['finished']:
            p=self.pair;text+=(' 当前同性连线'if p['relation']=='same'else' 当前异性粉圈')+f'；余{max(0,p["deadline"]-now):.1f}秒。'
        if self.pause_until is not None and not self.pause_done:text+=f' 阶段停手空窗余{max(0,self.pause_until-now):.1f}秒。'
        if self.mode=='pull':text+=f' 锁链吸附余{max(0,self.due-now):.1f}秒，解控散开！'
        if self.mode=='burst':text+=f' 近身爆发余{max(0,self.due-now):.1f}秒，离开8米。'
        if self.mode=='aoe':text+=f' 全屏攻击余{max(0,self.due-now):.1f}秒，判定时保持腾空！'
        for n in self.cages.values():text+=f' {n["captive"]}：'+({'trapped':f'笼中生命{n["captive_hp"]}%，击破其牢笼救援','rescued':'已救出','dead':'已阵亡'}[n['captive_state']])+'。'
        return dict(token=self.token,round=self.round,title='释楼云 · 连线与双笼',text=text,operations=[])

    def interact(self,operation,token,round_id,command_id):raise ValueError('释楼云机关需要实际走位或攻击牢笼')

    def _hold(self):
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();step=b['step']
        if step:
            f=max(0,min(1,(r.clock()-step['begin'])/(step['end_at']-step['begin'])))
            b['physical']=tuple(step['start'][i]+f*(step['end'][i]-step['start'][i])for i in range(3))+(step['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+f*(step['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None
        return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians'])]

    def _open(self,kind):
        sid=self.spec['skills'][kind];flow=(self.r.flow+1)&65535
        visual=build_cast_visual_probe(sid,self.boss['actor'],flow,routine=0x21)
        self._event(f'open:{kind}:{self.round}');self.mode=kind;self.due=self.r.clock()+(1 if kind=='pull'else 3);self.round+=1
        self.r.flow=flow;self.cast=(sid,flow)
        return [*self._hold(),visual,*self.r._notice('锁链拉人：准备解控，随后离开首领8米并击破两个同伴牢笼。'if kind=='pull'else'释楼云全屏一击：没有地面安全区，判定时保持腾空！')]

    def _air(self):
        r=self.r;sample=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if sample is None:return None
        from native_air_fact import project
        return project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),sample).get('original_native_is_air')

    def hit_inside(self,kind,p):
        now=self.r.clock()
        if kind in('line','circle'):
            n=self.pair
            if n is None or n['finished']:return False
            distance=self._distance(p,n['physical'])
            if kind=='line':return n['relation']=='same'and now<n['deadline']and now>=n['next_tick']and distance<1200
            return n['relation']=='different'and now>=n['deadline']and distance>400
        if self.mode!=kind or now<self.due:return False
        if kind=='aoe':return self._air()is not True
        return self._distance(p,self.boss['physical'])<=800 if kind=='burst'else p[3]==self.boss['physical'][3]

    def _hit(self,kind,p):
        r=self.r;percent={'line':5,'circle':80,'pull':0,'burst':60,'aoe':120}[kind]
        sid=self.spec['skills']['link'if kind in('line','circle')else kind]
        before=self.serial
        packets=r._attack(p,environment=ShilouyunHit(self,self.serial,(self.boss['actor'],),tuple(p),min(2**31-1,r.store.state.powers[0][1]*percent//100),skill_id=sid,ordinary_skill=sid if kind=='pull'else 0,kind=kind))
        if self.serial!=before and kind in('pull','burst','aoe'):packets.extend(self._end_cast(0x400))
        return packets

    def _impact(self,kind,p):
        if self._boss_controlled(kind):raise ValueError('释楼云已受控，本招不能完成')
        if self.mode!=kind or self.r.clock()<self.due:raise ValueError('释楼云尚未到判定时间')
        if self.hit_inside(kind,p):return self._hit(kind,p)
        self._event(f'avoid:{kind}:{self.serial}');self.serial+=1;self.mode='idle';self.round+=1;self.next_pull=self.r.clock()+25
        if kind=='aoe':self.aoe_done=True
        return self._end_cast(0x400)+self.r._notice('全屏判定时原生腾空，已避开本场这一击。'if kind=='aoe'else'已离开锁链近身爆发范围。')

    def _request(self,kind):
        if self.pending or self.r.clock()<self.retry:return
        r=self.r;sample=r._sample()
        if sample is None:return
        if kind=='pair':
            relation='same'if self.pair_round%2==0 else'different';p=sample[0];points=[dict(key=f'shilou:{self.token}:pair:{self.pair_round}',x=round(p[0]+(400 if relation=='same'else 1400)),y=round(p[1]),layer=p[3])]
        else:
            relation=None;p=self.boss['physical'];points=[dict(key=f'shilou:{self.token}:cage:{self.cage_round}:{i}',x=round(p[0]+(600 if i==0 else-600)),y=round(p[1]),layer=p[3])for i in range(2)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,relation=relation,points=points,ticket=ticket,answer=None,deadline=r.clock()+2)
        else:self.retry=r.clock()+1

    def _ground_poll(self):
        r=self.r;q=self.pending
        if q is None:return []
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer'];now=r.clock()
        if answer is None and now<q['deadline']:return []
        rows={p['key']:p for p in(answer or{}).get('points',())if p.get('ok')};valid=answer is not None and now<=q['deadline']and answer.get('scene',r.scene)==r.scene
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('wire_z','physical_z')):valid=False;break
        if not valid:self.pending=None;self.retry=now+1;return []
        nodes=[];packets=[]
        for i,p in enumerate(q['points']):
            spec=self.spec['partner']if q['kind']=='pair'else self.spec['cages'][i];a=spec['attributes'];v=rows[p['key']]
            wire=(p['x'],p['y'],round(v['wire_z']),p['layer']);physical=(p['x'],p['y'],v['physical_z'],p['layer']);actor=(2<<48)|int.from_bytes(hashlib.sha256(p['key'].encode()).digest()[:6],'big')
            name=('同性'if q['relation']=='same'else'异性')+'同伴投影（离线）'if q['kind']=='pair'else('主T'if i==0 else'治疗')+'同伴牢笼（离线）'
            hp=int(a['nMAX_HP']);dp=int(a['nMAX_DINGLI']);row=dict(boss_id=2,template_id=int(a['dwNpcID']),name=name,level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
            n=dict(row=row,actor=actor,hp=(hp,hp),dingli=(dp,dp),physical=physical,wire=wire,spawn_physical=physical,spawn_wire=wire,step=None,
                aggro=True,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=now,target_is_boss=False,enemy=True,visible=True,service=False,
                owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='server-authored offline cage spawn')
            if q['kind']=='pair':n.update(relation=q['relation'],deadline=now+(12 if q['relation']=='same'else 6),next_tick=now+1,finished=False)
            else:n.update(captive='主T同伴'if i==0 else'治疗同伴',captive_hp=100,captive_state='trapped',next_tick=now+1)
            packets.append(build_npc_spawn(NpcSpawn(actor,row['template_id'],*wire[:3],layer=wire[3],name=name,level=row['level'],hp=n['hp'],camp=int(a['dwGang']),nature=int(a['dwAttitude']))))
            if q['kind']=='cages':packets.append(build_unit_powers(actor,hp=n['hp'],dingli=n['dingli']))
            nodes.append(n)
        draft=copy.deepcopy(r.store.state)
        if q['kind']=='cages':
            for n in nodes:draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp'])
        self._event(f'spawn:{q["kind"]}:{self.pair_round if q["kind"]=="pair"else self.cage_round}',draft)
        if q['kind']=='pair':self.pair=nodes[0]
        else:self.cages={n['actor']:n for n in nodes};r.dungeon_units.update(self.cages);self.cage_round+=1;self.need_cages=False
        self.pending=None;self.round+=1
        return packets

    def _pair_poll(self,p):
        n=self.pair;now=self.r.clock()
        if n is None:return []
        if n['finished']:
            packets=[build_npc_leave(n['actor'])];self._event(f'pair-leave:{n["actor"]}');self.pair=None;return packets
        distance=self._distance(p,n['physical']);success=now<n['deadline']and distance>=1200 if n['relation']=='same'else distance<=400
        if success or n['relation']=='same'and now>=n['deadline']:
            packets=[build_npc_leave(n['actor'])];self._event(f'pair-end:{self.pair_round}')
            if success:self.pair_done.add(n['relation'])
            self.pair=None;self.pair_round+=1;self.next_pair=now+18;self.round+=1;return packets
        kind='line'if n['relation']=='same'else'circle'
        return self._hit(kind,p)if self.hit_inside(kind,p)else[]

    def _cage_poll(self):
        r=self.r;now=r.clock();updates=[];packets=[];draft=copy.deepcopy(r.store.state)
        for n in self.cages.values():
            if n['captive_state']!='trapped':continue
            if n['hp'][0]<=0:
                updates.append((n,n['captive_hp'],'rescued'));packets.append(build_npc_leave(n['actor']))
            elif now>=n['next_tick']:
                hp=max(0,n['captive_hp']-5);state='trapped'if hp else'dead';updates.append((n,hp,state))
                if not hp:
                    packets.append(build_npc_leave(n['actor']));draft.travel['instance']['hp'][str(n['actor'])]=[0,n['hp'][1]]
                    draft.travel['instance']['dead'].append(n['actor'])
        if not updates:return []
        self._event(f'captive:{self.serial}',draft);self.serial+=1
        for n,hp,state in updates:
            n['captive_hp']=hp;n['captive_state']=state;n['next_tick']=now+1
            if state!='trapped':n['visible']=False;n['hp']=(0,n['hp'][1])
        if all(n['captive_state']!='trapped'for n in self.cages.values()):
            if all(n['captive_state']=='rescued'for n in self.cages.values()):self.rescue_done=True
            self.next_pull=max(self.next_pull,now+25)
        self.round+=1;return packets

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;sample=r._sample()
        if sample is None:return []
        now=r.clock();p=sample[0];packets=[]
        if self.started is None:self.started=now
        if self.pending:
            packets.extend(self._ground_poll())
            if packets:return packets
        packets.extend(self._cage_poll())
        if packets:return packets
        packets.extend(self._pair_poll(p))
        if packets or not self.active():return packets
        if self.phase==0 and self.boss['hp'][0]*100<=self.boss['hp'][1]*85 and len(self.pair_done)==2:
            self._event('pause-start');self.phase=1;self.pause_until=now+10;self.round+=1;packets.extend(self._hold())
        if self.pause_until is not None and not self.pause_done:
            if now<self.pause_until:return packets
            self._event('pause-end');self.pause_done=True;self.next_pull=now;self.round+=1
        stage=sum(self.boss['hp'][0]*100<=self.boss['hp'][1]*cut for cut in(85,70,50,20))
        if self.pause_done and stage>self.phase:self._event(f'phase:{stage}');self.phase=stage;self.round+=1
        if self.need_cages and not self.pending:self._request('cages')
        if self._boss_controlled(self.mode):
            if self.mode!='idle':
                kind=self.mode
                self._event(f'controlled:{self.round}');self.mode='idle';self.next_pull=now+5;self.round+=1
                if kind=='pull':r.document_control.ground=None
                packets.extend(self._end_cast(0x200))
            return packets
        if self.mode!='idle':
            if now>=self.due:packets.extend(self._hit('pull',p)if self.mode=='pull'else self._impact(self.mode,p))
            return packets
        if self.pause_done and self.boss['hp'][0]*100<=self.boss['hp'][1]*40 and not self.aoe_done:
            return packets if self._boss_controlled('aoe') else packets+self._open('aoe')
        if self.pause_done and now>=self.next_pull and not self.need_cages and not any(n['captive_state']=='trapped'for n in self.cages.values()):return [*packets,*self._open('pull')]
        if self.pair is None and now>=self.next_pair and not self.pending:self._request('pair')
        return packets


def attack_options(mid,bid,options):
    if mid not in MAPS or bid!=2:return options
    return [o for o in options if o['skill_id']in resources()['encounters'][str(mid)]['rotation']]
