"""路小佳种植、六轮花生阵及真实跳跃窗口；缺失参数按明示单人规则补齐。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,time,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_unit_dead,_npc_ground_path,build_npc_stop
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe

BAD_COUNTS=(1,1,2,3,3,3)
NAMES={'field':'花生田','water':'水桶','fertilizer':'肥料','seed':'种子','pesticide':'驱虫药','fire':'火堆','worm':'害虫','good':'好花生','bad':'黑花生（坏）','gold':'金花生（离线载体）','clone':'八荒剑影','placement':'花生格'}


@lru_cache(maxsize=1)
def resources():
    d=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/luxiaojia.json').read_bytes())
    if d['schema']!='offline-document-luxiaojia-v1':raise ValueError('路小佳机制数据版本不符')
    return d


@dataclass(frozen=True)
class LuxiaojiaHit(HazardHit):
    kind:str='gold'

    @property
    def receipt(self):return f'luxiaojia:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial or not m.gold_active or m.r.clock()<m.gold_due or self.actors!=(m.boss['actor'],):raise ValueError('金花生来袭已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        q=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['金花生12秒来自文件；120%最大HP及原20182407/68693候选载体为离线补充。'];return q

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('金花生伤害尚未提交')
        m.serial+=1;m.round+=1;m.gold_active=False;m.gold_resolved=True


class Luxiaojia:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss
        spec=resources()['encounters']['11562']
        if runtime.context['map_id']!=11562:
            spec=copy.deepcopy(spec)
            bx,by=spec['boss']['position']['x'],spec['boss']['position']['y']
            sx,sy=int(round(runtime.boss['spawn_physical'][0])),int(round(runtime.boss['spawn_physical'][1]))
            dx,dy=sx-bx,sy-by
            if dx or dy:
                for key in ('grid_points','clone_points','clone_extra_points','placement_points','material_points'):
                    coll=spec.get(key)
                    items=coll.values() if isinstance(coll,dict) else (coll or ())
                    for pt in items:
                        if isinstance(pt,dict) and 'x' in pt and 'y' in pt:
                            pt['x']+=dx;pt['y']+=dy
                if isinstance(spec.get('field_point'),dict):
                    spec['field_point']['x']+=dx;spec['field_point']['y']+=dy
        self.spec=spec;self.token=uuid.uuid4().hex
        self.serial=1;self.round=0;self.phase=0;self.started=None;self.mode='farming';self.nodes={};self.services={};self.ground={}
        self.pending=None;self.retry=0;self.query_serial=0;self.commands=[];self.seen={};self.carry=None;self.carry_generation=0
        self.planted=False;self.water=43;self.fertilizer=43;self.growth=0;self.tick_at=math.inf;self.weather=0;self.weather_at=math.inf
        self.worm=None;self.worm_move=None;self.worm_index=0;self.next_worm=math.inf;self.spray_ready=0
        self.wave=0;self.wave_fed=0;self.fed=0;self.fuse=False;self.next_wave=math.inf;self.retry_round=False
        self.gold_active=False;self.gold_due=math.inf;self.gold_resolved=False;self.gold_started=False;self.weak=False;self.skip=None;self.skip_used=False
        if 'luxiaojia_weak' in runtime.context:
            self.started=runtime.clock();self.phase=1;self.mode='weak';self.weak=True
            self.fed=30;self.wave=6;self.wave_fed=5;self.gold_resolved=True

    def active(self):return self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def _distance(self,p,q):return math.dist(p[:3],q[:3])if p[3]==q[3]else math.inf

    def _controlled(self):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(self.r.mall.actor))or self.r.clock()<self.r.document_control.stagger_until

    def _event(self,tag,draft=None,*,advance=True):
        r=self.r
        if draft is None:draft=copy.deepcopy(r.store.state)
        receipt=f'luxiaojia:{self.token}:event:{self.round}:{self.serial}:{tag}'
        if receipt in r.context['casts']:raise ValueError('路小佳事件重复提交')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft)
        if advance:self.round+=1
        else:self.serial+=1

    def _air(self):
        r=self.r;s=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if s is None:return None
        from native_air_fact import project
        return project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),s).get('original_native_is_air')

    def _skip_open(self):
        q=self.skip;r=self.r;e=getattr(r.c.active[0],'entry_skills',None)
        if q is None:return False
        air=self._air()
        if air is True:q['observed_air']=True
        elif air is False and q['observed_air']:self.skip=None;return False
        return e is q['owner']and e.interruption_serial==q['interruption_serial']and q['scope']==(r.mall.actor,r.context['map_id'],r.scene,r.instance)and r.clock()<q['due']and q['phase'].get('cancel_reason')in(None,'new_entry','other_accepted_cast')and air is True

    def project(self,c):
        if not self.active()or'luxiaojia-document'in c.adapter_notes:return c
        notes=(*c.adapter_notes,'luxiaojia-document')
        if c.actor_id==self.boss['actor']:
            floor=0 if self.weak or self._skip_open()else 1 if self.skip_used else c.max_hp*51//100
            return replace(c,hp_floor=min(c.hp,floor),adapter_notes=notes)
        if c.actor_id in self.nodes:return replace(c,visible=False,adapter_notes=notes)
        return c

    def accepted(self,key,cast):
        r=self.r;e=getattr(r.c.active[0],'entry_skills',None)
        if not self.active()or r.casts.get(key)is not cast or not cast['charged']or not cast['accepted']or self.seen.get(key)==id(cast):return []
        if cast['instance']!=r.instance or cast['scene']!=r.scene:return []
        if self.mode!='array'or e is None or key[0]not in(1101091,1101291,1101391)or self.skip_used or self.boss['hp'][0]!=self.boss['hp'][1]*51//100:return []
        phases=[p for raw,p in e.issued.items()if p['root']==key[0]and p['flow']==key[1]and p['kind']=='default'and p.get('done')and e.authorize(raw)is p and 'native45_committed_at'in p]
        if phases:
            p=phases[0]
            if f'entry:{cast["entry_prefix"]}:{p["ordinal"]}:{p["skill"]}'not in r.context['casts']:raise ValueError('路小佳跳跃缺少真实提交凭据')
            self.skip=dict(owner=e,phase=p,interruption_serial=e.interruption_serial,scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance),due=p['native45_committed_at']+3,observed_air=self._air()is True);self.skip_used=True
            self.seen[key]=id(cast)
        return []

    def action_committed(self):
        if not self.active()or self.carry is None:return []
        packets=self.r._notice('技能实际释放成功，手中物品已掉落消失。')
        self.carry=None;self.carry_generation+=1;self.round+=1;return packets

    def _node(self,kind,key,physical,wire,*,slot=None):
        template=20182411+slot if kind=='good'else self.spec['kinds']['peanut'if kind=='gold'else kind]
        a=self.spec['npcs'][str(template)]['attributes'];hp=int(a['nMAX_HP']);actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{key}'.encode()).digest()[:6],'big')
        row=dict(boss_id=self.boss['row']['boss_id'],template_id=template,name=NAMES[kind],level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
        return dict(actor=actor,row=row,hp=(hp,hp),dingli=(0,0),kind=kind,slot=slot,physical=physical,wire=wire,spawn_physical=physical,spawn_wire=wire,step=None,aggro=False,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=0,target_is_boss=False,enemy=kind=='clone',visible=True,service=kind!='clone',owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='路小佳原布局')

    def _spawn(self,n):
        a=n['row']['original_definition']['attributes'];w=n['wire']
        return build_npc_spawn(NpcSpawn(n['actor'],n['row']['template_id'],*w[:3],layer=w[3],name=n['row']['name'],level=n['row']['level'],hp=n['hp'],camp=int(a['dwGang']),nature=int(a['dwAttitude'])))

    def _request(self,kind,*,command_id=None):
        r=self.r
        if self.pending is not None or r.clock()<self.retry:return
        if kind=='initial':
            layout=[dict(self.spec['field_point'],role='field'),dict(self.spec['fire_point'],role='fire')]
            layout +=[dict(p,role=k)for k,p in self.spec['material_points'].items()]
            layout +=[dict(p,role='grid:'+str(i))for i,p in enumerate(self.spec['grid_points'])]
            layout +=[dict(p,role='worm:'+str(i))for i,p in enumerate(self.spec['worm_points'])]
            origin=None;driver=None
        else:
            origin=self.worm['physical'];driver=r._sample()[0];fire=self.services['fire']['physical'];distance=self._distance(origin,fire);length=min(700,distance);dx=(fire[0]-origin[0])/distance;dy=(fire[1]-origin[1])/distance
            layout=[dict(x=round(origin[0]+dx*length*i/4),y=round(origin[1]+dy*length*i/4),layer=origin[3],role='spray:'+str(i))for i in range(1,5)]
        points=[dict(key=f'luxiaojia:{self.token}:{self.query_serial}:{i}',x=p['x'],y=p['y'],layer=p['layer'])for i,p in enumerate(layout)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,command_id=command_id,layout=layout,points=points,ticket=ticket,answer=None,deadline=r.clock()+2,origin=origin,driver=driver,carry_generation=self.carry_generation);self.query_serial+=1
        else:self.retry=r.clock()+1

    def _ground_poll(self):
        r=self.r;q=self.pending;now=r.clock()
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')};valid=answer is not None and now<=q['deadline']and answer.get('scene')==r.scene;height=q['origin'][2]if q['origin']else None
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('physical_z','wire_z')):valid=False;break
            if height is not None and abs(v['physical_z']-height)>80:valid=False;break
            if q['origin']:height=v['physical_z']
        if q['kind']=='spray':
            sample=r._sample();valid=valid and sample is not None and self._distance(sample[0],q['driver'])<=60 and not self._controlled()and self.carry is not None and self.carry['kind']=='pesticide'and self.carry_generation==q['carry_generation']and self.worm is not None and self.worm['physical']==q['origin']
        if not valid:
            if answer is None:r.terrain.cancel_height(q['ticket'])
            self.pending=None;self.retry=now+1;return []
        physical=[(p['x'],p['y'],rows[p['key']]['physical_z'],p['layer'])for p in q['points']];wires=[(p['x'],p['y'],round(rows[p['key']]['wire_z']),p['layer'])for p in q['points']]
        if q['kind']=='initial':
            ground={p['role']:(a,b)for p,a,b in zip(q['layout'],physical,wires)};nodes={k:self._node(k,k,*ground[k])for k in('field','fire','water','fertilizer','seed','pesticide')}
            nodes.update({'grid:'+str(i):self._node('placement','grid:'+str(i),*ground['grid:'+str(i)],slot=i)for i in range(16)})
            packets=[self._spawn(n)for n in nodes.values()]+r._notice('种植阶段：步行搬种、水、肥；水肥41时加2。六次健康生长后进入花生阵。');self._event('initial')
            self.ground=ground;self.services=nodes;self.nodes.update({n['actor']:n for n in nodes.values()});self.started=r.clock()
        else:
            n=self.worm;path=[n['physical'],*physical];wire_path=[n['wire'],*wires];lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])];direction=math.atan2(path[-1][1]-path[0][1],path[-1][0]-path[0][0]);packets=[_npc_ground_path(n['actor'],wire_path,direction,speed=300)]
            self._event('spray');self.commands=(self.commands+[q['command_id']])[-256:]
            begin=r.clock();self.worm_move=dict(path=path,wires=wire_path,lengths=lengths,begin=begin,due=begin+sum(lengths)/300);self.spray_ready=begin+1
        self.pending=None;return packets

    def _worm_poll(self):
        if self.worm_move is None:return []
        r=self.r;s=self.worm_move;n=self.worm;left=max(0,min(sum(s['lengths']),(r.clock()-s['begin'])*300))
        for i,length in enumerate(s['lengths']):
            if left<=length or i==len(s['lengths'])-1:
                f=min(1,left/length)if length else 1;a,b=s['path'][i:i+2];wa,wb=s['wires'][i:i+2];p=tuple(a[j]+(b[j]-a[j])*f for j in range(3))+(a[3],);w=tuple(round(wa[j]+(wb[j]-wa[j])*f)for j in range(3))+(wa[3],);break
            left-=length
        if r.clock()<s['due']:n['physical']=p;n['wire']=w;return []
        burn=self._distance(p,self.services['fire']['physical'])<=150;packets=[build_npc_leave(n['actor'])]if burn else[build_npc_stop(n['actor'],w,0.)]
        self._event('worm-burn'if burn else'worm-stop',advance=False);n['physical']=p;n['wire']=w;self.worm_move=None
        if burn:n['visible']=False;self.worm=None;self.next_worm=r.clock()+20
        return packets

    def _wave_nodes(self):return [n for n in self.nodes.values()if n['kind']in('good','bad','clone','gold')and n['visible']]

    def _begin_wave(self):
        r=self.r;number=self.wave if self.retry_round else self.wave+1;number=min(number,6);nodes=[]
        for slot in range(6):nodes.append(self._node('good',f'wave:{number}:{self.round}:good:{slot}',*self.ground['grid:'+str(slot)],slot=slot))
        for i in range(BAD_COUNTS[number-1]):
            slot=6+i*4;nodes.append(self._node('bad',f'wave:{number}:{self.round}:bad:{i}',*self.ground['grid:'+str(slot)],slot=slot));slot+=1;nodes.append(self._node('clone',f'wave:{number}:{self.round}:clone:{i}',*self.ground['grid:'+str(slot)],slot=slot))
        old=self._wave_nodes();draft=copy.deepcopy(r.store.state);ctx=draft.travel['instance'];old_ids={n['actor']for n in old}
        for actor in old_ids:ctx['hp'].pop(str(actor),None)
        ctx['dead']=[a for a in ctx['dead']if a not in old_ids]
        for n in nodes:
            if n['kind']=='clone':ctx['hp'][str(n['actor'])]=list(n['hp'])
        packets=[build_npc_leave(n['actor'])for n in old]+[self._spawn(n)for n in nodes]+r._notice(f'花生阵第{number}轮：最多投喂5颗好花生，留一颗引信，坏花生炸分身。'+('先布阵，再到花生田启动金花生；启动后才能投喂或引爆。'if number==6 else''))
        self._event('wave-start',draft)
        for n in old:n['visible']=False;r.dungeon_units.pop(n['actor'],None)
        for n in nodes:
            self.nodes[n['actor']]=n
            if n['kind']=='clone':r.dungeon_units[n['actor']]=n
        if not self.retry_round:self.wave_fed=0
        self.wave=number;self.retry_round=False;self.fuse=False;self.carry=None;self.carry_generation+=1;self.next_wave=math.inf;self.gold_active=False;self.gold_started=False;self.gold_due=math.inf;self.gold_resolved=number!=6
        return packets

    def _geometry(self,p,held,ops):
        if self.weak:return None
        now=self.r.clock()
        g=dict(kind='luxiaojia',stage=self.mode,player=p[:2]if p else None,center=self.services['field']['physical'][:2],
               reach=600,held=held,sites=[],cells=[],chain=[],hits=[],gold=self.gold_active)
        if self.mode=='farming':
            g['sites']=[dict(key=k,label=NAMES[k],position=self.services[k]['physical'][:2])for k in ('field','water','seed','pesticide','fertilizer','fire')]
            if self.worm:g['sites'].append(dict(key='worm',label='害虫',position=self.worm['physical'][:2]))
            if held=='pesticide':
                task='跟着害虫，靠近后反复喷向火堆'if self.worm else'害虫已清，放下驱虫药'
            elif held:task='步行回田使用'+NAMES[held]if self.planted==(held!='seed')else'放下手持物品，'+('先播种'if not self.planted else'已播种')
            elif not self.planted:task='向北取种，再步行回花生田'
            elif self.worm:task='向南取驱虫药，跟随害虫喷向火堆'
            elif min(self.water,self.fertilizer)<=41:task='向西取水'if self.water<=self.fertilizer else'向东取肥料'
            else:task='水肥保持 41–45，降到 41 补 2'
            if self.planted:task+=f' · 下次生长 {max(0,self.tick_at-now):.1f} 秒'
        else:
            nodes=self._wave_nodes()
            nuts={n['slot']:n for n in nodes if n['kind']in('good','bad')}
            clones={n['slot']for n in nodes if n['kind']=='clone'and n['hp'][0]}
            g['cells']=[dict(slot=i,position=self.services['grid:'+str(i)]['physical'][:2],
                             nut=nuts[i]['kind']if i in nuts else None,clone=i in clones)for i in range(16)]
            if self.next_wave!=math.inf:task=f'布阵中 · {max(0,self.next_wave-now):.1f} 秒'
            elif self.wave==6 and not self.gold_started:task='布阵后到田边启动金花生，限时 12 秒'
            elif held=='bad':task='投向分身或放到阵中，投本体会给他回血'
            elif self.gold_active:task=f'金花生 {max(0,self.gold_due-now):.1f} 秒 · 炸黑花生或喂满 30 颗'
            elif held=='good'and self.wave_fed<5:task='投给路小佳，留一颗作引信'
            elif self.wave_fed<5:task=f'本轮还需投喂 {5-self.wave_fed} 颗好花生'
            elif self.fuse and not clones:task='本轮完成'
            elif self.fuse:task='用黑花生消灭剩余分身'
            else:task='靠近剩下的好花生，确认连线再点燃'
            ignite=next((o for o in ops if o['enabled']and o['id'].startswith('ignite:')),None)
            if ignite:
                source=self.nodes[int(ignite['id'].split(':')[1])]
                exploded,targets,_=self._chain(source)
                g.update(chain=[n['slot']for n in exploded],hits=[n['slot']for n in targets])
                task+=f' · 第{source["slot"]+1}格可炸 {len(targets)}/{len(clones)} 个分身'
                lost=sum(n['kind']=='good'for n in exploded)
                if lost>1:task+=f'，会消耗 {lost} 颗好花生'
            if not self.skip_used and self.boss['hp'][0]==self.boss['hp'][1]*51//100:task+=' · 51% 可起跳，落地前击杀'
        g['task']=task if p else '等待角色位置'
        return g

    def state(self):
        if not self.active()or self.started is None:return None
        r=self.r;sample=r._sample();p=sample[0]if sample else None;free=p is not None and not self._controlled()and not(self.gold_active and r.clock()>=self.gold_due)and(self.mode=='farming'or self.next_wave==math.inf);ops=[];near=lambda n:bool(free and self._distance(p,n['physical'])<=600)
        held=self.carry['kind']if self.carry else None;text=f'水{self.water} / 肥{self.fertilizer}，天气{("晴","阴","雨")[self.weather]}；生长{self.growth}/6。手持{NAMES[held]if held else"无"}。'
        if self.mode=='farming':
            for k in('water','fertilizer','seed','pesticide'):ops.append(dict(id='take:'+k,label='取'+NAMES[k],enabled=bool(near(self.services[k])and held is None)))
            ops.append(dict(id='apply',label='向田中使用手持材料',enabled=bool((held in('water','fertilizer')if self.planted else held=='seed')and near(self.services['field']))))
            if self.worm is not None:ops.append(dict(id='spray',label='喷虫朝火堆推进7米',enabled=bool(held=='pesticide'and near(self.worm)and self.worm_move is None and self.pending is None and r.clock()>=max(self.retry,self.spray_ready))))
        elif not self.weak:
            text=f'花生阵第{self.wave}/6轮，本轮投喂{self.wave_fed}/5，累计{self.fed}/30。引信'+('已爆'if self.fuse else'未爆')+f'；手持{NAMES[held]if held else"无"}。'
            if self.gold_active:text+=f'金花生余{max(0,self.gold_due-r.clock()):.1f}秒。'
            armed=self.wave!=6 or self.gold_started
            if self.wave==6 and not self.gold_started:ops.append(dict(id='startgold',label='启动金花生（12秒）',enabled=near(self.services['field'])))
            for n in self._wave_nodes():
                if n['kind']in('good','bad'):ops.append(dict(id=f'pickup:{n["actor"]}',label=f'第{n["slot"]+1}格 · 拾取'+NAMES[n['kind']],enabled=bool(held is None and near(n))))
                if n['kind']=='good':ops.append(dict(id=f'ignite:{n["actor"]}',label=f'第{n["slot"]+1}格 · 点燃引信',enabled=bool(armed and near(n))))
                if n['kind']=='clone'and n['hp'][0]>0:ops.append(dict(id=f'throw:{n["actor"]}',label=f'向第{n["slot"]+1}格分身投花生',enabled=bool(armed and free and held in('good','bad')and self._distance(p,n['physical'])<=5000)))
            ops.append(dict(id='throw:boss',label='投向本体（回复5%）'if held=='bad'else'向本体投好花生',enabled=bool(armed and free and held in('good','bad')and self._distance(p,self.boss['physical'])<=5000 and(held=='bad'or self.wave_fed<5))))
            occupied={n['slot']for n in self._wave_nodes()if n['kind']in('good','bad')}
            for i in range(16):ops.append(dict(id='place:'+str(i),label=f'把花生摆在第{i+1}格',enabled=bool(held in('good','bad')and i not in occupied and near(self.services['grid:'+str(i)]))))
            ops.append(dict(id='retry',label='重置本轮布阵（保留已投喂数）',enabled=bool(free and not self.gold_active and self.next_wave==math.inf)))
        else:text='已累计30颗，路小佳永久虚弱；击杀即可完成。'
        if held:ops.append(dict(id='discard',label='放弃手持物品',enabled=free))
        if self._skip_open():text+=' 51%起跳击杀窗口生效，落地或3秒上限关闭。'
        return dict(token=self.token,round=self.round,title='路小佳 · 种植与花生阵',text=text,operations=ops,geometry=self._geometry(p,held,ops))

    def _kill_packets(self,targets,draft):
        from native_dungeon_units import prepare_death
        packets=[]
        for n in targets:
            draft.travel['instance']['hp'][str(n['actor'])]=[0,n['hp'][1]];prepare_death(self.r,draft,n,self.r.rng)
            packets.extend((build_unit_powers(n['actor'],hp=(0,n['hp'][1])),build_unit_dead(n['actor'],timestamp=int(time.time()))))
        return packets

    def _chain(self,start):
        available={n['slot']:n for n in self._wave_nodes()if n['kind']in('good','bad')};visited={start['slot']};queue=[start['slot']]
        while queue:
            slot=queue.pop();x,y=divmod(slot,4)
            for other in available:
                a,b=divmod(other,4)
                linked=abs(a-x)+abs(b-y)==1 or available[slot]['kind']=='bad'and available[other]['kind']=='bad'and(a==x or b==y)
                if other not in visited and linked:visited.add(other);queue.append(other)
        exploded=[available[i]for i in visited];bad=[n['slot']for n in exploded if n['kind']=='bad'];targets=[]
        for n in self._wave_nodes():
            if n['kind']=='clone'and n['hp'][0]>0 and any(n['slot']//4==s//4 or n['slot']%4==s%4 for s in bad):targets.append(n)
        return exploded,targets,bool(bad)

    def interact(self,operation,token,round_id,command_id):
        view=self.state();r=self.r
        if view is None or token!=self.token or round_id!=self.round or command_id in self.commands:raise ValueError('路小佳指令已过期')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('路小佳距离、持物或阶段不符')
        action,_,value=operation.partition(':');held=self.carry;packets=[];draft=None;targets=[];exploded=[];break_gold=False;new_node=None
        if action=='spray':
            self._request('spray',command_id=command_id)
            if self.pending is None:raise ValueError('未取得喷药路径，请稍后重试')
            return []
        if action=='startgold':new_node=self._node('gold',f'gold:{self.round}',*self.ground['field']);packets=[self._spawn(new_node)]+r._notice('金花生已出现：12秒内引爆黑花生或累计30颗！')
        elif action=='take':packets=r._notice('已拿起'+NAMES[value]+'；使用技能或翻滚会消失。')
        elif action=='apply':
            packets=r._notice('已播种，水肥初始43。'if held['kind']=='seed'else NAMES[held['kind']]+'增加2。')
        elif action=='pickup':n=self.nodes[int(value)];packets=[build_npc_leave(n['actor'])]
        elif action=='place':
            slot=int(value);new_node=self._node(held['kind'],f'placed:{self.round}',*self.ground['grid:'+str(slot)],slot=slot);packets=[self._spawn(new_node)]
        elif action=='ignite':
            exploded,targets,break_gold=self._chain(self.nodes[int(value)]);draft=copy.deepcopy(r.store.state);packets=[build_npc_leave(n['actor'])for n in exploded]+self._kill_packets(targets,draft)+r._notice('好花生连线引爆；黑花生沿同排同列炸分身。')
        elif action=='throw':
            draft=copy.deepcopy(r.store.state)
            if value=='boss':
                if held['kind']=='bad':
                    hp=min(self.boss['hp'][1],self.boss['hp'][0]+self.boss['hp'][1]*5//100);draft.travel['instance']['hp'][str(self.boss['actor'])]=[hp,self.boss['hp'][1]];packets=[build_unit_powers(self.boss['actor'],hp=(hp,self.boss['hp'][1]))]+r._notice('坏花生使本体回复5%最大气血，不计投喂。')
                else:packets=r._notice(f'投喂好花生：累计{self.fed+1}/30。')
            elif held['kind']=='bad':targets=[self.nodes[int(value)]];break_gold=True;packets=self._kill_packets(targets,draft)+r._notice('黑花生炸掉分身，并中断本波金花生。')
            else:packets=r._notice('好花生投给分身无效，已消耗。')
        elif action=='retry':packets=r._notice('3秒后重置本轮；已投喂数保留，上限仍为本轮5颗。')
        else:packets=r._notice('已放弃手持物品。')
        finish=operation=='throw:boss'and held['kind']=='good'and self.fed==29
        if finish:
            ctx=draft.travel['instance'];ctx['luxiaojia_weak']=True
            clones={n['actor']for n in self._wave_nodes()if n['kind']=='clone'}
            for actor in clones:ctx['hp'].pop(str(actor))
            ctx['dead']=[actor for actor in ctx['dead']if actor not in clones]
        self._event(operation,draft);now=r.clock()
        if action=='startgold':self.nodes[new_node['actor']]=new_node;self.gold_started=True;self.gold_active=True;self.gold_due=now+12;self.gold_resolved=False
        elif action=='take':self.carry=dict(kind=value)
        elif action=='apply':
            if held['kind']=='seed':
                self.planted=True;self.water=self.fertilizer=43;self.growth=0;self.tick_at=now+10
                if self.weather_at==math.inf:self.weather_at=now+20;self.next_worm=now+20
            elif held['kind']=='water':self.water+=2
            else:self.fertilizer+=2
            self.carry=None
        elif action=='pickup':n['visible']=False;self.carry=dict(kind=n['kind'])
        elif action=='place':self.nodes[new_node['actor']]=new_node;self.carry=None
        elif action=='ignite':
            self.fuse=True
            for n in exploded:n['visible']=False
        elif action=='throw':
            if value=='boss':
                if held['kind']=='bad':self.boss['hp']=(hp,self.boss['hp'][1])
                else:self.fed+=1;self.wave_fed+=1
            self.carry=None
        elif action=='retry':self.retry_round=True;self.next_wave=now+3;self.carry=None
        else:self.carry=None
        for n in targets:n['hp']=(0,n['hp'][1])
        if finish:
            self.weak=True;self.mode='weak';self.next_wave=math.inf;self.skip=None
            for actor in clones:r.dungeon_units.pop(actor)
            packets.extend(self.cleanup())
        elif break_gold and self.gold_active:packets.extend(self._retire_gold())
        if finish or break_gold:self.gold_active=False;self.gold_resolved=True
        self.carry_generation+=1;self.commands=(self.commands+[command_id])[-256:];return packets

    def _retire_gold(self):
        packets=[]
        for n in self._wave_nodes():
            if n['kind']=='gold':
                n['visible']=False;packets.append(build_npc_leave(n['actor']))
        return packets

    def poll(self,*,position_ready=True):
        if not self.active():return []
        r=self.r;now=r.clock();sample=r._sample()if position_ready else None
        if self.skip:
            air=self._air()if sample is not None else None
            if air is True:self.skip['observed_air']=True
            if now>=self.skip['due']or air is False and self.skip['observed_air']:self.skip=None
        if self.weak:return []
        if self.gold_active and now>=self.gold_due:
            if sample is None:return []
            packets=r._attack(sample[0],environment=LuxiaojiaHit(self,self.serial,(self.boss['actor'],),tuple(sample[0]),min(2**31-1,r.store.state.powers[0][1]*120//100),skill_id=self.spec['skills']['punishment']))
            if not self.gold_active:packets.extend(self._retire_gold())
            return packets
        if self.pending is not None and (sample is not None or now>self.pending['deadline']):
            packets=self._ground_poll()
            if packets:return packets
        if self.started is None:
            if sample is not None:self._request('initial')
            return []
        if self.mode=='farming':
            packets=self._worm_poll()
            if packets:return packets
            if not self.planted:return []
            if self.water>45 or self.fertilizer>45:
                packets=r._notice('过量导致烂根，请重新取种播种。');self._event('rot');self.planted=False;self.growth=0;return packets
            if now>=self.weather_at and now>=npc_shangshan_cast_until(self.boss):
                weather=(self.weather+1)%3;sid=self.spec['skills'][('weather_dry','weather_normal','weather_rain')[weather]];packets=[build_cast_visual_probe(sid,self.boss['actor'],(r.flow+1)&65535,routine=0x21)]+r._notice('天气转为'+('晴','阴','雨')[weather]+'。');self._event('weather',advance=False);self.weather=weather;self.weather_at=r.clock()+20;return packets
            if now>=self.tick_at:
                water=max(0,self.water+(-2,-1,1)[self.weather]);fert=max(0,self.fertilizer-1);healthy=41<=water<=45 and 41<=fert<=45 and self.worm is None;growth=self.growth+int(healthy);packets=r._notice(f'水{water} / 肥{fert}，生长{growth}/6'+('，有虫暂停。'if self.worm else'。'));self._event('growth',advance=growth>=6)
                self.water=water;self.fertilizer=fert;self.growth=growth;self.tick_at=r.clock()+10
                if growth>=6:self.mode='array';self.phase=1;self.next_wave=r.clock()+3;self.carry=None;self.carry_generation+=1
                return packets
            if self.worm is None and now>=self.next_worm:
                n=self._node('worm',f'worm:{self.worm_index}',*self.ground['worm:'+str(self.worm_index%7)]);packets=[self._spawn(n)]+r._notice('害虫出现，取驱虫药，近6米反复喷向火堆。');self._event('worm-spawn',advance=False);self.nodes[n['actor']]=n;self.worm=n;self.worm_index+=1;return packets
            return []
        if now>=self.next_wave:return self._begin_wave()
        if self.wave and self.wave<6 and self.wave_fed==5 and self.fuse and all(n['hp'][0]==0 for n in self._wave_nodes()if n['kind']=='clone')and self.next_wave==math.inf:
            packets=r._notice('本轮投喂、引信与分身均完成，3秒后下一轮。');self._event('wave-done');self.next_wave=r.clock()+3;return packets
        return []

    def cleanup(self):
        if self.pending and self.pending['answer']is None:self.r.terrain.cancel_height(self.pending['ticket'])
        packets=[build_npc_leave(n['actor'])for n in self.nodes.values()if n['visible']and n['actor']not in self.r.dungeon_units];self.nodes={};self.services={};self.pending=None;self.carry=None;self.worm_move=None;self.skip=None;return packets


def attack_options(mid,bid,options):
    if(mid,bid) not in ((11562,4),(10221,1)):return options
    basic=resources()['encounters']['11562']['skills']['basic']
    filtered=[o for o in options if o['skill_id'] in basic]
    return filtered or options
