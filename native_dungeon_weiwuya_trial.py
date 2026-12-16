"""魏无牙第三波。两波原鼠群之后处理六人连线、瘴毒墙和引鼠。"""
import hashlib
import math

from native_dungeon_barrier_geometry import region
from native_dungeon_zhangjing_trail import ground_point, location
from native_dungeon_packets import build_npc_move, build_npc_walk_speed
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn


LAST_GATE = 29
HITS = ('chain', 'wall', 'transfer', 'bomb')
COLORS = (('green', '绿'), ('red', '红'), ('blue', '蓝'), ('yellow', '黄'))
TIMES = dict(green=7000, red=7000, wall=10000, landing=4500, bombs=45000)
OFFSETS = {'center': (0, 0), 'green_arrow': (550, 0), 'red_arrow': (-550, 0)}
for i, (dx, dy) in enumerate(((1, 0), (-1, 0), (0, 1), (0, -1))):
    OFFSETS[f'rat{i}'] = (dx * 700, dy * 700)
    OFFSETS[f'gate{i}'] = (dx * 1650, dy * 1650)
for color, offsets in (
        ('green', ((-260, 0), (-165, 230), (0, 350), (165, 230), (260, 0))),
        ('red', ((-260, 0), (-1000, 700), (0, 1200), (1000, 700), (260, 0)))):
    for i, offset in enumerate(offsets):
        OFFSETS[f'{color}{i}'] = offset


for i, (dx, dy) in enumerate(((-120, 0), (-70, 120), (-70, -120), (80, 95), (80, -95))):
    OFFSETS[f'queue{i}'] = (550 + dx, dy)
    OFFSETS[f'exit{i}'] = (1650 + dx, dy)


def validate_saved(s):
    if 'trial' not in s:
        return
    t = s['trial']
    if (s['phase'] != 'fight' or s['cleared'] != 2 or s['wave'] is not None or type(t) is not dict
            or set(t) != {'phase', 'due', 'next', 'points', 'allies', 'left', 'lead', 'route', 'crossed'}
            or t['phase'] not in (*TIMES, 'done')
            or any(type(t[k]) is not int or t[k] < 0 for k in ('due', 'next'))
            or type(t['points']) is not dict or set(t['points']) != set(OFFSETS)
            or not all(ground_point(p) for p in t['points'].values())
            or type(t['allies']) is not list or len(t['allies']) != 5
            or any(type(v) is not int or not 0 <= v <= 100 for v in t['allies'])
            or type(t['crossed']) is not bool or type(t['left']) is not list
            or any(type(i) is not int or not 0 <= i < 4 for i in t['left'])
            or len(set(t['left'])) != len(t['left'])
            or t['lead'] is not None and (t['phase'] != 'bombs' or type(t['lead']) is not int or t['lead'] not in t['left'])):
        raise ValueError('魏无牙第三波的阶段、场地或引鼠记录不符')
    route = t['route']
    if route is not None and (t['lead'] is None or type(route) is not dict or set(route) != {'at', 'goal'}
            or type(route['at']) is not int or route['at'] < 0 or not ground_point(route['goal'])
            or route['goal'][4] != t['points']['center'][4]
            or route['goal'][:3] == t['points'][f'rat{t["lead"]}'][:3]):
        raise ValueError('魏无牙炸弹鼠路径不符')


def enter(t, phase, now):
    t.update(phase=phase, due=now + TIMES[phase], next=now + 3000)


def near(point, ground, radius):
    return (point[3] == ground[4] and abs(point[2]-ground[2]) <= 300
            and math.dist(point[:2], ground[:2]) <= radius)


def mistakes(t, point):
    color = t['phase']
    ring = [location(t['points'][f'{color}{i}'])[0] for i in range(5)]
    ring.append(point)
    return [i for i, p in enumerate(ring) if p[3] != ring[i-1][3] or abs(p[2]-ring[i-1][2]) > 300
            or (math.dist(p[:2], ring[i-1][:2]) > 400 if color == 'green'
                else math.dist(p[:2], ring[i-1][:2]) < 700)]


def half_width(t, now):
    return max(0, (t['due'] - now) * 1800 / TIMES['wall'])


def hit_kind(t, point, now, color):
    phase = t['phase']
    if phase in ('green', 'red'):
        if t['next'] <= now and mistakes(t, point):
            return 'chain'
    elif phase == 'wall':
        if now < t['due'] and near(point, t['points'][color + '_arrow'], 150):
            return 'transfer'
        center = t['points']['center']
        if now >= t['due'] or (now >= t['next'] and
                max(abs(point[i] - center[i]) for i in (0, 1)) >= half_width(t, now)):
            return 'wall'
    elif phase == 'landing' and now >= t['due']:
        return 'wall'
    elif phase == 'bombs' and now >= t['due'] and t['left']:
        return 'bomb'


def resolve(t, kind, point, now):
    if kind == 'chain':
        wrong = mistakes(t, point)
        for i, hp in enumerate(t['allies']):
            if len(wrong) >= 2 or i in wrong or (i+1) % 6 in wrong:
                t['allies'][i] = max(0, hp - 5)
        t['next'] = now + 1000
    elif kind == 'transfer':
        enter(t, 'landing', now)
    elif kind == 'wall':
        if now >= t['due']:
            enter(t, 'bombs', now)
        else:
            t['next'] = now + 1000
    elif kind == 'bomb':
        t.update(phase='done', lead=None, route=None)


class WeiTrial:
    def __init__(self, m):
        self.m = m
        self.color = 'green' if m.r.context['map_id'] == 202581 else 'red'
        self.exit = 'gate0' if self.color == 'green' else 'gate1'
        self.visible = {}
        self.notice = None
        self.motion = None

    def start(self):
        m = self.m
        x, y, _, layer = m.boss['spawn_physical']
        points = []
        for k, (dx, dy) in OFFSETS.items():
            if self.color == 'red' and k.startswith(('queue', 'exit')):
                dx = -dx
            points.append(dict(key=k, x=round(x + dx), y=round(y + dy), layer=layer))
        answer = m.ground('trial', points, round(m.boss['wire'][2]))
        if answer is None:
            return []
        def change(ctx, s):
            t = s['trial'] = dict(points=answer, allies=[100]*5, crossed=False, left=list(range(4)),
                                  lead=None, route=None)
            enter(t, 'green', m.ms())
        return m.marker('wei_green', change)

    def eligible(self, kind, point, at):
        return hit_kind(self.m.saved['trial'], point, self.m.ms(at), self.color) == kind

    def percent(self, kind, point, at):
        t = self.m.saved['trial']
        if kind == 'chain':
            return 10 if len(mistakes(t, point)) >= 2 else 5
        if kind == 'wall':
            return 50 if self.m.ms(at) >= t['due'] else 10
        if kind == 'bomb':
            return 35 * len(t['left'])
        return 0

    def transfer(self, control, hit):
        from native_dungeon_control import HitControl
        r = self.m.r
        a = tuple(round(v) for v in r._sample()[1])
        b = location(self.m.saved['trial']['points'][self.exit])[1]
        key = (r.instance, id(r.boss), hit.skill_id, r.flow)
        return HitControl(control, key, 0, .8, (a, b), math.atan2(b[1]-a[1], b[0]-a[0]), '瘴毒墙换区')

    def current_rat(self, t, now):
        start = t['points'][f'rat{t["lead"]}']
        route = t['route']
        if not route:
            return start
        goal = route['goal']
        distance = math.dist(start[:3], goal[:3])
        progress = min(1, max(0, now-route['at']) * self.m.rule['rat_speed_cm_s'] / (1000*distance))
        return [round(a + (b-a)*progress) for a, b in zip(start, goal)]

    def entered_gate(self, t, now):
        # 两次采样之间穿过门也算入门，只检查爆炸前已走过的路径。
        lead = t['lead']
        a = t['points'][f'rat{lead}']
        b = self.current_rat(t, min(now, t['due']))
        gate = t['points'][f'gate{lead}']
        dx, dy = b[0]-a[0], b[1]-a[1]
        length2 = dx*dx + dy*dy
        if not length2:
            return False
        ratio = min(1, max(0, ((gate[0]-a[0])*dx + (gate[1]-a[1])*dy) / length2))
        p = tuple(a[i] + (b[i]-a[i])*ratio for i in range(3)) + (a[4],)
        return near(p, gate, 175)

    def lure(self, t, point, wire, now):
        m = self.m
        lead = t['lead']
        if lead is None:
            for i in t['left']:
                if near(point, t['points'][f'rat{i}'], 180):
                    return m.marker('wei_lure', lambda ctx, s: s['trial'].update(lead=i))
            return []
        rat = self.current_rat(t, now)
        target = t['route']['goal'] if t['route'] else rat
        if 'lure' not in m.ground_queries and math.dist(point[:2], target[:2]) < 100:
            return []
        aim = dict(key='goal', x=round(point[0]), y=round(point[1]), layer=point[3])
        result = m.ground('lure', [aim], round(wire[2]))
        if result is None:
            return []
        goal = result['goal']
        if (not near(point, goal, 300) or region(m.arena, goal, 0) is None
                or math.dist(rat[:3], goal[:3]) < 1):
            return []
        def change(ctx, s):
            q = s['trial']
            q['points'][f'rat{lead}'] = rat
            q['route'] = dict(at=now, goal=goal)
        return m.marker('wei_bomb_chase', change)

    def poll(self, point, wire, at):
        m = self.m
        t = m.saved.get('trial')
        if t is None:
            if m.saved['cleared'] == 2 and m.floor(*m.boss['hp'], m.saved) == m.boss['hp'][0]:
                return self.start()
            return []
        now, phase = m.ms(at), t['phase']
        if phase in ('green', 'red') and now >= t['due']:
            to = 'red' if phase == 'green' else 'wall'
            return m.marker('wei_'+to, lambda ctx, s: enter(s['trial'], to, now))
        if phase == 'landing' and now <= t['due'] and near(point, t['points'][self.exit], 220):
            def crossed(ctx, s):
                s['trial']['crossed'] = True
                enter(s['trial'], 'bombs', now)
            return m.marker('wei_crossed', crossed)
        if t['lead'] is not None and self.entered_gate(t, now):
            lead = t['lead']
            def consume(ctx, s):
                q = s['trial']
                q['left'].remove(lead)
                q.update(lead=None, route=None)
                if not q['left']:
                    q['phase'] = 'done'
            m.cancel_ground('lure')
            return m.marker('wei_gate', consume)
        kind = hit_kind(t, point, now, self.color)
        if kind:
            if kind == 'bomb':
                m.cancel_ground('lure')
            return m.hit(kind, m.boss, point, at)
        if phase == 'bombs':
            return self.lure(t, point, wire, now)
        return []

    def sites(self, t):
        phase = t['phase']
        if phase in ('green', 'red'):
            for i in range(5):
                yield f'{phase}{i}', phase, ('绿线' if phase == 'green' else '红线')+str(i+1), 80
        if phase == 'wall':
            yield 'green_arrow', 'green', '绿箭头→', 150
            yield 'red_arrow', 'red', '←红箭头', 150
        if phase in ('wall', 'landing'):
            yield self.exit, self.color, '安全区', 220
            for i in range(5):
                yield f'queue{i}', 'partner', '同伴'+str(i+1), 36
        if phase == 'bombs':
            for i in t['left']:
                color, label = COLORS[i]
                yield f'rat{i}', color, label+'炸弹鼠', 180
                yield f'gate{i}', color, label+'门', 175

    def hint(self, t):
        phase = t['phase']
        if phase == 'green':
            return '缠骨锁绿线，靠近两端同伴至4米内。'
        if phase == 'red':
            return '缠骨锁红线，与两端同伴拉开至少7米。'
        if phase == 'wall':
            return '瘴毒墙内推，跟全队踩'+('绿' if self.color == 'green' else '红')+'箭头换区。'
        if phase == 'landing':
            return '箭头已消耗，抵达同色安全区。'
        if phase == 'bombs':
            if t['lead'] is None:
                return f'第三波还剩{len(t["left"])}只。靠近炸弹鼠引到同色门，一次一只。'
            color = COLORS[t['lead']][1]
            return f'{color}炸弹鼠正在追你，带它进入{color}门。'
        return f'{len(t["left"])}只炸弹鼠爆炸。' if t['left'] else '四只炸弹鼠全部入门。'

    def clear(self):
        packets = [build_npc_leave(actor) for actor in self.visible.values()]
        self.visible.clear()
        self.motion = None
        return packets

    def sync(self):
        m = self.m
        t = m.saved.get('trial')
        if not t:
            return self.clear()
        packets = []
        wanted = list(self.sites(t))
        keys = {k for k, *_ in wanted}
        for k in self.visible.keys() - keys:
            packets.append(build_npc_leave(self.visible.pop(k)))
        for key, _, name, _ in wanted:
            crossing = key.startswith('queue') and t['phase'] == 'landing'
            p = t['points'][key.replace('queue','exit') if crossing else key]
            if key in self.visible:
                if crossing and self.notice[0] == 'wall':
                    a, b = location(t['points'][key])[1], location(p)[1]
                    actor = self.visible[key]
                    packets.extend([build_npc_walk_speed(actor, 1400),
                        build_npc_move(actor, a, b, math.atan2(b[1]-a[1], b[0]-a[0]), speed=1400)])
                continue
            identity = f'{m.r.instance}:{m.saved["token"]}:trial:{key}'
            actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
            self.visible[key] = actor
            template = m.actors['jade']['id']
            if key.startswith('rat'):
                template = m.actors['small']['id']
                if key == f'rat{t["lead"]}':
                    p = self.current_rat(t, m.ms())
            elif t['phase'] in ('red', 'green') or key.startswith('queue'):
                template = 20258110
            packets.append(build_npc_spawn(NpcSpawn(actor, template, *p[:2], p[3], layer=p[4], name=name, level=155)))
        if self.motion != t['route']:
            self.motion = t['route']
            if self.motion:
                actor = self.visible[f'rat{t["lead"]}']
                a, b = location(self.current_rat(t, m.ms()))[1], location(self.motion['goal'])[1]
                if a != b:
                    speed = m.rule['rat_speed_cm_s']
                    packets.extend([build_npc_walk_speed(actor, speed),
                        build_npc_move(actor, a, b, math.atan2(b[1]-a[1], b[0]-a[0]), speed=speed)])
        notice = (t['phase'], t['lead'], len(t['left']))
        if self.notice != notice:
            self.notice = notice
            packets.extend(m.r._notice(self.hint(t)))
        return packets

    def geometry(self):
        t = self.m.saved.get('trial')
        if not t or t['phase'] == 'done':
            return None
        sample = self.m.r._sample()
        if sample is None:
            return None
        now, player = self.m.ms(), sample[0]
        sites = []
        for k, color, label, radius in self.sites(t):
            if k.startswith('queue'):
                continue
            p = self.current_rat(t, now) if k == f'rat{t["lead"]}' else t['points'][k]
            sites.append(dict(key=k, label=label, kind=color, position=location(p)[0], radius=radius))
        result = dict(kind='wei', phase=t['phase'], sites=sites, player=player,
                      remaining_ms=max(0,t['due']-now), guidance=self.hint(t), lead=t['lead'])
        if t['phase'] in ('green', 'red'):
            result.update(wrong=mistakes(t,player), allies=t['allies'])
        if t['phase'] == 'wall':
            result.update(center=t['points']['center'][:2], width=half_width(t, now), radius=1800)
        return result
