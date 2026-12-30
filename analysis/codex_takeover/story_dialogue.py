"""剧情位面的原对白回调。每句从实际发出时开始计时。"""
import copy
from bisect import bisect_left
from native_system_chat import build_system_chat

from intro_protocol import build_generic_event
from static.dungeons.designer_event_protocol import actor_membership, full_data, notify_section


class SceneWalk:
    def __init__(self,dungeon,slot,route,speed):
        self.d=dungeon
        self.slot=str(slot)
        self.route=route
        self.speed=speed
        self.waypoint=1
        self.arrival=0

    @property
    def arrived(self):
        return self.waypoint==len(self.route) and self.d.clock()>=self.arrival

    def poll(self):
        import math
        from native_dungeon_packets import build_npc_move,build_npc_walk_speed
        slot,route,speed=self.slot,self.route,self.speed
        world=self.d.c.npcs
        guide=world.points[slot]
        if guide['actor'] not in world.visible or self.d.clock()<self.arrival:return []
        if self.waypoint==len(route):return []
        height=world.height_details.get(slot)
        if not height:return []
        old=route[self.waypoint-1]
        new=route[self.waypoint]
        zfactor=height['z_factor']
        p=(*old[:2],round(old[2]/zfactor),guide['layer'])
        dest=(*new[:2],round(new[2]/zfactor),guide['layer'])
        self.arrival=self.d.clock()+math.dist(old,new)/speed
        self.waypoint+=1
        guide['x'],guide['y']=new[:2]
        world.heights[slot]=dest[2]
        height.update(wire_z=dest[2],physical_z=new[2])
        return [build_npc_walk_speed(guide['actor'],speed),build_npc_move(guide['actor'],p,dest,
                    math.atan2(new[1]-old[1],new[0]-old[0]),speed=speed)]


def approach(event,routes):
    import math
    d=event.d
    from native_dungeon_packets import build_npc_move,build_npc_walk_speed
    b=d.boss
    if not b or b['hp'][0]<=0 or b['aggro'] or b['step']:return []
    route=routes.get(str(b['row']['boss_id']))
    if not route:return []
    part=b.get('escort_point',0)
    if part==len(route):return []
    x,y,z,speed=route[part]
    b['escort_point']=part+1
    start=b['physical']
    end=(x,y,z,start[3])
    wire=(x,y,round(z/event.z_factor),start[3])
    if wire==b['wire']:return []
    speed=speed or int(b['row']['original_definition']['attributes']['nPatrolSpeed'])
    direction=math.atan2(y-start[1],x-start[0])
    now=d.clock()
    b['step']=dict(start=start,end=end,wire_end=wire,begin=now,end_at=now+math.dist(start[:3],end[:3])/speed)
    b['leash_center']=end
    b['walk_speed']=speed
    return [build_npc_walk_speed(b['actor'],speed),build_npc_move(b['actor'],b['wire'],wire,direction,speed=speed)]


class ScenePath:
    def __init__(self,event,slot):
        self.event=event
        self.slot=slot
        self.leg=1
        self.walk=None
        self.ready_at=None
        self.jump_at=None
        self.finished=False

    def poll(self,route,*,advance=True,wait_at_end=True):
        import math
        from npc_protocol import build_npc_leave
        d=self.event.d
        now=d.clock()
        world=d.c.npcs
        guide=world.points[self.slot]
        old=route[self.leg-1]
        if self.ready_at is None:
            self.ready_at=now+(old[5] if self.leg<len(route) or wait_at_end else 0)
        if now<self.ready_at:return []
        if self.leg==len(route):
            if advance:self.event.advance()
            self.leg=1
            self.ready_at=None
            self.finished=True
            return []
        if guide['actor'] not in world.visible:return []
        new=route[self.leg]
        packets=[]
        if new[6]:
            if self.jump_at is None:self.jump_at=now+math.dist(old[:3],new[:3])/new[4]
            if now<self.jump_at:return []
            height=world.height_details[self.slot]
            guide.update(x=new[0],y=new[1],layer=new[3])
            world.heights[self.slot]=round(new[2]/height['z_factor'])
            height.update(physical_z=new[2],wire_z=world.heights[self.slot])
            world.visible.remove(guide['actor'])
            packets.append(build_npc_leave(guide['actor']))
            self.jump_at=None
        else:
            if self.walk is None:self.walk=SceneWalk(d,self.slot,(old[:3],new[:3]),new[4])
            packets+=self.walk.poll()
            if not self.walk.arrived:return packets
            self.walk=None
        self.leg+=1
        self.ready_at=None
        return packets


class SceneTracks:
    """同时播放多人的定时路线。超出视野的人在再次进入视野时从当时的位置出现。"""
    def __init__(self,dungeon,routes):
        import math
        self.world=dungeon.c.npcs
        self.routes=routes
        self.times={}
        self.legs={}
        for k,route in routes.items():
            times=[0.]
            for a,b in zip(route,route[1:]):
                times.append(times[-1]+a[5]+math.dist(a[:3],b[:3])/b[4])
            self.times[k]=times

    def poll(self,elapsed):
        import math
        from bisect import bisect_right
        from native_dungeon_packets import build_npc_move,build_npc_walk_speed
        from npc_protocol import build_npc_leave
        world=self.world
        packets=[]
        for k,route in self.routes.items():
            times=self.times[k]
            leg=bisect_right(times,elapsed)-1
            a=route[leg]
            b=route[min(leg+1,len(route)-1)]
            after=elapsed-times[leg]-a[5]
            jump=b[6] or a[3]!=b[3]
            fraction=0 if jump else min(1,max(0,after*b[4]/max(1,math.dist(a[:3],b[:3]))))
            xyz=tuple(round(u+(v-u)*fraction) for u,v in zip(a[:3],b[:3]))
            p=world.points[k]
            p.update(x=xyz[0],y=xyz[1],layer=a[3])
            fixed_height = p.get('fixed_height')
            if fixed_height:
                p['position'] = dict(zip(('x','y','z'),xyz))
            actor=p['actor']
            visible = actor in world.visible
            if visible or (fixed_height and k in world.height_details):
                height=world.height_details[k]
                factor=height['z_factor']
                height.update(wire_z=round(xyz[2]/factor),physical_z=xyz[2])
                world.heights[k]=height['wire_z']
            if not visible:
                self.legs.pop(k,None)
                continue
            last=self.legs.get(k)
            if last and last[0]<leg and any(route[i][6] or route[i-1][3]!=route[i][3] for i in range(last[0]+1,leg+1)):
                self.legs.pop(k)
                world.visible.remove(actor)
                packets.append(build_npc_leave(actor))
                continue
            if after<0:
                self.legs[k]=(leg,False)
                continue
            if last==(leg,True):continue
            self.legs[k]=(leg,True)
            if jump or leg==len(route)-1:continue
            start=(*xyz[:2],height['wire_z'],a[3])
            dest=(*b[:2],round(b[2]/factor),b[3])
            if start!=dest:
                packets.extend((build_npc_walk_speed(actor,b[4]),build_npc_move(actor,start,dest,
                    math.atan2(b[1]-a[1],b[0]-a[0]),speed=b[4])))
        return packets


class SceneWave:
    """同场战斗单位使用地形采样、原阵营与同一个伤害事务。"""

    def __init__(self,dungeon,direction):
        self.d = dungeon
        self.direction = direction
        self.ground_query = None

    def spawn(self, rows, wire_z):
        from native_dungeon_runtime import actor_id
        from native_dungeon_packets import build_unit_powers
        from npc_protocol import NpcSpawn, build_npc_spawn

        d = self.d
        if self.ground_query is None:
            points = [dict(key=str(row['boss_id']),**row['position']) for row in rows]
            ticket = d.terrain.request(d.scene,d.mall.actor,d.context['map_id'],points,wire_z)
            if ticket:
                self.ground_query = ticket,d.clock()+2
            return []
        ticket,deadline = self.ground_query
        answer = d.terrain.take(ticket)
        if answer is None and d.clock() < deadline:
            return []
        self.ground_query = None
        if answer is None or answer.get('scene') != d.scene:
            return []
        ground = {a['key']: a for a in answer['points'] if a['ok']}
        if any(str(row['boss_id']) not in ground for row in rows):
            return []
        proposed = copy.deepcopy(d.store.state)
        units = {}
        packets = []
        for row in rows:
            slot = row['boss_id']
            pos = row['position']
            height = ground[str(slot)]
            attrs = row['original_definition']['attributes']
            actor = actor_id(d.instance,slot)
            hp = tuple(proposed.travel['instance']['hp'].setdefault(str(actor),[row['max_hp']]*2))
            dingli = (max(0,int(attrs.get('nMAX_DINGLI',0))),)*2
            wire = pos['x'],pos['y'],height['wire_z'],pos['layer']
            physical = wire[0],wire[1],height['physical_z'],wire[3]
            spawn = NpcSpawn(actor,row['template_id'],*wire[:3],layer=wire[3],name=row['name'],
                             level=row['level'],instance_id=slot,hp=hp,camp=int(attrs['dwGang']),
                             nature=int(attrs['dwAttitude']),direction=row.get('heading',self.direction))
            units[actor] = dict(actor=actor,row=row,hp=hp,dingli=dingli,physical=physical,wire=wire,
                                step=None,aggro=False,visible=True,target_is_boss=False,
                                owned_facing_radians=spawn.direction,owned_facing_verified=True,
                                owned_facing_origin='剧情波次原布点方向')
            packets.extend((build_npc_spawn(spawn),build_unit_powers(actor,hp=hp,dingli=dingli)))
        d._commit(proposed)
        d.dungeon_units = units
        return packets

class SceneDialogue:
    def __init__(self, dungeon, scene):
        self.d = dungeon
        self.spec = scene
        self.lines = []
        self.next_line = 0

    @property
    def step(self):
        return self.d.store.state.story_opening['bits']

    def _sync_panel(self, *, step=None):
        step = self.step if step is None else step
        previous = self.panel_step
        if previous == step:
            return []
        counts = [0] * 32
        for target, slot in enumerate(self.panel_slots, 1):
            counts[slot - 1] = int(step >= target)
        last_section = len(self.panel_slots)
        section = min(step + 1, last_section)
        previous_section = None if previous is None else min(previous + 1, last_section)
        packets = self._panel_packets(section, previous_section, counts)
        self.panel_step = step
        return packets

    def _panel_packets(self, section, previous_section, counts):
        d = self.d
        instances = d.c.instances
        joined = instances.designer_instance == d.instance
        event = self.spec.event
        opened = d.context['created']
        packets = []
        if not joined or previous_section is not None or any(counts):
            packets.append(full_data(event, opened, event_ints=counts))
        if not joined:
            packets.append(actor_membership(d.mall.actor, event))
            instances.designer_instance, instances.designer_logic = d.instance, event
        if previous_section != section:
            packets.append(notify_section(section, opened))
        return packets

    def cue(self, number, actor=0):
        return build_generic_event(0,self.spec.event,number,(actor,0,0,0))

    def advance(self):
        state = copy.deepcopy(self.d.store.state)
        state.story_opening['bits'] += 1
        if state.story_opening['bits'] == self.spec.done:
            state.travel['instance']['phase'] = 'complete'
        self.d.store._commit(state)
        self.d.c.npcs.talking = None

    def dialogue(self, lines):
        self.lines = list(lines)
        self.next_line = 0
        return self.play_due()

    def play_due(self):
        if self.d.clock() < self.next_line:
            return []
        if not self.lines:
            return None
        duration,packets = self.lines.pop(0)
        self.next_line = self.d.clock()+duration
        return packets


class WaveDialogue(SceneDialogue):
    """在同一个剧情进度中保存演出检查点与各批敌人的死亡。"""

    def __init__(self, dungeon, spec, starts, *, stage=None):
        super().__init__(dungeon, spec)
        from math import radians
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        self.stage = SHARED_STAGES[str(spec.quest)] if stage is None else stage
        self.waves = {}
        for start, formation in zip(starts, self.stage['battle_waves'], strict=True):
            rows = battle_rows([source[:5] for source in formation])
            for row, source in zip(rows, formation, strict=True):
                row['heading'] = radians(source[5])
            self.waves[start] = rows
        self.wave = SceneWave(dungeon, 0)
        self.panel = None
        self.moves = {}
        self.walks = {}
        self.line_index = 0

    def active_wave(self, step):
        return next((start for start, rows in self.waves.items()
                     if start <= step < start + (1 << len(rows)) - 1), None)

    def defeat_mask(self, phase):
        return min(max(0, self.step-phase), (1 << len(self.waves[phase]))-1)

    def defeated(self, row, slot):
        step = row['bits']
        phase = self.active_wave(step)
        if row['quest'] == self.spec.quest and phase is not None:
            for i, enemy in enumerate(self.waves[phase]):
                mark = 1 << i
                if enemy['boss_id'] == slot and not (step-phase)&mark:
                    row['bits'] += mark
                    return
        raise ValueError('当前剧情波次中没有可登记的对应击败目标')

    def sync_wave_panel(self, section, counts):
        phase = self.active_wave(self.step)
        current = section, counts, phase
        if current == self.panel:
            return []
        previous, self.panel = self.panel, current
        packets = self._panel_packets(section, previous[0] if previous else None, counts)
        if phase != (previous[2] if previous else None):
            packets.append(self.d._camp(self.waves[phase] if phase is not None else ()))
        return packets

    def combat_packets(self, phase):
        from npc_protocol import build_npc_leave

        d = self.d
        packets = []
        for actor, node in tuple(d.dungeon_units.items()):
            if node['hp'][0] <= 0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        if phase is not None and not d.dungeon_units:
            sample = d._sample()
            if sample and sample[0][3] == self.waves[phase][0]['position']['layer']:
                remaining = [enemy for i, enemy in enumerate(self.waves[phase]) if not (self.step-phase)&(1 << i)]
                packets.extend(self.wave.spawn(remaining, sample[1][2]))
        return packets

    def counterattack(self,skill):
        from math import atan2,dist
        from native_dungeon_packets import build_npc_attack
        from native_dungeon_units import position

        d = self.d
        if not d.dungeon_units:
            return []
        entry=d.c.active[0].entry_skills
        scope=(d.mall.actor,d.context['map_id'],d.c.npcs.scene,d.context['id'])
        from native_conglong_targetability import active_entry
        if entry is not None and active_entry(entry,scope,d.clock()):return []
        node, = d.dungeon_units.values()
        if not node['aggro']:
            return []
        sample = d._sample()
        if sample is None:
            return []
        now = d.clock()
        player = sample[0]
        enemy,_ = position(node,now)
        attrs = node['row']['original_definition']['attributes']
        if player[3]!=enemy[3] or dist(player[:3],enemy[:3])>int(attrs['nAlertRange']):
            return []
        ready = node.get('story_counter_at')
        if ready is None:
            node['story_counter_at'] = now+2.5
            return []
        if now<ready or d.c.active[0].entry_skills.controlled(node['actor'],include_npc_suppression=False):
            return []
        hp,maximum = d.store.state.powers[0]
        after = max(0,hp-int(attrs['nWAIGONG_ATK_MIN']))
        flow = (d.flow+1)&65535
        direction = atan2(player[1]-enemy[1],player[0]-enemy[0])
        packets = list(build_npc_attack(skill,node['actor'],flow,routine=0x101,direction=direction,
                                       target=d.mall.actor,damage=hp-after,current_hp=after,maximum_hp=maximum))
        proposed = copy.deepcopy(d.store.state)
        proposed.powers[0] = after,maximum
        d._commit(proposed)
        d.flow = flow
        node['story_counter_at'] = now+2.5
        if not after:
            node['aggro'] = False
            del node['story_counter_at']
            packets.extend(d._player_defeated(now=now))
        return packets

    def advance(self):
        super().advance()
        self.next_line = 0

    def begin_lines(self, sequence, moves):
        world = self.d.c.npcs
        slots = {str(slot) for _, _, slot in sequence if slot}
        slots.update(str(slot) for bindings in moves.values() for slot in bindings)
        actors = {slot: world.points[slot]['actor'] for slot in slots}
        if not set(actors.values()) <= world.visible:
            return []
        self.moves = moves
        self.line_index = 0
        lines = []
        for delay, code, slot in sequence:
            bindings = moves.get(code)
            if bindings:
                tracks = SceneTracks(self.d, {str(s): self.stage['tracks'][str(p)] for s, p in bindings.items()})
                delay = max(delay, max(times[-1] for times in tracks.times.values()))
            lines.append((delay, [self.cue(code, actors[str(slot)] if slot else 0)] if code else []))
        self.sequence = sequence
        return self.dialogue(lines)

    def play_due(self):
        if self.lines and self.d.clock() >= self.next_line:
            _, code, _ = self.sequence[self.line_index]
            for slot, path in self.moves.get(code, {}).items():
                track = SceneTracks(self.d, {str(slot): self.stage['tracks'][str(path)]})
                self.walks[slot] = track, self.d.clock()
            self.line_index += 1
        packets = super().play_due()
        if packets is None:
            # 对白已等足所有路线的时长，终点结算不再相减时钟而丢失跳层末点。
            movement = [packet for track, _ in self.walks.values()
                        for packet in track.poll(max(times[-1] for times in track.times.values()))]
            self.walks.clear()
            if movement:
                return movement
            return None
        for track, started in self.walks.values():
            packets.extend(track.poll(self.d.clock()-started))
        return packets


class SchoolBattle(SceneDialogue):
    batch_spans = ()

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS,SCHOOL_OF
        self.stage=SCHOOLS[SCHOOL_OF[spec.quest]]['stages'][str(spec.quest)]
        dungeon.rows=battle_rows(self.stage['combat_points'])
        dungeon.index=bisect_left(self.combat_steps,self.step)
        self.shown=None
        self.batch_counts=None
        if self.batch_spans:
            from story_school_step_wave import SchoolStepWave
            for begin,start,stop in self.batch_spans:
                if tuple(self.combat_steps[start:stop])!=tuple(range(begin,begin+stop-start)):
                    raise ValueError('职业batch_spans必须对应原连续combat_steps')
            self.wave=SchoolStepWave(dungeon,self.batch_spans,{},combat_steps=self.combat_steps)

    def defeated_count(self,start_row,stop_row,template_id=None):
        return sum(template_id is None or row['template_id']==template_id
                   for row in self.wave.completed_rows(start_row,stop_row))

    def batch_panel(self):
        if self.d.context['map_id']!=10503:
            return []
        counts=[0]*32
        counts[0]=self.defeated_count(0,6)
        counts[1]=self.defeated_count(6,13)
        counts[9]=self.defeated_count(13,19,20103015)
        counts[10]=self.defeated_count(13,19,20103031)
        if counts==self.batch_counts:
            return []
        self.batch_counts=counts
        return [full_data(self.spec.event,self.d.context['created'],event_ints=counts)]

    def poll(self,combat):
        if not self.batch_spans:
            return self._poll(combat)
        if self.d.store.state.travel['pending']:
            return []
        packets=self.wave.cleanup()
        packets.extend(self._poll(combat))
        if not self.d.store.state.travel['pending']:
            packets.extend(self.batch_panel())
        return packets

    def _poll(self,combat):
        d=self.d
        step=self.step
        if d.store.state.travel['pending']:return []
        if step==self.spec.done:return d.c.instances._leave(f'school:{self.spec.event}:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:return combat()
        if step in self.combat_steps:
            packets=combat()
            if step!=self.shown and step==self.step:
                self.shown=step
                index=d.index if self.batch_spans else self.combat_steps.index(step)
                p=d.rows[index]['position']
                hint=f"【{self.stage['name']}】前往（{round(p['x']/100)}，{round(p['y']/100)}）迎敌。"
                packets.append(build_system_chat(hint,server_time=int(d.store.wall_clock())))
            return packets
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            self.next_line=0
            return []
        if step in self.speeches:
            return self.dialogue([(delay,[self.cue(cue)]) for delay,cue in self.speeches[step]])
        return self.scene(step)
