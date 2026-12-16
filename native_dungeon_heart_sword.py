"""四张原混沌心剑图：心魔两波、随机首领、原生天气与单场复起。"""
from dataclasses import replace
import copy,math,struct,uuid
import heart_sword_content as content
from native_dungeon_hazard import HazardHit
from native_all_dungeon_attacks import inside_npc_shape
from native_dungeon_packets import build_unit_powers,build_npc_stop,_npc_ground_path
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_units import position as unit_position
from native_buff_protocol import build_buff_add,build_buff_remove
from skill_protocol import response,build_cast_visual_probe


def weather_packet(weather):
    return response(0x4813,struct.pack('>5i',weather,10,0,1,weather))

WEATHER_HAZARD_IDS={5,6,16,21,23,24}
WEATHER_HAZARD_INTERVAL=10.
WEATHER_HAZARD_DAMAGE_DENOMINATOR=50
WEATHER_HAZARD_NOTE='心剑恶劣天气离线规则：每10秒造成玩家最大气血2%的直接环境伤害；原触发、基数和周期未恢复。'
LOCAL_PLAYER_DAMAGE_MULTIPLIER=200.
LOCAL_NPC_DAMAGE_MULTIPLIER=.01
LOCAL_DAMAGE_NOTE='LOCAL心剑单人离线平衡：玩家对心魔与首领伤害×200，心剑NPC对玩家伤害×0.01；NPC原气血保留。'
DRINKING_BUFFS={302009:302012,302010:302013,302011:302014}
DRINKING_ATTACK_FIGHT_INDEX={302012:132,302013:138,302014:144}


class HeartSword:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.token=uuid.uuid4().hex
        self.serial=int(self.token,16);self.next_damage=0;self.turn=0
        self.mode='waiting';self.wave=0;self.wave_done=0;self.due=runtime.clock()
        self.nodes={};self.wave_actors=();self.pending=None;self.moving=None;self.retry=0
        self.guard_casts={}
        self.birth_motion={}
        self.pending_packets=[];self.guard_buff_serial=0x48540000
        from native_dungeon_heart_sword_control import HeartSwordBind
        self.bind=HeartSwordBind(self)
        from native_dungeon_heart_sword_rush import HeartSwordRush
        self.rush=HeartSwordRush(self)
        from native_dungeon_heart_sword_launch import HeartSwordLaunch
        self.launch=HeartSwordLaunch(self)
        self.weather=runtime.context['heart_sword']['weather'][self.boss['row']['boss_id']-1]
        self.weather_on=False;self.weather_next_damage=0.;self.started=False

    def active(self):
        r=self.r
        return r.active()and r.boss is self.boss and self.boss['hp'][0]>0 and r.store.state.powers[0][0]>0

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):
        if job is None:return True
        stage=job['stages'][job['index']]
        return not stage['cast_ms']or self.r.attack_provider.inside_windup(stage['skill_id'],self.boss['physical'],position,job['direction'])
    def block(self,job,position,plan):return None

    def quote(self,skill,attacker,defender,*,policy,rng,now,**kwargs):
        from native_dungeon_damage import quote_npc_attack
        return quote_npc_attack(skill,attacker,defender,policy=policy,rng=rng,catalog_data=self.r._npc_data(),**kwargs)

    def options(self):return content.attacks(self.boss['row']['template_id'])

    def project(self,c):
        node=self.nodes.get(c.actor_id)
        evasion=node.get('heart_sword_evasion')if node is not None else None
        if evasion is not None and self.r.clock()<evasion['until']:
            return replace(c,stats=replace(c.stats,evasion_rate=c.stats.evasion_rate+evasion['rate_add']),
                adapter_notes=(*c.adapter_notes,'LOCAL原2185 EvadeRate +999映射为evasion_rate +0.999'))
        if c.actor_id==self.boss['actor']and self.mode!='boss':
            return replace(c,visible=False,hp_floor=c.hp,adapter_notes=(*c.adapter_notes,'heart-sword-clear-waves-first'))
        return c

    def _event(self,tag,draft=None):
        r=self.r
        if draft is None:draft=copy.deepcopy(r.store.state)
        receipt=f'heart-sword:{self.token}:{tag}'
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        r._commit(draft)

    def _externally_controlled(self,node):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        from native_zhenwu_visual_resources import npc_shangshan_cast_until
        return bool(e and e.controlled(node['actor']))or self.r.clock()<npc_shangshan_cast_until(node)

    def _controlled(self,node):
        lock=node.get('heart_sword_skill_lock')
        birth=node.get('heart_sword_birth_bind_serial')
        bound=(self.r.clock()<node.get('heart_sword_bind_until',0)
            and(birth is None or node.get('heart_sword_bind_serial')!=birth))
        return(self._externally_controlled(node)or bound
            or lock is not None and lock['at']<=self.r.clock()<lock['until'])

    def _movement_controlled(self,node):
        return self._controlled(node)or self.r.clock()<node.get('heart_sword_bind_until',0)

    def guard_attack_committed(self,hit):
        if hit.source_actor in self.launch.jobs or hit.ordinary_skill in content.GUARD_CONTROLS:
            return self.launch.committed(hit)
        if not hit.ordinary_skill:return
        n=self.nodes[hit.source_actor];now=self.r.clock()
        job=self.guard_casts.get(hit.source_actor)
        if job is not None and job.get('bind_after_last'):
            if job['index']<len(job['stages'])-1:return
            milliseconds=job['self_bind_ms']
        else:
            for skill in content.attacks(n['row']['template_id']):
                if skill['skill_id']==hit.ordinary_skill and 'self_bind_ms'in skill:
                    milliseconds=skill['self_bind_ms'];break
            else:return
        serial=self.guard_buff_serial+1
        if serial>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
        packet=build_buff_add(n['actor'],1002,n['actor'],serial,milliseconds,statuses=((12,1),))
        n.update(heart_sword_bind_until=now+milliseconds/1000,heart_sword_bind_serial=serial,
            heart_sword_ordinary_bind_serial=serial)
        self.guard_buff_serial=serial
        if n['step']is not None:
            n['physical'],n['wire']=unit_position(n,now);n['step']=None
            self.pending_packets.append(build_npc_stop(n['actor'],n['wire'],n['owned_facing_radians']))
        if self.moving is not None:
            self.moving['paths'].pop(n['actor'],None)
            if not self.moving['paths']:
                self.r.terrain.cancel_height(self.moving['ticket']);self.moving=None
        self.pending_packets.append(packet)

    def prepare_drinking_reward(self,node):
        if self.nodes.get(node['actor'])is not node:return None
        markers=node.get('heart_sword_birth_marker_serials',{})
        marker=next((candidate for candidate in DRINKING_BUFFS if candidate in markers),None)
        if marker is None:return None
        buff=DRINKING_BUFFS[marker]
        key=(self.r.instance,buff,node['actor'])
        rewards=self.r.heart_sword_drinking_rewards
        if key in rewards or sum(1 for instance,buff_id,_ in rewards
                if instance==self.r.instance and buff_id==buff)>=3:return None
        serial=self.r.heart_sword_drinking_serial+1
        if serial>=2**32:raise OverflowError('心剑饮血效果序号耗尽')
        return dict(key=key,marker=marker,buff=buff,serial=serial,source=node['actor'],
            packet=build_buff_add(self.r.mall.actor,buff,node['actor'],serial,0,run_forever=True))

    def commit_drinking_reward(self,reward):
        buff=reward['buff'];serial=reward['serial'];key=reward['key']
        if key in self.r.heart_sword_drinking_rewards:raise ValueError('心剑饮血效果重复提交')
        if sum(1 for instance,buff_id,_ in self.r.heart_sword_drinking_rewards
                if instance==self.r.instance and buff_id==buff)>=3:raise ValueError('心剑饮血效果超过原Buff叠加上限')
        if serial!=self.r.heart_sword_drinking_serial+1:raise ValueError('心剑饮血效果序号发生变化')
        self.r.heart_sword_drinking_serial=serial
        self.r.heart_sword_drinking_rewards[key]=dict(serial=serial,source=reward['source'],marker=reward['marker'])
        self.r.emit('heart_sword_drinking_reward',instance=self.r.instance,source=reward['source'],
            marker=reward['marker'],buff=buff,layers=1,policy='LOCAL击杀饮血')
        return [reward['packet']]

    def _clear_self_bind(self,node,owner):
        serial=node.pop(owner,None)
        if serial is None or node.get('heart_sword_bind_serial')!=serial:return []
        node.pop('heart_sword_bind_until');node.pop('heart_sword_bind_serial')
        return [build_buff_remove(node['actor'],1002,serial)]

    def _take_pending_packets(self):
        packets=self.pending_packets;self.pending_packets=[]
        return packets

    def _distance(self,a,b):return math.dist(a[:3],b[:3])if a[3]==b[3]else math.inf

    def contacts(self,p):
        if not self.active()or self.mode!='guards':return ()
        return tuple(n['actor']for n in self.nodes.values()if n['hp'][0]>0
            and n['actor']not in self.birth_motion
            and(not self._controlled(n)or n['actor']in self.launch.jobs and not self._externally_controlled(n))
            and self._distance(unit_position(n,self.r.clock())[0],p)<=max(a['maximum_range']for a in content.attacks(n['row']['template_id'])))

    def _spawn_request(self):
        r=self.r;origin=self.boss['spawn_physical'];stage=self.boss['row']['boss_id']
        ids=content.wave(r.context,stage,self.wave)
        points=[dict(key=f'heart:{self.token}:{self.wave}:{i}',
            x=round(origin[0]+650*math.cos(2*math.pi*i/len(ids))),
            y=round(origin[1]+650*math.sin(2*math.pi*i/len(ids))),layer=origin[3])for i in range(len(ids))]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(ticket=ticket,points=points,ids=ids,answer=None,deadline=r.clock()+5)
        else:self.retry=r.clock()+1

    def _ground(self,q):
        if q['answer']is None:
            if self.r.clock()>q['deadline']:return False
            q['answer']=self.r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and self.r.clock()<q['deadline']:return None
        if answer is None or answer.get('scene')!=self.r.scene:return False
        rows={p['key']:p for p in answer.get('points',())if p.get('ok')}
        for p in q['points']:
            v=rows.get(p['key'])
            if (v is None or (v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])
                or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('wire_z','physical_z'))):return False
        return rows

    def _spawn_poll(self):
        r=self.r;q=self.pending;ground=self._ground(q)
        if ground is None:return []
        if ground is False:
            r.terrain.cancel_height(q['ticket']);self.pending=None;self.retry=r.clock()+1;return []
        from native_dungeon_runtime import actor_id
        stage=self.boss['row']['boss_id'];nodes={};packets=[];draft=copy.deepcopy(r.store.state)
        births=[];passives=[];markers=[];birth_actions=[];serial=self.guard_buff_serial;flow=r.flow
        from native_dungeon_heart_sword_birth_motion import prepare_jump as prepare_birth_jump
        birth=content.birth_bind_resources();bindings=birth['bindings']
        random_markers=content.birth_random_resources()['bindings'];trial=copy.deepcopy(r.rng)
        for i,(nid,p)in enumerate(zip(q['ids'],q['points'])):
            g=ground[p['key']];wire=(p['x'],p['y'],round(g['wire_z']),p['layer']);physical=(*wire[:2],g['physical_z'],wire[3])
            row=content.compose(nid,r.context['heart_sword']['level'],stage,dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
            actor=actor_id(r.instance,f'heart-guard:{stage}:{self.wave}:{i}');hp=(row['max_hp'],row['max_hp'])
            md=max(0,int(row['original_definition']['attributes']['nMAX_DINGLI']));dp=(md,md)
            n=dict(actor=actor,row=row,hp=hp,dingli=dp,physical=physical,wire=wire,spawn_physical=physical,spawn_wire=wire,
                kind='heart_guard',visible=True,enemy=True,service=False,target_is_boss=False,step=None,aggro=True,phase=0,
                next_attack=0,skill_ready={},skill_index=0,last_move=0,owned_facing_radians=0.,owned_facing_verified=True,
                owned_facing_origin='心剑离线心魔出生方向')
            a=row['original_definition']['attributes']
            packets.extend((build_npc_spawn(NpcSpawn(actor,nid,*wire[:3],layer=wire[3],name=row['name'],level=row['level'],hp=hp,camp=int(a['dwGang']),nature=int(a['dwAttitude']))),
                build_unit_powers(actor,hp=hp,dingli=dp)))
            binding=bindings.get(str(nid))
            if binding is not None:
                flow=(flow+1)&65535
                direction=n['owned_facing_radians']
                packets.append(prepare_birth_jump(n,flow,direction))
                birth_actions.append((n,direction))
                serial+=1
                if serial>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
                milliseconds=binding['milliseconds']
                packets.append(build_buff_add(actor,1002,actor,serial,milliseconds,statuses=((12,1),)))
                births.append((n,serial,milliseconds))
            passive=birth['passive'].get(str(nid))
            if passive is not None:
                serial+=1
                if serial>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
                packets.append(build_buff_add(actor,passive['buff'],actor,serial,passive['milliseconds'],
                    run_forever=True))
                passives.append((n,serial))
            marker=birth['markers'].get(str(nid))
            random_marker=random_markers.get(str(nid))
            if random_marker is not None:
                result=trial.randint(0,random_marker['maximum'])
                if random_marker['lower']<=result<=random_marker['upper']:marker=random_marker
            if marker is not None:
                serial+=1
                if serial>=2**32:raise OverflowError('心剑心魔Buff序号耗尽')
                packets.append(build_buff_add(actor,marker['buff'],actor,serial,marker['milliseconds'],
                    run_forever=True))
                markers.append((n,marker['buff'],serial))
            nodes[actor]=n;draft.travel['instance']['hp'][str(actor)]=list(hp)
        self._event(f'wave:{self.wave}',draft)
        r.rng.setstate(trial.getstate())
        now=r.clock();self.guard_buff_serial=serial
        if birth_actions:r.flow=flow
        from native_dungeon_heart_sword_birth_motion import start as start_birth_motion
        for n,direction in birth_actions:
            self.birth_motion[n['actor']]=start_birth_motion(n,now,direction)
        for n,owned,milliseconds in births:
            n.update(heart_sword_birth_bind_serial=owned,heart_sword_bind_serial=owned,
                heart_sword_bind_until=now+milliseconds/1000)
        for n,owned in passives:n['heart_sword_birth_passive_serial']=owned
        for n,buff,owned in markers:n.setdefault('heart_sword_birth_marker_serials',{})[buff]=owned
        self.nodes.update(nodes);r.dungeon_units.update(nodes);self.wave_actors=tuple(nodes)
        self.wave+=1;self.pending=None;self.mode='guards';self.next_damage=r.clock()+2
        r.emit('heart_sword_wave_spawned',instance=r.instance,stage=stage,wave=self.wave,npcs=q['ids'])
        return [*packets,*r._notice(f'心剑第{stage}场，第{self.wave}波心魔（{len(nodes)}只）。清除心魔后挑战首领。')]

    def _move_poll(self,p):
        r=self.r;now=r.clock();packets=[]
        for n in self.nodes.values():
            if n['actor']in self.rush.jobs or n['actor']in self.launch.jobs or n['actor']in self.birth_motion:continue
            if n['step']is not None:
                n['physical'],n['wire']=unit_position(n,now)
                if n['hp'][0]<=0 or self._movement_controlled(n)or n['physical'][3]!=p[3]:
                    n['step']=None;packets.append(build_npc_stop(n['actor'],n['wire'],n['owned_facing_radians']))
                elif now>=n['step']['end_at']:n['step']=None
        if self.moving is not None:
            q=self.moving
            for actor,path in tuple(q['paths'].items()):
                if path['origin'][3]!=p[3]:q['paths'].pop(actor)
            if not q['paths']:
                r.terrain.cancel_height(q['ticket']);self.moving=None;return packets
            ground=self._ground(q)
            if ground is None:return packets
            self.moving=None
            if ground is False:
                r.terrain.cancel_height(q['ticket']);self.retry=now+1;return packets
            for actor,path in q['paths'].items():
                n=self.nodes[actor];origin,wire=path['origin'],path['wire']
                if actor in self.rush.jobs or actor in self.launch.jobs or actor in self.birth_motion:continue
                if n['hp'][0]<=0 or n['step']is not None or self._movement_controlled(n)or n['physical']!=origin:continue
                if actor in self.guard_casts and self.guard_casts[actor]['skill'].get('stop_while_cast'):continue
                if self._distance(origin,p)<=path['reach']:continue
                points=[ground[k]for k in path['keys']];heights=[origin[2],*(v['physical_z']for v in points)]
                if any(abs(a-b)>80 for a,b in zip(heights,heights[1:])):continue
                physical=[origin,*((v['x'],v['y'],v['physical_z'],origin[3])for v in points)]
                wires=[wire,*((v['x'],v['y'],round(v['wire_z']),origin[3])for v in points)]
                lengths=[math.dist(a[:3],b[:3])for a,b in zip(physical,physical[1:])]
                direction=math.atan2(physical[-1][1]-origin[1],physical[-1][0]-origin[0])
                n.update(step=dict(path=physical,wires=wires,lengths=lengths,begin=now,end_at=now+sum(lengths)/path['speed']),
                    owned_facing_radians=direction,owned_facing_origin='心剑心魔经地形验证的追击方向')
                packets.append(_npc_ground_path(actor,wires,direction,speed=path['speed']))
            return packets
        if now<self.retry:return packets
        paths={};points=[]
        for actor,n in self.nodes.items():
            if actor in self.rush.jobs or actor in self.launch.jobs or actor in self.birth_motion:continue
            if n['hp'][0]<=0 or n['step']is not None or self._movement_controlled(n):continue
            if actor in self.guard_casts and self.guard_casts[actor]['skill'].get('stop_while_cast'):continue
            origin=n['physical'];distance=self._distance(origin,p)
            reach=max(a['maximum_range']for a in content.attacks(n['row']['template_id'])if 'rush'not in a and 'launch'not in a)
            speed=n['row']['battle_speed']
            if distance<=reach or not math.isfinite(distance)or speed<=0:continue
            distance2=math.dist(origin[:2],p[:2])
            if not distance2:continue
            length=min(speed*1.25,max(0,distance2-reach*.8));keys=[]
            for i in range(1,4):
                key=f'heart-move:{self.token}:{actor}:{i}';keys.append(key)
                points.append(dict(key=key,x=round(origin[0]+(p[0]-origin[0])*length/distance2*i/3),
                    y=round(origin[1]+(p[1]-origin[1])*length/distance2*i/3),layer=origin[3]))
            paths[actor]=dict(origin=origin,wire=n['wire'],keys=keys,speed=speed,reach=reach)
        if points:
            ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
            if ticket:self.moving=dict(ticket=ticket,points=points,paths=paths,answer=None,deadline=now+2)
            else:self.retry=now+1
        return packets

    def _guard_cast_poll(self,p):
        r=self.r;packets=[]
        for actor,job in tuple(self.guard_casts.items()):
            n=self.nodes[actor];now=r.clock()
            if n['hp'][0]<=0 or self._controlled(n):
                del self.guard_casts[actor];continue
            if not job['opened']:
                stage=job['stages'][job['index']];flow=(r.flow+1)&65535
                visuals=[build_cast_visual_probe(stage['skill_id'],actor,flow,routine=0x101,
                    caster_direction=job['direction'],target=r.mall.actor)]if not stage.get('no_visual')else[]
                self._event(f'guard-stage:{actor}:{flow}:{stage["skill_id"]}')
                now=r.clock()
                due=(job['started_at']+sum(s['cast_ms']for s in job['stages'][:job['index']+1])/1000
                    if job.get('timed_stages')else now+stage['cast_ms']/1000)
                job.update(skill=stage,flow=flow,opened=True,due=due)
                r.flow=flow;packets.extend(visuals)
            if now<job['due']:continue
            center=job['center'];skill=job['skill']
            contacts=self.contacts(p)
            if skill.get('no_damage'):
                self._event(f'guard-step:{actor}:{job["flow"]}')
            elif 'shape'in skill:
                center=unit_position(n,now)[0]
                inside=(inside_npc_shape(skill['shape'],center,p,job['direction'])
                    and skill['minimum_range']<=self._distance(center,p)<=skill['maximum_range'])
            else:
                if 'radius'in skill:
                    # 原method3构造器未取回；弓手固定施放点为离线圆形规则。
                    inside=(p[3]==center[3] and abs(p[2]-center[2])<=skill['height']
                        and math.dist(p[:2],center[:2])<=skill['radius'])
                else:
                    source=unit_position(n,now)[0]
                    distance=self._distance(source,p)
                    inside=(p[3]==source[3] and abs(p[2]-source[2])<=skill['target_height']
                        and skill['minimum_range']<=distance<=skill['maximum_range'])
            if not skill.get('no_damage'):
                if actor not in contacts or not inside:
                    self._event(f'guard-miss:{actor}:{job["flow"]}')
                    r.emit('heart_sword_guard_missed',actor=actor,skill=skill['skill_id'])
                else:
                    hit=HazardHit(self,self.serial,contacts,tuple(p),0,skill_id=skill['skill_id'],source_actor=actor,
                        ordinary_skill=skill['skill_id'],interval=0.,damage_ratio=skill.get('damage_ratio',1.))
                    before=self.serial;packets.extend(r._attack(p,environment=hit))
                    packets.extend(self._take_pending_packets())
                    if self.serial==before:continue
            job['index']+=1
            if job['index']<len(job['stages']):
                job['opened']=False
            else:
                del self.guard_casts[actor]
            if not self.active():self.guard_casts.clear();break
        return packets

    def maintain(self):
        active=self.active();now=self.r.clock();packets=[*self.bind.poll(),*self.rush.maintain(),*self.launch.maintain(),*self._take_pending_packets()]
        packets.extend(self._birth_motion_poll(active,now))
        if not active:self.guard_casts.clear()
        for actor,n in self.nodes.items():
            markers=n.get('heart_sword_birth_marker_serials')
            if markers is not None and(not active or self.mode!='guards'or n['hp'][0]<=0):
                packets.extend(build_buff_remove(actor,buff,owned)for buff,owned in markers.items())
                del n['heart_sword_birth_marker_serials']
            passive=n.get('heart_sword_birth_passive_serial')
            if passive is not None and(not active or self.mode!='guards'or n['hp'][0]<=0):
                n.pop('heart_sword_birth_passive_serial')
                packets.append(build_buff_remove(actor,2511,passive))
            for owner in('heart_sword_ordinary_bind_serial','heart_sword_birth_bind_serial'):
                serial=n.get(owner)
                if serial is not None and(n.get('heart_sword_bind_serial')!=serial
                    or not active or self.mode!='guards'or n['hp'][0]<=0 or now>=n['heart_sword_bind_until']):
                    packets.extend(self._clear_self_bind(n,owner))
            if not active or n['hp'][0]<=0 or self._controlled(n):self.guard_casts.pop(actor,None)
            if active and n['hp'][0]>0 and(not self._movement_controlled(n)or actor in self.rush.jobs or actor in self.launch.jobs or actor in self.birth_motion):continue
            if n['step']is not None:
                n['physical'],n['wire']=unit_position(n,now);n['step']=None
                packets.append(build_npc_stop(actor,n['wire'],n['owned_facing_radians']))
            if self.moving is not None:self.moving['paths'].pop(actor,None)
        if self.moving is not None and not self.moving['paths']:
            self.r.terrain.cancel_height(self.moving['ticket']);self.moving=None
        return packets

    def poll(self):
        packets=[*self.maintain(),*self._poll()]
        if not self.weather_on or self.weather not in WEATHER_HAZARD_IDS or not self.active():return packets
        now=self.r.clock()
        if now<self.weather_next_damage:return packets
        sample=self.r._sample()
        if sample is None:return packets
        position=sample[0];actors=self.contacts(position)
        maximum=self.r.store.state.powers[0][1]
        hit=HazardHit(self,self.serial,actors,tuple(position),
            max(1,maximum//WEATHER_HAZARD_DAMAGE_DENOMINATOR),skill_id=66613,interval=0.,
            environment_note=WEATHER_HAZARD_NOTE)
        if hit.receipt in self.r.context['casts']:
            hit.committed();self.weather_next_damage=self.r.clock()+WEATHER_HAZARD_INTERVAL
            return packets
        before=self.serial;packets.extend(self.r._attack(position,environment=hit))
        if self.serial!=before:self.weather_next_damage=self.r.clock()+WEATHER_HAZARD_INTERVAL
        return packets

    def _birth_motion_poll(self,active,now):
        from native_dungeon_heart_sword_birth_motion import prepare_smash as prepare_birth_smash
        packets=[]
        for actor,job in tuple(self.birth_motion.items()):
            node=self.nodes[actor]
            if not active or self.mode!='guards' or node['hp'][0]<=0:
                if node['step'] is not None:
                    node['physical'],node['wire']=unit_position(node,now);node['step']=None
                    packets.append(build_npc_stop(actor,node['wire'],node['owned_facing_radians']))
                del self.birth_motion[actor]
                continue
            if job['phase']=='jump' and now>=job['jump_end']:
                node['physical'],node['wire']=unit_position(node,now);node['step']=None
                packets.append(build_npc_stop(actor,node['wire'],job['direction']))
                job['phase']='landed'
            if job['phase']=='landed' and now>=job['smash_at']:
                flow=(self.r.flow+1)&65535
                packets.append(prepare_birth_smash(node,flow,job['direction']))
                self.r.flow=flow;job['phase']='smash'
                job['smash_end']=job['smash_at']+content.birth_motion_resources()['local_policy']['smash_duration_ms']/1000
                if now>=job['smash_end']:
                    del self.birth_motion[actor]
            elif job['phase']=='smash' and now>=job['smash_end']:
                del self.birth_motion[actor]
        return packets

    def _poll(self):
        if not self.active():return []
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None:return []
        p=sample[0]
        if not self.started:
            if r.heart_guide is None or r.heart_guide.ready_stage!=self.boss['row']['boss_id']:return []
            if self._distance(p,self.boss['spawn_physical'])>6500:return []
            self._event('start');self.started=True;self.weather_on=True;now=r.clock();self.due=now+3
            self.weather_next_damage=now+WEATHER_HAZARD_INTERVAL if self.weather in WEATHER_HAZARD_IDS else 0.
            label=next(w['name']for w in content.resources()['weather']if w['id']==self.weather)
            effect='恶劣天气每10秒造成玩家最大气血2%的环境伤害'if self.weather in WEATHER_HAZARD_IDS else'晴天不造成周期天气伤害'
            return [weather_packet(self.weather),*r._notice(f'心剑战境：本场天气为{label}，{effect}；3秒后出现第一波心魔。')]
        if self.mode=='waiting':
            if self.pending:return self._spawn_poll()
            if now<max(self.due,self.retry):return []
            if self.wave_done==2:
                row=self.boss['row'];a=row['original_definition']['attributes'];w=self.boss['wire']
                packets=[build_npc_spawn(NpcSpawn(self.boss['actor'],row['template_id'],*w[:3],layer=w[3],
                    name=row['name'],level=row['level'],instance_id=row['boss_id'],hp=self.boss['hp'],camp=int(a['dwGang']),nature=int(a['dwAttitude']))),
                    build_unit_powers(self.boss['actor'],hp=self.boss['hp'],dingli=self.boss['dingli'])]
                self._event('boss-open');self.mode='boss';self.boss['aggro']=True;self.boss['next_attack']=r.clock()+2
                return [*packets,*r._notice('心魔已清除，本场首领现身：'+self.boss['row']['name']+'。')]
            self._spawn_request();return []
        if self.mode=='boss':return []
        if all(self.nodes[a]['hp'][0]<=0 for a in self.wave_actors):
            self._event(f'wave-clear:{self.wave}')
            if self.moving is not None:r.terrain.cancel_height(self.moving['ticket'])
            self.wave_done+=1;self.mode='waiting';self.due=r.clock()+3;self.moving=None
            self.guard_casts.clear()
            packets=[build_npc_leave(a)for a in self.wave_actors if self.nodes[a]['visible']]
            for a in self.wave_actors:self.nodes[a]['visible']=False
            text='本批心魔已清，3秒后出现更多心魔。'if self.wave_done<2 else'心魔全部清除，3秒后挑战本场首领。'
            return [*packets,*r._notice(text)]
        packets=[*self.rush.poll(p),*self.launch.poll(p),*self._take_pending_packets()]
        if not self.active():return packets
        packets.extend(self._move_poll(p))
        packets.extend(self._guard_cast_poll(p))
        if not self.active():return packets
        now=r.clock()
        contacts=self.contacts(p)
        if contacts and now>=self.next_damage:
            for offset in range(len(contacts)):
                actor=contacts[(self.turn+offset)%len(contacts)];n=self.nodes[actor]
                if actor in self.guard_casts or actor in self.rush.jobs or actor in self.launch.jobs:continue
                origin=unit_position(n,now)[0];distance=self._distance(origin,p)
                direction=math.atan2(p[1]-origin[1],p[0]-origin[0])
                from native_zhenwu_visual_resources import npc_shangshan_skill_out
                air_skill=None
                if (n['row']['template_id']==content.COMMANDER and origin[2]!=p[2]
                    and now>=n['skill_ready'].get(26261,0)):
                    candidate=content.commander_air_chain_attack()
                    if (candidate['minimum_range']<=distance<=candidate['maximum_range']
                        and abs(origin[2]-p[2])<=candidate['target_height']
                        and npc_shangshan_skill_out(n,r._npc_data()['nodes'].get('26261'),now)[0]!='All'):
                        air_skill=candidate
                if air_skill is not None:
                    skill=air_skill
                else:
                    choices=[a for a in content.attacks(n['row']['template_id'])
                        if a['minimum_range']<=distance<=a['maximum_range']and now>=n['skill_ready'].get(a['skill_id'],0)
                        and('target_height'not in a or abs(origin[2]-p[2])<=a['target_height'])
                        and('shape'not in a or inside_npc_shape(a['shape'],origin,p,direction))
                        and(n['row']['template_id']!=content.COMMANDER or a['skill_id']not in(83311,83312)
                            or n['hp'][0]*2<=n['hp'][1])]
                    choices=[a for a in choices if npc_shangshan_skill_out(n,r._npc_data()['nodes'].get(str(a['skill_id'])),now)[0]!='All']
                    if not choices:continue
                    hp_ratio=n['hp'][0]/n['hp'][1]
                    preferred=None
                    if n['row']['template_id']==content.MELEE:
                        preferred=4339 if distance>250 or hp_ratio<=.35 else 4330
                    elif n['row']['template_id']==content.ELDER:
                        preferred=84502 if hp_ratio<=.35 else 84506 if distance>=350 else None
                    elif n['row']['template_id']==content.COMMANDER and hp_ratio<=.5 and distance<=4000:
                        preferred=(83311,83312)[n.get('commander_state_two_index',0)%2]
                    skill=next((a for a in choices if a['skill_id']==preferred),choices[n['skill_index']%len(choices)])
                    if skill['skill_id']==content.ELDER_SKILL:
                        variant=skill['local_strikes'][n.get('elder_strike_index',0)%len(skill['local_strikes'])]
                        skill=dict(skill,stages=variant['stages'],self_bind_ms=variant['self_bind_ms'],
                            local_strike=variant['strike'])
                if 'launch'in skill:
                    if now<self.retry:continue
                    packets.extend(self.launch.begin(n,skill,p,direction));self.turn+=offset+1;break
                if 'rush'in skill:
                    if now<self.retry:continue
                    packets.extend(self.rush.begin(n,skill,p,direction));self.turn+=offset+1;break
                if skill.get('cast_ms')or 'stages'in skill:
                    stages=skill.get('stages',(skill,));stage=stages[0]
                    flow=(r.flow+1)&65535
                    visuals=[build_cast_visual_probe(sid,actor,flow,routine=0x101,caster_direction=direction,target=r.mall.actor)
                        for sid in dict.fromkeys((skill['skill_id'],*(()if stage.get('no_visual')else(stage['damage_skill'],))))]
                    binding=self.bind.prepare(actor,skill['bind_ms'])if 'bind_ms'in skill else None
                    self._event(f'guard-cast:{actor}:{flow}')
                    now=r.clock()
                    if 'local_strike' in skill:
                        n['elder_strike_index']=n.get('elder_strike_index',0)+1
                    packets.extend(self.bind.install(binding))
                    self.guard_casts[actor]=dict(skill=stage,stages=stages,index=0,opened=True,
                        center=tuple(origin if 'shape'in stage else p),
                        direction=direction,due=now+stage['cast_ms']/1000,flow=flow,
                        bind_after_last='local_strike'in skill,
                        self_bind_ms=skill.get('self_bind_ms'),
                        timed_stages='local_strike' in skill,started_at=now)
                    if skill.get('stop_while_cast'):
                        n['physical'],n['wire']=unit_position(n,now);n['step']=None
                        n.update(owned_facing_radians=direction,owned_facing_origin='心剑心魔蓄力锁定方向')
                        packets.append(build_npc_stop(actor,n['wire'],direction))
                    n['skill_ready'][skill['skill_id']]=now+skill['cooldown_ms']/1000
                    n['skill_index']+=1
                    self.turn+=offset+1;r.flow=flow
                    packets.extend(visuals)
                    text=('正在连续出招，移动躲避每段攻击。'if 'stages'in skill else
                        '正在蓄力，远离其周围10米可躲避。'if 'shape'in skill else'正在蓄力，离开当前4米范围可躲避。')
                    packets.extend(r._notice(n['row']['name']+text))
                    break
                hit=HazardHit(self,self.serial,contacts,tuple(p),0,skill_id=skill['skill_id'],source_actor=actor,
                    ordinary_skill=skill['skill_id'],interval=0.,routine=skill.get('routine',0x101))
                before=self.serial;attacks=r._attack(p,environment=hit);packets.extend(attacks)
                packets.extend(self._take_pending_packets())
                if self.serial!=before:
                    now=r.clock()
                    if skill.get('stop_while_cast')and n['step']is not None:
                        n['physical'],n['wire']=unit_position(n,now);n['step']=None
                        n.update(owned_facing_radians=direction,owned_facing_origin='心剑心魔瞬发攻击停止追击')
                        packets.append(build_npc_stop(actor,n['wire'],direction))
                    self.turn+=offset+1;n['skill_index']+=1
                    n['skill_ready'][skill['skill_id']]=now+(skill['cooldown_ms']or 1500)/1000
                    break
        return packets

    def cleanup(self):
        packets=[*self.bind.clear(),*self.rush.cleanup(),*self.launch.cleanup(),*self._birth_motion_cleanup(),
            *(build_buff_remove(n['actor'],buff,owned)for n in self.nodes.values()
                for buff,owned in n.pop('heart_sword_birth_marker_serials',{}).items()),
            *(build_buff_remove(n['actor'],2511,n.pop('heart_sword_birth_passive_serial'))
                for n in self.nodes.values()if 'heart_sword_birth_passive_serial'in n),
            *(p for n in self.nodes.values()for owner in('heart_sword_ordinary_bind_serial','heart_sword_birth_bind_serial')
                for p in self._clear_self_bind(n,owner)),
            *([weather_packet(1)]if self.weather_on else [])]
        for query in(self.pending,self.moving):
            if query is not None:self.r.terrain.cancel_height(query['ticket'])
        self.weather_on=False;self.weather_next_damage=0.;self.pending=None;self.moving=None;self.guard_casts.clear()
        return packets

    def _birth_motion_cleanup(self):
        packets=[];now=self.r.clock()
        for actor in tuple(self.birth_motion):
            node=self.nodes[actor]
            if node['step'] is not None:
                node['physical'],node['wire']=unit_position(node,now);node['step']=None
                packets.append(build_npc_stop(actor,node['wire'],node['owned_facing_radians']))
            del self.birth_motion[actor]
        return packets
