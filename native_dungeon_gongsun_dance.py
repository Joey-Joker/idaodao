"""Gongsun Ling's local line interception cycle."""
import hashlib
import math

from native_dungeon_barrier_geometry import arenas, region
from native_dungeon_cast_visuals import CastVisuals
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe


def design():
    from native_dungeon_gongsunling import resources
    return resources()['dance']


def endpoints(anchor, count, length):
    return [(round(anchor[0]+length*math.cos(math.tau*i/count)),
             round(anchor[1]+length*math.sin(math.tau*i/count))) for i in range(count)]


def take_ground(runtime, request, places):
    answer = runtime.terrain.take(request)
    if answer is None:
        return None
    if answer.get('timeout'):
        return []
    points = {p['key']:p for p in answer['points']}
    if answer['scene'] != runtime.scene or set(points) != {p['key'] for p in places}:
        raise ValueError('公孙灵舞魂地形回包不符')
    if not all(p['ok'] for p in points.values()):
        return []
    ground = []
    for place in places:
        p = points[place['key']]
        if (any(p[k]!=place[k] for k in ('x','y','layer')) or not math.isfinite(p['physical_z'])
                or not 0<=round(p['wire_z'])<2**24):
            raise ValueError('公孙灵舞魂落点不符')
        ground.append([p['x'],p['y'],p['physical_z'],round(p['wire_z'])])
    return ground


def validate_saved(data, state, map_id):
    if data is None:
        return
    if (type(data) is not dict or state['phase'] != 'pending'
            or data.get('phase') not in ('lines','failed','weak','output')
            or type(data.get('due_ms')) is not int or data['due_ms'] < state['end_ms']):
        raise ValueError('公孙灵挡线阶段或时限不符')
    if data['phase'] != 'lines':
        if set(data) != {'phase','due_ms'}:
            raise ValueError('公孙灵挡线结算残留旧站位')
        return
    if set(data) != {'phase','due_ms','anchor','points','covered','generation'}:
        raise ValueError('公孙灵挡线正在进行的字段不符')
    count = len(design()['souls'][str(map_id)])
    coverage = data['covered']
    if (type(coverage) is not list or len(coverage) >= count or any(type(v) is not bool for v in coverage)
            or type(data['generation']) is not int or not 0 <= data['generation'] < state['serial']):
        raise ValueError('公孙灵挡线进度或代际不符')
    anchor, points = data['anchor'], data['points']
    if (type(anchor) is not list or len(anchor) != 4 or type(anchor[3]) is not int or not 0 <= anchor[3] < 128
            or any(type(x) not in (int,float) or not math.isfinite(x) for x in anchor[:3])
            or type(points) is not list or len(points) != count):
        raise ValueError('公孙灵挡线落点不符')
    for point, xy in zip(points, endpoints(anchor,count,design()['length_cm']), strict=True):
        if (type(point) is not list or len(point) != 4 or tuple(point[:2]) != xy
                or type(point[2]) not in (int,float) or not math.isfinite(point[2])
                or type(point[3]) is not int or not 0 <= point[3] < 2**24):
            raise ValueError('公孙灵挡线地形不符')


class Dance:
    def __init__(self, mechanic):
        self.m = mechanic
        self.r = mechanic.r
        self.rules = design()
        self.templates = self.rules['souls'][str(self.r.context['map_id'])]
        self.ground = None
        self.actors = ()
        self.casts = CastVisuals()

    @property
    def saved(self):
        return self.m.saved.get('dance')

    @property
    def phase(self):
        data = self.saved
        return None if data is None else data['phase']

    def weak(self, at):
        data = self.saved
        return data is not None and data['phase']=='weak' and at < data['due_ms']

    def cancel_ground(self):
        if self.ground is not None:
            self.r.terrain.cancel_height(self.ground[0])
            self.ground = None

    def retire(self, routine):
        packets = []
        for key in tuple(self.casts.opened):
            packets.extend(self.casts.end(key, routine))
        packets.extend(build_npc_leave(actor) for actor in self.actors)
        self.actors = ()
        return packets

    def actor(self, generation, index):
        key = f'{self.r.instance}:{self.m.token}:{self.m.saved["round"]}:{generation}:dance:{index}'
        return (2 << 48) | int.from_bytes(hashlib.sha256(key.encode()).digest()[:6], 'big')

    def publish(self):
        data = self.saved
        if self.phase != 'lines':
            had_souls = bool(self.actors)
            packets = self.retire(0x400 if self.phase in ('weak','failed') else 0x200)
            if had_souls and self.phase == 'weak':
                packets.extend(self.r._notice('五道剑气全部挡下，公孙灵虚弱5秒。'))
            elif had_souls and self.phase == 'failed':
                packets.extend(self.r._notice('有剑气未挡住，公孙灵将发动全场攻击。'))
            return packets
        packets = []
        anchor = data['anchor']
        if not self.actors:
            self.r._cancel_walk_query()
            packets.extend(self.r._interrupt_boss_stage(self.m.boss,self.r.clock()))
            self.actors = tuple(self.actor(data['generation'],i) for i in range(len(self.templates)))
            for actor, template, (x,y,_,wire_z) in zip(self.actors,self.templates,data['points'],strict=True):
                angle = math.atan2(anchor[1]-y,anchor[0]-x)
                packets.append(build_npc_spawn(NpcSpawn(actor,template,x,y,wire_z,layer=anchor[3],
                    name='浑脱舞魂',direction=angle,level=145,hp=(500,500),camp=9,nature=2)))
            self.r.flow = (self.r.flow+1)&65535
            packets.append(build_cast_visual_probe(self.rules['cast_skill'],self.m.boss['actor'],self.r.flow,routine=0x101))
        index = len(data['covered'])
        if index not in self.casts.opened:
            for key in tuple(self.casts.opened):
                packets.extend(self.casts.end(key,0x400))
            x,y,*_ = data['points'][index]
            angle = math.atan2(anchor[1]-y,anchor[0]-x)
            packets.append(self.casts.begin(self.r,index,self.rules['line_skill'],self.actors[index],
                routine=0x21,direction=angle))
            target_x,target_y = (round((a+b)/200) for a,b in zip(anchor[:2],(x,y),strict=True))
            packets.extend(self.r._notice(f'挡住第{index+1}道剑气，站在舞魂与标记之间（{target_x}，{target_y}）。'))
        return packets

    def poll_ground(self, point, at):
        if self.ground is None:
            from native_dungeon_barrier import WALLS
            mid = self.r.context['map_id']
            arena = arenas()[str(mid)][str(WALLS[mid][1][self.m.boss['row']['boss_id']])]
            center = self.m.boss['spawn_physical']
            if region(arena,point) is None or point[3]!=center[3] or abs(point[2]-center[2])>300:
                return []
            anchor = point if math.dist(point[:2],center[:2])<=self.rules['anchor_limit_cm'] else center
            places = [dict(key=f'gsl:dance:{i}',x=x,y=y,layer=anchor[3])
                for i,(x,y) in enumerate(endpoints(anchor,len(self.templates),self.rules['length_cm']))]
            request = self.r.terrain.request(self.r.scene,self.r.mall.actor,mid,places,round(self.m.boss['wire'][2]))
            self.ground = (request,anchor,places)
            return []
        request,anchor,places = self.ground
        ground = take_ground(self.r,request,places)
        if ground is None:
            return []
        self.ground = None
        if not ground:
            return []
        return self.m.marker('dance_open',lambda s:s.update(river=None,dance=dict(
            phase='lines', due_ms=at+self.rules['line_ms'], anchor=list(anchor), points=ground,
            covered=[], generation=s['serial'])))

    def covered(self, point, data):
        x,y,z,layer = data['anchor']
        if point[3] != layer:
            return False
        ex,ey,ez,_ = data['points'][len(data['covered'])]
        dx,dy = ex-x,ey-y
        length = math.hypot(dx,dy)
        px,py = point[0]-x,point[1]-y
        along = (px*dx+py*dy)/length
        edge = self.rules['edge_cm']
        return (edge <= along <= length-edge
                and abs(px*dy-py*dx)/length <= self.rules['half_width_cm']
                and abs(point[2]-(z+(ez-z)*along/length)) <= self.rules['height_cm'])

    def settle_line(self, data, blocked, at):
        covered = data['covered'] + [blocked]
        if len(covered) < len(self.templates):
            return dict(data,covered=covered,due_ms=at+self.rules['line_ms'])
        if all(covered):
            return dict(phase='weak',due_ms=at+self.rules['weak_ms'])
        return dict(phase='failed',due_ms=at)

    def validate_hit(self, hit):
        data = self.saved
        phase = 'lines' if hit.kind=='dance_block' else 'failed'
        if (data is None or data['phase']!=phase or data['due_ms']!=hit.schedule_ms
                or round(hit.at*1000)<data['due_ms']
                or phase=='lines' and not self.covered(hit.position,data)):
            raise ValueError('公孙灵挡线来袭阶段或站位已变化')

    def issue(self, kind, point, data):
        from native_dungeon_gongsunling import GslHit
        from native_juezhi_event_read import capture
        skill = self.rules['line_skill'] if kind=='dance_block' else self.rules['failure_skill']
        hp = self.r.store.state.powers[0][1]
        damage = max(1,hp*self.rules['block_damage_percent']//100) if kind=='dance_block' else 0
        hit = GslHit(self.m,self.m.saved['serial'],(self.m.boss['actor'],),tuple(point),damage,
            skill_id=skill,source_actor=self.m.boss['actor'],ordinary_skill=skill if kind=='dance_failure' else 0,
            at=self.r.clock(),token=self.m.token,round=self.m.saved['round'],schedule_ms=data['due_ms'],kind=kind)
        capture(self.m,hit)
        self.m.issued = hit
        return self.r._attack(hit.position,environment=hit)

    def poll(self, point, at):
        data = self.saved
        if self.phase == 'lines':
            if at < data['due_ms']:
                return self.publish()
            if point is not None and self.covered(point,data):
                return self.issue('dance_block',point,data)
            result = self.settle_line(data,False,at)
            return self.m.marker('dance_miss',lambda s:s.update(dance=result))
        if self.phase == 'failed':
            if point is not None and point[3]==self.m.boss['spawn_physical'][3]:
                return self.issue('dance_failure',point,data)
            return []
        if self.phase == 'weak':
            if at >= data['due_ms']:
                duration = self.m.output_ms()
                result = dict(phase='output',due_ms=data['due_ms']+duration)
                return self.m.marker('dance_output',lambda s:s.update(dance=result),
                    lambda:self.r._notice(f'公孙灵恢复，进入{duration//1000}秒输出时间。'))
            return []
        due = self.m.saved['end_ms']+self.rules['first_delay_ms'] if data is None else data['due_ms']
        if point is not None and at>=due:
            return self.poll_ground(point,at)
        return []
