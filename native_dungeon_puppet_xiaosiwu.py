"""朝天宫傀儡萧四无：原丝线/阵位与明确的单人解救规则。"""
from dataclasses import dataclass,field,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_npc_walk_speed,_npc_ground_path
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe

NAMES=dict(baihui='百会',zusanli='足三里',sanyinjiao='三阴交',shenque='神阙')
POLARITIES=('yin','yin','yang','yang','yin')

def saved_actors(q):
    return set(q['silk'].values())|{row[0]for row in q['adds']}


def validate_saved(q,ctx):
    keys={'phase','silk','cut','adds','defence','add_ms','wu','wu_ms','combo','full','soul_ms','used','acu_count','acu_step','acu_ms','next_acu_ms'}
    if ((ctx['map_id'],ctx['plane_id'])not in ((11600,512000),(11601,512001))
            or type(q)is not dict or set(q)!=keys):
        raise ValueError('傀儡萧四无存档或地图不符')
    challenge=ctx['map_id']==11601
    if (any(type(q[k])is not int or q[k]<0 for k in keys-{'silk','cut','adds','full','used'})
            or q['phase']>(5 if challenge else 3)or q['wu']>4 or q['acu_step']>1 or type(q['full'])is not bool):
        raise ValueError('傀儡萧四无阶段或层数不符')
    if (type(q['silk'])is not dict or q['silk']and set(q['silk'])!={str(i)for i in range(432,444)}
            or any(type(a)is not int for a in q['silk'].values())or type(q['adds'])is not list):
        raise ValueError('傀儡萧四无端点或分身不符')
    for row in q['adds']:
        if (type(row)is not list or len(row)!=3 or type(row[0])is not int or row[1]not in ('75','76','77','78')
                or type(row[2])is not int or row[2]<0):
            raise ValueError('傀儡萧四无分身位置或时间不符')
    actors=saved_actors(q)
    if len(actors)!=len(q['silk'])+len(q['adds'])or any(str(a)not in ctx['hp']for a in actors):
        raise ValueError('傀儡萧四无附属单位气血不符')
    for key,limit in (('cut',12),('used',5)):
        values=q[key]
        if type(values)is not list or any(type(i)is not int or not 0<=i<limit for i in values)or len(set(values))!=len(values):
            raise ValueError('傀儡萧四无断线或阵眼不符')
    if (q['soul_ms']and (not challenge or q['phase']not in(1,4))or q['used']and not q['soul_ms']
            or len(q['used'])>=5 or sorted(POLARITIES[i]for i in q['used'])!=sorted(POLARITIES[:len(q['used'])])
            or q['acu_step']and not q['acu_ms']):
        raise ValueError('傀儡萧四无搜魂或解穴进度不符')


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/puppet_xiaosiwu.json').read_bytes())


@dataclass(frozen=True)
class PuppetXiaoHit(HazardHit):
    kind:str='silk'
    sampled_at:float|None=None
    outcome:dict=field(default_factory=dict,compare=False)

    @property
    def receipt(self):return f'puppet-xiaosiwu:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('傀儡萧四无来袭来源已变化')
        if not self.actors or self.actors!=m.contacts(self.kind,self.position,self.sampled_at):raise ValueError('傀儡萧四无来袭时点或范围已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        if self.kind in('basic','full'):
            self.validate();r=self.controller.r
            from native_dungeon_damage import quote_npc_attack,POLICY
            data=r._npc_data();node=copy.deepcopy(data['nodes'][str(self.skill_id)])
            # contacts已判断锁向形状或同层全屏；原径向/高度筛选不重复缩小文档范围。
            node['selection'].update(distanceMin=0,distanceMax=100000,range=100000,height=100000)
            q=quote_npc_attack(self.skill_id,r._npc(),defender,policy=POLICY,rng=r.rng,catalog_data=dict(data,nodes={**data['nodes'],str(self.skill_id):node}),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            if not self.ordinary_skill:
                from native_dungeon_hazard import POLICY as ENV
                q.update(arithmetic_policy=q['policy'],policy=ENV,environmental=True)
            q.update(document_receipt=self.receipt,hazard_actors=self.actors)
            return q
        q=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['丝线每边10%、飞刀15%、错穴40%最大HP及单人解穴为明确离线规则。'];return q

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('傀儡萧四无来袭尚未提交')
        m.serial+=1
        if self.kind!='silk'or m.mode not in ('soul','acupoint'):m.round+=1
        m._resolved(self.kind,self.actors,self.position,self.sampled_at)


class PuppetXiaosiwu:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])];self.challenge=runtime.context['map_id']==11601
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.phase=0;self.failed=False;self.started=None
        self.events=((90,'silk'),(70,'soul'),(65,'adds'),(40,'acupoint'),(30,'soul'))if self.challenge else((90,'silk'),(65,'adds'),(40,'acupoint'))
        self.pending=None;self.retry=0;self.query_serial=0;self.mode='idle';self.due=math.inf
        self.silk={};self.edges={};self.cut=set();self.last_player=None;self.player_at=runtime.clock();self.next_silk=0
        self.adds={};self.add_wave=0;self.defence_layers=0;self.next_adds=math.inf;self.adds_active=False
        self.knives={};self.knife_serial=0;self.knife_cast=None;self.next_knife=math.inf;self.knives_enabled=False
        self.basic=None;self.basic_count=0;self.next_basic=math.inf;self.full_pending=False
        self.basic_cast=None
        self.wu=0;self.wu_until=0
        self.eyes={};self.soul_used=set();self.soul_step=0;self.soul_wave=0
        self.acu_count=0;self.acu_step=0;self.acu_site=None;self.acu_path=None;self.acu_origin=None;self.acu_confirmed=False;self.next_acu=math.inf;self.acu_advances=False
        self.third_at=-math.inf;self.third_owner=None;self.third_generation=None;self.third_phase=None;self.third_packet=None;self.seen={}

        if 'puppet_xiaosiwu'in runtime.context:
            q=runtime.context['puppet_xiaosiwu'];self.phase=q['phase'];self.cut=set(q['cut'])
            self.defence_layers=q['defence'];self.wu=q['wu'];self.wu_until=self._restore_time(q['wu_ms'])
            self.basic_count=q['combo'];self.full_pending=q['full']
            self.acu_count=q['acu_count'];self.acu_confirmed=self.acu_count>0;self.acu_step=q['acu_step']
            if self.acu_confirmed:self.next_acu=self._restore_time(q['next_acu_ms'])
            self.knives_enabled=self.phase>(2 if self.challenge else 1)
            self.adds_active=bool(q['adds']);self.add_wave=len(q['adds'])//4
            if self.adds_active:self.next_adds=self._restore_time(q['add_ms'])
            self.soul_wave=sum(event=='soul' for _,event in self.events[:self.phase])
            if q['soul_ms']:self.mode='soul_spawn'
            self.boss['aggro']=True

    def _stamp(self,seconds):
        return round((self.r.store.wall_clock()+seconds)*1000)

    def _restore_time(self,stamp):
        return self.r.clock()+max(0,stamp/1000-self.r.store.wall_clock())

    def rescue_remaining(self):
        saved=self.r.context['puppet_xiaosiwu']['acu_ms']
        return max(0,saved/1000-self.r.store.wall_clock())if saved else 90

    def active(self):return self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0 and not self.failed
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def _near(self,p,q,d):return p[3]==q[3]and abs(p[2]-q[2])<=300 and math.dist(p[:2],q[:2])<=d
    def _controlled(self):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(self.boss['actor']))or self.r.clock()<self.boss.get('bianfu_control_until',0)

    def _event(self,tag,draft=None,**progress):
        r=self.r
        if draft is None:draft=copy.deepcopy(r.store.state)
        receipt=f'puppet-xiaosiwu:{self.token}:event:{self.round}:{tag}'
        if receipt in r.context['casts']:raise ValueError('傀儡萧四无事件重复提交')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        if progress:draft.travel['instance'].setdefault('puppet_xiaosiwu',{}).update(progress)
        r._commit(draft)
        if tag!='wu-expire':self.round+=1

    def project(self,c):
        if not self.active()or'puppet-xiaosiwu-document'in c.adapter_notes:return c
        change={}
        if c.actor_id==self.boss['actor']:
            floor=c.max_hp*self.events[self.phase][0]//100 if self.phase<len(self.events)else 0
            if self.mode in('soul','soul_spawn','acu_spawn','acu-transfer','acu-teleport','acu-arrival','acupoint'):floor=c.hp
            s=c.stats;factor=1+self.defence_layers*.1
            change=dict(hp_floor=min(c.hp,floor),stats=replace(s,external_defense=s.external_defense*factor,internal_defense=s.internal_defense*factor))
        elif c.actor_id in self.r.dungeon_units and self.mode=='soul':change['hp_damage_multiplier']=0.
        else:return c
        return replace(c,adapter_notes=(*c.adapter_notes,'puppet-xiaosiwu-document'),**change)

    def would_fourth(self,plan,environment):
        return self._stack_hit(plan,environment)and (self.wu if self.r.clock()<self.wu_until else 0)>=3

    def _stack_hit(self,plan,environment):
        return (environment is None or type(environment)is PuppetXiaoHit and environment.kind in('basic','full','silk','knife'))and any(h['hit']for h in plan['hits'])

    def stage_incoming(self,draft,plan,environment,fourth):
        ctx=draft.travel['instance']
        if 'puppet_xiaosiwu'not in ctx:return
        q=ctx['puppet_xiaosiwu']
        if self._stack_hit(plan,environment):
            q.update(wu=4 if fourth else (self.wu if self.r.clock()<self.wu_until else 0)+1,wu_ms=self._stamp(120))
        if type(environment)is PuppetXiaoHit:
            if environment.kind in('basic','full'):q.update(self._combo_progress())
            elif environment.kind=='knife':
                cuts=self._knife_events(None,environment.sampled_at)[1]
                q['cut']=sorted(self.cut|cuts.keys())
            elif environment.kind=='acupoint'and not q['acu_ms']:q.update(acu_ms=self._stamp(90),acu_step=0)

    def incoming_committed(self,plan,environment):
        if not self._stack_hit(plan,environment):return
        if 'puppet_xiaosiwu'not in self.r.context:return
        self.wu=self.r.context['puppet_xiaosiwu']['wu'];self.wu_until=self.r.clock()+120
        if self.wu>=4:self.failed=True

    def _air(self):
        r=self.r;s=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if s is None:return None
        from native_air_fact import project
        return project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),s).get('original_native_is_air')

    def accepted(self,key,cast):
        r=self.r;e=getattr(r.c.active[0],'entry_skills',None)
        if not self.active()or e is None or key[0]!=1101391 or r.casts.get(key)is not cast or not cast['charged']or not cast['accepted']or self.seen.get(key)==id(cast):return []
        if cast['instance']!=r.instance or cast['scene']!=r.scene or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=e.generation:return []
        phases=[(raw,p)for raw,p in e.issued.items()if p['root']==key[0]and p['flow']==key[1]and p['kind']=='default'and p.get('done')and e.authorize(raw)is p and'native45_committed_at'in p]
        if not phases:return []
        raw,p=phases[0]
        if f'entry:{cast["entry_prefix"]}:{p["ordinal"]}:{p["skill"]}'not in r.context['casts']:raise ValueError('三段跳缺成功提交凭据')
        self.third_at=p['native45_committed_at'];self.third_owner=e;self.third_generation=e.generation;self.third_phase=p;self.third_packet=raw;self.seen[key]=id(cast)
        while len(self.seen)>256:del self.seen[next(iter(self.seen))]
        return []

    def _third_air(self):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return self.basic is not None and self.third_at>=self.basic['opened']and e is not None and e is self.third_owner and e.generation==self.third_generation and e.authorize(self.third_packet)is self.third_phase and 0<=self.r.clock()-self.third_at<=3 and self._air()is True

    def _node(self,kind,key,p,w):
        template=self.spec['kinds'][kind];a=self.spec['npcs'][str(template)]['attributes'];hp=int(a['nMAX_HP']);dp=int(a['nMAX_DINGLI'])
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{key}'.encode()).digest()[:6],'big');enemy=kind.startswith(('silk_','add_'))
        name=NAMES[kind[4:]]if kind.startswith('eye_')else'移穴锚点'if kind=='acupoint_anchor'else'搜魂阵眼'if kind=='soul_eye'else'飞刀'if kind=='knife'else a['szName']
        if kind.startswith('add_'):name+=f"·{self.spec['army_labels'][kind[4:]]}号"
        row=dict(boss_id=3,template_id=template,name=name,level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=w[0],y=w[1],z=w[2],layer=w[3]))
        return dict(actor=actor,row=row,hp=(hp,hp),dingli=(min(dp,int(a.get('nINIT_DINGLI',dp))),dp),kind=kind,physical=p,wire=w,spawn_physical=p,spawn_wire=w,step=None,aggro=False,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=0,target_is_boss=False,enemy=enemy,visible=True,service=not enemy,owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='原点位/离线五眼已核地形')

    def _spawn(self,n):
        a=n['row']['original_definition']['attributes'];w=n['wire']
        return build_npc_spawn(NpcSpawn(n['actor'],n['row']['template_id'],*w[:3],layer=w[3],name=n['row']['name'],level=n['row']['level'],hp=n['hp'],camp=int(a['dwGang']),nature=int(a['dwAttitude'])))

    def _request(self,kind,layout,*,origin=None):
        r=self.r
        if self.pending is not None or r.clock()<self.retry:return
        points=[dict(key=f'puppet-xiaosiwu:{self.token}:{self.query_serial}:{i}',x=round(v['x']),y=round(v['y']),layer=v['layer'])for i,v in enumerate(layout)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,layout=layout,points=points,ticket=ticket,answer=None,deadline=r.clock()+2,origin=origin);self.query_serial+=1
        else:self.retry=r.clock()+1

    def _cancel_pending(self):
        if self.pending and self.pending['answer']is None:self.r.terrain.cancel_height(self.pending['ticket'])
        self.pending=None

    def _clear_adds(self,draft):
        actors=set(self.adds);ctx=draft.travel['instance']
        for actor in actors:ctx['hp'].pop(str(actor))
        ctx['dead']=[a for a in ctx['dead']if a not in actors]

    def _layout_request(self):
        layout=[self.spec['boss_point']]
        if 'puppet_xiaosiwu'in self.r.context:
            q=self.r.context['puppet_xiaosiwu']
            layout.extend(dict(self.spec['silk_points'][key],owner=key)for key in q['silk'])
            if q['adds']:layout.extend(dict(v,owner=k)for k,v in self.spec['add_points'].items())
        self._request('layout',layout)

    def _restore_layout(self,query,ps,ws):
        r=self.r;ctx=r.context;packets=[];silk={};adds={}
        if 'puppet_xiaosiwu'in ctx:
            q=ctx['puppet_xiaosiwu']
            points={v['owner']:(p,w)for v,p,w in zip(query['layout'][1:],ps[1:],ws[1:])}
            for key,actor in q['silk'].items():
                n=self._node('silk_'+key,'silk:'+key,*points[key])
                n['actor']=actor;silk[key]=n
            for actor,key,stamp in q['adds']:
                n=self._node('add_'+key,'add:'+str(actor),*points[key])
                n.update(actor=actor,defence_due=self._restore_time(stamp));adds[actor]=n
            for n in [*silk.values(),*adds.values()]:
                n['hp']=tuple(ctx['hp'][str(n['actor'])]);n['visible']=n['hp'][0]>0
                if n['visible']:packets.extend((self._spawn(n),build_unit_powers(n['actor'],hp=n['hp'],dingli=n['dingli'])))
            self._event('layout')
        else:
            self._event('layout',phase=0,silk={},cut=[],adds=[],defence=0,add_ms=0,wu=0,wu_ms=0,combo=0,full=False,
                        soul_ms=0,used=[],acu_count=0,acu_step=0,acu_ms=0,next_acu_ms=0)
        self.silk=silk;self.adds=adds
        if silk:self.edges={i:(str(v['from_instance']),str(v['to_instance']))for i,v in enumerate(self.spec['silk_segments'])}
        r.dungeon_units.update({n['actor']:n for n in [*silk.values(),*adds.values()]})
        self.started=r.clock();self.next_basic=self.started+(0 if self.full_pending else 4)
        if self.knives_enabled:self.next_knife=self.started+20
        return packets

    def _ground_poll(self,player=None):
        r=self.r;q=self.pending;now=r.clock()
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={p['key']:p for p in(answer or{}).get('points',())if p.get('ok')};valid=answer is not None and now<=q['deadline']and answer.get('scene')==r.scene
        height=q['origin'][2]if q['origin']is not None else None
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer'))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('physical_z','wire_z')):valid=False;break
            if height is not None and abs(v['physical_z']-height)>80:valid=False;break
            if q['kind']in('knife-path','teleport'):height=v['physical_z']
        if q['kind']=='teleport':
            sample=r._sample();valid=valid and sample is not None and sample[0][3]==q['origin'][3]and math.dist(sample[0][:3],q['origin'][:3])<=60
        if q['kind']=='knife-path':valid=valid and q['actor']in self.knives and self.knives[q['actor']]['step']is None and self.knives[q['actor']]['physical']==q['origin']
        if not valid:self._cancel_pending();self.retry=now+1;return []
        ps=[(p['x'],p['y'],rows[p['key']]['physical_z'],p['layer'])for p in q['points']];ws=[(p['x'],p['y'],round(rows[p['key']]['wire_z']),p['layer'])for p in q['points']]
        kind=q['kind'];packets=[]
        if kind=='layout':
            packets=self._restore_layout(q,ps,ws)
        elif kind in('silk','adds'):
            nodes={v['owner']:self._node(v['kind'],f'{kind}:{self.add_wave}:{v["owner"]}',p,w)for v,p,w in zip(q['layout'],ps,ws)}
            draft=copy.deepcopy(r.store.state)
            for n in nodes.values():draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp']);packets.extend((self._spawn(n),build_unit_powers(n['actor'],hp=n['hp'],dingli=n['dingli'])))
            packets.extend(r._notice('三圈丝线已出现，击破端点或引刀割线。'if kind=='silk'else'四名带字分身出现；存活10秒将增加首领防御。'))
            progress=draft.travel['instance']['puppet_xiaosiwu']
            if kind=='silk':progress.update(phase=self.phase+1,silk={k:n['actor']for k,n in nodes.items()})
            else:
                progress.update(phase=self.phase+int(self.mode=='adds_spawn'),add_ms=self._stamp(20))
                stamp=self._stamp(10)
                progress['adds'].extend([n['actor'],k,stamp]for k,n in nodes.items())
            self._event(kind+'-spawn',draft);r.dungeon_units.update({n['actor']:n for n in nodes.values()})
            if kind=='silk':
                self.silk=nodes;self.edges={i:(str(v['from_instance']),str(v['to_instance']))for i,v in enumerate(self.spec['silk_segments'])};self.phase+=1
            else:
                deadline=r.clock()+10
                for n in nodes.values():n['defence_due']=deadline
                self.adds.update({n['actor']:n for n in nodes.values()});self.add_wave+=1;self.next_adds=r.clock()+20;self.adds_active=True
                if self.mode=='adds_spawn':self.phase+=1;self.knives_enabled=True;self.next_knife=r.clock()
            self.mode='idle'
        elif kind=='soul':
            eyes={i:self._node('soul_eye',f'soul:{self.soul_wave}:{i}',p,w)for i,(p,w)in enumerate(zip(ps,ws))}
            saved=r.context['puppet_xiaosiwu'];used=set(saved['used'])
            for i,n in eyes.items():
                n['polarity']=POLARITIES[i];n['row']['name']=('阴'if n['polarity']=='yin'else'阳')+'阵眼'+str(i+1)
                n['visible']=i not in used
                if n['visible']:packets.append(self._spawn(n))
            packets.extend(r._notice('阴阳大悲赋：技能被封，实际靠近五眼3米，按阴阴阳阳阴逐眼解封。'))
            self._event('soul-open',phase=self.phase,soul_ms=saved['soul_ms']or self._stamp(90))
            self.eyes=eyes;self.soul_used=used;self.soul_step=len(used);self.soul_wave+=1;self.mode='soul'
            self.due=self._restore_time(saved['soul_ms'])if saved['soul_ms']else r.clock()+90
            e=getattr(r.c.active[0],'entry_skills',None)
            if e is not None:e.cancel('document_soul_seal')
        elif kind=='acupoint':
            eyes={v['owner']:self._node(v['kind'],f'acu:{self.acu_count}:{v["owner"]}',p,w)for v,p,w in zip(q['layout'],ps,ws)}
            packets=[self._spawn(n)for n in eyes.values()];self._event('acu-layout');self.eyes=eyes;self.mode='acu-transfer'
        elif kind=='teleport':
            sample=r._sample();path=(tuple(round(v)for v in sample[1]),*ws)
            packets=r._notice('移穴路径已核验，准备传送。');self._event('teleport-ready')
            self.acu_path=path;self.acu_origin=sample[0];self.mode='acu-teleport'
        elif kind=='knife-spawn':
            n=self._node('knife',f'knife:{self.knife_serial}',ps[0],ws[0]);a=self.knife_cast['origin'];b=self.knife_cast['target'];d=math.atan2(b[1]-a[1],b[0]-a[0])
            n.update(direction=d,distance=0.,hit=False,last_at=now);packets=[self._spawn(n),build_npc_walk_speed(n['actor'],500)]
            self._event('knife-spawn');self.knives[n['actor']]=n;self.knife_serial+=1;self.knife_cast=None;self.next_knife=r.clock()+20;n['last_at']=r.clock()
        elif kind=='knife-path':
            n=self.knives[q['actor']];path=[n['physical'],*ps];wires=[n['wire'],*ws];lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])]
            packets=[_npc_ground_path(n['actor'],wires,n['direction'],speed=500)];self._event('knife-path');begin=r.clock();n['step']=dict(begin=begin,end_at=begin+sum(lengths)/500,path=path,wires=wires,lengths=lengths,final=6000-n['distance']<=600);n['last_at']=begin;n['player']=player
        self.pending=None;return packets

    def _contact(self,a,b,c,d,radius):
        if a[3]!=b[3]or a[3]!=c[3]or c[3]!=d[3]:return None
        v=(d[0]-c[0],d[1]-c[1]);vv=v[0]**2+v[1]**2;dp=tuple(b[i]-a[i]for i in range(3));dv=tuple(d[i]-c[i]for i in range(3))
        u0=((a[0]-c[0])*v[0]+(a[1]-c[1])*v[1])/vv if vv else 0;du=(dp[0]*v[0]+dp[1]*v[1])/vv if vv else 0
        cuts=sorted({0.,1.,*(t for t in((0-u0)/du,(1-u0)/du)if 0<t<1)})if du else[0.,1.]
        for left,right in zip(cuts,cuts[1:]):
            u=u0+du*(left+right)/2
            base,slope=(0.,0.)if u<=0 else(1.,0.)if u>=1 else(u0,du)
            x=tuple(a[i]-c[i]-base*dv[i]for i in range(3));dx=tuple(dp[i]-slope*dv[i]for i in range(3));aa=dx[0]**2+dx[1]**2;bb=2*(x[0]*dx[0]+x[1]*dx[1]);cc=x[0]**2+x[1]**2-radius**2;lo,hi=left,right
            if aa:
                disc=bb*bb-4*aa*cc
                if disc<0:continue
                lo=max(lo,(-bb-math.sqrt(disc))/(2*aa));hi=min(hi,(-bb+math.sqrt(disc))/(2*aa))
            elif cc>0:continue
            if dx[2]:
                z=sorted(((-300-x[2])/dx[2],(300-x[2])/dx[2]));lo=max(lo,z[0]);hi=min(hi,z[1])
            elif abs(x[2])>300:continue
            if lo<=hi:return lo
        return None

    def _edge_live(self,i):
        a,b=self.edges[i]
        return i not in self.cut and self.silk[a]['hp'][0]>0 and self.silk[b]['hp'][0]>0

    def _silk_contacts(self,p,when=None):
        now=self.r.clock()if when is None else when
        tracked=self.last_player is not None and self.last_player[3]==p[3]
        a,start=(self.last_player,self.player_at)if tracked else(p,now)
        contacts=[]
        for i,(x,y)in self.edges.items():
            if not self._edge_live(i):continue
            f=self._contact(a,p,self.silk[x]['physical'],self.silk[y]['physical'],50)
            if f is not None:contacts.append((i,start+f*(now-start)))
        cuts=self._knife_events(None,now)[1]if contacts and self.knives else{}
        return tuple(i for i,at in contacts if at<cuts.get(i,math.inf))

    def _knife_position(self,n,when):
        s=n['step']
        if s is None:return n['physical'],n['wire']
        left=max(0,when-s['begin'])*500
        for i,length in enumerate(s['lengths']):
            if length and left<=length:
                f=left/length;a=s['path'][i];b=s['path'][i+1];u=s['wires'][i];v=s['wires'][i+1]
                return tuple(a[j]+f*(b[j]-a[j])for j in range(3))+(a[3],),tuple(round(u[j]+f*(v[j]-u[j]))for j in range(3))+(u[3],)
            left-=length
        return s['path'][-1],s['wires'][-1]

    def _knife_events(self,p,now):
        changes=[];cuts={};hits=[]
        for actor,n in self.knives.items():
            s=n['step']
            if s is None:continue
            physical,wire=self._knife_position(n,now)
            times=[(n['last_at'],n['physical'])];at=s['begin']
            for length,point in zip(s['lengths'],s['path'][1:]):
                at+=length/500
                if n['last_at']<at<now:times.append((at,point))
            times.append((now,physical))
            previous=n['player']
            track=p is not None and previous is not None and previous[3]==p[3]==physical[3]and now>n['last_at']
            hit=p is not None and not n['hit']and self._near(p,physical,150)
            travelled=0
            for (t,a),(u,b)in zip(times,times[1:]):
                travelled+=math.dist(a[:3],b[:3])
                for i,(x,y)in self.edges.items():
                    if not self._edge_live(i):continue
                    f=self._contact(a,b,self.silk[x]['physical'],self.silk[y]['physical'],50)
                    if f is not None:cuts[i]=min(cuts.get(i,math.inf),t+(u-t)*f)
                if track and not n['hit']and not hit:
                    # 对齐每段刀路和角色采样的时间，再用相对位移判定水平距离和高差。
                    rel=[]
                    for when,q in ((t,a),(u,b)):
                        f=(when-n['last_at'])/(now-n['last_at'])
                        rel.append(tuple(q[j]-previous[j]-f*(p[j]-previous[j])for j in range(3))+(p[3],))
                    zero=(0,0,0,p[3])
                    hit=self._contact(*rel,zero,zero,150)is not None
            if hit:hits.append(actor)
            distance=n['distance']+travelled;done=now>=s['end_at']
            # 终点取整到厘米，最后一段抵达后不再为不足一厘米的余量申请零长度路径。
            gone=distance>=6000-1e-6 or done and s['final']
            changes.append((n,physical,wire,distance,done,gone))
        return changes,cuts,tuple(hits)

    def _advance_knives(self,p):
        now=self.r.clock();changes,cuts,hits=self._knife_events(p,now)
        if not changes:return []
        retired=[build_npc_leave(n['actor'])for n,_,_,_,_,gone in changes if gone]
        if cuts:retired.extend(self.r._notice(f'飞刀已切断{len(cuts)}条丝线。'))
        packets=[]
        if hits:
            serial=self.serial;packets=self._hit('knife',p,sampled_at=now)
            if self.serial==serial or not self.knives:return packets
        elif retired:self._event('knife-advance',cut=sorted(self.cut|cuts.keys()))
        self.cut.update(cuts)
        for n,pos,w,distance,done,gone in changes:
            n.update(physical=pos,wire=w,distance=distance,last_at=now,player=p)
            if done:n['step']=None
            if gone:del self.knives[n['actor']]
        return [*packets,*retired]

    def contacts(self,kind,p,sampled_at=None):
        now=self.r.clock()if sampled_at is None else sampled_at;boss=(self.boss['actor'],)
        if kind=='silk':return self._silk_contacts(p,now)if now>=self.next_silk and self.mode not in('acu-transfer','acu-teleport','acu-arrival')else()
        if kind=='knife':return self._knife_events(p,now)[2]
        if kind in('basic','full'):
            if self.basic is None or self.basic['kind']!=kind or now<self.basic['due']or self._controlled()or now<npc_shangshan_cast_until(self.boss):return ()
            a=self.basic['origin']
            if kind=='full':return boss if p[3]==a[3]and math.dist(p[:2],a[:2])<=10000 and not self._third_air()else()
            d=self.basic['direction'];dx=p[0]-a[0];dy=p[1]-a[1];forward=dx*math.cos(d)+dy*math.sin(d);side=dy*math.cos(d)-dx*math.sin(d)
            return boss if p[3]==a[3]and abs(p[2]-a[2])<=1000 and math.hypot(dx,dy)<=3000 and abs(math.atan2(side,forward))<=math.pi/3 else()
        if kind=='teleport':return boss if self.mode=='acu-teleport'and self.acu_path is not None and p[3]==self.acu_origin[3]and math.dist(p[:3],self.acu_origin[:3])<=60 else()
        if kind=='acupoint':return boss if self.mode=='acu-arrival'and self._near(p,self.eyes['anchor']['physical'],150)else()
        if kind=='wrong-acu':return boss if self.mode=='acupoint'and now<self.due else()
        return ()

    def _hit(self,kind,p,*,sampled_at=None):
        if sampled_at is None:sampled_at=self.r.clock()
        actors=self.contacts(kind,p,sampled_at)
        if not actors:return []
        if kind=='acupoint':self.acu_duration=self.rescue_remaining()
        percent=dict(silk=10*len(actors),knife=15,teleport=0,acupoint=0,**{'wrong-acu':40}).get(kind,0)
        sid=80551 if kind=='basic'else 80590 if kind=='full'else self.spec['skills']['teleport']if kind=='teleport'else self.spec['skills']['acupoint_penalty']if kind=='wrong-acu'else self.spec['skills']['environment']
        packets=self.r._attack(p,environment=PuppetXiaoHit(self,self.serial,actors,tuple(p),min(2**31-1,self.r.store.state.powers[0][1]*percent//100),skill_id=sid,ordinary_skill=sid if kind=='basic'else 0,kind=kind,sampled_at=sampled_at))
        if kind in('basic','full')and self.basic is None:packets.extend(self._end_basic(0x400))
        return packets

    def _end_basic(self,routine):
        if self.basic_cast is None:return []
        sid,flow,direction=self.basic_cast;self.basic_cast=None
        return [build_cast_visual_probe(sid,self.boss['actor'],flow,routine=routine,caster_direction=direction)]

    def _combo_progress(self):
        basic=self.basic['kind']=='basic';count=self.basic_count+int(basic)
        return dict(combo=count,full=basic and count%3==0)

    def _basic_done(self):
        progress=self._combo_progress()
        if self.basic['kind']=='full':self.third_at=-math.inf
        self.basic=None;self.basic_count=progress['combo'];self.full_pending=progress['full']
        self.next_basic=self.r.clock()+(0 if self.full_pending else 2.5)

    def _resolved(self,kind,actors,position,sampled_at):
        if kind in('basic','full'):self._basic_done()
        elif kind=='silk':self.next_silk=sampled_at+1;self.last_player=position;self.player_at=sampled_at
        elif kind=='knife':
            for a in actors:self.knives[a]['hit']=True
        elif kind=='teleport':self.mode='acu-arrival';self.due=self.r.clock()+10;self.last_player=None
        elif kind=='acupoint':self.mode='acupoint';self.due=self.r.clock()+self.acu_duration;self.acu_step=self.r.context['puppet_xiaosiwu']['acu_step'];self.last_player=position;self.player_at=sampled_at

    def _ritual_start(self,mode,*,advance=False):
        packets=[build_npc_leave(n['actor'])for n in self.knives.values()]
        draft=copy.deepcopy(self.r.store.state)
        if mode=='acu_spawn'and advance:
            self._clear_adds(draft);packets.extend(build_npc_leave(n['actor'])for n in self.adds.values()if n['visible'])
            draft.travel['instance']['puppet_xiaosiwu'].update(phase=self.phase,adds=[],add_ms=0)
        self._event('ritual-start:'+mode,draft);self.knives={};self.knife_cast=None;self.basic=None;self.mode=mode;self._cancel_pending()
        packets.extend(self._end_basic(0x200))
        if mode=='acu_spawn':
            if advance:
                for actor in self.adds:self.r.dungeon_units.pop(actor)
                self.adds={};self.adds_active=False;self.next_adds=math.inf
            self.acu_site=self.spec['acupoint_sites'][self.acu_count%len(self.spec['acupoint_sites'])];self.acu_advances=advance;self.acu_path=None
        return packets

    def _ritual_done(self):
        self.mode='idle';self.eyes={};self.due=math.inf;self.next_basic=self.r.clock()+2.5
        if self.knives_enabled:self.next_knife=self.r.clock()+20
        if self.adds_active:
            self.next_adds=self.r.clock()+20;deadline=self.r.clock()+10
            for n in self.adds.values():n['defence_due']=deadline

    def state(self):
        if not self.active():return None
        r=self.r;now=r.clock();sample=r._sample();p=sample[0]if sample else None
        wu=self.wu if now<self.wu_until else 0
        ops=[];tips=[];g=dict(kind='puppet_xiaosiwu',stage=self.mode,boss=self.boss['physical'][:2],
            player=p[:2]if p else None,wu=wu,links=[],nodes=[],adds=[],knives=[],attack=None,eyes=[],anchor=None)
        text=f'四无 {wu}/4 层'
        if wu:text+=f'，还剩 {self.wu_until-now:.1f} 秒'
        text+=f'。首领防御 +{self.defence_layers*10}%，已完成 {self.basic_count} 次普攻。'
        if self.silk:
            g['nodes']=[n['physical'][:2]for n in self.silk.values()if n['hp'][0]]
            g['links']=[(self.silk[a]['physical'][:2],self.silk[b]['physical'][:2])for i,(a,b)in self.edges.items()if self._edge_live(i)]
            text+=f' 丝线剩 {len(g["links"])}/12 条。'
        if self.basic:
            b=self.basic;full=b['kind']=='full'
            g['attack']=dict(full=full,origin=b['origin'][:2],direction=b['direction'],radius=10000 if full else 3000)
            hint=('三段跳腾空有效'if self._third_air()else'全屏，立即三段跳')if full else f'圆弧第 {self.basic_count%3+1} 下，绕到背后'
            tips.append(hint+f' · {max(0,b["due"]-now):.1f} 秒')
        elif self.full_pending:tips.append('下一击全屏，预警开始后再三段跳')
        if self.knife_cast:
            c=self.knife_cast;a=c['origin'];b=c['target']
            g['knives'].append(dict(position=a[:2],target=b[:2],direction=math.atan2(b[1]-a[1],b[0]-a[0]),length=6000))
            tips.append(f'飞刀方向已锁定，离开黄线 · {max(0,c["due"]-now):.1f} 秒')
        for n in self.knives.values():
            at=self._knife_position(n,now)[0]
            g['knives'].append(dict(position=at[:2],target=None,direction=n['direction'],length=max(0,6000-n['distance']-math.dist(n['physical'][:3],at[:3]))))
        groups={}
        for n in self.adds.values():
            if not n['hp'][0]:continue
            num=self.spec['army_labels'][n['kind'][4:]]
            item=groups.setdefault(num,dict(number=num,position=n['physical'][:2],count=0,seconds=math.inf))
            item['count']+=1;item['seconds']=min(item['seconds'],max(0,n['defence_due']-now))
        if groups:
            g['adds']=sorted(groups.values(),key=lambda item:item['seconds'])
            first=g['adds'][0]['seconds']
            soon='、'.join(str(item['number'])for item in g['adds']if item['seconds']==first)
            tips.append(f'优先击杀 {soon} 号分身 · 距增防 {first:.1f} 秒')
        if self.mode=='soul':
            target=POLARITIES[self.soul_step];name='阴'if target=='yin'else'阳'
            tips.append(f'阴阴阳阳阴 · 已解 {self.soul_step}/5，找{name}眼 · {max(0,self.due-now):.1f} 秒')
            for i,n in self.eyes.items():
                used=i in self.soul_used;label=f'{i+1}号'+('阴'if n['polarity']=='yin'else'阳')
                near=p is not None and self._near(p,n['physical'],300)
                g['eyes'].append(dict(position=n['physical'][:2],name=label,used=used,match=n['polarity']==target,near=near))
                ops.append(dict(id=f'soul:{i}',label=label+('（已用）'if used else'（错序）'if n['polarity']!=target else''),enabled=not used and now<self.due and near))
        if self.mode in('acu-transfer','acu-teleport','acu-arrival','acupoint'):
            g['anchor']=self.eyes['anchor']['physical'][:2]
            if self.mode=='acupoint':
                order=('sanyinjiao','shenque')if self.challenge else('baihui','zusanli')
                tips.append(f'第 {self.acu_step+1} 次救援，踩{NAMES[order[self.acu_step]]} · {max(0,self.due-now):.1f} 秒')
                for i,key in enumerate(NAMES,1):
                    if key not in self.eyes:continue
                    label=f'{i} {NAMES[key]}'
                    g['eyes'].append(dict(position=self.eyes[key]['physical'][:2],name=label,match=key==order[self.acu_step],used=key in order[:self.acu_step]))
                    ops.append(dict(id='rescue:'+key,label=label,shortcut=str(i),enabled=now<self.due))
            elif self.mode=='acu-arrival':tips.append(f'等待抵达锚点 1.5 米内 · {max(0,self.due-now):.1f} 秒')
            else:tips.append('移穴路径核验中')
        if wu==3:tips.append('四无已达三层，再中招将倒地')
        if not p:tips.insert(0,'等待角色位置')
        if not tips:tips.append('三次圆弧后准备三段跳，远离丝线'if g['links']else'注意圆弧方向，第三下后准备三段跳')
        g['task']='\n'.join(tips)
        return dict(token=self.token,round=self.round,title='傀儡·萧四无 · 丝线与解穴',text=text,operations=ops,geometry=g)

    def interact(self,operation,token,round_id,command_id):
        r=self.r;view=self.state()
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round:raise ValueError('傀儡萧四无交互已换代')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('请在当前窗口靠近正确阵眼')
        action,key=operation.split(':')
        if action=='soul':
            i=int(key);n=self.eyes[i]
            if n['polarity']!=POLARITIES[self.soul_step]:
                from native_dungeon_failure import fail
                leave=build_npc_leave(n['actor']);packets=fail(self,'阴阳眼次序错误，一次性阵眼已用错')
                self.soul_used.add(i);n['visible']=False;return [leave,*packets]
            last=self.soul_step==4;packets=[build_npc_leave(n['actor']),*r._notice('阴阳阵眼已消耗。')]
            self._event('soul:'+command_id,phase=self.phase+int(last),used=[]if last else sorted(self.soul_used|{i}),soul_ms=0 if last else r.context['puppet_xiaosiwu']['soul_ms']);self.soul_used.add(i);n['visible']=False;self.soul_step+=1
            if last:self.phase+=1;self._ritual_done()
            return packets
        order=('sanyinjiao','shenque')if self.challenge else('baihui','zusanli')
        if key!=order[self.acu_step]:return self._hit('wrong-acu',r._sample()[0])
        last=self.acu_step==1;packets=r._notice('助手已踩'+NAMES[key]+'。')
        if last:packets.extend(build_npc_leave(n['actor'])for n in self.eyes.values())
        self._event('rescue:'+command_id,phase=self.phase+int(last and self.acu_advances),acu_count=self.acu_count+int(last),
                    acu_step=0 if last else 1,acu_ms=0 if last else r.context['puppet_xiaosiwu']['acu_ms'],
                    next_acu_ms=self._stamp(30)if last else 0)
        self.acu_step+=1
        if last:
            if self.acu_advances:self.phase+=1
            self.acu_count+=1;self.acu_confirmed=True;self.next_acu=r.clock()+30;self.r.document_control.stagger_until=0;self._ritual_done()
        return packets

    def poll(self,*,position_ready=True):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;now=r.clock();sample=r._sample()if position_ready else None
        if sample is None:
            self.last_player=None
            if self.pending and now>self.pending['deadline']:self._cancel_pending();self.retry=now+1
            return self._advance_knives(None)if self.knives else []
        p=sample[0]
        if self.started is None:
            if self.pending is None:self._layout_request();return []
            return self._ground_poll()
        cast_locked=self._controlled()or now<npc_shangshan_cast_until(self.boss)
        if self.basic is not None and cast_locked:
            job=self.basic
            self._event('basic-cancel');self.basic=None;self.next_basic=r.clock()+2.5
            return self._end_basic(0x200)
        if self.wu and now>=self.wu_until:
            packets=r._notice('四无120秒未再命中，层数清除。');self._event('wu-expire',wu=0,wu_ms=0);self.wu=0;return packets
        if self.mode in('soul','acupoint','acu-arrival')and now>=self.due:
            from native_dungeon_failure import fail
            return fail(self,'阴阳阵超时'if self.mode=='soul'else'移穴未实际抵达'if self.mode=='acu-arrival'else'解穴超时')
        if self.contacts('silk',p,now):return self._hit('silk',p,sampled_at=now)
        if self.mode not in('acu-transfer','acu-teleport','acu-arrival'):self.last_player=p;self.player_at=now
        if self.mode=='idle':
            if self.phase<len(self.events)and self.boss['hp'][0]<=self.boss['hp'][1]*self.events[self.phase][0]//100:
                event=self.events[self.phase][1]
                if event in('soul','acupoint'):return self._ritual_start('soul_spawn'if event=='soul'else'acu_spawn',advance=True)
                packets=r._notice('丝线阶段启动。'if event=='silk'else'飞刀与增防分身阶段启动。');self._event('phase-start:'+event);self.mode=event+'_spawn';self.basic=None;return [*packets,*self._end_basic(0x200)]
            if self.acu_confirmed and now>=self.next_acu:return self._ritual_start('acu_spawn')
        if self.pending is not None:return self._ground_poll(p)
        if self.mode=='silk_spawn':self._request('silk',[dict(v,owner=k,kind='silk_'+k)for k,v in self.spec['silk_points'].items()]);return []
        if self.mode=='adds_spawn':self._request('adds',[dict(v,owner=k,kind='add_'+k)for k,v in self.spec['add_points'].items()]);return []
        if self.mode=='soul_spawn':self._request('soul',self.spec['soul_points']);return []
        if self.mode=='acu_spawn':
            site=self.acu_site;self._request('acupoint',[dict(site['anchor'],owner='anchor',kind='acupoint_anchor'),*[dict(v,owner=k,kind='eye_'+k)for k,v in site['eyes'].items()]]);return []
        if self.mode=='acu-transfer':
            a=p;b=self.eyes['anchor']['physical'];self._request('teleport',[dict(x=a[0]+(b[0]-a[0])*i/4,y=a[1]+(b[1]-a[1])*i/4,layer=a[3])for i in range(1,5)],origin=a);return []
        if self.mode=='acu-teleport':
            if not self.contacts('teleport',p):
                self.acu_path=None;self.acu_origin=None;self.mode='acu-transfer';return []
            return self._hit('teleport',p)
        if self.mode=='acu-arrival':
            if not self._near(p,self.eyes['anchor']['physical'],150):return []
            return self._hit('acupoint',p)
        if self.mode in('soul','acupoint'):return []
        if self.adds_active:
            due=[n for n in self.adds.values()if n['hp'][0]>0 and now>=n['defence_due']]
            if due:
                packets=r._notice(f'{len(due)}名存活分身使防御增加{len(due)*10}%。');draft=copy.deepcopy(r.store.state)
                due_ids={n['actor']for n in due};stamp=self._stamp(10)
                for row in draft.travel['instance']['puppet_xiaosiwu']['adds']:
                    if row[0]in due_ids:row[2]=stamp
                self._event('add-defence',draft,defence=self.defence_layers+len(due));self.defence_layers+=len(due)
                deadline=r.clock()+10
                for n in due:n['defence_due']=deadline
                return packets
            if now>=self.next_adds:self._request('adds',[dict(v,owner=k,kind='add_'+k)for k,v in self.spec['add_points'].items()]);return []
        if self.knives:
            before=r.store.state;packets=self._advance_knives(p)
            if r.store.state is not before:return packets
            for actor,n in self.knives.items():
                if n['step']is None:
                    a=n['physical'];distance=min(600,6000-n['distance']);d=n['direction'];self._request('knife-path',[dict(x=a[0]+math.cos(d)*distance*i/4,y=a[1]+math.sin(d)*distance*i/4,layer=a[3])for i in range(1,5)],origin=a)
                    if self.pending:self.pending['actor']=actor
                    return []
        if self.knives_enabled and self.knife_cast is None and now>=self.next_knife:
            packets=r._notice('飞刀锁定2秒：已锁定当前实际位置，移开并让刀穿过丝线。');self._event('knife-lock');self.knife_cast=dict(origin=self.boss['physical'],target=tuple(p),due=r.clock()+2);return packets
        if self.knife_cast is not None and now>=self.knife_cast['due']:
            a=self.knife_cast['origin'];self._request('knife-spawn',[dict(x=a[0],y=a[1],layer=a[3])]);return []
        if self.basic is not None:
            if now<self.basic['due']:return []
            if self.contacts(self.basic['kind'],p):return self._hit(self.basic['kind'],p)
            packets=r._notice('已避开全屏。'if self.basic['kind']=='full'else'已避开圆弧。');self._event('basic-avoided',**self._combo_progress());self._basic_done();return [*packets,*self._end_basic(0x400)]
        if now>=self.next_basic and not cast_locked:
            kind='full'if self.full_pending else'basic';sid=80590 if kind=='full'else 80551;a=self.boss['physical'];direction=math.atan2(p[1]-a[1],p[0]-a[0])
            self._event('basic-open');r.flow=(r.flow+1)&65535;self.basic_cast=(sid,r.flow,direction)
            self.basic=dict(kind=kind,sid=sid,origin=a,direction=direction,opened=r.clock(),due=r.clock()+(2 if kind=='full'else 1.5))
            return [build_cast_visual_probe(sid,self.boss['actor'],r.flow,routine=0x21,caster_direction=direction),*r._notice('第三下后全屏：2秒内三段跳。'if kind=='full'else f'圆弧第{self.basic_count%3+1}下：1.5秒后落下。')]
        return []

    def cleanup(self):
        packets=[build_npc_leave(n['actor'])for n in[*self.knives.values(),*self.eyes.values()]if n['visible']]
        packets.extend(self._end_basic(0x200))
        self._cancel_pending();self.knives={};self.eyes={};self.basic=None;self.silk={};self.adds={};return packets
