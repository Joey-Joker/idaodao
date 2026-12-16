"""久蚩离线机制：同批法相击杀、真实破冰、三千世界和100秒重置。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_npc_walk_speed,_npc_ground_path,build_unit_powers,build_npc_stop
from native_dungeon_hazard import HazardHit
from native_dungeon_units import position as unit_position
from native_zhenwu_visual_resources import npc_shangshan_cast_until, npc_shangshan_move_until
from skill_protocol import build_cast_visual_probe
from native_dungeon_cast_visuals import CastVisuals

@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/jiuchi.json').read_bytes())
    if data['schema']!='offline-document-jiuchi-v1':raise ValueError('久蚩机制数据版本不符')
    return data

@dataclass(frozen=True)
class JiuchiHit(HazardHit):
    job_id:int=0

    @property
    def receipt(self):return f'jiuchi:{self.controller.token}:{self.controller.epoch}:hit:{self.serial}:{self.job_id}'

    def validate(self):
        m=self.controller;j=m.jobs.get(self.job_id)
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial or j is None:raise ValueError('久蚩来袭已换代')
        if self.source is None or self.source['hp'][0]<=0 or(j['source'],j['skill'])!=(self.source_actor,self.skill_id)or not self.actors or self.actors!=m.contacts(self.job_id,self.position):raise ValueError('久蚩来袭来源或接触已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate()
        from native_dungeon_damage import quote_npc_attack,POLICY
        m=self.controller;data=m.r._npc_data();node=copy.deepcopy(data['nodes'][str(self.skill_id)]);j=m.jobs[self.job_id]
        node['selection'].update(distanceMin=0,distanceMax=100000,range=100000)
        multiplier=m.rules['final']['boss_attack_multiplier']if m.final_started is not None and self.source is m.boss else m.rules['opening']['failed_survivor_attack_multiplier']if self.source_actor in m.strengthened else 1
        node['fields']['m_fLifeDamageFactor']=j['factor']*multiplier
        plan=quote_npc_attack(self.skill_id,replace(m.r._npc(self.source),enemy=True),defender,policy=POLICY,rng=m.r.rng,catalog_data=dict(data,nodes={**data['nodes'],str(self.skill_id):node}),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
        plan.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors,document_offline_factor=node['fields']['m_fLifeDamageFactor'])
        return plan

    def prepare_shared(self,draft):
        return []

    def committed(self,plan):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('久蚩来袭尚未提交')
        m.serial+=1;m.round+=1;m.jobs.pop(self.job_id,None)

class Jiuchi:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.mid=str(runtime.context['map_id']);self.challenge=self.mid=='11609'
        self.spec=resources()['encounters'][self.mid];self.rules=resources()['rules'];self.token=uuid.uuid4().hex;self.bound_scope=self.scope()
        self.closed=False;self.epoch=0;self.round=0;self.serial=1;self.transaction_serial=0;self.entity_serial=0;self.job_serial=0;self.query_serial=0
        self.cast_visuals=CastVisuals();self.nodes={};self.jobs={};self.ground={};self.pending=None;self.retry=0;self.started=None;self.terminal_retired=()
        self.opening_started=False;self.opening_done=False;self.opening_ids=();self.revive_at=None;self.strengthened=set()
        self.phase=0;self.world=None;self.world_count=0;self.world_clear=False;self.world_starting=None
        self.bind=False;self.ice=None;self.channel=None;self.control_generation=0;self.control_started=None;self.escape_until=0;self.escape_casts={};self.escape_facts={};self.accepted_casts={};self.commands=[]
        self.next_basic=self.next_negatives=self.next_world_hazard=math.inf;self.water_inside=False;self.next_water_freeze=math.inf;self.water_mark=None
        self.final_started=None;self.final_deadline=None;self.last_countdown=None;self.death_at=None;self.final_cleaned=False;self.history=[]
        from native_dungeon_lianhua_input import NativeLianhua
        self.native=NativeLianhua(self,113129)

    def scope(self):return self.r.mall.actor,self.r.context['map_id'],self.r.scene,self.r.instance
    def active(self):return not self.closed and self.scope()==self.bound_scope and self.r.active()and self.r.boss is self.boss and self.r.context['hp'][str(self.boss['actor'])][0]>0 and self.r.store.state.powers[0][0]>0
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def action_committed(self):return []
    def store_committed(self):return None
    def prepare_death(self,draft,node):return None

    def speed_frame(self,slow=None):
        value=int(self.water_inside)if slow is None else slow
        return dict(token=self.token,scope=self.scope(),boss=id(self.boss),slow=value,
            multiplier=self.rules['worlds']['water']['slow_factor']if value else 1.)

    def _event(self,tag,draft=None,*,slow_after=None):
        if self.scope()!=self.bound_scope:raise ValueError('久蚩事件所属场景已变化')
        if draft is None:draft=copy.deepcopy(self.r.store.state)
        receipt=f'jiuchi:{self.token}:{self.epoch}:event:{self.round}:{tag}'
        if receipt in self.r.context['casts']:raise ValueError('久蚩事件重复提交')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        r=self.r;e=r.c.active[0].entry_skills;speed=None
        if slow_after is not None:
            from native_dungeon_speed import prepare_override
            from native_career_speed_runtime import prepare
            scope=self.scope();state=e.fresh_state(scope)
            speed=prepare(r,e,state,dict(scope=scope,position=r._sample()[0],now=r.clock()),draft,document_override=prepare_override(r,slow_after,receipt))
        def after():
            if slow_after is not None:self.water_inside=bool(slow_after)
            from native_career_speed_owner import Speed
            if isinstance(speed,Speed)and e.state is None:e.state=state;e.scope=scope
        r._commit(draft,resetting_encounter=True,after_store=after);self.round+=1
        if speed is not None:
            from native_career_speed_runtime import installed
            return installed(r,e,speed,())[0]
        return []

    def project(self,c,*,combat=None):
        if c.actor_id!=self.boss['actor']and c.actor_id not in self.nodes:return c
        ice=self.ice if combat is None else combat.ice
        opening_done=self.opening_done if combat is None else combat.opening_done
        if self.bind or(ice is not None and c.actor_id!=ice)or(c.actor_id==self.boss['actor']and not opening_done):return replace(c,hp_floor=c.hp,adapter_notes=(*c.adapter_notes,'jiuchi-mechanic-protected'))
        if c.actor_id in self.nodes:
            n=self.nodes[c.actor_id];return replace(c,position=unit_position(n,self.r.clock())[0],visible=n['visible'],enemy=True,adapter_notes=(*c.adapter_notes,'jiuchi-document'))
        return c

    def gate_action(self,target,*,control_escape=False,displacement=False):
        if not self.active():return
        if control_escape:return
        if self.bind:raise ValueError('风缚中须先F解缚或使用真实解控')
        if self.ice is not None and(target!=self.ice or displacement):raise ValueError('冻结中仅可攻击本次冰体或使用真实解控')

    def gate_proposal(self,proposal,context,prepared):
        if not self.active()or not(self.bind or self.ice is not None):return
        from native_entry_motion import IDS
        from native_career_cast_bridge import Commit,_SEAL
        escape=False;motion=proposal['spell']in IDS or self.r.document_control.jumping(proposal['spell'])
        if prepared is not None:
            if type(prepared)is not Commit or prepared.seal is not _SEAL or prepared.cast is not proposal['_career_cast']:raise ValueError('久蚩施法门禁需要当前认证职业提案')
            from native_career_action_owner import validate
            validate(prepared.action,cooldowns=self.r.cooldowns)
            escape=any(a['kind']in('clear_control','cleanse_control_request','cleanse_self_control','cleanse')and a['source_root']==proposal['spell']for a in prepared.action.applied)
            motion=motion or any(a['kind']in('movement','retreat','self_rush','rush_target','delegate_motion')for a in prepared.cast.batch.actions)
        self.gate_action(context.get('target'),control_escape=escape,displacement=motion)

    def movement_limit(self,path,*,elapsed,speed):
        if not self.active()or not path:return tuple(path)
        if elapsed<0 or speed<0 or not math.isfinite(elapsed+speed):raise ValueError('久蚩位移参数无效')
        if self.bind or self.ice is not None or speed==0:return(tuple(path[0]),)
        remaining=elapsed;result=[tuple(path[0])]
        water=self.world is not None and self.world['kind']=='water'and not self.world_clear
        center=self.ground['center'][0]if water else None;radius=self.rules['geometry']['world_radius']
        for raw_end in path[1:]:
            begin=result[-1];end=tuple(raw_end)
            if end[3]!=begin[3]:raise ValueError('久蚩位移不可跨层')
            cuts=[0.,1.];dx,dy=end[0]-begin[0],end[1]-begin[1];length2=dx*dx+dy*dy
            if water and begin[3]==center[3]:
                if length2:
                    fx,fy=begin[0]-center[0],begin[1]-center[1];b=2*(fx*dx+fy*dy);disc=b*b-4*length2*(fx*fx+fy*fy-radius*radius)
                    if disc>=0:cuts.extend(v for v in((-b-math.sqrt(disc))/(2*length2),(-b+math.sqrt(disc))/(2*length2))if 0<v<1)
                if end[2]!=begin[2]:cuts.extend(v for v in((center[2]-300-begin[2])/(end[2]-begin[2]),(center[2]+300-begin[2])/(end[2]-begin[2]))if 0<v<1)
            cuts=sorted(set(cuts))
            for lo,hi in zip(cuts,cuts[1:]):
                a=tuple(begin[i]+(end[i]-begin[i])*lo for i in range(3))+(begin[3],);b=tuple(begin[i]+(end[i]-begin[i])*hi for i in range(3))+(begin[3],)
                mid=tuple((a[i]+b[i])/2 for i in range(3))+(begin[3],);factor=self.rules['worlds']['water']['slow_factor']if water and self._in_water(mid)else 1
                distance=math.dist(a[:3],b[:3]);seconds=distance/(speed*factor)
                if seconds>remaining:
                    ratio=0 if seconds==0 else remaining/seconds;result.append(tuple(a[i]+(b[i]-a[i])*ratio for i in range(3))+(a[3],));return tuple(result)
                result.append(b);remaining-=seconds
        return tuple(result)

    def accepted(self,key,cast):
        if not self.active()or self.r.casts.get(key)is not cast or not cast['charged']or not cast['accepted']or self.accepted_casts.get(key)==id(cast):return[]
        if self.channel is not None:
            self._event('channel-action-cancel');self.channel=None
        controlled=self.bind or self.ice is not None or self.water_mark is not None
        proven=self.escape_facts.get(key)==(id(cast),self.epoch,self.control_generation)
        packets=self.escape_committed(key,cast,prevents_control=True)if controlled and(proven or self._immune_control(source_root=key[0]))else[]
        self.accepted_casts[key]=id(cast);return packets

    def cast_installed(self,prepared,proposal):
        from native_career_cast_bridge import Commit,_SEAL
        from native_career_action_owner import ActionsProposal,_SEAL as action_seal,_fingerprint
        if type(prepared)is not Commit or prepared.seal is not _SEAL or prepared.cast is not proposal.get('_career_cast'):raise ValueError('久蚩解控需要原职业已提交施法')
        action=prepared.action
        if type(action)is not ActionsProposal or action.seal is not action_seal or action.payload_sha256!=_fingerprint(action):raise ValueError('久蚩解控职业动作内容已变化')
        if action.owner is not self.r or action.scope!=self.bound_scope or action.token not in getattr(action.controller,'_career_action_installed',{}):raise ValueError('久蚩解控职业事务或场景不符')
        if not self.active()or not(self.bind or self.ice is not None or self.water_mark is not None):return
        key=(proposal['spell'],proposal['flow']);cast=self.r.casts[key]
        if cast['created']<self.control_started:return
        if any(a['kind']in('clear_control','cleanse_control_request','cleanse_self_control','cleanse')and a['source_root']==key[0]for a in action.applied):self.escape_facts[key]=(id(cast),self.epoch,self.control_generation)

    def _immune_control(self,*,source_root=None):
        if source_root is None and self.r.clock()<self.escape_until:return True
        entry=self.r.c.active[0].entry_skills
        from native_career_sequence_immunity import active
        leases=(entry.state or{}).get('status',{}).get('career_effect_leases',{}).values()
        return any(v['target']==self.r.mall.actor and(source_root is None or v['source']==source_root)and tuple(v['scope'])==self.scope()and active(entry,v,self.r.clock())and(v.get('sequence_owner')or self.r.clock()<v['until'])and(v.get('modifiers',{}).get('immune_control')or v.get('modifiers',{}).get('immune_all'))for v in leases)

    def escape_committed(self,key,cast,*,prevents_control):
        proven=self.escape_facts.get(key)==(id(cast),self.epoch,self.control_generation)or self._immune_control(source_root=key[0])
        if not self.active()or self.r.casts.get(key)is not cast or not cast['charged']or not cast['accepted']or not prevents_control or not proven or self.escape_casts.get(key)==id(cast):raise ValueError('久蚩解控须真实当前已付费动作和已验证免控事实')
        draft=copy.deepcopy(self.r.store.state);retired=[]if self.ice is None else[self.ice];packets=self._retire(draft,retired)
        self._event('escape:'+str(key),draft);self._install(retired=retired)
        packets.extend(self.cast_visuals.end('bind',0x200));packets.extend(self.cast_visuals.end(('freeze',self.ice),0x200))
        self.bind=False;self.ice=None;self.channel=None;self.water_mark=None
        self.escape_until=self.r.clock()+self.rules['worlds']['water']['escape_accepted_immune_seconds'];self.escape_casts[key]=id(cast)
        if self.pending is not None and self.pending['kind']in('ice','negatives'):self._cancel_ground()
        return packets+self.r._notice('已通过真实解控解除风缚与冻结。')

    def _near(self,a,b,radius,height=300):return a[3]==b[3]and abs(a[2]-b[2])<=height and math.dist(a[:2],b[:2])<=radius
    def _controlled(self,actor):
        e=self.r.c.active[0].entry_skills
        return e.controlled(actor)or actor==self.r.mall.actor and self.r.clock()<self.r.document_control.stagger_until
    def _grounded(self,point):
        from native_air_fact import project
        sample=self.r.entry_sample(self.r.scene,self.r.mall.actor,self.r.context['map_id'])
        return sample is not None and project(dict(scope=self.scope()),sample).get('original_native_is_air')is False and point[3]==self.ground['center'][0][3]
    def _in_water(self,point):return self.world is not None and self.world['kind']=='water'and not self.world_clear and self._near(point,self.ground['center'][0],self.rules['geometry']['world_radius'])

    def _node(self,template,kind,physical,wire,slot):
        a=copy.deepcopy(self.spec['npcs'][str(template)]['attributes']);hp=int(a['nMAX_HP']);dp=int(a['nMAX_DINGLI']);self.entity_serial+=1
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{self.epoch}:{kind}:{slot}:{self.entity_serial}'.encode()).digest()[:6],'big')
        row=dict(boss_id=3,template_id=template,name=a['szName'],level=int(a['nLevel']),max_hp=hp,skills=[113100],original_definition=dict(attributes=a),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
        return dict(actor=actor,row=row,hp=(hp,hp),dingli=(dp,dp),kind=kind,slot=slot,physical=tuple(physical),wire=tuple(wire),step=None,visible=True,enemy=True,service=False,aggro=False,phase=0,next_attack=self.r.clock()+2,skill_ready={},skill_index=0,last_move=0,next_move=self.r.clock(),owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='久蚩核地形单位')

    def _spawn_packet(self,n):
        a=n['row']['original_definition']['attributes'];w=n['wire']
        return build_npc_spawn(NpcSpawn(n['actor'],n['row']['template_id'],*w[:3],layer=w[3],name=n['row']['name'],level=n['row']['level'],hp=n['hp'],camp=int(a['dwGang']),nature=int(a['dwAttitude'])))
    def _retire(self,draft,actors):
        actors=set(actors)
        for actor in actors:draft.travel['instance']['hp'].pop(str(actor),None)
        draft.travel['instance']['dead']=[a for a in draft.travel['instance']['dead']if a not in actors]
        return[build_npc_leave(a)for a in sorted(actors)]
    def _install(self,made=(),retired=()):
        for actor in retired:
            n=self.nodes.pop(actor)
            if self.r.dungeon_units.get(actor)is n:self.r.dungeon_units.pop(actor)
        for n in made:self.nodes[n['actor']]=n;self.r.dungeon_units[n['actor']]=n
    def _path(self,a,b):
        count=max(1,math.ceil(math.dist(a[:2],b[:2])/100));return[tuple(a[j]+(b[j]-a[j])*i/count for j in range(3))+(a[3],)for i in range(count+1)]
    def _request(self,kind,paths,**extra):
        if self.pending is not None or self.r.clock()<self.retry:return
        points=[];layout=[]
        for key,path in paths.items():
            for i,point in enumerate(path):points.append(dict(key=f'jch:{self.token}:{self.epoch}:{self.query_serial}:{key}:{i}',x=round(point[0]),y=round(point[1]),layer=point[3]));layout.append((key,i))
        ticket=self.r.terrain.request(self.r.scene,self.r.mall.actor,self.r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,paths=paths,points=points,layout=layout,ticket=ticket,answer=None,deadline=self.r.clock()+2,extra=extra,epoch=self.epoch);self.query_serial+=1
        else:self.retry=self.r.clock()+1
    def _cancel_ground(self):
        if self.pending is not None:
            ticket=self.pending['ticket']
            self.pending=None
            self.r.terrain.cancel_height(ticket)
    def _ground_poll(self):
        q=self.pending;now=self.r.clock()
        if q['answer']is None:q['answer']=self.r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return[]
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')};valid=answer is not None and now<=q['deadline']and answer.get('scene')==self.r.scene and q['epoch']==self.epoch
        paths={};wires={};heights={}
        for point,(key,i)in zip(q['points'],q['layout']):
            v=rows.get(point['key'])
            if v is None or(v['x'],v['y'],v.get('layer'))!=(point['x'],point['y'],point['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('physical_z','wire_z'))or abs(v['physical_z']-heights.get(key,q['paths'][key][0][2]))>80:valid=False;break
            heights[key]=v['physical_z'];paths.setdefault(key,[]).append((point['x'],point['y'],v['physical_z'],point['layer']));wires.setdefault(key,[]).append((point['x'],point['y'],round(v['wire_z']),point['layer']))
        if not valid:self._cancel_ground();self.retry=now+1;return[]
        return self._ground_ready(q,paths,wires)

    def _ground_ready(self,q,paths,wires):
        kind=q['kind'];now=self.r.clock();made=[];packets=[]
        if kind=='move':
            n=self.boss if q['extra']['actor']==self.boss['actor']else self.nodes.get(q['extra']['actor'])
            if n is None or n['hp'][0]<=0 or self._controlled(n['actor'])or now<npc_shangshan_move_until(n)or unit_position(n,now)[0]!=q['extra']['begin']:self.pending=None;return[]
        if kind in('ice','negatives')and(self.ice is not None or self._immune_control()or self.phase==3 or(kind=='negatives'and(self.bind or self.phase!=1))):self.pending=None;return[]
        if kind in('ice','negatives'):
            current=self.r._sample()
            if current is None or not self._near(current[0],q['paths']['ice'][0],60):self.pending=None;return[]
            if kind=='ice'and(self.world is None or self.world['index']!=q['extra']['world_index']or self.water_mark!=q['extra']['water_mark']or not self._in_water(current[0])):self.pending=None;return[]
        counter=self.entity_serial
        if kind in('opening','world','ice','negatives'):
            for key,(template,role)in q['extra']['descriptors'].items():made.append(self._node(template,role,paths[key][0],wires[key][0],key))
        self.entity_serial=counter
        draft=copy.deepcopy(self.r.store.state)
        for n in made:draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp'])
        self._event(kind+'-ground',draft);self.entity_serial+=len(made);self._install(made);packets+=[self._spawn_packet(n)for n in made]
        if kind=='layout':self.ground={key:(path[0],wires[key][0])for key,path in paths.items()};self.started=now
        elif kind=='opening':self.opening_started=True;self.opening_ids=tuple(n['actor']for n in made)
        elif kind=='world':
            packets.extend(self.cast_visuals.end('world',0x400))
            self.world=dict(kind=q['extra']['world_kind'],keys=tuple(n['actor']for n in made),start=now,index=self.world_count);self.world_count+=1;self.world_clear=False;self.world_starting=None;self.phase=2;self.next_world_hazard=now+3;self.water_inside=False;self.next_water_freeze=math.inf
            packets+=self.r._notice('三千世界：'+{'fire':'熔岩界','wind':'狂风界','water':'甘露界'}[self.world['kind']]+'；击倒本轮全部钥匙怪。')
        elif kind in('ice','negatives'):
            self.ice=made[0]['actor'];self.control_generation+=1;self.control_started=now;self.water_mark=None
            if kind=='negatives':
                self.bind=True;self.next_negatives=now+self.rules['negatives']['interval'];self._fire(paths['ice'][0],self.rules['negatives']['fire'])
                packets+=self.r._notice('风缚、冰冻、火圈：先自行解缚，再攻击深冬之寒破冰，最后离开火圈。')
                packets+=[self.cast_visuals.begin(self.r,key,sid,self.boss['actor'],routine=0x100)for key,sid in(('bind',113126),(('freeze',self.ice),113130))]
            elif self._in_water(paths['ice'][0]):self.next_water_freeze=now+self.rules['worlds']['water']['freeze_interval']
        elif kind=='move':
            path=paths['move'];lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])];total=sum(lengths);n['next_move']=now+.25
            if total:
                n['step']=dict(path=path,wires=wires['move'],lengths=lengths,begin=now,end_at=now+total/700,speed=700)
                angle=math.atan2(path[-1][1]-path[0][1],path[-1][0]-path[0][0]);packets+=[build_npc_walk_speed(n['actor'],700),_npc_ground_path(n['actor'],wires['move'],angle,speed=700)]
        self.pending=None;return packets

    def _spawn_request(self,kind,instances,**extra):
        points={r['attributes']['InstanceID']:r['attributes']for r in resources()['original_bindings']['geometry']['original_layout'][self.mid]['points']}
        self._request(kind,{str(i):[self.ground[str(i)][0]]for i in instances},descriptors={str(i):(int(points[str(i)]['NPCID']),'opening'if kind=='opening'else'key')for i in instances},**extra)
    def _ice_request(self,point):
        self._request('ice',dict(ice=[tuple(point)]),descriptors=dict(ice=(20185616,'ice')),world_index=self.world['index'],water_mark=self.water_mark)
    def _job(self,kind,source,origin,radius,factor,warning=0):
        self.job_serial+=1;j=dict(id=self.job_serial,kind=kind,source=source['actor'],skill=113100,origin=tuple(origin),radius=radius,factor=factor,due=self.r.clock()+warning,epoch=self.epoch);self.jobs[j['id']]=j;return j
    def contacts(self,job_id,point):
        j=self.jobs.get(job_id)
        if j is None or j['epoch']!=self.epoch or self.r.clock()<j['due']:return()
        source=self.boss if j['source']==self.boss['actor']else self.nodes.get(j['source'])
        return(j['source'],)if source is not None and source['hp'][0]>0 and not(j['kind']in('basic','key')and(self._controlled(source['actor'])or self.r.clock()<npc_shangshan_cast_until(source)))and self._near(point,j['origin'],j['radius'])else()
    def _hit(self,j,point):
        hit=JiuchiHit(self,self.serial,self.contacts(j['id'],point),tuple(point),0,skill_id=j['skill'],source_actor=j['source'],ordinary_skill=j['skill'],job_id=j['id'])
        packets=self.r._attack(point,environment=hit)
        if j['id']not in self.jobs:packets.extend(self.cast_visuals.end(j['id'],0x400))
        if not self.active():packets.extend(self.cast_visuals.clear())
        return packets
    def _fire(self,point,conf):
        count=max(1,int(conf['lifetime_seconds']/conf['tick_seconds']))
        for i in range(count):self._job('fire',self.boss,point,conf['radius'],conf['damage_factor'],conf['warning_seconds']+i*conf['tick_seconds'])

    def _negatives(self,point):
        if self.bind or self.ice is not None or self._immune_control():return[]
        self._request('negatives',dict(ice=[tuple(point)]),descriptors=dict(ice=(20185616,'ice')))
        return[]

    def _retire_resolved(self):
        retired=[a for a,n in self.nodes.items()if n['hp'][0]<=0 and not(n['kind']=='opening'and not self.opening_done)]
        if not retired:return[]
        draft=copy.deepcopy(self.r.store.state);packets=self._retire(draft,retired);self._event('retire',draft);self._install(retired=retired);packets.extend(self.cast_visuals.clear(retired))
        for actor in retired:packets.extend(self.cast_visuals.end(('freeze',actor),0x400))
        if self.world is not None:self.world['keys']=tuple(a for a in self.world['keys']if a not in retired)
        return packets
    def _clear_stage(self):
        retired=[a for a,n in self.nodes.items()if n['kind']in('key','ice')]
        draft=copy.deepcopy(self.r.store.state);packets=self._retire(draft,retired);packets+=self._event('clear-stage',draft,slow_after=0 if self.water_inside else None);self._install(retired=retired)
        packets.extend(self.cast_visuals.clear(retired));packets.extend(self.cast_visuals.end('world',0x200))
        packets.extend(self.cast_visuals.end('bind',0x200))
        for actor in retired:packets.extend(self.cast_visuals.end(('freeze',actor),0x200))
        self._cancel_ground()
        self.world=None;self.world_clear=False;self.world_starting=None;self.bind=False;self.ice=None;self.channel=None;self.water_mark=None;self.water_inside=False;self.next_water_freeze=math.inf;self.jobs={i:j for i,j in self.jobs.items()if j['kind']=='basic'}
        return packets
    def _revive(self):
        draft=copy.deepcopy(self.r.store.state);revived=[]
        for actor in self.opening_ids:
            n=self.nodes[actor]
            if draft.travel['instance']['hp'][str(actor)][0]<=0:draft.travel['instance']['hp'][str(actor)]=[n['hp'][1],n['hp'][1]];revived.append(actor)
        draft.travel['instance']['dead']=[a for a in draft.travel['instance']['dead']if a not in revived]
        self._event('opening-revive',draft)
        for actor in revived:self.nodes[actor]['hp']=tuple(self.r.context['hp'][str(actor)])
        self.revive_at=None
        return[self._spawn_packet(self.nodes[a])for a in revived]

    def _poll_world(self,point):
        now=self.r.clock();packets=[];hp,maximum=self.r.context['hp'][str(self.boss['actor'])]
        thresholds=self.rules['phases']['challenge_world_thresholds'if self.challenge else'normal_world_thresholds'];sequence=self.rules['worlds']['challenge_sequence'if self.challenge else'normal_sequence']
        if self.world_clear:packets+=self._clear_stage()
        unlocked=sum(hp*100<=maximum*v for v in thresholds)
        if self.world is None and self.world_count<unlocked:
            if self.world_starting is None:
                if self.bind or self.ice is not None or any(j['kind']=='fire'for j in self.jobs.values()):packets+=self._clear_stage()
                self._event('world-warning');self.world_starting=now+self.rules['worlds']['transition_warning_seconds'];self.phase=2
                packets.append(self.cast_visuals.begin(self.r,'world',self.rules['worlds']['carriers'][self.world_count],self.boss['actor'],routine=0x100))
            elif now>=self.world_starting:self._spawn_request('world',self.rules['worlds']['challenge_key_instances'if self.challenge else'normal_key_instances'],world_kind=sequence[self.world_count])
        if self.world is None:return packets
        kind=self.world['kind']
        if kind=='water':
            inside=self._in_water(point)
            if inside!=self.water_inside:
                packets+=self._event('water-enter'if inside else'water-exit',slow_after=int(inside));self.next_water_freeze=now+self.rules['worlds']['water']['freeze_first_after_enter']if inside else math.inf
                if not inside:self.water_mark=None
            if inside and self.ice is None and now>=self.next_water_freeze and not self._immune_control()and self.water_mark is None:
                self._event('water-mark');self.control_generation+=1;self.control_started=now;self.water_mark=now+self.rules['worlds']['water']['mark_warning_seconds'];packets+=self.r._notice('甘露界标记：立即解控，或攻击冰体解除冻结。')
            if self.water_mark is not None and now>=self.water_mark and inside and not self._immune_control():
                self._ice_request(point)
        elif now>=self.next_world_hazard:
            self._event('world-'+kind)
            if kind=='fire':conf=self.rules['worlds']['fire'];self._fire(point,conf);self.next_world_hazard=now+conf['interval']
            else:
                if not self._immune_control():self.bind=True;self.control_generation+=1;self.control_started=now
                self.next_world_hazard=now+self.rules['worlds']['wind']['bind_interval']
        return packets

    def _stop_chase(self,node,now):
        node['physical'],node['wire']=unit_position(node,now)
        node['step']=None
        return build_npc_stop(node['actor'],node['wire'],0.)

    def _poll_units(self,point):
        now=self.r.clock();packets=[]
        for n in(self.boss,*self.nodes.values()):
            if n['hp'][0]<=0 or n.get('kind')=='ice'or(n is self.boss and not self.opening_done):continue
            controlled=self._controlled(n['actor'])
            move_locked=controlled or now<npc_shangshan_move_until(n)
            if move_locked and n.get('step'):
                packets.append(self._stop_chase(n,now))
            if controlled:
                continue
            if n.get('step')and now>=n['step']['end_at']:n['physical'],n['wire']=unit_position(n,now);n['step']=None
            pos=unit_position(n,now)[0];key=n.get('kind')=='key';radius=self.rules['worlds']['key_attacks']['range']if key else 400
            if self._near(point,pos,radius):
                ready=n['next_attack']if n is not self.boss else self.next_basic
                if now>=max(ready,npc_shangshan_cast_until(n)):
                    self._event('attack:'+str(n['actor']));job=self._job('key'if key else'basic',n,pos,radius,self.rules['worlds']['key_attacks']['factor']if key else 5,1 if key else.5)
                    if n is self.boss:self.next_basic=now+1.5
                    else:n['next_attack']=now+(4 if key else 1.5)
                    packets.append(self.cast_visuals.begin(self.r,job['id'],113100,n['actor'],routine=0x100))
            elif not move_locked and not key and self.pending is None and now>=n.get('next_move',0)and not n.get('step')and point[3]==pos[3]:
                distance=math.dist(pos[:2],point[:2])
                if distance<=250:continue
                travel=min(350,distance-250);end=tuple(pos[i]+(point[i]-pos[i])*travel/distance for i in range(3))+(pos[3],)
                self._request('move',dict(move=self._path(pos,end)),actor=n['actor'],begin=pos)
        return packets

    def state(self):
        if not self.active():return None
        sample=self.r._sample();point=None if sample is None else sample[0];enabled=self.bind and self.channel is None and point is not None and bool(self.ground)and not self._controlled(self.r.mall.actor)and self._grounded(point)
        now=self.r.clock();remaining=None if self.final_deadline is None else max(0,math.ceil(self.final_deadline-now))
        world_names={'fire':'熔岩界','wind':'狂风界','water':'甘露界'}
        if remaining is not None:
            text=f'虚无末法：剩余{remaining}秒。';guidance='倒计时结束会整场重置，集中攻击久蚩。'
        elif not self.opening_done:
            text='开场法相。';guidance='聚拢法相，用一次群攻同时击倒；分批击倒会复活并强化存活法相。'
            if self.revive_at is not None:text+=f' 法相复活余{max(0,self.revive_at-now):.1f}秒。'
        elif self.world_starting is not None:
            text=f'世界转换：余{max(0,self.world_starting-now):.1f}秒。';guidance='世界出现后，击倒全部钥匙怪解除。'
        elif self.world is not None:
            text=world_names[self.world['kind']]+'。';guidance='击倒全部钥匙怪解除世界。'
        else:
            text='三相控制阶段。';guidance='躲开业火；遭遇风缚先解缚，冻结时攻击冰体。'
        if self.bind:
            text+=' 风缚中。'
            guidance='先解缚：使用朔风或点击自行解缚，保持地面位置1秒。'+('随后攻击冰体解除冻结。'if self.ice is not None else'')
        if self.channel is not None:text+=f' 解缚中余{max(0,self.channel["until"]-now):.1f}秒。'
        if self.ice is not None:
            text+=' 冻结中。'
            if not self.bind:guidance='攻击冰体解除冻结。'
        if self.water_inside:text+=' 甘露减速中。'
        if self.water_mark is not None:text+=f' 冻结标记余{max(0,self.water_mark-now):.1f}秒，可用解控技能解除。'
        geometry=None
        if point is not None and self.ground:
            zones=[]
            if self.world is not None and self.world['kind']=='water'and not self.world_clear:
                zones.append(dict(kind='water',position=list(self.ground['center'][0]),radius=self.rules['geometry']['world_radius'],
                    label='甘露界',detail='范围内减速并周期冻结',active=True,available=False,danger=True))
            fires={}
            for job in self.jobs.values():
                if job['kind']=='fire':fires.setdefault(tuple(job['origin']),[]).append(job)
            geometry=dict(kind='lianhua',name='久蚩',center=list(self.ground['center'][0]),player=list(point),
                boss=dict(position=list(unit_position(self.boss,now)[0]),hp=list(self.boss['hp'])),zones=zones,
                units=[dict(kind=n['kind'],label={'opening':'开场法相','key':'钥匙怪','ice':'冰体'}[n['kind']],
                    position=list(unit_position(n,now)[0]),radius=80,hp=list(n['hp']))for n in self.nodes.values()if n['hp'][0]>0],
                warnings=[dict(position=list(origin),radius=jobs[0]['radius'],remaining=max(0,min(j['due']for j in jobs)-now),
                    label=f'业火·余{len(jobs)}次')for origin,jobs in fires.items()],guidance=guidance,
                legend='青色：你　橙色：法相与钥匙怪　蓝色：冰体　红色：危险范围；淡色为不同层。')
        return dict(token=self.token,round=self.round,generation=self.epoch,title='久蚩 · 三千世界',text=text,
            operations=[dict(id=f'unbind:{self.control_generation}',label='自行解缚（保持1秒）',enabled=bool(enabled))]if self.bind else[],countdown=remaining,geometry=geometry)
    def interact(self,operation,token,round_id,command_id,*,native=False):
        view=self.state()
        if view is None or token!=self.token or round_id!=self.round or type(command_id)is not str or not 1<=len(command_id)<=160 or command_id in self.commands:raise ValueError('久蚩解缚指令已过期')
        selected=next((v for v in view['operations']if v['id']==operation),None)
        if selected is None or not selected['enabled']:raise ValueError('当前须地面风缚状态才能自行解缚')
        self._event('unbind-start:'+command_id)
        self.channel=dict(generation=self.control_generation,position=tuple(self.r._sample()[0]),
                          until=self.r.clock()+self.rules['negatives']['bind']['channel_seconds'],completed=False)
        self.commands=(self.commands+[command_id])[-256:]
        return self.r._notice('正在自行解缚，保持地面位置1秒。')+([]if native else self.native.sync())
    def _poll_channel(self,point):
        if self.channel is None:return[]
        if not self.bind or self._controlled(self.r.mall.actor)or self.channel['generation']!=self.control_generation or not self._grounded(point)or math.dist(point[:3],self.channel['position'][:3])>5:
            self._event('unbind-cancel');self.channel=None;return[]
        if self.r.clock()>=self.channel['until']:
            self._event('unbind-complete')
            self.channel['completed']=True
            self.bind=False;self.channel=None
            return self.cast_visuals.end('bind',0x400)+self.r._notice('风缚已解除；攻击冰体才能移动。'if self.ice is not None else'风缚已解除。')
        return[]

    def _reset(self,reason='deadline'):
        draft=copy.deepcopy(self.r.store.state);retired=list(self.nodes);packets=self._retire(draft,retired);ctx=draft.travel['instance'];ctx['hp'][str(self.boss['actor'])]=[self.boss['hp'][1]]*2;ctx['dead']=[a for a in ctx['dead']if a!=self.boss['actor']]
        packets+=self._event('full-reset',draft,slow_after=0 if self.water_inside else None);self._install(retired=retired);self.r._cancel_followups('jiuchi_countdown_reset');self.r.casts.clear();self.r.document_control.clear()
        packets.extend(self.r.barrier.clear('jiuchi_full_reset'))
        packets.extend(self.cast_visuals.clear())
        self._cancel_ground()
        self.epoch+=1;self.serial+=1;self.jobs.clear();self.opening_ids=();self.opening_started=self.opening_done=False;self.revive_at=None;self.strengthened.clear();self.phase=0;self.world=None;self.world_count=0;self.world_clear=False;self.world_starting=None;self.bind=False;self.ice=None;self.channel=None;self.water_mark=None;self.water_inside=False;self.escape_until=0;self.final_started=self.final_deadline=self.last_countdown=self.death_at=None;self.final_cleaned=False;self.started=self.r.clock();self.next_basic=self.next_negatives=self.next_world_hazard=self.next_water_freeze=math.inf
        self.control_started=None;self.control_generation+=1;self.escape_facts.clear();self.escape_casts.clear();self.accepted_casts.clear();self.terminal_retired=()
        self.boss.update(hp=tuple(ctx['hp'][str(self.boss['actor'])]),physical=self.boss['spawn_physical'],wire=self.boss['spawn_wire'],step=None,aggro=reason!='leash',phase=0,skill_ready={},next_attack=0,next_move=self.r.clock())
        self.history.append(dict(kind='full-reset',at=self.r.clock(),epoch=self.epoch,reason=reason));return packets+[build_npc_leave(self.boss['actor']),self._spawn_packet(self.boss)]+self.r._notice('离开战斗范围，久蚩整场重置。'if reason=='leash'else'虚无末法100秒已到，久蚩整场重置，重新完成开场法相。')

    def poll_deadline(self):
        if self.final_deadline is not None and self.r.clock()>=self.final_deadline:
            return self._reset()
        return []

    def poll(self):
        packets=self._poll()
        return packets+self.native.sync()

    def _poll(self):
        if not self.active():return self.cleanup()
        deadline_packets=self.poll_deadline()
        if deadline_packets:return deadline_packets
        now=self.r.clock()
        sample=self.r._sample()
        if sample is None:return[]
        point=sample[0];packets=[]
        if self.pending is not None:
            packets+=self._ground_poll()
            if packets:return packets
        if not self.ground:
            z,layer=self.boss['physical'][2:];paths=dict(center=[(*self.rules['geometry']['center'],z,layer)])
            for row in resources()['original_bindings']['geometry']['original_layout'][self.mid]['points']:
                a=row['attributes'];paths[a['InstanceID']]=[(int(a['PosX']),int(a['PosY']),z,layer)]
            self._request('layout',paths);return packets
        if not self.boss['aggro']:return packets
        if not self.opening_started:
            if now>=self.started+self.rules['opening']['spawn_after']:self._spawn_request('opening',self.rules['opening']['challenge_instances'if self.challenge else'normal_instances'])
            return packets
        if self.revive_at is not None and now>=self.revive_at:packets+=self._revive()
        if self.phase==3:
            if not self.final_cleaned:packets+=self._clear_stage();self.final_cleaned=True
            remaining=math.ceil(self.final_deadline-now)
            if remaining!=self.last_countdown:self._event('countdown:'+str(remaining));self.last_countdown=remaining;packets+=self.r._notice(f'虚无末法：剩余{remaining}秒。')
        elif self.opening_done:
            hp,maximum=self.r.context['hp'][str(self.boss['actor'])]
            if hp*100<=maximum*69:packets+=self._poll_world(point)
            elif now>=self.next_negatives:packets+=self._negatives(point)
        packets+=self._poll_channel(point)
        for j in tuple(self.jobs.values()):
            if j['kind']in('basic','key'):
                source=self.boss if j['source']==self.boss['actor']else self.nodes.get(j['source'])
                locked=source is not None and now<npc_shangshan_cast_until(source)
                if locked or self._controlled(j['source']):
                    packets+=self._event('control-cancel:'+str(j['id']));self.jobs.pop(j['id'])
                    packets.extend(self.cast_visuals.end(j['id'],0x200))
                    if locked:
                        if source.get('step'):
                            packets.append(self._stop_chase(source,now))
                        return packets
                    continue
            if now<j['due']:continue
            if self.contacts(j['id'],point):return packets+self._hit(j,point)
            self._event('miss:'+str(j['id']));self.jobs.pop(j['id']);packets.extend(self.cast_visuals.end(j['id'],0x400))
        packets+=self._retire_resolved();packets+=self._poll_units(point);return packets

    def cleanup(self, *, send_leave=True):
        if self.closed:return self.native.clear()
        retired=list(self.nodes);packets=[]
        if self.r.context is not None and(retired or self.water_inside)and self.scope()==self.bound_scope:
            draft=copy.deepcopy(self.r.store.state);retired_packets=self._retire(draft,retired)
            if send_leave:packets.extend(retired_packets)
            if self.water_inside or any(str(actor)in self.r.context['hp'] or actor in self.r.context['dead'] for actor in retired):
                packets+=self._event('cleanup',draft,slow_after=0 if self.water_inside else None)
        self._cancel_ground()
        packets.extend(self.cast_visuals.clear());packets.extend(self.native.clear());self._install(retired=retired);self.closed=True;self.jobs.clear();self.bind=False;self.ice=None;self.channel=None;self.world=None;self.water_mark=None;self.water_inside=False
        return packets
