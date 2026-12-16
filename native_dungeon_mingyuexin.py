"""朝天宫明月心：原实体与明确的单人剑阵、七叶、悲煞和七眼规则。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_npc_walk_speed,_npc_ground_path
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe

ELEMENTS=('wind','fire','water','thunder')
NAMES=dict(wind='承影',fire='轩辕',water='龙渊',thunder='赤宵')
JOB_NAMES=dict(basic='剑气',flower='双生花',full='全场剑气',fan='前方扇斩',heart='心剑',rose='蔷薇',qyl='七叶莲华',root='束缚',**{'element-water':'龙渊直线','element-thunder':'赤宵落点'})

def saved_actors(q):
    return set(q['swords'].values())|{a for pair in q['pairs']for a in pair.values()}


def validate_saved(q,ctx):
    flags={'elements','aligned','gathered'}
    numbers={'phase','stacks','stack_ms','rose_ms','flower_ms','heart_ms','vulnerability','vulnerable_ms',
             'pair_ms','anchor_ms','cycle_ms','rage','enhanced_done','cloth_ms'}
    if ((ctx['map_id'],ctx['plane_id'])not in ((11600,512000),(11601,512001))
            or type(q)is not dict or set(q)!=flags|numbers|{'swords','pairs','deaths','cycle'}):
        raise ValueError('明月心存档或地图不符')
    challenge=ctx['map_id']==11601
    if (any(type(q[k])is not bool for k in flags)or any(type(q[k])is not int or q[k]<0 for k in numbers)
            or q['phase']>(4 if challenge else 2)or q['stacks']>=10 or q['enhanced_done']>q['rage']
            or q['cycle']not in ('p1','qyl','wind','full-warning','fan-warning','safe','next')):
        raise ValueError('明月心阶段、计时或层数不符')
    if (type(q['swords'])is not dict or q['swords']and set(q['swords'])!=set(ELEMENTS)
            or type(q['pairs'])is not list or len(q['pairs'])>(2 if challenge else 0)
            or any(type(pair)is not dict or set(pair)!={'bei','sha'}for pair in q['pairs'])
            or any(type(a)is not int for group in [q['swords'],*q['pairs']]for a in group.values())
            or not q['pairs']and (q['pair_ms']or q['aligned'])or q['gathered']and not q['aligned']):
        raise ValueError('明月心四剑或悲煞分组不符')
    actors=saved_actors(q)
    if len(actors)!=len(q['swords'])+2*len(q['pairs'])or any(str(a)not in ctx['hp']for a in actors):
        raise ValueError('明月心附属单位气血不符')
    dead={str(a)for pair in q['pairs']for a in pair.values()if a in ctx['dead']}
    if type(q['deaths'])is not dict or set(q['deaths'])!=dead:
        raise ValueError('悲煞死亡与掩体记录不符')
    for row in q['deaths'].values():
        if (type(row)is not list or len(row)!=5 or type(row[0])is not int or row[0]<=0
                or any(type(v)not in(int,float)or not math.isfinite(v)for v in row[1:4])or type(row[4])is not int):
            raise ValueError('悲煞死亡时间或位置不符')


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/mingyuexin.json').read_bytes())
    if data['schema']!='offline-document-mingyuexin-v1':raise ValueError('明月心机制数据版本不符')
    return data

@dataclass(frozen=True)
class MingyuexinHit(HazardHit):
    kind:str='qyl'
    job_id:int=0
    sampled_at:float|None=None

    @property
    def receipt(self):return f'mingyuexin:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('明月心来袭来源已变化')
        if not self.actors or self.actors!=m.contacts(self.kind,self.position,self.job_id,self.sampled_at):raise ValueError('明月心来袭范围或时点已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();m=self.controller
        if self.kind in('basic','flower','full','fan'):
            from native_dungeon_damage import quote_npc_attack,POLICY
            data=m.r._npc_data();node=copy.deepcopy(data['nodes'][str(self.skill_id)])
            node['selection'].update(distanceMin=0,distanceMax=100000,range=100000)
            node['fields']['m_fLifeDamageFactor']*=1+.1*m.rage
            q=quote_npc_attack(self.skill_id,m.r._npc(),defender,policy=POLICY,rng=m.r.rng,catalog_data=dict(data,nodes={**data['nodes'],str(self.skill_id):node}),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            if not self.ordinary_skill:
                from native_dungeon_hazard import POLICY as ENV
                q.update(arithmetic_policy=q['policy'],policy=ENV,environmental=True)
            q.update(document_receipt=self.receipt,hazard_actors=self.actors)
            return q
        q=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['明月心已明确的离线百分比伤害；愤怒按1+0.1*层线性增长，原职业防御由既有来袭事务处理。']
        return q

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('明月心来袭尚未成功提交')
        m.serial+=1;m._resolved(self.kind,self.job_id,self.actors)

class Mingyuexin:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])];self.rules=resources()['runtime_rules'];self.v=self.rules['offline_values'];self.challenge=runtime.context['map_id']==11601
        self.token=uuid.uuid4().hex;self.round=0;self.serial=1;self.phase=0;self.failed=False;self.closed=False;self.started=None
        self.events=((90,'swords'),(80,'pair'),(60,'p2pair'),(50,'enhance'))if self.challenge else((90,'swords'),(60,'p2'))
        self.pending=None;self.query_serial=0;self.retry=0;self.ground={};self.mode='idle';self.spawn_serial=0
        self.swords={};self.sword_layers=0;self.next_stack=0;self.element_pending=False;self.sword_done=False
        self.puppets={};self.pair_wave=0;self.pair_deadline=math.inf;self.pair_active=False;self.pair_damage=False;self.pair_initial={};self.deaths={};self.corpses={};self.pair_complete=0;self.align_used=False
        self.objects={};self.eyes={};self.next_contact=0;self.event_serial=0;self.last_player=None;self.last_player_at=None
        self.jobs={};self.job_serial=0;self.next_basic=math.inf;self.next_heart=math.inf;self.next_flower=math.inf;self.rose_done=False
        self.vulnerability=0;self.vulnerability_until=0
        self.p2=False;self.enhanced=False;self.rage=0;self.qyl_completed=0;self.enhanced_completed=0;self.cycle_anchor=None;self.next_qyl=math.inf;self.cycle_stage=None;self.cycle_due=math.inf;self.safe_until=0
        self.cloth_step=0;self.cloth_started=None;self.cloth_until=0;self.cloth_lease=0;self.cloth_ready=0;self.cloth_done=False;self.cloth_sixth_at=math.inf
        self.third=None;self.roll=None;self.seen={}
        if 'mingyuexin'in runtime.context:
            q=runtime.context['mingyuexin'];self.phase=q['phase'];self.mode='restoring';self.boss['aggro']=True
            self.sword_layers=q['stacks'];self.element_pending=q['elements']
            self.pair_wave=len(q['pairs']);self.pair_active=bool(q['pair_ms']);self.pair_complete=self.pair_wave-int(self.pair_active)
            self.align_used=q['aligned'];self.enhanced=self.challenge and self.phase==4
            self.p2=q['cycle']!='p1';self.rage=self.qyl_completed=q['rage'];self.enhanced_completed=q['enhanced_done']
            self.vulnerability=q['vulnerability']

    def _stamp(self,seconds=0):
        return round((self.r.store.wall_clock()+seconds)*1000)

    def _when(self,stamp):
        return self.r.clock()+(stamp/1000-self.r.store.wall_clock())

    def active(self):return not self.closed and self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0 and not self.failed
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def _near(self,p,q,d):return p[3]==q[3]and abs(p[2]-q[2])<=self.v['vertical_tolerance_cm']and math.dist(p[:2],q[:2])<=d
    def _controlled(self,actor):
        entry=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(entry and entry.controlled(actor))or actor==self.r.mall.actor and self.r.clock()<self.r.document_control.stagger_until

    def _event(self,tag,draft=None,**progress):
        r=self.r
        if draft is None:draft=copy.deepcopy(r.store.state)
        receipt=f'mingyuexin:{self.token}:event:{self.event_serial}:{tag}'
        if receipt in r.context['casts']:raise ValueError('明月心事件重复提交')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        if progress:draft.travel['instance'].setdefault('mingyuexin',{}).update(progress)
        r._commit(draft);self.event_serial+=1
        if tag in ('heart-open','pair-spawn','pair-complete','pair-align','phase:p2','cloth-expire')or tag.startswith(('guard:','cloth:')):self.round+=1

    def project(self,c):
        if not self.active()or'mingyuexin-document'in c.adapter_notes:return c
        change={}
        if c.actor_id==self.boss['actor']:
            floor=c.max_hp*self.events[self.phase][0]//100 if self.phase<len(self.events)else 0
            if self.phase==0:floor=c.max_hp*(80 if self.challenge else 60)//100
            locked=self.mode!='idle'or any(n['hp'][0]>0 for n in self.swords.values())or self.pair_active
            if locked:floor=c.hp
            elif self.p2 and(self.qyl_completed==0 or self.enhanced and self.enhanced_completed==0):floor=max(floor,1)
            change['hp_floor']=min(c.hp,floor)
        elif c.actor_id==self.r.mall.actor:
            s=c.stats;factor=1+.05*self.sword_layers
            change['stats']=replace(s,external_attack=tuple(v*factor for v in s.external_attack),internal_attack=tuple(v*factor for v in s.internal_attack),typed_attack={k:v*factor for k,v in s.typed_attack.items()})
        else:return c
        return replace(c,adapter_notes=(*c.adapter_notes,'mingyuexin-document'),**change)

    def prepare_death(self,draft,node):
        if node['actor']==self.boss['actor']:
            ctx=draft.travel['instance'];aux=set(self.r.dungeon_units)-{self.boss['actor']}
            if 'mingyuexin'in ctx:aux.update(saved_actors(ctx.pop('mingyuexin')))
            for actor in aux:ctx['hp'].pop(str(actor),None)
            ctx['dead']=[actor for actor in ctx['dead']if actor not in aux]
            return
        if node['actor']not in self.puppets:return
        receipt=f'mingyuexin:{self.token}:death:{node["actor"]}'
        ctx=draft.travel['instance'];ctx['casts']=(ctx['casts']+[receipt])[-256:]
        ctx['mingyuexin']['deaths'][str(node['actor'])]=[self._stamp(),*self._position(node,self.r.clock())[0]]

    def store_committed(self):
        if self.closed or not self.puppets:return
        ctx=self.r.context
        present={a for a in self.puppets if str(a)in ctx['hp']}
        # 首领重置先整体移除辅怪持久状态，再调用旧控制器的 cleanup。
        if not present and not any(a in ctx['dead']for a in self.puppets):return
        if len(present)!=len(self.puppets):raise ValueError('悲煞持久状态只移除了部分实体')
        now=self.r.clock()
        for actor,n in self.puppets.items():
            hp=ctx['hp'][str(actor)][0]
            if hp<self.pair_initial[actor]:self.pair_damage=True
            if actor in ctx['dead']and hp==0 and actor not in self.deaths:
                receipt=f'mingyuexin:{self.token}:death:{actor}'
                if receipt not in ctx['casts']:raise ValueError('悲煞死亡缺少真实伤害提交凭据')
                self.deaths[actor]=now;self.corpses[actor]=dict(actor=actor,physical=tuple(ctx['mingyuexin']['deaths'][str(actor)][1:]),wave=self.pair_wave)

    def _air(self):
        r=self.r;sample=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if sample is None:return None
        from native_air_fact import project
        return project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),sample).get('original_native_is_air')

    def accepted(self,key,cast):
        r=self.r;entry=getattr(r.c.active[0],'entry_skills',None)
        from native_roll_completion import ROLLS
        if not self.active()or entry is None or key[0]not in ROLLS|{1101391}or r.casts.get(key)is not cast or not cast['charged']or not cast['accepted']or self.seen.get(key)==id(cast):return []
        if cast['instance']!=r.instance or cast['scene']!=r.scene or cast.get('entry_controller')!=id(entry)or cast.get('entry_generation')!=entry.generation:return []
        phases=[(raw,p)for raw,p in entry.issued.items()if p['root']==key[0]and p['flow']==key[1]and p['kind']=='default'and p.get('done')and entry.authorize(raw)is p]
        if not phases:return []
        raw,phase=phases[-1]
        if f'entry:{cast["entry_prefix"]}:{phase["ordinal"]}:{phase["skill"]}'not in r.context['casts']:return []
        if key[0]==1101391:
            if'native45_committed_at'not in phase:return []
            at=phase['native45_committed_at']
        else:
            if'ground_roll_committed_at'not in phase or phase['ground_roll_scope']!=entry.scope:return []
            at=phase['ground_roll_committed_at']
        proof=dict(owner=entry,generation=entry.generation,phase=phase,packet=raw,at=at,created=cast['created'])
        if key[0]==1101391:self.third=proof
        elif self.cloth_step==6 and cast['created']>=self.cloth_sixth_at:self.roll=proof
        self.seen[key]=id(cast)
        while len(self.seen)>256:del self.seen[next(iter(self.seen))]
        return []

    def _proof(self,proof,opened,seconds):
        entry=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(proof and entry is proof['owner']and entry.generation==proof['generation']and entry.authorize(proof['packet'])is proof['phase']and proof['at']>=opened and 0<=self.r.clock()-proof['at']<=seconds)

    def _cloth(self):return self.cloth_started is not None and self.r.clock()<min(self.cloth_until,self.cloth_lease)

    def _node(self,kind,key,p,w):
        template=self.spec['kinds'][kind];a=self.spec['npcs'][str(template)]['attributes'];hp=int(a['nMAX_HP']);dp=int(a['nMAX_DINGLI'])
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{key}'.encode()).digest()[:6],'big');enemy=kind.startswith(('sword_','puppet_'))and kind!='sword_array'
        name='铁舞天衣阵眼（离线）'if kind=='cloth_eye'else a.get('szName')or kind
        row=dict(boss_id=4,template_id=template,name=name,level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=w[0],y=w[1],z=w[2],layer=w[3]))
        return dict(actor=actor,row=row,hp=(hp,hp),dingli=(min(dp,int(a.get('nINIT_DINGLI',dp))),dp),kind=kind,physical=p,wire=w,spawn_physical=p,spawn_wire=w,step=None,aggro=False,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=0,target_is_boss=False,enemy=enemy,visible=True,service=not enemy,owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='明月心已确认地形',next_damage=0)

    def _spawn(self,node):
        a=node['row']['original_definition']['attributes'];w=node['wire']
        return build_npc_spawn(NpcSpawn(node['actor'],node['row']['template_id'],*w[:3],layer=w[3],name=node['row']['name'],level=node['row']['level'],hp=node['hp'],camp=int(a['dwGang']),nature=int(a['dwAttitude'])))

    def _request(self,kind,layout,*,origins=None):
        r=self.r
        if self.pending is not None or r.clock()<self.retry:return
        points=[dict(key=f'mingyuexin:{self.token}:{self.query_serial}:{i}',x=round(v['x']),y=round(v['y']),layer=v['layer'])for i,v in enumerate(layout)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,layout=layout,points=points,ticket=ticket,answer=None,deadline=r.clock()+2,origins=origins or{});self.query_serial+=1
        else:self.retry=r.clock()+1

    def _cancel_pending(self):
        if self.pending and self.pending['answer']is None:self.r.terrain.cancel_height(self.pending['ticket'])
        self.pending=None

    def _layout_request(self):
        layout=[dict(self.spec['boss_point'],owner='boss')]+[dict(v,owner='cloth:'+str(i))for i,v in enumerate(self.spec['cloth_points'])]
        if self.challenge:layout.append(dict(self.spec['pair_center_point'],owner='pair-center'))
        if 'mingyuexin'in self.r.context:
            q=self.r.context['mingyuexin']
            for k in q['swords']:layout.append(dict(self.spec['sword_points'][k],owner=k))
            if q['pairs']:
                center=self.spec['pair_center_point']
                for i,k in enumerate(('bei','sha')):
                    layout.append(dict(self.spec['puppet_points'][k],owner=k))
                    if q['aligned']:layout.append(dict(owner='seek:'+k,x=center['x'],y=center['y']+(-150 if i==0 else 150),layer=center['layer']))
        self._request('layout',layout)

    def _restore_layout(self,ground):
        r=self.r;ctx=r.context;packets=[];swords={};puppets={}
        if 'mingyuexin'not in ctx:
            self._event('layout',phase=0,swords={},stacks=0,stack_ms=0,elements=False,rose_ms=self._stamp(10),
                        heart_ms=0,flower_ms=0,vulnerability=0,vulnerable_ms=0,pairs=[],pair_ms=0,deaths={},
                        aligned=False,gathered=False,cycle='p1',cycle_ms=0,anchor_ms=0,rage=0,enhanced_done=0,cloth_ms=0)
            self.started=r.clock();self.next_basic=self.started+4
            return packets
        q=ctx['mingyuexin']
        for k,a in q['swords'].items():
            n=self._node('sword_'+k,'sword:'+k,*ground[k]);n['actor']=a;swords[k]=n
        if q['pairs']:
            for k,a in q['pairs'][-1].items():
                spot='seek:'+k if q['gathered']else k
                n=self._node('puppet_'+k,'pair:'+k,*ground[spot]);n['actor']=a;puppets[a]=n
                if q['aligned']and not q['gathered']and a not in ctx['dead']:
                    n.update(seek=ground['seek:'+k][0],speed=self.v['puppet_gather_speed_cm_s'],mobile=True)
        for n in [*swords.values(),*puppets.values()]:
            a=n['actor'];n['hp']=tuple(ctx['hp'][str(a)]);n['visible']=n['hp'][0]>0
            if n['visible']:
                packets.extend((self._spawn(n),build_unit_powers(a,hp=n['hp'],dingli=n['dingli'])))
                if n.get('mobile'):packets.append(build_npc_walk_speed(a,n['speed']))
        self._event('layout')
        self.swords=swords;self.puppets=puppets
        self.sword_done=bool(swords)and all(not n['hp'][0]for n in swords.values())
        self.pair_initial={a:n['hp'][1]for a,n in puppets.items()}
        self.pair_damage=any(n['hp'][0]<n['hp'][1]for n in puppets.values())
        if self.pair_active:self.pair_deadline=self._when(q['pair_ms'])
        for wave,pair in enumerate(q['pairs'],1):
            for a in pair.values():
                if a not in ctx['dead']:continue
                stamp,*p=q['deaths'][str(a)]
                self.deaths[a]=self._when(stamp);self.corpses[a]=dict(actor=a,physical=tuple(p),wave=wave)
        r.dungeon_units.update({n['actor']:n for n in [*swords.values(),*puppets.values()]})
        self.mode='idle';self.rose_done=not q['rose_ms'];self.started=r.clock()if self.rose_done else self._when(q['rose_ms'])-10
        self.vulnerability_until=self._when(q['vulnerable_ms']);self.next_stack=self._when(q['stack_ms'])
        self.cloth_ready=self._when(q['cloth_ms'])
        if self.p2:
            self.cycle_anchor=self._when(q['anchor_ms']);self.cycle_due=self._when(q['cycle_ms'])
            if q['cycle']=='qyl':self.next_qyl=self.cycle_due
            else:self.cycle_stage=q['cycle']
            if self.cycle_stage=='safe':self.safe_until=self.cycle_due
        else:
            self.next_basic=r.clock()+4
            if swords:self.next_heart=self._when(q['heart_ms']);self.next_flower=self._when(q['flower_ms'])
        return packets

    def _ground_poll(self):
        r=self.r;q=self.pending;now=r.clock()
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')};heights={k:p[2]for k,p in q['origins'].items()};valid=answer is not None and now<=q['deadline']and answer.get('scene')==r.scene
        for point,layout in zip(q['points'],q['layout']):
            v=rows.get(point['key']);owner=layout['owner']
            if v is None or(v['x'],v['y'],v.get('layer'))!=(point['x'],point['y'],point['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('physical_z','wire_z')):valid=False;break
            if owner in heights:
                if abs(v['physical_z']-heights[owner])>80:valid=False;break
                heights[owner]=v['physical_z']
        if q['kind']=='move':valid=valid and all(a in self._moving()and self._moving()[a]['physical']==p and self._moving()[a]['step']is None for a,p in q['origins'].items())
        if q['kind']=='align':valid=valid and self.pair_active and now<self.pair_deadline and not self.align_used and all(n['hp'][0]>0 for n in self.puppets.values())
        if not valid:
            self._cancel_pending();self.retry=now+1
            return r._notice('合击位置核验失败，未改变悲煞气血。')if q['kind']=='align'else []
        ps=[(p['x'],p['y'],rows[p['key']]['physical_z'],p['layer'])for p in q['points']];ws=[(p['x'],p['y'],round(rows[p['key']]['wire_z']),p['layer'])for p in q['points']];kind=q['kind'];packets=[]
        if kind=='layout':
            eyes={int(v['owner'].split(':')[1]):self._node('cloth_eye',v['owner'],p,w)for v,p,w in zip(q['layout'],ps,ws)if v['owner'].startswith('cloth:')}
            for i,n in eyes.items():n['row']['name']=f'铁舞天衣·{i+1}眼（离线）';packets.append(self._spawn(n))
            ground={v['owner']:(p,w)for v,p,w in zip(q['layout'],ps,ws)}
            packets.extend(self._restore_layout(ground));self.eyes=eyes;self.ground=ground
            packets.extend(r._notice('明月心：90%四剑，60%七叶。机关交互显示实际坐标；七眼与合击为单人替代。'))
        elif kind=='swords':
            nodes={v['owner']:self._node(v['kind'],f'sword:{v["owner"]}',p,w)for v,p,w in zip(q['layout'],ps,ws)};draft=copy.deepcopy(r.store.state)
            for n in nodes.values():draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp']);packets.extend((self._spawn(n),build_unit_powers(n['actor'],hp=n['hp'],dingli=n['dingli'])))
            self._event('swords-spawn',draft,phase=self.phase+1,swords={k:n['actor']for k,n in nodes.items()},heart_ms=self._stamp(15),flower_ms=self._stamp(20))
            self.swords=nodes;r.dungeon_units.update({n['actor']:n for n in nodes.values()});self.mode='idle';self.phase+=1;self.next_flower=r.clock()+20;self.next_heart=r.clock()+15
            packets.extend(r._notice('四剑已现：3米内每秒一层剑意，每层增伤5%；10层触发四种可躲机关，实际击破四剑解除护盾。'))
        elif kind=='pair':
            nodes={v['owner']:self._node('puppet_'+v['owner'],f'pair:{self.pair_wave}:{v["owner"]}',p,w)for v,p,w in zip(q['layout'],ps,ws)};draft=copy.deepcopy(r.store.state)
            for n in nodes.values():draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp']);packets.extend((self._spawn(n),build_unit_powers(n['actor'],hp=n['hp'],dingli=n['dingli'])))
            progress=draft.travel['instance']['mingyuexin']
            progress['pairs'].append({k:n['actor']for k,n in nodes.items()})
            if self.pair_wave==1:progress.update(cycle='qyl',anchor_ms=self._stamp(),cycle_ms=self._stamp(),elements=False)
            self._event('pair-spawn',draft,phase=self.phase+1,pair_ms=self._stamp(30),aligned=False,gathered=False)
            self.puppets={n['actor']:n for n in nodes.values()};self.pair_initial={a:n['hp'][0]for a,n in self.puppets.items()};r.dungeon_units.update(self.puppets)
            self.pair_active=True;self.pair_damage=False;self.align_used=False;self.pair_deadline=r.clock()+30;self.pair_wave+=1;self.phase+=1;self.mode='idle'
            if self.pair_wave==2:packets.extend(self._p2_start())
            packets.extend(r._notice('悲、煞各400万气血：30秒内击破，两具死亡差不得超过2秒；先攻击，再到合击点3米内对齐气血。'))
        elif kind=='flowers':
            nodes=[self._node('flower',f'flower:{self.spawn_serial}:{i}',p,w)for i,(p,w)in enumerate(zip(ps,ws))];packets=[self._spawn(n)for n in nodes]
            self._event('flowers-spawn',flower_ms=self._stamp(20));self.spawn_serial+=1;self.next_flower=r.clock()+20
            for n in nodes:self.objects[n['actor']]=dict(n,expires=math.inf,mobile=False,hazard='flower')
            self._job('flower',80853,2,centers=ps,actors=tuple(n['actor']for n in nodes),opened=r.clock());packets.extend(r._notice('双花2秒后绽放：本次真实付费三段跳，并在判定时保持腾空。'))
        elif kind in('wind-darts','elements'):
            nodes=[]
            for i,(v,p,w)in enumerate(zip(q['layout'],ps,ws)):
                n=self._node(v['kind'],f'object:{self.spawn_serial}:{i}',p,w);n.update(mobile=v.get('mobile',False),hazard=v['hazard'],expires=now+v['lifetime'],direction=v.get('direction'),distance=0.,hit=False,speed=v.get('speed',0),last_sample=now,active_after=now+(2 if kind=='elements'else 0),next_damage=now+(2 if kind=='elements'else 0))
                nodes.append(n);packets.append(self._spawn(n))
                if n['mobile']:packets.append(build_npc_walk_speed(n['actor'],n['speed']))
            if kind=='wind-darts':self._event('wind-darts-spawn',cycle='full-warning',cycle_ms=self._stamp(7))
            else:self._event('elements-spawn',elements=False)
            begun=r.clock();self.spawn_serial+=1
            for n,v in zip(nodes,q['layout']):n.update(expires=begun+v['lifetime'],last_sample=begun,active_after=begun+(2 if kind=='elements'else 0),next_damage=begun+(2 if kind=='elements'else 0))
            self.objects.update({n['actor']:n for n in nodes})
            if kind=='wind-darts':self.cycle_stage='full-warning';self.cycle_due=r.clock()+7
            else:
                self.element_pending=False
                for element in('water','thunder'):
                    n=self.swords[element];self._job('element-'+element,80701 if element=='water'else 80702,2,origin=n['physical'],direction=q['direction'],target=q['target'],radius=450)
            packets.extend(r._notice('风镖已出现，持续走位；贴近外围避开飞镖。'if kind=='wind-darts'else'四剑特效：躲开追踪风、脚下火、龙渊直线和赤宵落点。'))
        elif kind=='align':
            total=sum(self.r.context['hp'][str(a)][0]for a in self.puppets);actors=list(self.puppets);values=((total+1)//2,total//2)
            if min(values)<=0:raise ValueError('合击对齐要求两具傀儡仍存活')
            draft=copy.deepcopy(r.store.state)
            for a,hp in zip(actors,values):draft.travel['instance']['hp'][str(a)]=[hp,self.puppets[a]['hp'][1]]
            self._event('pair-align',draft,aligned=True)
            for (a,hp),p in zip(zip(actors,values),ps):
                n=self.puppets[a];n['hp']=(hp,n['hp'][1]);n['seek']=p;n['speed']=self.v['puppet_gather_speed_cm_s'];n['mobile']=True
                packets.extend((build_unit_powers(a,hp=n['hp']),build_npc_walk_speed(a,n['speed'])))
            self.align_used=True;packets.extend(r._notice('合击只把现有总气血等分，气血总量不变；悲煞沿真实地形聚拢，请用实际技能收尾。'))
        elif kind=='move':
            moves=[]
            for actor,origin in q['origins'].items():
                n=self._moving()[actor];ids=[i for i,v in enumerate(q['layout'])if v['owner']==actor];path=[origin,*[ps[i]for i in ids]];wires=[n['wire'],*[ws[i]for i in ids]];lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])]
                direction=math.atan2(path[-1][1]-origin[1],path[-1][0]-origin[0]);packets.append(_npc_ground_path(actor,wires,direction,speed=n['speed']));moves.append((n,path,wires,lengths))
            self._event('move')
            for n,path,wires,lengths in moves:n['step']=dict(begin=r.clock(),end_at=r.clock()+sum(lengths)/n['speed'],path=path,wires=wires,lengths=lengths,speed=n['speed']);n['last_sample']=r.clock()
        self.pending=None;return packets

    def _job(self,kind,sid,warning,**kw):
        self.job_serial+=1;job=dict(id=self.job_serial,kind=kind,sid=sid,opened=self.r.clock(),due=self.r.clock()+warning,origin=self.boss['physical'],direction=0.);job.update(kw)
        self.jobs[job['id']]=job;return job

    def _open(self,kind,sid,warning,p,**kw):
        origin=self.boss['physical'];direction=math.atan2(p[1]-origin[1],p[0]-origin[0]);flow=(self.r.flow+1)&65535;packets=[build_cast_visual_probe(sid,self.boss['actor'],flow,routine=0x21,caster_direction=direction)]
        self._event(kind+'-open');self.r.flow=flow;self._job(kind,sid,warning,origin=origin,direction=direction,target=tuple(p),cast_flow=flow,cast_actor=self.boss['actor'],**kw);return packets

    def _cancel_job(self,job):
        if 'cast_flow'not in job:return []
        return [build_cast_visual_probe(job['sid'],job['cast_actor'],job.pop('cast_flow'),routine=0x200,caster_direction=job['direction'])]

    def _p2_start(self):
        packets=[packet for job in self.jobs.values()for packet in self._cancel_job(job)]
        self.p2=True;self.cycle_anchor=self.r.clock();self.next_qyl=self.cycle_anchor;self.next_flower=math.inf;self.next_heart=math.inf;self.element_pending=False
        self.jobs={};self.next_basic=math.inf
        for n in self.objects.values():n['expires']=self.r.clock()
        return packets

    def _line(self,p,origin,direction,length,width):
        if p[3]!=origin[3]or abs(p[2]-origin[2])>self.v['vertical_tolerance_cm']:return False
        dx=p[0]-origin[0];dy=p[1]-origin[1];f=dx*math.cos(direction)+dy*math.sin(direction);side=dy*math.cos(direction)-dx*math.sin(direction)
        return 0<=f<=length and abs(side)<=width/2

    def covered(self,p,origin):
        if p[3]!=origin[3]:return False
        vx=p[0]-origin[0];vy=p[1]-origin[1];length=vx*vx+vy*vy
        if not length:return False
        for actor,corpse in self.corpses.items():
            if actor not in self.r.context['dead']or self.r.context['hp'].get(str(actor),[1])[0]!=0:continue
            q=corpse['physical']
            if q[3]!=p[3]:continue
            t=((q[0]-origin[0])*vx+(q[1]-origin[1])*vy)/length
            if not 0<t<1:continue
            if math.hypot(q[0]-(origin[0]+t*vx),q[1]-(origin[1]+t*vy))<=self.v['corpse_cover_radius_cm']and abs(q[2]-(origin[2]+t*(p[2]-origin[2])))<=self.v['corpse_cover_height_cm']:return True
        return False

    def contacts(self,kind,p,job_id=0,sampled_at=None):
        now=self.r.clock()if sampled_at is None else sampled_at;boss=(self.boss['actor'],)
        if kind=='hazard':
            if now<self.next_contact or now<self.safe_until or self._cloth():return ()
            return tuple(a for a,n in self.objects.items()if n['hazard']in('wind','fire','dart')and now<n['expires']and not n.get('hit')and now>=n['next_damage']and self._hazard_contact(n,p,now))
        job=self.jobs.get(job_id)
        if job is None or job['kind']!=kind or now<job['due']:return ()
        if self._cloth()and not(kind=='qyl'and job['enhanced']):return ()
        a=job['origin']
        if kind=='flower':
            if self._proof(self.third,job['opened'],3)and self._air()is True:return ()
            return boss if any(self._near(p,c,4000)for c in job['centers'])else()
        if kind in('rose','element-thunder'):return boss if self._near(p,job['target'],300 if kind=='rose'else 450)else()
        if kind=='heart':return ()if job.get('guarded')else boss if self._near(p,a,6000)else()
        if kind=='qyl':
            if job['enhanced']:return ()if self.covered(p,a)else boss
            return boss if self._line(p,a,job['direction'],3000,300)else()
        if kind=='full':return boss if self._near(p,a,4000)else()
        if kind=='fan':return boss if self._near(p,a,3000)and abs(math.atan2(math.sin(math.atan2(p[1]-a[1],p[0]-a[0])-job['direction']),math.cos(math.atan2(p[1]-a[1],p[0]-a[0])-job['direction'])))<=math.pi/2 else()
        if kind in('basic','element-water'):return boss if self._line(p,a,job['direction'],3000,300)else()
        if kind=='root':return boss if self._near(p,a,10000)else()
        return ()

    def _hit(self,kind,p,job_id=0,*,sampled_at=None):
        actors=self.contacts(kind,p,job_id,sampled_at)
        if not actors:return []
        job=self.jobs.get(job_id);sid=job['sid']if job else 80701
        percent={'rose':120,'heart':60*(1+.5*(self.vulnerability if self.r.clock()<self.vulnerability_until else 0)),'qyl':120,'element-water':35,'element-thunder':40,'root':0}.get(kind,0)
        if kind=='hazard':percent=sum(self.v['fire_damage_percent']if self.objects[a]['hazard']=='fire'else self.v['projectile_damage_percent']for a in actors)
        damage=min(2**31-1,math.ceil(self.r.store.state.powers[0][1]*percent/100*(1+.1*self.rage)))
        return self.r._attack(p,environment=MingyuexinHit(self,self.serial,actors,tuple(p),damage,skill_id=sid,ordinary_skill=sid if kind=='basic'else 0,kind=kind,job_id=job_id,sampled_at=sampled_at))

    def outcome(self,kind,job_id,*,hit):
        if kind=='qyl':
            enhanced=self.jobs[job_id]['enhanced']
            return dict(rage=self.rage+1,enhanced_done=self.enhanced_completed+int(enhanced),cycle='wind',cycle_ms=self._stamp(3))
        if kind=='full':return dict(cycle='fan-warning',cycle_ms=self._stamp(2))
        if kind=='fan':return dict(cycle='safe',cycle_ms=self._stamp(15))
        if kind=='root':return dict(cycle='next',cycle_ms=self._stamp(1))
        if kind=='rose':return dict(rose_ms=0)
        if kind=='heart':
            now=self.r.clock();changes=dict(heart_ms=self._stamp(max(0,self.jobs[job_id]['opened']+15-now)))
            if hit:changes.update(vulnerability=(self.vulnerability if now<self.vulnerability_until else 0)+1,vulnerable_ms=self._stamp(30))
            return changes
        return {}

    def _resolved(self,kind,job_id,actors):
        now=self.r.clock()
        if kind=='hazard':
            self.next_contact=now+1
            for a in actors:
                n=self.objects[a];n['next_damage']=now+1
                if n['hazard']=='dart':n['hit']=True
            return
        job=self.jobs.pop(job_id)
        if kind=='qyl':self.qyl_completed+=1;self.enhanced_completed+=int(job['enhanced']);self.rage+=1;self.cycle_stage='wind';self.cycle_due=now+3
        elif kind=='full':self.cycle_stage='fan-warning';self.cycle_due=now+2
        elif kind=='fan':self.cycle_stage='safe';self.safe_until=now+15;self.cycle_due=self.safe_until;self.next_basic=math.inf
        elif kind=='root':
            self.cycle_stage='next';self.cycle_due=now+1
        elif kind=='heart':
            self.vulnerability=(self.vulnerability if now<self.vulnerability_until else 0)+1;self.vulnerability_until=now+30
        elif kind=='flower':
            for a in job['actors']:self.objects[a]['expires']=now

    def _avoided(self,job):
        kind=job['kind'];packets=[build_cast_visual_probe(job['sid'],self.boss['actor'],(self.r.flow+1)&65535,routine=0x101,caster_direction=job['direction'])]
        self._event(kind+'-avoided',**self.outcome(kind,job['id'],hit=False))
        if kind=='heart':self.jobs.pop(job['id'])
        else:self._resolved(kind,job['id'],())
        return packets

    def _moving(self):return {**{a:n for a,n in self.objects.items()if n['mobile']and self.r.clock()>=n['active_after']},**{a:n for a,n in self.puppets.items()if n.get('mobile')and n['hp'][0]>0}}

    def _segment_near(self,a,b,p,radius):
        if a[3]!=b[3]or a[3]!=p[3]:return False
        dx=b[0]-a[0];dy=b[1]-a[1];x=a[0]-p[0];y=a[1]-p[1];aa=dx*dx+dy*dy;bb=2*(x*dx+y*dy);cc=x*x+y*y-radius*radius;lo,hi=0.,1.
        if aa:
            disc=bb*bb-4*aa*cc
            if disc<0:return False
            lo=max(lo,(-bb-math.sqrt(disc))/(2*aa));hi=min(hi,(-bb+math.sqrt(disc))/(2*aa))
        elif cc>0:return False
        dz=b[2]-a[2];z=a[2]-p[2];height=self.v['vertical_tolerance_cm']
        if dz:
            limits=sorted(((-height-z)/dz,(height-z)/dz));lo=max(lo,limits[0]);hi=min(hi,limits[1])
        elif abs(z)>height:return False
        return lo<=hi

    def _hazard_contact(self,n,p,now):
        radius=self.v['fire_radius_cm']if n['hazard']=='fire'else self.v['projectile_radius_cm'];at=self._position(n,now)[0]
        if self._near(p,at,radius):return True
        if self.last_player is None or now<=self.last_player_at or self.last_player[3]!=p[3]:return False
        start=max(self.last_player_at,n['active_after'],n['next_damage']);end=now
        if start>=end:return False
        cuts={start,end};step=n['step']
        if step is not None:
            elapsed=step['begin']
            if start<elapsed<end:cuts.add(elapsed)
            for length in step['lengths']:
                elapsed+=length/step['speed']
                if start<elapsed<end:cuts.add(elapsed)
        relative=[]
        for when in sorted(cuts):
            ratio=(when-self.last_player_at)/(now-self.last_player_at);player=tuple(self.last_player[i]+ratio*(p[i]-self.last_player[i])for i in range(3))+(p[3],);obj=self._position(n,when)[0]
            if player[3]!=obj[3]:return False
            relative.append(tuple(player[i]-obj[i]for i in range(3))+(p[3],))
        return any(self._segment_near(a,b,(0,0,0,p[3]),radius)for a,b in zip(relative,relative[1:]))

    def _position(self,n,when):
        step=n['step']
        if step is None:return n['physical'],n['wire']
        remaining=max(0,(when-step['begin'])*step['speed'])
        for i,length in enumerate(step['lengths']):
            if length and remaining<=length:
                ratio=remaining/length;a=step['path'][i];b=step['path'][i+1];u=step['wires'][i];v=step['wires'][i+1]
                return tuple(a[j]+ratio*(b[j]-a[j])for j in range(3))+(a[3],),tuple(round(u[j]+ratio*(v[j]-u[j]))for j in range(3))+(u[3],)
            remaining-=length
        return step['path'][-1],step['wires'][-1]

    def _move_poll(self,p):
        now=self.r.clock();layout=[];origins={}
        for actor,n in self._moving().items():
            if n['step']is not None:
                n['physical'],n['wire']=self._position(n,now)
                n['last_sample']=now
                if now<n['step']['end_at']:continue
                n['step']=None
            a=n['physical']
            if n['kind'].startswith('puppet_'):
                dest=n['seek'];distance=math.dist(a[:2],dest[:2])
                if distance<=1:n['mobile']=False;continue
                direction=math.atan2(dest[1]-a[1],dest[0]-a[0]);distance=min(600,distance)
            elif n['hazard']=='wind':direction=math.atan2(p[1]-a[1],p[0]-a[0]);distance=min(300,math.dist(a[:2],p[:2]))
            else:direction=n['direction'];distance=600
            if distance<1:continue
            origins[actor]=a
            layout.extend(dict(owner=actor,x=a[0]+math.cos(direction)*distance*i/4,y=a[1]+math.sin(direction)*distance*i/4,layer=a[3])for i in range(1,5))
        if (self.pair_active and self.align_used and not self.r.context['mingyuexin']['gathered']
                and all(n['hp'][0]and not n['mobile']for n in self.puppets.values())):
            self._event('gathered',gathered=True)
        if layout:self._request('move',layout,origins=origins)

    def _wind_request(self,p):
        a=self.boss['physical'];layout=[dict(owner='wind',kind='tornado',hazard='wind',mobile=True,speed=300,lifetime=15,x=a[0],y=a[1],layer=a[3])]
        for i in range(self.v['dart_count']):
            angle=i*2*math.pi/self.v['dart_count'];layout.append(dict(owner='dart:'+str(i),kind='knife',hazard='dart',mobile=True,speed=self.v['dart_speed_cm_s'],direction=angle,lifetime=8,x=a[0],y=a[1],layer=a[3]))
        self._request('wind-darts',layout)

    def _element_request(self,p):
        layout=[dict(owner='wind',kind='tornado',hazard='wind',mobile=True,speed=300,lifetime=8,x=self.swords['wind']['physical'][0],y=self.swords['wind']['physical'][1],layer=p[3]),dict(owner='fire',kind='ground_fire',hazard='fire',mobile=False,lifetime=8,x=p[0],y=p[1],layer=p[3])]
        self._request('elements',layout)
        if self.pending:self.pending.update(target=tuple(p),direction=math.atan2(p[1]-self.swords['water']['physical'][1],p[0]-self.swords['water']['physical'][0]))

    def state(self):
        if not self.active()or self.mode=='restoring':return None
        r=self.r;sample=r._sample();p=sample[0]if sample else None;now=r.clock();free=p is not None and not self._controlled(r.mall.actor);ops=[]
        g=dict(kind='mingyuexin',boss=self.boss['physical'][:2],player=p[:2]if p else None,p2=self.p2,enhanced=self.enhanced,
               swords=[],puppets=[],center=None,eyes=[],next_eye=None,corpses=[],covered=False,jobs=[],hazards=[],safe=max(0,self.safe_until-now))
        text=f'{"P2"if self.p2 else"P1"}，剑意{self.sword_layers}/10，愤怒{self.rage}，易伤{self.vulnerability if now<self.vulnerability_until else 0}。'
        if now<self.vulnerability_until:text+=f' 易伤余{self.vulnerability_until-now:.1f}秒。'
        tips=[]
        for j in sorted(self.jobs.values(),key=lambda j:j['due']):
            k=j['kind'];seconds=max(0,j['due']-now)
            job=dict(kind=k,seconds=seconds,origin=j['origin'][:2],direction=j['direction'])
            if k in ('rose','element-thunder'):job.update(target=j['target'][:2],radius=300 if k=='rose'else 450)
            if k=='flower':job['centers']=[c[:2]for c in j['centers']]
            if k=='heart':job['guarded']=j.get('guarded',False)
            if k=='qyl':job['enhanced']=j['enhanced']
            g['jobs'].append(job)
            text+=f' {JOB_NAMES[k]}判定余{seconds:.1f}秒。'
            if k=='heart':tips.append('影侍已接心剑'if job['guarded']else'按 F 让影侍挡心剑')
            elif k=='flower':tips.append('三段跳，花开时保持腾空')
            elif k=='qyl'and j['enhanced']:
                g['covered']=p is not None and self.covered(p,j['origin'])
                tips.append('尸体已挡住强化七叶，保持站位'if g['covered']else'强化七叶，立刻躲到悲煞尸体后')
            elif k in ('qyl','basic','element-water'):tips.append('离开红色直线')
            elif k in ('rose','element-thunder','full'):tips.append('离开红圈')
            elif k=='fan':tips.append('绕到扇形背后')
        hearts=[j for j in self.jobs.values()if j['kind']=='heart']
        if not self.p2:ops.append(dict(id='guard',label='F · 影侍挡本次心剑',enabled=bool(free and hearts and now<hearts[0]['due']and not hearts[0].get('guarded'))))
        for key,n in self.swords.items():
            if n['hp'][0]:g['swords'].append(dict(name=NAMES[key],position=n['physical'][:2],hp=math.ceil(100*n['hp'][0]/n['hp'][1])))
        for n in self.objects.values():
            if n['hazard']=='flower'or n['hit']or now>=n['expires']or g['safe']:continue
            radius=self.v['fire_radius_cm']if n['hazard']=='fire'else self.v['projectile_radius_cm']
            g['hazards'].append(dict(kind=n['hazard'],position=self._position(n,now)[0][:2],radius=radius))
        if self.pair_active:
            center=self.ground['pair-center'][0];g['center']=center[:2]
            text+=f' 悲煞第{self.pair_wave}波余{max(0,self.pair_deadline-now):.1f}秒，合击点({center[0]:.0f},{center[1]:.0f})。'
            dead=[self.deaths[a]for a in self.puppets if a in self.deaths]
            if dead:text+=f' 同步击破余{max(0,min(dead)+self.rules["puppets"]["offline_sync_death_seconds"]-now):.1f}秒。'
            for n in self.puppets.values():
                if n['hp'][0]:g['puppets'].append(dict(name='悲'if n['kind']=='puppet_bei'else'煞',position=self._position(n,now)[0][:2],hp=math.ceil(100*n['hp'][0]/n['hp'][1])))
            align=free and self.retry<=now<self.pair_deadline and self.pair_damage and not self.align_used and self.pending is None and not dead and self._near(p,center,300)
            ops.append(dict(id='align',label='G · 等分气血并聚拢悲煞',enabled=bool(align)))
            if len(dead)==1:tips.append('立即击破剩余傀儡')
            elif not dead:tips.append('用范围技能同步击破'if self.align_used else'攻击傀儡后到合击点 3 米内按 G')
        for actor,c in self.corpses.items():
            if actor in r.context['dead']and r.context['hp'][str(actor)][0]==0:g['corpses'].append(c['physical'][:2])
        if self.p2:
            text+=f' 铁舞接力{self.cloth_step}/7，保护余{max(0,min(self.cloth_until,self.cloth_lease)-now):.1f}秒。'
            if self._cloth()and self.cloth_step<7:tips.append('翻滚到第七眼按 7'if self.cloth_step==6 else f'走到第{self.cloth_step+1}眼按 {self.cloth_step+1}')
            elif now<self.cloth_ready:text+=f' 铁舞冷却{self.cloth_ready-now:.1f}秒。'
            for i in range(7):
                q=self.ground['cloth:'+str(i)][0];ready=i==0 and now>=self.cloth_ready or i==self.cloth_step and self._cloth()
                g['eyes'].append(q[:2])
                if ready:
                    g['next_eye']=i;text+=f' 第{i+1}眼({q[0]:.0f},{q[1]:.0f})。'
                if i==6:ready=ready and self._proof(self.roll,self.cloth_sixth_at,2)
                ops.append(dict(id='cloth:'+str(i),label=f'{i+1} · 铁舞眼'+('（翻滚补位）'if i==6 else''),enabled=bool(free and ready and self._near(p,q,self.v['cloth_interact_radius_cm']))))
            if g['safe']:tips.append(f'安全输出还剩 {g["safe"]:.1f} 秒，随后束缚')
            elif self.cycle_stage=='wind':tips.append(f'风镖将在 {max(0,self.cycle_due-now):.1f} 秒后出现')
            elif self.cycle_stage is None:text+=f' 下轮七叶余{max(0,self.next_qyl-now):.1f}秒。'
        if self.enhanced:text+=' 强化七叶须用尸体遮挡，铁舞无效。'
        if not tips:
            if g['hazards']:tips.append('避开风、火与飞镖，保持移动')
            elif g['swords']:tips.append('剑圈 3 米内叠剑意，击破四剑解除剑盾')
            elif self.p2:tips.append('留意七叶锁向和铁舞接力')
            elif self.rose_done:tips.append('继续攻击明月心')
            else:tips.append('开战 10 秒内压到 89% 以下可跳过蔷薇')
        g['task']=' · '.join(dict.fromkeys(tips))
        return dict(token=self.token,round=self.round,title='明月心 · 四剑与七叶',text=text,operations=ops,geometry=g)

    def interact(self,operation,token,round_id,command_id):
        view=self.state()
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round:raise ValueError('明月心交互已换代')
        if not any(v['id']==operation and v['enabled']for v in view['operations']):raise ValueError('请按当前提示真实走位、施法后交互')
        now=self.r.clock()
        if operation=='guard':
            job=next(j for j in self.jobs.values()if j['kind']=='heart');self._event('guard:'+command_id,**self.outcome('heart',job['id'],hit=False));job['guarded']=True
            return self.r._notice('轮换影侍承接本次心剑；下一次红线仍需手动命令。')
        if operation=='align':
            center=self.ground['pair-center'][0];self._request('align',[dict(owner=str(i),x=center[0],y=center[1]+(-150 if i==0 else 150),layer=center[3])for i in range(2)])
            if self.pending is None:raise ValueError('合击点地形核验未受理，请稍后重试')
            return self.r._notice('合击请求已受理，正在核验聚拢位置。确认地形后才等分气血。')
        i=int(operation.split(':')[1]);self._event('cloth:'+command_id,**(dict(cloth_ms=self._stamp(40))if i==0 else{}))
        if i==0:self.cloth_started=self.r.clock();self.cloth_until=self.cloth_started+7;self.cloth_ready=self.cloth_started+40;self.cloth_done=False;self.roll=None
        self.cloth_step=i+1;self.cloth_lease=min(self.cloth_until,self.r.clock()+self.v['cloth_handoff_seconds'])
        if i==5:self.cloth_sixth_at=self.r.clock()
        if i==6:self.cloth_done=True;self.cloth_lease=self.cloth_until
        return self.r._notice(f'铁舞{i+1}/7眼已接，保护最多到首次启动后7秒。')

    def poll(self,*,position_ready=True):
        if not self.active():return []
        r=self.r;sample=r._sample()if position_ready else None
        if sample is None or not self.boss['aggro']:
            self.last_player=None;self.last_player_at=None
            if self.pending and r.clock()>self.pending['deadline']:self._cancel_pending();self.retry=r.clock()+1
            return []
        p=sample[0];now=r.clock()
        packets=self._poll(p,now)
        self.last_player=tuple(p);self.last_player_at=now
        return packets

    def _poll(self,p,now):
        r=self.r
        if self.started is None:
            if self.pending is not None:return self._ground_poll()
            self._layout_request();return []
        if self.pair_active:
            dead=[a for a in self.puppets if a in self.deaths]
            times=[self.deaths[a]for a in dead];sync=self.rules['puppets']['offline_sync_death_seconds']
            if len(dead)==2 and max(times)<=self.pair_deadline and max(times)-min(times)<=sync:
                self._event('pair-complete',pair_ms=0);self.pair_active=False;self.pair_complete+=1
                return r._notice('悲煞均已由实际攻击击败，真实死亡位置保留作七叶掩体。')
            if dead and now>=min(times)+sync:
                from native_dungeon_failure import fail
                return fail(self,'悲煞死亡间隔超过2秒，先倒下的傀儡提前引爆')
            if now>=self.pair_deadline:
                from native_dungeon_failure import fail
                return fail(self,'悲煞未在30秒内同步击破，狂暴引爆')
        if self.cloth_started is not None and now>=min(self.cloth_until,self.cloth_lease):
            self._event('cloth-expire');self.cloth_started=None;self.cloth_step=0;self.roll=None
            return r._notice('铁舞保护结束。')
        expired=[a for a,n in self.objects.items()if now>=n['expires']or self.cycle_stage=='safe'and n['hazard']in('wind','dart')]
        if expired:
            packets=[build_npc_leave(a)for a in expired];self._event('objects-clear')
            for a in expired:del self.objects[a]
            if self.pending and self.pending['kind']=='move':self._cancel_pending()
            return packets
        shangshan=now<npc_shangshan_cast_until(self.boss)
        if shangshan:
            basic=next((j for j in self.jobs.values()if j['kind']=='basic'),None)
            if basic:
                self._event('basic-cancel');self._resolved('basic',basic['id'],())
                return self._cancel_job(basic)
        # 先结算已到期预警；地形请求不抢占既有伤害或15秒安全窗口。
        due=sorted((j for j in self.jobs.values()if now>=j['due']),key=lambda j:(j['due'],j['id']))
        if due:
            j=due[0];kind=j['kind']
            if kind=='qyl'and j['enhanced']and not self.covered(p,j['origin']):
                from native_dungeon_failure import fail
                return fail(self,'强化七叶未被真实悲煞尸体遮挡')
            if self.contacts(kind,p,j['id']):return self._hit(kind,p,j['id'])
            return self._avoided(j)
        if self.contacts('hazard',p,sampled_at=now):return self._hit('hazard',p,sampled_at=now)
        if self.pending is not None:return self._ground_poll()
        if self.mode=='swords':self._request('swords',[dict(v,owner=k,kind='sword_'+k)for k,v in self.spec['sword_points'].items()]);return []
        if self.mode=='pair':self._request('pair',[dict(v,owner=k)for k,v in self.spec['puppet_points'].items()]);return []
        if self.swords and not self.sword_done and all(n['hp'][0]==0 for n in self.swords.values()):
            self._event('swords-broken');self.sword_done=True;return r._notice('四剑全破，剑盾解除。')
        if self.phase<len(self.events)and not self.pair_active and(not self.swords or self.sword_done)and self.boss['hp'][0]<=self.boss['hp'][1]*self.events[self.phase][0]//100:
            event=self.events[self.phase][1];progress={}
            if event=='p2':progress=dict(phase=self.phase+1,cycle='qyl',anchor_ms=self._stamp(),cycle_ms=self._stamp(),elements=False)
            elif event=='enhance':progress=dict(phase=self.phase+1)
            self._event('phase:'+event,**progress);packets=[]
            if event=='swords':self.mode='swords'
            elif event in('pair','p2pair'):self.mode='pair'
            elif event=='p2':self.phase+=1;packets.extend(self._p2_start())
            else:self.phase+=1;self.enhanced=True
            return packets+r._notice(dict(swords='四剑阵已启动。',pair='第一波悲煞将现身。',p2pair='第二波悲煞与七叶阶段已启动。',p2='七叶阶段已启动。',enhance='七叶已强化，必须借真实悲煞尸体遮挡。')[event])
        if now<self.safe_until:return []
        if self.p2:
            if self.cycle_stage=='safe'and now>=self.cycle_due:
                packets=self._open('root',80735,0,p);self.cycle_stage='root-pending';return packets
            if self.cycle_stage=='next'and now>=self.cycle_due:
                slot=math.floor((now-self.cycle_anchor)/40)+1;next_qyl=self.cycle_anchor+40*slot
                self._event('next-cycle',cycle='qyl',cycle_ms=self._stamp(next_qyl-now));self.next_qyl=next_qyl;self.cycle_stage=None
            if self.cycle_stage=='wind'and now>=self.cycle_due:self._wind_request(p);return []
            if self.cycle_stage=='full-warning'and now>=self.cycle_due:
                packets=self._open('full',80702,3,p);self.cycle_stage='full-pending';return packets
            if self.cycle_stage=='fan-warning'and now>=self.cycle_due:
                packets=self._open('fan',80703,3,p);self.cycle_stage='fan-pending';return packets
            if self.cycle_stage is None and now>=self.next_qyl:
                packets=self._open('qyl',80701,3,p,enhanced=self.enhanced);self.cycle_stage='qyl-pending';self.next_qyl=math.inf;return packets+r._notice('七叶3秒后判定，'+('立刻到真实尸体背后。'if self.enhanced else'离开锁向直线或接铁舞七眼。'))
        else:
            if not self.rose_done and now>=self.started+10:
                if self.boss['hp'][0]<self.boss['hp'][1]*89/100:self._event('rose-skip',rose_ms=0);self.rose_done=True;return r._notice('已压到89%以下，首发蔷薇跳过。')
                packets=self._open('rose',80802,2,p);self.rose_done=True;return packets+r._notice('蔷薇已锁脚下3米，2秒内离开。')
            if now>=self.next_stack and any(n['hp'][0]>0 and self._near(p,n['physical'],300)for n in self.swords.values()):
                self._event('sword-stack',stacks=(self.sword_layers+1)%10,stack_ms=self._stamp(1),elements=self.element_pending or self.sword_layers==9)
                self.sword_layers+=1;self.next_stack=r.clock()+1
                if self.sword_layers==10:self.sword_layers=0;self.element_pending=True
                return r._notice('剑意'+str(self.sword_layers)+'层'+('，四剑特效已触发。'if self.element_pending else'。'))
            if self.element_pending:self._element_request(p);return []
            if now>=self.next_heart and not any(j['kind']=='heart'for j in self.jobs.values()):
                packets=self._open('heart',80802,2,p);self.next_heart=r.clock()+15;return packets+r._notice('心剑红线2秒后命中；可命令影侍挡一次。')
            if now>=self.next_flower and not any(j['kind']=='flower'for j in self.jobs.values()):
                center=self.boss['physical'];other=(2*center[0]-p[0],2*center[1]-p[1],p[2],p[3]);self._request('flowers',[dict(owner=str(i),x=v[0],y=v[1],layer=v[3])for i,v in enumerate((p,other))]);return []
            if now>=self.next_basic and not shangshan and not self._controlled(self.boss['actor'])and not any(j['kind']=='basic'for j in self.jobs.values()):
                packets=self._open('basic',80701,.9,p);self.next_basic=r.clock()+3;return packets
        self._move_poll(p);return []

    def cleanup(self):
        packets=[packet for job in self.jobs.values()for packet in self._cancel_job(job)]+[build_npc_leave(n['actor'])for n in[*self.objects.values(),*self.eyes.values()]if n['visible']];self.closed=True;self.objects={};self.eyes={};self.jobs={};self._cancel_pending();self.cloth_started=None;self.third=None;self.roll=None;self.puppets={};self.pair_initial={};self.deaths={};self.corpses={};self.pair_active=False;self.last_player=None;self.last_player_at=None;return packets
