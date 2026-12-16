"""龙首山附属单位与金钟罩：真实破定、站位、三次上限，同一战斗Store。"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from dataclasses import replace
from npc_protocol import NpcSpawn,build_npc_spawn
from native_dungeon_packets import build_unit_powers
from native_buff_protocol import build_buff_add,build_buff_remove

MAPS=frozenset((10940,10906,10924))
CROSS_BLADE=61565
CROSS_RANGE=6000


def attack_options(map_id,boss_id,options):
    if map_id in MAPS and boss_id==1:
        for option in options:
            if option['skill_id']in(62805,62806):
                option['stages']=(dict(skill_id=option['skill_id'],cast_ms=800,damaging=True),)
                option['cooldown_ms']=15000
                option.update(minimum_range=0,maximum_range=500)
    if map_id in MAPS and boss_id==2:
        for option in options:
            if option['skill_id']==CROSS_BLADE:
                option.update(maximum_range=CROSS_RANGE,document_mechanic='xiaopang_cross_blade')
    return options


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/auxiliaries.json').read_text(encoding='utf-8'))
    if data['schema']!='document-longshou-auxiliaries-v1':raise ValueError('龙首山附属单位资源版本不符')
    return data


class Longshou:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.pending=None;self.retry=0;self.unit=None
        self.started=False;self.buff_serial=0
        token=f"document-xiaopang:{runtime.instance}:{self.boss['actor']}:{uuid.uuid4().hex}"
        self.actor=(2<<48)|int.from_bytes(hashlib.sha256(token.encode()).digest()[:6],'big')

    def cleanup(self):
        self.pending=None
        return [] # 战斗单位的597与HP清理由DungeonRuntime统一处理。

    def poll(self):
        r=self.r;now=r.clock()
        if self.boss is not r.boss or self.boss['hp'][0]<=0 or not self.boss['aggro']:return []
        if not self.started:
            self.boss['skill_ready'][CROSS_BLADE]=now+30;self.started=True
        packets=[]
        if self.unit is None:
            if self.pending:
                response=r.terrain.take(self.pending['id'])
                if response is None:
                    if now<self.pending['deadline']:return []
                    self.pending=None;self.retry=now+1
                    return []
                pending=self.pending;self.pending=None
                point=next((p for p in response.get('points',())if p.get('ok')and p.get('key')==pending['key']),None)
                if response.get('scene',r.scene)!=r.scene or point is None:
                    self.retry=now+1;return []
                template=resources()['xiaopang_templates'][str(r.context['map_id'])]
                source=resources()['npcs'][str(template)];attrs=source['attributes']
                maximum=int(attrs['nMAX_HP']);dingli=int(attrs['nMAX_DINGLI'])
                wire=(round(point['x']),round(point['y']),round(point['wire_z']),self.boss['wire'][3])
                physical=(point['x'],point['y'],point['physical_z'],wire[3])
                row=dict(boss_id=self.boss['row']['boss_id'],template_id=template,name='张小胖',
                    level=int(attrs['nLevel']),max_hp=maximum,skills=[],
                    position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]),original_definition=dict(attributes=attrs))
                node=dict(row=row,actor=self.actor,hp=(maximum,maximum),dingli=(dingli,dingli),
                    wire=wire,physical=physical,spawn_wire=wire,spawn_physical=physical,step=None,aggro=False,
                    phase=0,next_attack=0,skill_ready={},last_move=now,skill_index=0,
                    target_is_boss=False,enemy=True,visible=True,service=False,shield_uses=0,shield_until=0,
                    owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='server-authored auxiliary NpcSpawn direction')
                spawn=build_npc_spawn(NpcSpawn(self.actor,template,*wire[:3],layer=wire[3],name=row['name'],
                    level=row['level'],hp=node['hp'],camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude'])))
                proposed=copy.deepcopy(r.store.state);proposed.travel['instance']['hp'][str(self.actor)]=[maximum,maximum]
                r._commit(proposed)
                r.dungeon_units[self.actor]=node;self.unit=node
                r.emit('dungeon_auxiliary_spawned',instance=r.instance,actor=self.actor,template=template,auxiliary_kind='xiaopang',hp=node['hp'],dingli=node['dingli'])
                return [spawn,build_unit_powers(self.actor,hp=node['hp'],dingli=node['dingli']),
                    *r._notice('许季鹰：先打空张小胖定力，再站到他背后挡刀。金钟罩整场最多挡三轮。')]
            if now>=self.retry:
                x,y,z,layer=self.boss['spawn_wire'];key=f'{r.instance}:xiaopang:{self.actor}'
                rid=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],[dict(key=key,x=x+400,y=y,layer=layer)],z)
                if rid:self.pending=dict(id=rid,key=key,deadline=now+9)
                else:self.retry=now+1
            return []
        node=self.unit
        if node['hp'][0]<=0:return []
        if node['dingli'][0]==0 and node['shield_until']==0:
            self.buff_serial+=1
            duration=int(node['row']['original_definition']['attributes']['nLIJIE_LAST_TIME'])
            node['shield_until']=now+duration/1000
            packets.append(build_buff_add(node['actor'],resources()['buffs']['shield'],node['actor'],self.buff_serial,duration))
            packets.extend(r._notice('张小胖已破定，金钟罩持续15秒；请让他挡在你和许季鹰之间。'))
        elif node['shield_until'] and now>=node['shield_until']:
            node['dingli']=(node['dingli'][1],node['dingli'][1]);node['shield_until']=0
            packets.append(build_buff_remove(node['actor'],resources()['buffs']['shield'],self.buff_serial))
            packets.append(build_unit_powers(node['actor'],dingli=node['dingli']))
        return packets

    def open_stage(self,job,position):
        if job['root']!=CROSS_BLADE:return None,[]
        if 'document_direction'not in job:
            job['document_direction']=math.atan2(position[1]-self.boss['physical'][1],position[0]-self.boss['physical'][0])
        direction=job['document_direction']+job['index']*math.pi/2
        direction=math.atan2(math.sin(direction),math.cos(direction))
        notice=self.r._notice('十字闪光刀诀：站在已破定的小胖背后，或提前离开刀光方向。')if job['index']==0 else []
        return direction,notice

    def inside(self,job,position):
        if not job or job['root']!=CROSS_BLADE:return None
        origin=self.boss['physical'];dx,dy=position[0]-origin[0],position[1]-origin[1]
        angle=job['direction'];forward=dx*math.cos(angle)+dy*math.sin(angle)
        side=-dx*math.sin(angle)+dy*math.cos(angle)
        return position[3]==origin[3]and abs(position[2]-origin[2])<=300 and 0<=forward<=CROSS_RANGE and abs(side)<=250

    def quote(self,skill,caster,defender,**kwargs):
        from native_dungeon_damage import quote_npc_attack
        data=self.r._npc_data();node=copy.deepcopy(data['nodes'][str(skill)])
        node['selection'].update(range=CROSS_RANGE,distanceMax=CROSS_RANGE)
        catalog=dict(data,nodes=dict(data['nodes'],**{str(skill):node}))
        caster=replace(caster,adapter_notes=(*caster.adapter_notes,
            'LOCAL document cross blade:60m four-direction rectangles;width5m;height3m;maximum-HP failure damage'))
        plan=quote_npc_attack(skill,caster,defender,catalog_data=catalog,aggregate_combo=False,**kwargs)
        hit=plan['hits'][0]
        if not hit['hit']:return plan
        # 资料明确刀光命中为致命失败，不能随旧低等级NPC系数退化成几十点伤害。
        # 仍进入原有职业防御/护盾/神兵复活管线；小胖遮挡在该管线前拦截。
        amount=defender.max_hp;damage=min(defender.hp,amount);hp=(defender.hp-damage,defender.max_hp)
        plan.update(document_damage_policy='cross_blade_max_hp_on_hit',carrier_incoming_damage=plan['incoming_damage'],
            incoming_damage=amount,damage=damage,new_hp=hp,killed=hp[0]==0)
        hit.update(document_damage=amount,incoming_damage=amount,damage=damage,new_hp=hp[0],critical=False)
        plan['feedback']['event37']=[(defender.actor_id,damage,hp[0],0)]
        plan['feedback']['power_sync']['powers'][0]=hp
        plan['feedback']['unit_dead_actor']=defender.actor_id if hp[0]==0 else None
        return plan

    def block(self,job,position,plan):
        node=self.unit
        if not job or job['root']!=CROSS_BLADE or node is None or node['hp'][0]<=0:return None
        if plan.get('incoming_damage',plan['damage'])<=0:return None
        if node['dingli'][0]>0 or self.r.clock()>=node['shield_until']:return None
        if node['shield_uses']>=3 and job.get('document_shield_actor')!=node['actor']:return None
        origin=self.boss['physical'];p=node['physical']
        if origin[3]!=position[3]or p[3]!=position[3]or abs(p[2]-position[2])>300:return None
        dx,dy=position[0]-origin[0],position[1]-origin[1];square=dx*dx+dy*dy
        if not square:return None
        along=((p[0]-origin[0])*dx+(p[1]-origin[1])*dy)/square
        if not 0<along<1:return None
        if math.hypot(p[0]-origin[0]-along*dx,p[1]-origin[1]-along*dy)>250:return None
        return node

    def blocked(self,node,job):
        if job.get('document_shield_actor')==node['actor']:return []
        node['shield_uses']+=1;job['document_shield_actor']=node['actor']
        self.r.emit('dungeon_xiaopang_block',instance=self.r.instance,actor=node['actor'],used=node['shield_uses'],limit=3)
        return self.r._notice(f'金钟罩挡下刀光，本场已使用{node["shield_uses"]}/3次。')


def create(runtime):
    if runtime.context['map_id']not in MAPS:return None
    if runtime.boss['row']['boss_id']==2:return Longshou(runtime)
    if runtime.boss['row']['boss_id']==3:
        from native_dungeon_tornado import Tornadoes
        return Tornadoes(runtime)
    if runtime.boss['row']['boss_id']==4:
        from native_dungeon_xinniang import Xinniang
        return Xinniang(runtime)
    return None
