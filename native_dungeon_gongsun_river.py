"""Local West River dance: route marks, guided flight and committed results."""
import hashlib
import math

from native_dungeon_barrier_geometry import arenas, region
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_gongsun_dance import take_ground
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe


def design():
    from native_dungeon_gongsunling import resources
    return resources()['river']


def layout(origin, point, offsets):
    angle = math.atan2(point[1]-origin[1],point[0]-origin[0])
    turn = round(angle/(math.pi/2)) % 4
    c,s = ((1,0),(0,1),(-1,0),(0,-1))[turn]
    return [(round(origin[0]+x*c-y*s),round(origin[1]+x*s+y*c)) for x,y in offsets]


def validate_saved(data, state):
    if data is None:
        return
    if (type(data) is not dict or state['phase']!='pending'
            or data.get('phase') not in ('mark','aim','flight','weak','failed','output')
            or type(data.get('due_ms')) is not int or data['due_ms']<state['end_ms']):
        raise ValueError('公孙灵西河之舞阶段或时限不符')
    phase = data['phase']
    expected = {'phase','due_ms'}
    if phase in ('mark','aim','flight'):
        expected |= {'origin','points','generation'}
    if phase in ('aim','flight'):
        expected.add('route')
    if phase=='flight':
        expected.add('landed')
    if set(data)!=expected:
        raise ValueError('公孙灵西河之舞阶段字段不符')
    if phase in ('weak','failed','output'):
        return
    origin,points = data['origin'],data['points']
    config = design()
    count = len(config['offsets'])
    if (type(data['generation']) is not int or not 0<=data['generation']<state['serial']
            or type(origin) is not list or len(origin)!=4 or type(origin[3]) is not int or not 0<=origin[3]<128
            or any(type(v) not in (int,float) or not math.isfinite(v) for v in origin[:3])
            or type(points) is not list or len(points)!=count):
        raise ValueError('公孙灵西河之舞落点或代际不符')
    for point in points:
        if (type(point) is not list or len(point)!=4 or type(point[0]) is not int or type(point[1]) is not int
                or type(point[2]) not in (int,float) or not math.isfinite(point[2])
                or type(point[3]) is not int or not 0<=point[3]<2**24):
            raise ValueError('公孙灵西河舞魂地形不符')
    xy = [tuple(p[:2]) for p in points]
    x,y,*_ = origin
    if not any(xy==layout(origin,probe,config['offsets'])
            for probe in ((x+1,y),(x,y+1),(x-1,y),(x,y-1))):
        raise ValueError('公孙灵西河舞魂排列不符')
    if phase=='mark':
        return
    route = data['route']
    if type(route) is not list or len(route)>count:
        raise ValueError('公孙灵西河连线数量不符')
    seen = set()
    for mark in route:
        if (type(mark) is not list or len(mark)!=4 or type(mark[0]) is not int
                or not 0<=mark[0]<count or mark[0] in seen
                or any(type(v) not in (int,float) or not math.isfinite(v) for v in mark[1:])):
            raise ValueError('公孙灵西河连线位置或编号不符')
        point = points[mark[0]]
        if (math.dist(mark[1:3],point[:2])>config['guide_radius_cm']
                or abs(mark[3]-point[2])>config['height_cm']):
            raise ValueError('公孙灵西河连线超出舞魂范围')
        seen.add(mark[0])
    if phase=='flight' and (type(data['landed']) is not int or not 0<=data['landed']<len(route)):
        raise ValueError('公孙灵火鸟飞行进度不符')


class River:
    def __init__(self, mechanic):
        self.m = mechanic
        self.r = mechanic.r
        self.rules = design()
        mid = str(self.r.context['map_id'])
        self.soul = self.rules['souls'][mid]
        self.cast_skill = self.rules['cast_skill'][mid]
        self.ground = None
        self.casts = CastVisuals()
        self.actors = ()
        self.flown_index = None

    @property
    def saved(self):
        return self.m.saved.get('river')

    @property
    def phase(self):
        data = self.saved
        return None if data is None else data['phase']

    def weak(self, at):
        data = self.saved
        return data is not None and data['phase']=='weak' and at<data['due_ms']

    def cancel_ground(self):
        if self.ground is not None:
            self.r.terrain.cancel_height(self.ground[0])
            self.ground = None

    def retire(self, routine):
        packets = self.casts.end('mark',routine)
        packets.extend(build_npc_leave(actor) for actor in self.actors)
        self.actors = ()
        self.flown_index = None
        return packets

    def actor(self, generation, index):
        key = f'{self.r.instance}:{self.m.token}:{self.m.saved["round"]}:{generation}:river:{index}'
        return (2 << 48) | int.from_bytes(hashlib.sha256(key.encode()).digest()[:6],'big')

    def publish(self):
        data = self.saved
        phase = self.phase
        if phase not in ('mark','aim','flight'):
            had_souls = bool(self.actors)
            packets = self.retire(0x400 if phase in ('weak','failed') else 0x200)
            if had_souls and phase=='weak':
                packets.extend(self.r._notice('火鸟已飞过五个西河舞魂，公孙灵虚弱5秒。'))
            elif had_souls and phase=='failed':
                packets.extend(self.r._notice('火鸟未飞过全部舞魂，公孙灵将发动全场攻击。'))
            return packets
        if phase=='mark':
            if 'mark' in self.casts.opened:
                return []
            self.r._cancel_walk_query()
            packets = self.r._interrupt_boss_stage(self.m.boss,self.r.clock())
            packets.append(self.casts.begin(self.r,'mark',self.cast_skill,self.m.boss['actor'],routine=0x21))
            return packets+self.r._notice('西河之舞点名，1秒后生成五个舞魂。')
        packets = self.casts.end('mark',0x400)
        if not self.actors:
            self.actors = tuple(self.actor(data['generation'],i) for i in range(len(data['points'])))
            layer = data['origin'][3]
            for i,(actor,(x,y,_,z)) in enumerate(zip(self.actors,data['points'],strict=True)):
                packets.append(build_npc_spawn(NpcSpawn(actor,self.soul,x,y,z,layer=layer,
                    name=f'西河舞魂·{i+1}',level=145,hp=(500,500),camp=9,nature=2)))
            if phase=='aim':
                coords = ' → '.join(f'（{round(p[0]/100)}，{round(p[1]/100)}）' for p in data['points'])
                packets.extend(self.r._notice(f'10秒内依次走近1至5号舞魂，接通火鸟路线。{coords}'))
        if phase=='flight' and data['landed']!=self.flown_index:
            i = data['landed']
            start,end = self.leg(data,i)
            source = self.m.boss['actor'] if i==0 else self.actors[data['route'][i-1][0]]
            self.r.flow = (self.r.flow+1)&65535
            packets.append(build_cast_visual_probe(self.rules['flight_skill'],source,self.r.flow,routine=0x101,
                caster_direction=math.atan2(end[1]-start[1],end[0]-start[0]),target=self.actors[data['route'][i][0]]))
            self.flown_index = i
        return packets

    def poll_ground(self, point, at):
        if self.ground is None:
            from native_dungeon_barrier import WALLS
            mid = self.r.context['map_id']
            arena = arenas()[str(mid)][str(WALLS[mid][1][self.m.boss['row']['boss_id']])]
            center = self.m.boss['spawn_physical']
            if region(arena,point) is None or point[3]!=center[3] or abs(point[2]-center[2])>300:
                return []
            origin = self.m.boss['physical']
            offsets = self.rules['offsets']
            positions = layout(origin,point,offsets)
            if (origin[3]!=center[3] or region(arena,origin) is None
                    or any(region(arena,xy) is None for xy in positions)):
                origin = center
                positions = layout(origin,point,offsets)
            places = [dict(key=f'gsl:river:{i}',x=x,y=y,layer=origin[3]) for i,(x,y) in enumerate(positions)]
            request = self.r.terrain.request(self.r.scene,self.r.mall.actor,mid,places,round(self.m.boss['wire'][2]))
            self.ground = (request,origin,places)
            return []
        request,origin,places = self.ground
        ground = take_ground(self.r,request,places)
        if ground is None:
            return []
        self.ground = None
        if not ground:
            return []
        return self.m.marker('river_mark',lambda s:s.update(dance=None,river=dict(
            phase='mark',due_ms=at+self.rules['mark_ms'],generation=s['serial'],origin=list(origin),points=ground)))

    def link(self, data, point):
        if point is None or point[3]!=data['origin'][3]:
            return None
        seen = {mark[0] for mark in data['route']}
        for i,soul in enumerate(data['points']):
            if (i not in seen and math.dist(point[:2],soul[:2])<=self.rules['guide_radius_cm']
                    and abs(point[2]-soul[2])<=self.rules['height_cm']):
                return [i,*point[:3]]
        return None

    def leg(self, data, i):
        marks = data['route']
        return (data['origin'][:3] if i==0 else marks[i-1][1:],marks[i][1:])

    def travel_ms(self, data, i):
        a,b = self.leg(data,i)
        return math.ceil(1000*math.dist(a,b)/self.rules['speed_cm_s'])

    def crossings(self, data, index):
        a,b = self.leg(data,index)
        dx,dy,dz = (v-u for u,v in zip(a,b,strict=True))
        start = None if index==0 else data['route'][index-1][0]
        length_sq = dx*dx+dy*dy
        crossed = []
        for i,(x,y,z,_) in enumerate(data['points']):
            if i==start:
                continue
            t = max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/length_sq))
            if (math.hypot(x-a[0]-dx*t,y-a[1]-dy*t)<=self.rules['guide_radius_cm']
                    and abs(z-a[2]-dz*t)<=self.rules['height_cm']):
                crossed.append(i)
        return crossed

    def fail(self, at):
        return self.m.marker('river_failed',lambda s:s.update(river=dict(phase='failed',due_ms=at)))

    def validate_hit(self, hit):
        data = self.saved
        if (data is None or data['phase']!='failed' or data['due_ms']!=hit.schedule_ms
                or round(hit.at*1000)<data['due_ms']):
            raise ValueError('公孙灵西河漏线来袭已变化')

    def issue(self, point, data):
        from native_dungeon_gongsunling import GslHit
        from native_juezhi_event_read import capture
        skill = self.m.dance.rules['failure_skill']
        actor = self.m.boss['actor']
        hit = GslHit(self.m,self.m.saved['serial'],(actor,),tuple(point),0,skill_id=skill,source_actor=actor,
            ordinary_skill=skill,at=self.r.clock(),token=self.m.token,round=self.m.saved['round'],
            schedule_ms=data['due_ms'],kind='river_failure')
        capture(self.m,hit)
        self.m.issued = hit
        return self.r._attack(hit.position,environment=hit)

    def poll(self, point, at):
        data = self.saved
        if data is None or data['phase']=='output':
            if point is not None and (data is None or at>=data['due_ms']):
                return self.poll_ground(point,at)
            return []
        phase = data['phase']
        if phase=='failed':
            if point is not None and point[3]==self.m.boss['spawn_physical'][3]:
                return self.issue(point,data)
            return []
        if at < data['due_ms']:
            if phase=='aim':
                mark = self.link(data,point)
                if mark is not None:
                    route = data['route']+[mark]
                    return self.m.marker('river_link',lambda s:s.update(river=dict(data,route=route)),
                        lambda:self.r._notice(f'已接通{len(route)}/5段，最后连接{mark[0]+1}号舞魂。'))
            return []
        if phase=='mark':
            return self.m.marker('river_spawn',lambda s:s.update(river=dict(
                data,phase='aim',route=[],due_ms=at+self.rules['prepare_ms'])))
        if phase=='aim':
            if not data['route']:
                return self.fail(at)
            return self.m.marker('river_launch',lambda s:s.update(river=dict(
                data,phase='flight',landed=0,due_ms=at+self.travel_ms(data,0))))
        if phase=='flight':
            landed = data['landed']
            if data['route'][landed][0]!=landed or self.crossings(data,landed)!=[landed]:
                return self.fail(at)
            next_index = landed+1
            if next_index==len(data['points']):
                return self.m.marker('river_weak',lambda s:s.update(river=dict(
                    phase='weak',due_ms=at+self.m.dance.rules['weak_ms'])))
            if next_index==len(data['route']):
                return self.fail(at)
            return self.m.marker('river_hop',lambda s:s.update(river=dict(
                data,landed=next_index,due_ms=at+self.travel_ms(data,next_index))))
        duration = self.m.output_ms()
        return self.m.marker('river_output',lambda s:s.update(river=dict(
            phase='output',due_ms=data['due_ms']+duration)),
            lambda:self.r._notice(f'公孙灵恢复，进入{duration//1000}秒输出时间。'))
