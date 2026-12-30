"""苍梧击飞、双斩与两套连招：原参数、地形路径和准确控制实例。"""
from dataclasses import dataclass
import copy,math,struct
from native_buff_protocol import build_buff_add,build_buff_remove
from native_dungeon_packets import build_npc_stop,_cast_layout
from native_dungeon_units import position
from native_all_dungeon_attacks import inside_npc_shape
from native_dungeon_hazard import HazardHit
from native_dungeon_heart_sword_fire import armor_instances
from native_dungeon_control import AwaitGround,HitControl,ESCAPES
from skill_protocol import build_cast_visual_probe
from skill_movement_protocol import MovePoint,build_move_event


def _caster_feedback(packets,wires,direction):
    out=[];done=False
    for packet in packets:
        if not done and packet[4:8]==bytes.fromhex('0000015f'):
            _,count_at,end,_=_cast_layout(packet)
            event=build_move_event([MovePoint(*p)for p in wires],direction)
            raw=bytearray(packet[:end]+event+packet[end:]);raw[count_at]+=1
            struct.pack_into('>I',raw,0,len(raw));packet=bytes(raw);_cast_layout(packet);done=True
        out.append(packet)
    if not done:raise ValueError('苍梧位移缺少本次命中报文')
    return out


@dataclass(frozen=True)
class LaunchControl:
    owner:object
    hit:object
    player:object
    caster:object=None

    def feedback(self,packets):
        job=self.owner.jobs[self.hit.source_actor]
        if self.player is not None:
            packets=HitControl(self.owner.r.document_control,(),0,0,
                self.player['path'],job['direction']).feedback(packets)
        rule=job['skill']['launch']
        if ('root'in job and rule.get('self_motion_usage')!=1
            or 'root'not in job and not rule.get('self_motion_usage')and not rule.get('motion_at_hit')):return packets
        wires=(job['wires'][0],job['wires'][-1])if 'root'in job else job['wires']
        return _caster_feedback(packets,wires,job['direction'])

    def committed_feedback(self,packets):
        if self.caster is None or 'self_phases'not in self.caster['job']['skill']['launch']:return packets
        job=self.caster['job']
        return _caster_feedback(packets,job['default_wires'],job['direction'])


class HeartSwordLaunch:
    def __init__(self,mechanic):
        self.m=mechanic;self.r=mechanic.r;self.jobs={};self.lease=None;self.suppression=None
        self.restraint=None;self.knockdown=None;self.hitdown=None;self.serial=0x48550000
        self.delayed=[];self.target_marks={}
        self.seen={key:cast for key,cast in self.r.casts.items()if cast['charged']and cast['accepted']}

    def begin(self,node,skill,target,direction):
        origin,wire=position(node,self.r.clock());rule=skill['launch']
        if 'stages'in rule:
            self.m._event(f'launch-prepare:{node["actor"]}:{self.r.flow}')
            job=dict(node=node,root=skill,stages=rule['stages'],index=0,started=False,target=tuple(target),
                direction=direction,query=None,step=None,serial=None,combo_serial=None,until=self.r.clock(),
                next_at=self.r.clock())
            self.jobs[node['actor']]=job
            node.update(physical=origin,wire=wire,step=None)
            if self.m.moving is not None:
                self.m.moving['paths'].pop(node['actor'],None)
                if not self.m.moving['paths']:
                    self.r.terrain.cancel_height(self.m.moving['ticket']);self.m.moving=None
            self._stage(job)
            return [build_npc_stop(node['actor'],wire,direction)]
        points=[dict(key=f'heart-launch:{self.m.token}:{node["actor"]}:{i}',
            x=round(origin[0]+math.cos(direction)*rule['self_length']*i/3),
            y=round(origin[1]+math.sin(direction)*rule['self_length']*i/3),layer=origin[3])for i in range(4)]
        self.m._event(f'launch-prepare:{node["actor"]}:{self.r.flow}')
        self.jobs[node['actor']]=dict(node=node,skill=skill,origin=origin,wire=wire,
            direction=direction,points=points,query=None,phase='ground',step=None,serial=None)
        node.update(physical=origin,wire=wire,step=None)
        if self.m.moving is not None:
            self.m.moving['paths'].pop(node['actor'],None)
            if not self.m.moving['paths']:
                self.r.terrain.cancel_height(self.m.moving['ticket']);self.m.moving=None
        return [build_npc_stop(node['actor'],wire,direction)]

    def _stage(self,job):
        origin,wire=position(job['node'],self.r.clock());skill=job['stages'][job['index']]
        rule=skill['launch'];motion=rule['self_motion']
        if 'target_dash'in rule:
            dash=rule['target_dash'];distance=max(0,self.m._distance(origin,job['target'])-dash['standoff'])
            motion=(*motion,*(()if distance==0 else(dict(left=dash['left'],time=dash['time'],length=distance,height=0.),)))
        # 原float32端点相差数微秒；离线时间网格合并这些端点，保留倒退与停顿。
        times=sorted({0.,*(round(c['left']+c['time']*i/3,5)for c in motion for i in range(4))})
        distances=[sum(c['length']*max(0,min(1,(t-c['left'])/c['time']))for c in motion)for t in times]
        if 'self_phases'in skill['launch']:
            # LOCAL空间网格覆盖两阶段任意提交间隔，命中慢写盘不重置CHANT或重新查移动起点。
            curves=[c for phase in skill['launch']['self_phases'].values()for c in phase]
            active_curves=list(skill['launch']['self_phases'].get(2,()))
            if rule.get('target_dash',{}).get('compose_with_phases')and motion:curves.append(motion[-1])
            if rule.get('target_dash',{}).get('compose_with_phases')and motion:active_curves.append(motion[-1])
            low=sum(min(0,c['length'])for c in curves);high=sum(max(0,c['length'])for c in curves)
            distances=sorted({low,high,0.,*(v for v in range(math.ceil(low/50)*50,math.floor(high/50)*50+1,50))})
            job['motion_grid']=distances;job['phase_curves']=tuple(curves);job['active_phase_curves']=tuple(active_curves)
        elif rule.get('self_rush'):
            length=sum(c['length']for c in motion)
            distances=[*range(0,math.ceil(length),50),length];job['motion_grid']=distances
        points=[dict(key=f'hsq:{self.m.token}:{job["node"]["actor"]:x}:{job["index"]}:{i}',
            x=round(origin[0]+math.cos(job['direction'])*distance),
            y=round(origin[1]+math.sin(job['direction'])*distance),layer=origin[3])for i,distance in enumerate(distances)]
        job.update(skill=skill,origin=origin,wire=wire,phase='ground',points=points,times=times,motion=motion,
            query=None,expected_position=origin)

    def _stage_ground(self,job,target):
        now=self.r.clock();skill=job['skill'];origin=job['origin'];rule=skill['launch'];node=job['node']
        from native_zhenwu_visual_resources import npc_shangshan_skill_out
        mode,until=npc_shangshan_skill_out(node,self.r._npc_data()['nodes'][str(skill['skill_id'])],now)
        if mode=='All':
            self.m.retry=until;return self.clear(node['actor'])
        reach=skill.get('cast_reach',skill)
        if not job['started']and(not reach['minimum_range']<=self.m._distance(origin,target)<=reach['maximum_range']
            or abs(origin[2]-target[2])>reach['target_height']):
            self.m.retry=now+1;return self.clear(node['actor'])
        ground=self._query(job,job['points'],(*job['wire'],origin[2]),
            origin_index=job['motion_grid'].index(0)if 'self_phases'in rule else 0)if job['motion']else[]
        if ground is None:return []
        if ground is False:
            self.m.retry=now+1;return self.clear(node['actor'])
        path=[origin,*((p['x'],p['y'],p['physical_z'],origin[3])for p in ground[1:])]
        wires=[job['wire'],*((p['x'],p['y'],round(p['wire_z']),origin[3])for p in ground[1:])]
        if 'self_arc'in rule and any(round(p['wire_z']+rule['self_arc']['m_fHeight'])>=2**24 for p in ground):
            self.m.retry=now+1;return self.clear(node['actor'])
        phase_step=None
        if 'self_phases'in rule:
            curves=job['phase_curves'];active_curves=job['active_phase_curves']
            height=sum(max(0,c['height'])for c in curves)
            if any(round(p['wire_z']+height)>=2**24 for p in ground):
                self.m.retry=now+1;return self.clear(node['actor'])
            path=[(p['x'],p['y'],p['physical_z'],origin[3])for p in ground]
            wires=[(p['x'],p['y'],round(p['wire_z']),origin[3])for p in ground]
            i=job['motion_grid'].index(0);path[i]=origin;wires[i]=job['wire']
            phase_step=dict(motion_channels=[dict(begin=now,curves=active_curves)],distances=job['motion_grid'],
                path=path,wires=wires,begin=now,end_at=now+max(c['left']+c['time']for c in active_curves))
        target_marks=self._prepare_target_marks(job,now)if rule.get('target_buffs')else None
        flow=(self.r.flow+1)&65535;packets=[];serial=job['serial'];allocator=self.m.guard_buff_serial
        if (skill['cast_ms']or 'start_routine'in rule)and not skill.get('no_visual'):
            visual=build_cast_visual_probe(skill['skill_id'],node['actor'],flow,routine=rule.get('start_routine',rule.get('cast_routine',0x101)),
                caster_direction=job['direction'],target=self.r.mall.actor)
            if len(wires)>1 and not rule.get('motion_at_hit'):
                _,count_at,end,_=_cast_layout(visual)
                endpoints=(position(dict(step=phase_step),now)[1],position(dict(step=phase_step),phase_step['end_at'])[1])if phase_step is not None else(wires[0],wires[-1])
                event=build_move_event([MovePoint(*p)for p in endpoints],job['direction'])
                raw=bytearray(visual[:end]+event+visual[end:]);raw[count_at]+=1
                struct.pack_into('>I',raw,0,len(raw));visual=bytes(raw);_cast_layout(visual)
            packets.append(visual)
        if rule['self_bind_ms']and not rule.get('self_bind_at_hit'):
            serial=allocator+1
            if serial>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
            if job['serial']is not None:packets.append(build_buff_remove(node['actor'],1002,job['serial']))
            packets.append(build_buff_add(node['actor'],1002,node['actor'],serial,rule['self_bind_ms'],statuses=((12,1),)))
            allocator=serial
        combo=None
        if 'combo_ms'in rule:
            combo=allocator+1
            if combo>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
            packets.append(build_buff_add(node['actor'],1024,node['actor'],combo,rule['combo_ms']))
            allocator=combo
        armor=None
        if 'armor_ms'in rule and not rule.get('armor_at_hit'):
            allocator+=1
            if allocator>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
            armor=dict(id=rule.get('armor_id',1023),source=node['actor'],serial=allocator,at=now,until=now+rule['armor_ms']/1000,
                token=self.m.token,scope=(self.r.mall.actor,self.r.context['map_id'],self.r.scene,self.r.instance))
            packets.extend(self._replace_armor(job,armor))
            packets.append(build_buff_add(node['actor'],armor['id'],node['actor'],allocator,rule['armor_ms']))
        evasion=None
        if 'self_evasion'in rule:
            spec=rule['self_evasion'];allocator+=1
            if allocator>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
            evasion=dict(buff=spec['buff'],source=node['actor'],serial=allocator,rate_add=spec['rate_add'],
                at=now,until=now+spec['duration_ms']/1000)
            packets.append(build_buff_add(node['actor'],evasion['buff'],node['actor'],allocator,spec['duration_ms']))
        skill_lock=None
        if 'skill_lock_ms'in rule:
            allocator+=1
            if allocator>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
            skill_lock=dict(id=2094,source=node['actor'],serial=allocator,at=now,until=now+rule['skill_lock_ms']/1000)
            packets.append(build_buff_add(node['actor'],2094,node['actor'],allocator,rule['skill_lock_ms'],statuses=((12,1),)))
        binding=self.m.bind.prepare(node['actor'],rule['bind_ms'])if 'bind_ms'in rule else None
        self.m._event(f'launch-stage:{node["actor"]}:{flow}:{skill["skill_id"]}')
        if combo is not None:packets=self._clear_combo(job)+packets
        if skill.get('interrupt_target')and not job.get('target_interrupted'):
            entry=getattr(self.r.c.active[0],'entry_skills',None)
            if entry is not None:entry.cancel('heart_sword_26261_interrupt')
            job['target_interrupted']=True
        if target_marks is not None:
            packets.extend(self._install_target_marks(target_marks,self.r.clock()))
        packets.extend(self.m.bind.install(binding))
        now=self.r.clock()
        if phase_step is not None:
            phase_step['begin']=now;phase_step['motion_channels'][0]['begin']=now
            phase_step['end_at']=now+max(c['left']+c['time']for c in job['active_phase_curves'])
        if armor is not None:armor.update(at=now,until=now+rule['armor_ms']/1000)
        if evasion is not None:evasion.update(at=now,until=now+rule['self_evasion']['duration_ms']/1000)
        if skill_lock is not None:skill_lock.update(at=now,until=now+rule['skill_lock_ms']/1000)
        if not job['started']:
            root=job['root'];node['skill_ready'][root['skill_id']]=now+root['cooldown_ms']/1000;node['skill_index']+=1
            if root['skill_id']in(83311,83312):
                node['commander_state_two_index']=node.get('commander_state_two_index',0)+1
        hit_delay=skill.get('hit_delay_ms')
        due_ms=skill['cast_ms']if hit_delay is None else hit_delay
        job.update(phase='windup',query=None,path=path,wires=wires,started=True,due=now+due_ms/1000,flow=flow)
        if rule['self_bind_ms']and not rule.get('self_bind_at_hit'):
            job.update(serial=serial,until=now+rule['self_bind_ms']/1000)
            node.update(heart_sword_bind_until=job['until'],heart_sword_bind_serial=serial)
        if combo is not None:
            job.update(combo_serial=combo,combo_until=now+rule['combo_ms']/1000)
            node.update(heart_sword_combo_serial=combo,heart_sword_combo_until=job['combo_until'])
        if armor is not None:
            job['armor']=armor;node['heart_sword_armor']=armor
        if evasion is not None:
            job['evasion']=evasion;node['heart_sword_evasion']=evasion
        if skill_lock is not None:
            job['skill_lock']=skill_lock;node['heart_sword_skill_lock']=skill_lock
        self.m.guard_buff_serial=allocator
        if phase_step is not None:
            node['step']=phase_step;job['step']=phase_step;job['chant_step']=phase_step
        elif len(path)>1 and not rule.get('motion_at_hit'):
            step=dict(path=path,wires=wires,times=job['times'],begin=now,end_at=now+job['times'][-1])
            if 'self_arc'in rule:step['self_arc']=rule['self_arc']
            node['step']=step;job['step']=step
        node.update(owned_facing_radians=job['direction'],owned_facing_origin='心剑原动作时点的离线分段位移')
        self.r.flow=flow
        return packets

    def _prepare_target_marks(self,job,now):
        entry=getattr(self.r.c.active[0],'entry_skills',None);target=self.r.mall.actor
        scope=(target,self.r.context['map_id'],self.r.scene,self.r.instance)
        data=[];packets=[];serial=entry.serial if entry is not None else self.m.guard_buff_serial
        state=None;base=None;worker=None
        if entry is not None:
            base=entry.state if entry.scope==scope and entry.state is not None else entry.fresh_state(scope)
            state=copy.deepcopy(base);worker=copy.copy(entry);worker.scope=scope
        for buff,duration in job['skill']['launch']['target_buffs']:
            serial+=1
            if serial>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
            if worker is None:
                row=dict(id=buff,group=buff,category=0,categories=[0,0,0,0],serial=serial,
                    until=now+duration/1000,native=True,source=job['node']['actor'],layers=1,
                    definition_captured=True,effective_categories=[],extra_categories_captured=True,
                    original_lifetime_literal=duration,lifetime_policy='original-logic-ms-or-default5000')
                packets.append(build_buff_add(target,buff,job['node']['actor'],serial,duration))
            else:
                before=worker.serial;worker.serial=serial-1
                worker.add_buff(state,target,buff,duration,packets,group=buff,source=job['node']['actor'],at=now)
                if worker.serial!=serial or worker.serial==before:
                    raise ValueError('心剑Buff2003本地序号分配变化')
                row=state['buffs'][str(target)][str(buff)]
                row.update(group=buff,category=0,categories=[0,0,0,0],native=True,
                    definition_captured=True,effective_categories=[],extra_categories_captured=True,
                    source=job['node']['actor'],layers=1,original_lifetime_literal=duration,
                    lifetime_policy='original-logic-ms-or-default5000')
                packets.append(build_buff_add(target,buff,job['node']['actor'],serial,duration))
            data.append(dict(target=target,buff=buff,serial=serial,until=now+duration/1000,
                duration=duration,scope=scope,entry=entry,row=copy.deepcopy(row)))
        return dict(entries=tuple(data),packets=packets,entry=entry,base=base,state=state,
            serial_before=entry.serial if entry is not None else self.m.guard_buff_serial,
            serial_after=serial,scope=scope)

    def _install_target_marks(self,proposal,committed):
        entry=proposal['entry'];packets=list(proposal['packets'])
        if entry is not None:
            if entry.serial!=proposal['serial_before']:
                raise ValueError('心剑Buff2003序号在施放提交期间变化')
            from native_career_state_patch import make,apply
            live=entry.state if entry.scope==proposal['scope']and entry.state is not None else proposal['base']
            entry.scope=proposal['scope'];entry.state=apply(live,make(proposal['base'],proposal['state']))
            entry.state['version']+=1;entry.serial=proposal['serial_after']
        else:self.m.guard_buff_serial=proposal['serial_after']
        for item in proposal['entries']:
            item['until']=committed+item['duration']/1000
            if entry is not None:
                row=entry.state['buffs'][str(item['target'])][str(item['buff'])]
                row['until']=item['until'];item['row']=copy.deepcopy(row)
            self.target_marks[(item['target'],item['buff'])]=item
        return packets

    def _clear_target_mark(self,key,mark):
        self.target_marks.pop(key,None)
        entry=mark['entry'];row=None
        if entry is not None and entry.scope==mark['scope']and entry.state is not None:
            rows=entry.state['buffs'].get(str(mark['target']),{})
            current=rows.get(str(mark['buff']))
            if current is not None and current['serial']==mark['serial']:
                row=rows.pop(str(mark['buff']));entry.state['version']+=1
        elif entry is None:row=mark['row']
        if row is None:return []
        return [build_buff_remove(mark['target'],mark['buff'],mark['serial'])]

    def clear(self,actor):
        job=self.jobs.pop(actor);node=job['node'];packets=[]
        if job['query']is not None:self.r.terrain.cancel_height(job['query']['ticket'])
        if job['step']is not None and node['step']is job['step']:
            node['physical'],node['wire']=position(node,self.r.clock());node['step']=None
            packets.append(build_npc_stop(actor,node['wire'],job['direction']))
        packets.extend(self._clear_bind(job))
        packets.extend(self._clear_combo(job))
        packets.extend(self._clear_armor(job))
        packets.extend(self._clear_evasion(job))
        packets.extend(self._clear_skill_lock(job))
        return packets

    def _clear_bind(self,job):
        serial=job['serial'];job['serial']=None;node=job['node']
        if serial is None or node.get('heart_sword_bind_serial')!=serial:return []
        node.pop('heart_sword_bind_until');node.pop('heart_sword_bind_serial')
        return [build_buff_remove(node['actor'],1002,serial)]

    def _replace_armor(self,job,armor):
        previous=job.get('armor');packets=[];others=[]
        if previous is not None:
            for row in (previous,*previous.get('others',())):
                if row['id']==armor['id']:
                    packets.append(build_buff_remove(job['node']['actor'],row['id'],row['serial']))
                else:others.append({k:v for k,v in row.items()if k!='others'})
        if others:armor['others']=tuple(others)
        return packets

    def _clear_armor(self,job,*,expired=False):
        armor=job.get('armor')
        if armor is None:return []
        job['armor']=None;node=job['node']
        if node.get('heart_sword_armor')!=armor:return []
        packets=[];remaining=[];now=self.r.clock()
        for row in armor_instances(node):
            if expired and now<row['until']:remaining.append({k:v for k,v in row.items()if k!='others'})
            else:packets.append(build_buff_remove(node['actor'],row['id'],row['serial']))
        if remaining:
            current=remaining[0]
            if len(remaining)>1:current['others']=tuple(remaining[1:])
            job['armor']=current;node['heart_sword_armor']=current
        else:node.pop('heart_sword_armor')
        return packets

    def _clear_skill_lock(self,job):
        lock=job.get('skill_lock')
        if lock is None:return []
        job['skill_lock']=None;node=job['node']
        if node.get('heart_sword_skill_lock')!=lock:return []
        node.pop('heart_sword_skill_lock')
        return [build_buff_remove(node['actor'],2094,lock['serial'])]

    def _clear_evasion(self,job):
        evasion=job.get('evasion')
        if evasion is None:return []
        job['evasion']=None;node=job['node']
        if node.get('heart_sword_evasion') is not evasion:return []
        node.pop('heart_sword_evasion')
        return [build_buff_remove(node['actor'],evasion['buff'],evasion['serial'])]

    def _clear_combo(self,job):
        serial=job.get('combo_serial')
        if serial is None:return []
        node=job['node'];job['combo_serial']=None
        e=self.r.c.active[0].entry_skills
        if e is not None and e.state is not None:
            markers=e.state['status'].get('heart_sword_combo_interrupts',{})
            if markers.get(str(node['actor']))==(self.m.token,serial):markers.pop(str(node['actor']))
        if node.get('heart_sword_combo_serial')!=serial:return []
        node.pop('heart_sword_combo_serial');node.pop('heart_sword_combo_until')
        return [build_buff_remove(node['actor'],1024,serial)]

    def _query(self,job,points,wire,*,origin_index=0):
        q=job['query']
        if q is None:
            ticket=self.r.terrain.request(self.r.scene,self.r.mall.actor,self.r.context['map_id'],points,wire[2])
            if not ticket:return False
            job['query']=q=dict(ticket=ticket,points=points,answer=None,deadline=self.r.clock()+2)
        ground=self.m._ground(q)
        if ground is None or ground is False:return ground
        values=[ground[p['key']]for p in points]
        if (abs(values[origin_index]['physical_z']-wire[4])>80
            or any(abs(a['physical_z']-b['physical_z'])>80 for a,b in zip(values,values[1:]))
            or any(not 0<=v<2**24 for p in values for v in(p['x'],p['y'],round(p['wire_z'])))):
            return False
        return values

    def _finish(self,job):
        now=self.r.clock();node=job['node'];skill=job['skill']
        if job['query']is not None:self.r.terrain.cancel_height(job['query']['ticket'])
        if 'root'not in job:
            node['skill_ready'][skill['skill_id']]=now+skill['cooldown_ms']/1000;node['skill_index']+=1
        job['phase']='recovery';job['query']=None
        job['next_at']=now+job['skill'].get('next_delay_ms',0)/1000

    def _default_action(self,job):
        rule=job['skill']['launch'];allocator=self.m.guard_buff_serial;after=allocator;serial=None;armor=None;packets=[]
        if not(rule.get('motion_at_hit')or rule.get('self_bind_at_hit')or rule.get('armor_at_hit')or rule.get('self_phases',{}).get(1)):return None
        if rule.get('self_bind_at_hit'):
            serial=allocator+1
            if serial>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
            if job['serial']is not None:
                packets.append(build_buff_remove(job['node']['actor'],1002,job['serial']))
            packets.append(build_buff_add(job['node']['actor'],1002,job['node']['actor'],serial,
                rule['self_bind_ms'],statuses=((12,1),)))
            after=serial
        if rule.get('armor_at_hit'):
            after+=1
            if after>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
            armor=dict(id=rule.get('armor_id',1023),source=job['node']['actor'],serial=after,token=self.m.token,
                scope=(self.r.mall.actor,self.r.context['map_id'],self.r.scene,self.r.instance))
            packets.extend(self._replace_armor(job,armor))
            packets.append(build_buff_add(job['node']['actor'],armor['id'],job['node']['actor'],after,rule['armor_ms']))
        return dict(job=job,allocator=allocator,after_allocator=after,serial=serial,armor=armor,packets=packets)

    def _install_default(self,proposal):
        if proposal is None:return []
        job=proposal['job'];node=job['node'];rule=job['skill']['launch'];now=self.r.clock()
        if self.m.guard_buff_serial!=proposal['allocator']:raise ValueError('苍梧DEFAULT自身Buff分配器变化')
        if proposal['serial']is not None:
            job.update(serial=proposal['serial'],until=now+rule['self_bind_ms']/1000)
            node.update(heart_sword_bind_serial=job['serial'],heart_sword_bind_until=job['until'])
        if proposal['armor']is not None:
            armor=proposal['armor'];armor.update(at=now,until=now+rule['armor_ms']/1000)
            job['armor']=armor;node['heart_sword_armor']=armor
        self.m.guard_buff_serial=proposal['after_allocator']
        if rule.get('motion_at_hit'):
            if 'root'in job:
                if rule.get('self_rush'):
                    step=dict(path=job['path'],wires=job['wires'],distances=job['motion_grid'],
                        motion_channels=[dict(begin=now,curves=rule['self_motion'])],begin=now,
                        end_at=now+max(c['left']+c['time']for c in rule['self_motion']))
                else:step=dict(path=job['path'],wires=job['wires'],times=job['times'],begin=now,end_at=now+job['times'][-1])
                if 'self_arc'in rule:step['self_arc']=rule['self_arc']
            else:
                step=dict(path=job['path'],wires=job['wires'],
                    lengths=[math.dist(a[:3],b[:3])for a,b in zip(job['path'],job['path'][1:])],
                    begin=now,end_at=now+rule['self_duration'])
                node.update(owned_facing_radians=job['direction'],
                    owned_facing_origin=f'心剑{job["skill"]["skill_id"]}离线锁定方向及原水平曲线路径')
            node['step']=step;job['step']=step
        if rule.get('self_phases',{}).get(1):
            # 保留CHANT原时钟，包括尚未完成的前移和零水平正高度曲线。
            step=job['chant_step']
            start=position(dict(step=step),now)[1]
            step['motion_channels'].append(dict(begin=now,curves=rule['self_phases'][1]))
            step['end_at']=max(channel['begin']+c['left']+c['time']for channel in step['motion_channels']for c in channel['curves'])
            job['default_wires']=(start,position(dict(step=step),step['end_at'])[1])
            node['step']=step;job['step']=step
        return proposal['packets']

    def _default_empty(self,job,kind):
        proposal=self._default_action(job)
        flow=(self.r.flow+1)&65535;rule=job['skill']['launch']
        packet=build_cast_visual_probe(job['skill']['skill_id'],job['node']['actor'],flow,
            routine=rule['hit_routine'],caster_direction=job['direction'])
        if rule.get('motion_at_hit'):
            wires=(job['wires'][0],job['wires'][-1])if 'root'in job else job['wires']
            packet,=_caster_feedback([packet],wires,job['direction'])
        self.m._event(f'launch-default-{kind}:{job["node"]["actor"]}:{flow}')
        self.r.flow=flow
        own=self._install_default(proposal)
        if rule.get('self_phases',{}).get(1):packet,=_caster_feedback([packet],job['default_wires'],job['direction'])
        return [packet,*own]

    def committed(self,hit):
        self._finish(self.jobs[hit.source_actor])

    def poll(self,target):
        out=[];r=self.r;now=r.clock()
        for actor,job in tuple(self.jobs.items()):
            n=job['node'];skill=job['skill'];origin=job['origin']
            if job['phase']=='recovery':
                if ('root'in job and job['index']+1<len(job['stages'])and(job['step']is None or skill.get('next_during_motion'))
                    and now>=job.get('next_at',now)):
                    job['index']+=1;self._stage(job)
                continue
            if job['phase']=='ground':
                if 'root'in job:
                    out.extend(self._stage_ground(job,target));continue
                if (not skill['minimum_range']<=self.m._distance(origin,target)<=skill['maximum_range']
                    or abs(origin[2]-target[2])>skill['target_height']):
                    self.m.retry=now+1;out.extend(self.clear(actor));continue
                ground=self._query(job,job['points'],(*job['wire'],origin[2]))
                if ground is None:continue
                if ground is False:
                    self.m.retry=now+1;out.extend(self.clear(actor));continue
                path=[origin,*((p['x'],p['y'],p['physical_z'],origin[3])for p in ground[1:])]
                wires=[job['wire'],*((p['x'],p['y'],round(p['wire_z']),origin[3])for p in ground[1:])]
                flow=(r.flow+1)&65535;serial=self.m.guard_buff_serial+1;allocator=serial
                if serial>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
                duration=skill['launch']['self_bind_ms']
                visual=build_cast_visual_probe(skill['skill_id'],actor,flow,routine=skill['launch']['cast_routine'],
                    caster_direction=job['direction'],target=r.mall.actor)
                buff=build_buff_add(actor,1002,actor,serial,duration,statuses=((12,1),))
                armor=None;extra=[];rule=skill['launch']
                if rule.get('armor_ms')and not rule.get('armor_at_hit'):
                    allocator+=1
                    if allocator>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
                    armor=dict(id=rule.get('armor_id',1023),source=actor,serial=allocator,
                        token=self.m.token,scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance))
                    extra.append(build_buff_add(actor,armor['id'],actor,allocator,rule['armor_ms']))
                self.m._event(f'launch-cast:{actor}:{flow}')
                now=r.clock()
                if armor is not None:armor.update(at=now,until=now+rule['armor_ms']/1000)
                hit_delay=skill.get('hit_delay_ms')
                due_ms=skill['cast_ms']if hit_delay is None else hit_delay
                job.update(phase='windup',query=None,serial=serial,path=path,wires=wires,
                    until=now+duration/1000,due=now+due_ms/1000)
                n.update(heart_sword_bind_until=job['until'],heart_sword_bind_serial=serial)
                if armor is not None:job['armor']=armor;n['heart_sword_armor']=armor
                self.m.guard_buff_serial=allocator;r.flow=flow;out.extend((visual,buff,*extra));continue
            from native_zhenwu_visual_resources import npc_shangshan_skill_out
            mode,_=npc_shangshan_skill_out(n,r._npc_data()['nodes'][str(skill['skill_id'])],now,accepted=True)
            if mode=='All':
                out.extend(self.clear(actor));continue
            if now<job['due']:continue
            if skill.get('no_damage'):
                if skill['launch'].get('motion_at_hit'):out.extend(self._default_empty(job,'motion'))
                else:self.m._event(f'launch-empty-stage:{actor}:{job["flow"]}:{skill["skill_id"]}')
                self._finish(job);continue
            if 'root'in job:origin=position(n,now)[0]
            inside=(skill['minimum_range']<=self.m._distance(origin,target)<=skill['maximum_range']
                and inside_npc_shape(skill['shape'],origin,target,job['direction']))
            if not inside:
                out.extend(self._default_empty(job,'miss'))
                if job['query']is not None:r.terrain.cancel_height(job['query']['ticket'])
                self._finish(job);r.emit('heart_sword_guard_missed',actor=actor,skill=skill['skill_id']);continue
            contacts=self.m.contacts(target)
            hit=HazardHit(self.m,self.m.serial,contacts,tuple(target),0,skill_id=skill['skill_id'],
                source_actor=actor,ordinary_skill=skill['skill_id'],interval=0.,
                routine=skill['launch'].get('hit_routine',0x101))
            out.extend(r._attack(target,environment=hit))
            if not self.m.active():
                out.extend(self.maintain());break
        return out

    def prepare_control(self,hit,plan,incoming):
        job=self.jobs[hit.source_actor];r=self.r;now=r.clock();entry=r.c.active[0].entry_skills
        state=None;allocator=self.serial;scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)
        if entry is not None:state=entry.fresh_state(scope);allocator=entry.serial
        immune=plan['killed']or not any(h['hit']for h in plan['hits'])
        from native_career_incoming import Controller
        from native_career_target_conditions import values as target_conditions
        for stage in incoming.stages:
            modifiers=getattr(stage.transition,'modifiers',{})
            immune=immune or modifiers.get('immune_control')or modifiers.get('immune_all')
            if type(stage.controller)is Controller:
                state=stage.transition.effects.state;allocator=stage.transition.effects.primitive.after_serial
                immune=immune or any(a['kind']in('cancel_incoming_control','prevent_control')for a in stage.transition.batch.actions)
                immune=immune or target_conditions(entry,stage.controller.attacker.actor,
                    registry=stage.controller.registry,context=stage.controller.context if '_juezhi_event_read'in stage.controller.context else None).get('disable_control_output')
        if entry is not None:
            from native_career_sequence_immunity import active as sequence_active
            for lease in state.get('status',{}).get('career_effect_leases',{}).values():
                if (lease['target']==r.mall.actor and tuple(lease['scope'])==scope
                    and(lease.get('modifiers',{}).get('immune_control')or lease.get('modifiers',{}).get('immune_all'))
                    and(sequence_active(entry,lease,now)if lease.get('sequence_owner')else now<lease['until'])):immune=True
        caster=self._default_action(job)
        if immune:return LaunchControl(self,hit,None,caster)
        sample=r._sample()
        if sample is None:raise AwaitGround()
        begin,wire=sample;rule=job['skill']['launch'];angle=job['direction']
        q=job['query']
        if q is not None and q['begin']!=tuple(begin):
            r.terrain.cancel_height(q['ticket']);job['query']=None;q=None
        points=[dict(key=f'heart-hitup:{self.m.token}:{hit.source_actor}:{i}',
            x=round(begin[0]+math.cos(angle)*rule['distance']*i/3),
            y=round(begin[1]+math.sin(angle)*rule['distance']*i/3),layer=begin[3])for i in range(4)]
        ground=self._query(job,points,(*wire,begin[2]))
        if job['query']is not None:job['query']['begin']=tuple(begin)
        if ground is None:raise AwaitGround()
        if ground is False:
            self.m.retry=now+1;self.m.pending_packets.extend(self.clear(hit.source_actor));raise AwaitGround()
        # 原event31传路径；客户端沿原动作曲线播放，真实到达仍只认玩家采样。
        path=(tuple(round(v)for v in wire),*((p['x'],p['y'],round(p['wire_z']),begin[3])for p in ground[1:]))
        packets=[];rows={};base=state;state=copy.deepcopy(base)
        clone=copy.copy(entry)if entry is not None else None
        if clone is not None:clone.scope=scope;clone.serial=allocator
        serial=allocator
        for buff,duration in (*rule['buffs'],*rule.get('hitup_buffs',())):
            if clone is not None:
                before=clone.serial
                clone.add_buff(state,r.mall.actor,buff,duration,packets,source=hit.source_actor,at=now,native_statuses=((12,1),))
                if clone.serial==before:
                    if 'root'in job:continue
                    return LaunchControl(self,hit,None,caster)
                row=state['buffs'][str(r.mall.actor)][str(buff)]
                if row['native']is not True:raise ValueError('心剑控制需要原Buff定义')
                serial=clone.serial
            else:
                serial+=1
                if serial>=2**32:raise OverflowError('心剑控制Buff序号耗尽')
                row=dict(id=buff,source=hit.source_actor,serial=serial,until=now+duration/1000,native=True)
                packets.append(build_buff_add(r.mall.actor,buff,hit.source_actor,serial,duration,statuses=((12,1),)))
            rows[buff]=copy.deepcopy(row)
        if not rows and not rule.get('delayed_buffs')and(rule['buffs']or not rule.get('target_curves')and not rule.get('hitup')):
            return LaunchControl(self,hit,None,caster)
        groups={}
        if 'root'in job:
            for buff,row in rows.items():
                slot=('lease'if rule['hitup']else'knockdown')if buff in(1001,1004)else{1002:'restraint',1005:'suppression',1051:'hitdown'}[buff]
                groups.setdefault(slot,{})[buff]=row
        else:
            if rule.get('buff_slots'):
                for buff,row in rows.items():groups.setdefault(rule['buff_slots'][buff],{})[buff]=row
            else:groups['suppression'if job['skill']['skill_id']==78983 else'lease']=rows
        return LaunchControl(self,hit,dict(entry=entry,base=base,state=state,allocator=allocator,serial=serial,
            scope=scope,rows=rows,path=path,packets=packets,source=hit.source_actor,at=now,
            groups=groups,skill=job['skill']['skill_id'],policy=rule['policy'],
            delayed=rule.get('delayed_buffs',())),caster)

    def install_control(self,proposal):
        if proposal.hit.receipt not in self.r.context['casts']:raise ValueError('心剑控制尚未提交')
        caster_packets=self._install_default(proposal.caster)
        q=proposal.player
        if q is None:return caster_packets
        if not q['rows']and not q['delayed']:return caster_packets
        entry=q['entry']
        if self.jobs[proposal.hit.source_actor]['skill']['launch'].get('hit_routine')==256:
            committed=self.r.clock();delay=committed-q['at'];q['at']=committed
            for buff,row in q['rows'].items():
                row['until']+=delay
                if entry is not None:q['state']['buffs'][str(self.r.mall.actor)][str(buff)]['until']=row['until']
        replaced=[]
        for slot in q['groups']:
            previous=getattr(self,slot)
            if previous is not None and(entry is None or previous['entry']is not entry):
                replaced.extend(self.clear_control(lease=previous))
        if entry is not None:
            if entry.serial!=q['allocator']:raise ValueError('心剑控制受方分配器变化')
            from native_career_state_patch import make,apply
            live=entry.state if entry.scope==q['scope']and entry.state is not None else q['base']
            entry.scope=q['scope'];entry.state=apply(live,make(q['base'],q['state']));entry.serial=q['serial']
            entry.state['version']+=1
            if set(q['rows'])-{1002,1051}:entry.cancel('heart_sword_original_martial_control')
        for slot,rows in q['groups'].items():setattr(self,slot,dict(q,slot=slot,rows=rows))
        delayed={}
        for buff,delay,duration in q['delayed']:
            slot='lease'if buff in(1001,1004)else{1002:'restraint',1005:'suppression'}[buff]
            delayed.setdefault((delay,slot),[]).append((buff,q['at']+delay+duration/1000))
        for (delay,slot),buffs in delayed.items():
            self.delayed.append(dict(proposal=q,buffs=tuple(buffs),slot=slot,due=q['at']+delay,
                until=max(until for _,until in buffs),receipt=f'{proposal.hit.serial:x}:{slot}:{delay}'))
        self.serial=q['serial']
        self.m.bind.sync()
        event=('heart_sword_hitup_installed'if q['skill']==78982 else'heart_sword_suppression_installed'
            if q['skill']==78983 else'heart_sword_martial_control_installed')
        self.r.emit(event,
            source=q['source'],path_sent=True,physical_arrival_verified=False,
            policy=q['policy'])
        return [*caster_packets,*replaced,*q['packets']]

    def _prepare_delayed(self,pending,now):
        original=pending['proposal'];entry=original['entry'];packets=[];rows={};serial=self.serial;state=None
        if entry is not None:
            state=entry.fresh_state(original['scope']);clone=copy.copy(entry);clone.scope=original['scope']
            from native_career_sequence_immunity import active as sequence_active
            for lease in state['status'].get('career_effect_leases',{}).values():
                if (lease['target']==self.r.mall.actor and tuple(lease['scope'])==original['scope']
                    and(lease.get('modifiers',{}).get('immune_control')or lease.get('modifiers',{}).get('immune_all'))
                    and(sequence_active(entry,lease,now)if lease.get('sequence_owner')else now<lease['until'])):
                    return state,entry.serial,rows,packets
            from native_career_target_conditions import values as target_conditions
            if target_conditions(entry,original['source']).get('disable_control_output'):
                return state,entry.serial,rows,packets
            serial=entry.serial
        for buff,until in pending['buffs']:
            if now>=until:continue
            duration=max(1,math.ceil((until-now)*1000))
            if entry is not None:
                before=clone.serial
                clone.add_buff(state,self.r.mall.actor,buff,duration,packets,source=original['source'],at=now,native_statuses=((12,1),))
                if before==clone.serial:continue
                serial=clone.serial;row=state['buffs'][str(self.r.mall.actor)][str(buff)]
                if row['native']is not True:raise ValueError('心剑延迟控制需要原Buff定义')
            else:
                serial+=1
                if serial>=2**32:raise OverflowError('心剑控制Buff序号耗尽')
                row=dict(id=buff,source=original['source'],serial=serial,native=True)
                packets.append(build_buff_add(self.r.mall.actor,buff,original['source'],serial,duration,statuses=((12,1),)))
            row['until']=until;rows[buff]=copy.deepcopy(row)
        return state,serial,rows,packets

    def _delayed_controls(self):
        now=self.r.clock();packets=[]
        for pending in tuple(self.delayed):
            original=pending['proposal'];node=self.m.nodes.get(original['source'])
            invalid=(not self.m.active()or self.m.mode!='guards'or node is None or node['hp'][0]<=0
                or self.m._externally_controlled(node)or original['scope']!=(self.r.mall.actor,self.r.context['map_id'],self.r.scene,self.r.instance))
            if invalid or now>=pending['until']:
                self.delayed.remove(pending);continue
            if now<pending['due']:continue
            state,serial,rows,out=self._prepare_delayed(pending,now)
            self.m._event('delayed-buff:'+pending['receipt'])
            committed=self.r.clock()
            state,serial,rows,out=self._prepare_delayed(pending,committed)
            if rows and self.m.active()and node['hp'][0]>0 and not self.m._externally_controlled(node):
                entry=original['entry'];previous=getattr(self,pending['slot'])
                if previous is not None and(entry is None or previous['entry']is not entry):
                    packets.extend(self.clear_control(lease=previous))
                if entry is not None:
                    entry.scope=original['scope'];entry.state=state;entry.serial=serial;entry.state['version']+=1
                    entry.cancel('heart_sword_delayed_control')
                    if previous is not None and previous['entry']is entry:
                        rows={**{buff:row for buff,row in previous['rows'].items()
                            if buff not in rows and committed<row['until']and self._present(previous,buff,row)},**rows}
                self.serial=serial
                setattr(self,pending['slot'],dict(original,slot=pending['slot'],rows=rows,at=committed))
                packets.extend(out)
            self.delayed.remove(pending)
        self.m.bind.sync()
        return packets

    def _present(self,q,buff,row):
        e=q['entry']
        if e is None:return True
        if e.scope!=q['scope']or e.state is None:return False
        current=e.state['buffs'].get(str(self.r.mall.actor),{}).get(str(buff))
        return current is not None and current['serial']==row['serial']

    def controls(self):return tuple(q for q in(self.lease,self.suppression,self.restraint,self.knockdown,self.hitdown)if q is not None)

    def _bound(self,q):
        return self.m.active()and any(self._present(q,b,row)and self.r.clock()<row['until']for b,row in q['rows'].items())

    def bound(self):return any(self._bound(q)for q in self.controls())

    def clear_control(self,*,expired=False,lease=None):
        packets=[];now=self.r.clock()
        for q in self.controls()if lease is None else(lease,):
            e=q['entry']
            for buff,row in tuple(q['rows'].items()):
                if expired and now<row['until']and self._present(q,buff,row):continue
                if self._present(q,buff,row):
                    if e is not None:e.state['buffs'][str(self.r.mall.actor)].pop(str(buff));e.state['version']+=1
                    packets.append(build_buff_remove(self.r.mall.actor,buff,row['serial']))
                q['rows'].pop(buff)
            if not q['rows']:setattr(self,q['slot'],None)
        self.m.bind.sync()
        return packets

    def reject_cast(self,skill):
        if not self.bound():return None
        from native_zhenpai_recast import input_owned
        e=self.r.c.active[0].entry_skills
        q=self.suppression
        if q is not None and self._bound(q):
            mode=self.suppression_skill_out(skill)
            if mode=='All':return '苍梧精锐压制：原1005限制当前技能类别'
            if mode=='OnlyEffect':return '苍梧精锐压制：类别15仅有原效果分支，当前无主动施法入口'
        q=self.knockdown
        if q is not None and self._bound(q):
            mode=self.knockdown_skill_out(skill)
            if mode is not None:return '苍梧精锐击倒：原1001限制当前技能类别'
        if self.lease is None or not self._bound(self.lease):return None
        if skill in ESCAPES or e is not None and input_owned(e,skill):return None
        rows=e.rows if e is not None else{}
        row=rows.get(skill)
        if row is not None:
            from native_shenbing_advanced import entry_categories
            if entry_categories(row,fixed=True)[0]==9:return None
        return '苍梧精锐击飞：等待落地或使用解控'

    def suppression_skill_out(self,skill):
        e=self.r.c.active[0].entry_skills
        row=(e.rows.get(skill)if e is not None else None)or next((r for r in self.r.c.profile['resources']['rows']if r['id']==skill),None)
        if row is None:return 'All'
        from native_shenbing_advanced import entry_categories
        first,second,third,_=entry_categories(row,fixed=True)
        if second==15:return 'OnlyEffect'
        return 'All'if first!=9 and third!=10 else None

    def knockdown_skill_out(self,skill):
        e=self.r.c.active[0].entry_skills
        row=(e.rows.get(skill)if e is not None else None)or next((r for r in self.r.c.profile['resources']['rows']if r['id']==skill),None)
        if row is None:return 'All'
        from native_shenbing_advanced import entry_categories
        first,second,_,_=entry_categories(row,fixed=True)
        if second==15:return 'OnlyEffect'
        return None if first in(9,10)or {27,38}.intersection(entry_categories(row))else'All'

    def accepted(self,key,cast):
        if not cast['charged']or not cast['accepted']or self.seen.get(key)is cast:return []
        self.seen[key]=cast
        while len(self.seen)>256:del self.seen[next(iter(self.seen))]
        if self.lease is None or not self._bound(self.lease):return []
        if cast['created']<self.lease['at']:return []
        from native_zhenpai_recast import input_owned
        e=self.r.c.active[0].entry_skills
        if key[0]in ESCAPES or e is not None and input_owned(e,key[0]):return self.clear_control(lease=self.lease)
        return []

    def maintain(self):
        now=self.r.clock();packets=[]
        for actor,job in tuple(self.jobs.items()):
            n=job['node']
            invalid=(not self.m.active()or self.m.mode!='guards'or self.m.nodes.get(actor)is not n
                or n['hp'][0]<=0 or self.m._externally_controlled(n))
            if job['serial']is not None and n.get('heart_sword_bind_serial')!=job['serial']:invalid=True
            if job['serial']is not None and now>=job['until']:packets.extend(self._clear_bind(job))
            evasion=job.get('evasion')
            if evasion is not None:
                if n.get('heart_sword_evasion')is not evasion:invalid=True
                elif now>=evasion['until']:packets.extend(self._clear_evasion(job))
            armor=job.get('armor')
            if armor is not None:
                if n.get('heart_sword_armor')!=armor:invalid=True
                elif any(now>=row['until']for row in armor_instances(n)):packets.extend(self._clear_armor(job,expired=True))
            lock=job.get('skill_lock')
            if lock is not None:
                if n.get('heart_sword_skill_lock')!=lock:invalid=True
                if now>=lock['until']:packets.extend(self._clear_skill_lock(job))
            if 'root'not in job and job['phase']!='recovery'and(n['step']is not None or n['physical']!=job['origin']):invalid=True
            if 'root'in job and n['step']is not job['step']:invalid=True
            if 'root'in job and n['physical']!=job['expected_position']:invalid=True
            if job.get('combo_serial')is not None:
                e=self.r.c.active[0].entry_skills
                marker=e.state['status'].get('heart_sword_combo_interrupts',{}).get(str(actor))if e is not None and e.state is not None else None
                if now<job['combo_until']and marker==(self.m.token,job['combo_serial']):invalid=True
                if n.get('heart_sword_combo_serial')!=job['combo_serial']:invalid=True
                if now>=job['combo_until']:packets.extend(self._clear_combo(job))
            if invalid:
                packets.extend(self.clear(actor));continue
            if job['query']is not None and now>job['query']['deadline']:
                self.m.retry=now+1;packets.extend(self.clear(actor));continue
            if job['phase']=='recovery'or 'root'in job:
                if job['step']is not None:
                    if n['step']is not job['step']:packets.extend(self.clear(actor));continue
                    n['physical'],n['wire']=position(n,now)
                    if 'root'in job:job['expected_position']=n['physical']
                    if now>=job['step']['end_at']:n['step']=None;job['step']=None
                if(job['phase']=='recovery'and now>=job['until']and job['step']is None and job.get('armor')is None and job.get('skill_lock')is None
                    and job.get('combo_serial')is None
                    and('root'not in job or job['index']+1==len(job['stages']))):packets.extend(self.clear(actor))
        scope=(self.r.mall.actor,self.r.context['map_id'],self.r.scene,self.r.instance)
        for key,mark in tuple(self.target_marks.items()):
            if not self.m.active()or mark['scope']!=scope or now>=mark['until']:
                packets.extend(self._clear_target_mark(key,mark))
        for q in self.controls():
            n=self.m.nodes.get(q['source'])
            invalid=(not self.m.active()or self.m.mode!='guards'or n is None or n['hp'][0]<=0 or self.m._externally_controlled(n))
            packets.extend(self.clear_control(expired=not invalid,lease=q))
        packets.extend(self._delayed_controls())
        return packets

    def cleanup(self):
        self.delayed.clear()
        return [*(p for actor in tuple(self.jobs)for p in self.clear(actor)),
            *(p for key,mark in tuple(self.target_marks.items())for p in self._clear_target_mark(key,mark)),
            *self.clear_control()]
