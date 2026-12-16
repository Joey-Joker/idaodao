"""信娘与咒哥双光环；明确资料数值及原召唤身份，其余为离线补充。"""
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn
from native_dungeon_packets import build_unit_powers,build_npc_move,build_npc_walk_speed
from native_dungeon_hazard import HazardHit

KEY='offline-xinniang-aura'


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/xinniang.json').read_text(encoding='utf8'))
    if data['schema']!='offline-document-xinniang-v1':raise ValueError('信娘光环资源版本不符')
    return data


def project(owner,combatant):
    mechanic=getattr(owner,'document_mechanics',None)
    if not isinstance(mechanic,Xinniang)or not mechanic.active():return combatant
    if any(note.startswith(KEY)for note in combatant.adapter_notes):return combatant
    stats=combatant.stats
    if combatant.actor_id==owner.mall.actor:
        add=mechanic.attack_stacks*6 if mechanic.unit is not None and mechanic.unit['hp'][0]>0 else 0
        if not add:return combatant
        stats=replace(stats,external_attack=tuple(min(2**31-1,v+add)for v in stats.external_attack),
            internal_attack=tuple(min(2**31-1,v+add)for v in stats.internal_attack))
    elif combatant.actor_id==owner.boss['actor']:
        factor=1+mechanic.defense_stacks*.1
        if factor==1:return combatant
        stats=replace(stats,external_defense=min(2**31-1,stats.external_defense*factor),
            internal_defense=min(2**31-1,stats.internal_defense*factor))
    else:return combatant
    return replace(combatant,stats=stats,adapter_notes=(*combatant.adapter_notes,KEY+':3s/+6;defense10%per-stack<=100;offline'))


class Xinniang:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.unit=None;self.pending=None;self.retry=0
        self.attack_stacks=0;self.defense_stacks=0;self.next_aura=0;self.next_damage=0;self.serial=1
        token=f'xinniang:{runtime.instance}:{uuid.uuid4().hex}'
        self.actor=(2<<48)|int.from_bytes(hashlib.sha256(token.encode()).digest()[:6],'big')
        self.merged=False;self.notified=0

    def active(self):
        return self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0

    def cleanup(self):
        self.attack_stacks=self.defense_stacks=0;self.pending=None
        return []

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def contacts(self,position):
        n=self.unit
        if n is None or n['hp'][0]<=0:return ()
        return(self.actor,)if n['physical'][3]==position[3]and math.dist(n['physical'][:3],position[:3])<=320 else()

    def _spawn(self,p):
        r=self.r;spec=resources()['encounters'][str(r.context['map_id'])];attrs=spec['attributes'];template=int(attrs['dwNpcID'])
        hp=int(attrs['nMAX_HP']);dp=int(attrs['nMAX_DINGLI']);initial=min(dp,int(attrs['nINIT_DINGLI']))
        wire=(round(p['x']),round(p['y']),round(p['wire_z']),self.boss['wire'][3])
        row=dict(boss_id=4,template_id=template,name='咒哥',level=int(attrs['nLevel']),max_hp=hp,skills=[],
            original_definition=dict(attributes=attrs),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
        node=dict(row=row,actor=self.actor,hp=(hp,hp),dingli=(initial,dp),wire=wire,
            physical=(p['x'],p['y'],p['physical_z'],wire[3]),spawn_wire=wire,
            spawn_physical=(p['x'],p['y'],p['physical_z'],wire[3]),step=None,aggro=True,phase=0,next_attack=0,
            skill_ready={},skill_index=0,last_move=r.clock(),target_is_boss=False,enemy=True,visible=True,service=False,
            owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='server-authored original auxiliary spawn')
        spawn=build_npc_spawn(NpcSpawn(self.actor,template,*wire[:3],layer=wire[3],name='咒哥',level=row['level'],
            hp=node['hp'],camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude'])))
        proposed=copy.deepcopy(r.store.state);proposed.travel['instance']['hp'][str(self.actor)]=[hp,hp];r._commit(proposed)
        self.unit=node;r.dungeon_units[self.actor]=node;self.next_aura=r.clock()+3;self.next_damage=r.clock()+2
        return [spawn,build_unit_powers(self.actor,hp=node['hp'],dingli=node['dingli']),
            *r._notice('咒哥出现：分开时每3秒加6点内外功，信娘同时叠防；将两人拉到4米内可清除双光环。')]

    def _advance_aura(self,now,packets):
        if self.unit is None:return
        n=self.unit
        if n['hp'][0]<=0:self.attack_stacks=0
        merged=n['hp'][0]>0 and n['physical'][3]==self.boss['physical'][3]and math.dist(n['physical'][:3],self.boss['physical'][:3])<=400
        if merged:
            if self.attack_stacks or self.defense_stacks:packets.extend(self.r._notice('花叶相合，双光环已抵消。'))
            self.attack_stacks=self.defense_stacks=0;self.next_aura=now+3
        elif now>=self.next_aura:
            count=int((now-self.next_aura)//3)+1;self.next_aura+=count*3
            self.defense_stacks=min(100,self.defense_stacks+count)
            if n['hp'][0]>0:self.attack_stacks+=count
            if now>=self.notified:
                packets.extend(self.r._notice(f'双光环：内外功各+{self.attack_stacks*6}，信娘防御{self.defense_stacks}/100层。'))
                self.notified=now+9
        self.merged=merged

    def poll(self):
        r=self.r;now=r.clock();packets=[]
        if not self.active()or not self.boss['aggro']:return []
        spec=resources()['encounters'][str(r.context['map_id'])]
        if self.unit is None and self.boss['hp'][0]*100>self.boss['hp'][1]*spec['phase_percent']:return []
        sample=r._sample()
        if sample is None:return []
        position=sample[0]
        entry=getattr(r.c.active[0],'entry_skills',None)
        from native_zhenwu_visual_resources import npc_shangshan_move_until
        controlled=self.unit is not None and entry is not None and entry.controlled(self.unit['actor'],include_npc_suppression=False)
        movement_locked=self.unit is not None and (controlled or now<npc_shangshan_move_until(self.unit))
        if self.unit is not None and self.unit['step']is not None and not movement_locked:
            n=self.unit;s=n['step'];ratio=max(0,min(1,(now-s['begin'])/(s['end_at']-s['begin'])))
            n['physical']=tuple(s['start'][i]+ratio*(s['end'][i]-s['start'][i])for i in range(3))+(n['physical'][3],)
            if ratio==1:n['wire']=s['wire_end'];n['step']=None
        if self.pending:
            pending=self.pending;answer=r.terrain.take(pending['id'])
            if answer is None and now<pending['deadline']:
                self._advance_aura(now,packets)
                return packets
            self.pending=None;self.retry=now+.25
            p=next((p for p in(answer or{}).get('points',())if p.get('ok')and p['key']==pending['key']),None)
            if p is not None and answer.get('scene',r.scene)==r.scene:
                if pending['kind']=='spawn':packets.extend(self._spawn(p))
                elif self.unit['hp'][0]>0 and self.unit['step']is None and not movement_locked:
                    n=self.unit;end=(p['x'],p['y'],p['physical_z'],n['wire'][3]);wire=(round(p['x']),round(p['y']),round(p['wire_z']),n['wire'][3])
                    distance=math.dist(n['physical'][:2],end[:2])
                    if distance>1 and wire!=n['wire']:
                        angle=math.atan2(end[1]-n['physical'][1],end[0]-n['physical'][0]);speed=int(n['row']['original_definition']['attributes']['nBattleSpeed'])
                        packets.extend((build_npc_walk_speed(n['actor'],speed),build_npc_move(n['actor'],n['wire'],wire,angle,speed=speed)))
                        n['step']=dict(start=n['physical'],end=end,wire_end=wire,begin=now,end_at=now+distance/speed)
        if self.unit is None:
            if now>=self.retry and not self.pending:
                x,y,z,layer=self.boss['wire'];key=f'xinniang-spawn:{self.actor}'
                ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],[dict(key=key,x=x+1000,y=y,layer=layer)],z)
                if ticket:self.pending=dict(id=ticket,key=key,kind='spawn',deadline=now+3)
            return packets
        n=self.unit
        self._advance_aura(now,packets)
        if n['hp'][0]<=0:return packets
        if controlled:return packets
        contacts=self.contacts(position)
        if contacts and now>=self.next_damage:
            hit=HazardHit(self,self.serial,contacts,tuple(position),0,skill_id=62105,source_actor=n['actor'],ordinary_skill=62105,interval=2.)
            packets.extend(r._attack(position,environment=hit))
        if r.store.state.powers[0][0]<=0:return packets
        if not movement_locked and not contacts and n['step']is None and not self.pending and now>=self.retry and n['physical'][3]==position[3]:
            dx,dy=position[0]-n['physical'][0],position[1]-n['physical'][1];distance=math.hypot(dx,dy)
            length=min(300,max(0,distance-200))
            if length>1:
                key=f'xinniang-move:{self.actor}'
                point=dict(key=key,x=round(n['physical'][0]+dx*length/distance),y=round(n['physical'][1]+dy*length/distance),layer=n['wire'][3])
                ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],[point],n['wire'][2])
                if ticket:self.pending=dict(id=ticket,key=key,kind='move',deadline=now+1.5)
        return packets
