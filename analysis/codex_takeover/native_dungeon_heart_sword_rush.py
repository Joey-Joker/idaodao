"""苍梧原目标冲锋：查地形后提交无伤动作，原动作驱动两点路径。"""
import math,struct
from native_buff_protocol import build_buff_add,build_buff_remove
from native_dungeon_packets import build_npc_stop
from native_dungeon_units import position
from skill_protocol import build_cast_visual_probe,response
from skill_movement_protocol import MovePoint,with_move_path


class HeartSwordRush:
    def __init__(self,mechanic):
        self.m=mechanic;self.r=mechanic.r;self.jobs={}

    def begin(self,node,skill,target,direction):
        now=self.r.clock();origin,wire=position(node,now)
        distance=math.dist(origin[:2],target[:2]);stop=skill['rush']['stop_distance']
        ratio=max(0,distance-stop)/distance
        end=(round(origin[0]+(target[0]-origin[0])*ratio),
             round(origin[1]+(target[1]-origin[1])*ratio))
        points=[dict(key=f'heart-rush:{self.m.token}:{node["actor"]}:{i}',
            x=round(origin[0]+(end[0]-origin[0])*i/3),
            y=round(origin[1]+(end[1]-origin[1])*i/3),layer=origin[3])for i in range(4)]
        self.m._event(f'rush-prepare:{node["actor"]}:{self.r.flow}')
        self.jobs[node['actor']]=dict(node=node,skill=skill,origin=origin,wire=wire,
            target=tuple(target),direction=direction,points=points,query=None,phase='ground')
        node.update(physical=origin,wire=wire,step=None)
        if self.m.moving is not None:
            self.m.moving['paths'].pop(node['actor'],None)
            if not self.m.moving['paths']:
                self.r.terrain.cancel_height(self.m.moving['ticket']);self.m.moving=None
        return [build_npc_stop(node['actor'],wire,direction)]

    def clear(self,actor):
        job=self.jobs.pop(actor);node=job['node'];packets=[]
        if job['query']is not None:self.r.terrain.cancel_height(job['query']['ticket'])
        if job['phase']=='cast':
            if job['step']is not None and node['step']is job['step']:
                node['physical'],node['wire']=position(node,self.r.clock());node['step']=None
                packets.append(build_npc_stop(actor,node['wire'],job['direction']))
            if node.get('heart_sword_bind_serial')==job['serial']:
                node.pop('heart_sword_bind_until');node.pop('heart_sword_bind_serial')
                packets.append(build_buff_remove(actor,1002,job['serial']))
        return packets

    def cleanup(self):
        return [packet for actor in tuple(self.jobs)for packet in self.clear(actor)]

    def maintain(self):
        packets=[];now=self.r.clock()
        for actor,job in tuple(self.jobs.items()):
            n=job['node']
            if (not self.m.active()or self.m.mode!='guards'or self.m.nodes.get(actor)is not n
                or n['hp'][0]<=0 or self.m._externally_controlled(n)):
                packets.extend(self.clear(actor));continue
            if job['phase']=='cast':
                if n.get('heart_sword_bind_serial')!=job['serial']or n['step']is not job['step']:
                    packets.extend(self.clear(actor));continue
                if job['step']is not None:
                    n['physical'],n['wire']=position(n,now)
                    if now>=job['step']['end_at']:n['step']=None;job['step']=None
                if now>=job['until']:packets.extend(self.clear(actor))
            elif n['step']is not None or n['physical']!=job['origin']:
                packets.extend(self.clear(actor))
            elif job['query']is not None and now>job['query']['deadline']:
                self.m.retry=now+1;packets.extend(self.clear(actor))
        return packets

    def poll(self,target):
        packets=[];r=self.r;now=r.clock()
        for actor,job in tuple(self.jobs.items()):
            if job['phase']!='ground':continue
            skill=job['skill'];n=job['node'];origin=job['origin']
            distance=self.m._distance(origin,target)
            if (tuple(target)!=job['target']or not skill['minimum_range']<=distance<=skill['maximum_range']
                or abs(origin[2]-target[2])>skill['target_height']):
                self.m.retry=now+1;packets.extend(self.clear(actor));continue
            q=job['query']
            if q is None:
                ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],job['points'],job['wire'][2])
                if not ticket:
                    self.m.retry=now+1;packets.extend(self.clear(actor));continue
                q=dict(ticket=ticket,points=job['points'],answer=None,deadline=now+2)
                job['query']=q
            ground=self.m._ground(q)
            if ground is None:continue
            if ground is False:
                self.m.retry=now+1;packets.extend(self.clear(actor));continue
            values=[ground[p['key']]for p in job['points']]
            physical=[origin,*((v['x'],v['y'],v['physical_z'],origin[3])for v in values[1:])]
            wires=[job['wire'],*((v['x'],v['y'],round(v['wire_z']),origin[3])for v in values[1:])]
            if (abs(values[0]['physical_z']-origin[2])>80
                or any(abs(a[2]-b[2])>80 for a,b in zip(physical,physical[1:]))
                or any(not 0<=v<2**24 for wire in wires for v in wire[:3])):
                self.m.retry=now+1;packets.extend(self.clear(actor));continue
            flow=(r.flow+1)&65535;serial=self.m.guard_buff_serial+1
            if serial>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
            rule=skill['rush']
            visual=with_move_path(build_cast_visual_probe(skill['skill_id'],actor,flow,
                routine=0x101,caster_direction=job['direction']),
                [MovePoint(*wires[0]),MovePoint(*wires[-1])],job['direction'])
            visual=response(0x15f,visual[12:32]+bytes([1])+struct.pack('>Q',r.mall.actor)+visual[33:])
            buff=build_buff_add(actor,1002,actor,serial,rule['bind_ms'],statuses=((12,1),))
            self.m._event(f'rush-cast:{actor}:{flow}')
            started=r.clock();until=started+rule['bind_ms']/1000
            step=dict(path=physical,wires=wires,lengths=[math.dist(a[:3],b[:3])for a,b in zip(physical,physical[1:])],
                begin=started+rule['delay'],end_at=started+rule['delay']+rule['duration'])
            job.update(phase='cast',serial=serial,until=until,step=step)
            n.update(step=step,heart_sword_bind_until=until,heart_sword_bind_serial=serial,
                owned_facing_radians=job['direction'],owned_facing_origin=f'心剑{skill["skill_id"]}已查地形的离线目标冲锋')
            n['skill_ready'][skill['skill_id']]=started+skill['cooldown_ms']/1000;n['skill_index']+=1
            self.m.guard_buff_serial=serial;r.flow=flow
            packets.extend((visual,buff))
        return packets
