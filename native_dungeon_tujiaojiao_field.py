"""千面修罗的配毒、鸳鸯针、限时救援与红圈。时间单位为毫秒，距离为厘米。"""
import math

from native_career_target_registry import inside_radius
from npc_terrain import HEIGHT_QUERY_SECONDS


YANG, YIN = 0, 1
COLORS = ('阳', '阴')
POISON, FUSION = (55003, 55004), (55070, 55071)
# 手册95、97至98页。禁碰时长、圈半径、伤害与单人站位为离线取值。
INTERVAL, FORBID, TICK = 30000, 5000, 1000
CONTACT, NEEDLE, RING = 200, 300, 150
COUNTS = (5, 6, 7, 5, 6, 7)
WINDOW = 4000
RED_CAST, RED_INTERVAL, RED_RANGE = 2000, 12000, 300
DAMAGE_SKILLS = dict(poison=20258040, clash=20258214, needle=20258041, lost=20258065, red=20258023)
# 配毒三人、针圈三人及七个救援位。围绕两图相同的首领出生点，救援可沿环线走完。
OFFSETS = ((0, 900), (-780, -450), (780, -450),
           (-780, 450), (0, -900), (780, 450)) + tuple(
    (round(300 * math.cos(i * math.tau / 7)), round(300 * math.sin(i * math.tau / 7))) for i in range(7))
FIELDS = {'ground', 'color', 'poison', 'next', 'until', 'contact', 'partners', 'white', 'pulse',
          'rounds', 'rescue', 'red', 'red_at', 'red_done'}


def validate_field(f, mid):
    if type(f) is not dict or set(f) != FIELDS:
        raise ValueError('屠娇娇场地存档字段不符')
    if (type(f['ground']) is not list or len(f['ground']) != len(OFFSETS)
            or any(type(p) is not list or len(p) != 2 or type(p[0]) not in (float,int) or not math.isfinite(p[0])
                   or type(p[1]) is not int or not 0 <= p[1] < 2**24 for p in f['ground'])):
        raise ValueError('屠娇娇场地地形不符')
    if (any(type(f[k]) is not int or f[k] < 0 for k in ('color','next','until','pulse','red_at'))
            or f['color'] not in (YANG,YIN) or type(f['poison']) is not bool
            or type(f['contact']) is not int or not -1 <= f['contact'] < 3
            or type(f['partners']) is not list or len(f['partners']) != 3
            or any(type(hp) is not int or not 0 <= hp <= 100 for hp in f['partners'])
            or f['until'] and (not f['poison'] or f['next'] - f['until'] != INTERVAL - FORBID)
            or f['white'] is not None and (type(f['white']) is not int or not 0 <= f['white'] < 1 << (2 if mid==202541 else 3))):
        raise ValueError('屠娇娇阴阳和针圈状态不符')
    rounds, current = f['rounds'], f['rescue']
    if (type(rounds) is not list or len(rounds) + int(current is not None) > len(COUNTS)
            or current is not None and (type(current) is not dict or set(current) != {'mask','puppet','due'}
                or type(current['due']) is not int or current['due'] < WINDOW)):
        raise ValueError('擅入谷者轮数或期限不符')
    for i, row in enumerate(rounds + ([] if current is None else [current])):
        if (type(row) is not dict or i < len(rounds) and set(row) != {'mask','puppet'}
                or any(type(row[k]) is not int or not 0 <= row[k] < 1 << COUNTS[i] for k in ('mask','puppet'))
                or row['puppet'] & ~row['mask']):
            raise ValueError('擅入谷者救援人数不符')
    red = f['red']
    if type(f['red_done']) is not bool or red is not None and (
            type(red) is not list or len(red) != 5 or any(type(v) not in (int,float) or not math.isfinite(v) for v in red)
            or type(red[3]) is not int or type(red[4]) is not int or not 0 <= red[4] < 2**24
            or f['red_at'] < RED_CAST or len(rounds) != 3 or current is not None):
        raise ValueError('屠娇娇红圈位置或阶段不符')


def puppet_position(m):
    from native_career_puppet_bridge import PuppetBridge, _meta
    bridge = m.r.c.puppet_bridge
    if type(bridge) is not PuppetBridge or bridge.scope != m.bound_scope:
        return None
    entity = bridge.lifecycle.snapshot(m.r.clock())
    if (not entity or entity['mode'] != 'placed' or not entity['pose_fresh'] or not entity['arrived']
            or entity['pending'] or entity['cosmetic_hidden'] or not entity['ground_verified']):
        return None
    pose = _meta(bridge.controller.state)['confirmed']
    if pose['revision'] != entity['revision'] or tuple(pose['wire']) != tuple(entity['position']):
        return None
    return tuple(pose['physical'])


class TuField:
    def __init__(self, owner):
        self.m, self.r = owner, owner.r
        # 同场重置先写入新存档，旧谷民退出仍使用出生时的场次。
        self.scope = f'{self.r.instance}:{owner.token}'
        self.mid = self.r.context['map_id']
        self.count = 2 if self.mid == 202541 else 3
        x,y,_,self.layer = owner.boss['spawn_physical']
        self.xy = tuple((round(x+dx), round(y+dy)) for dx,dy in OFFSETS)
        self.query = None
        from native_dungeon_tujiaojiao_view import FieldView
        self.view = FieldView(self)

    @property
    def saved(self):
        return self.m.saved.get('field')

    def floor(self, hp, maximum):
        f = self.saved
        if f is None:
            gate = 90
        elif f['white'] is None:
            gate = 89
        elif len(f['rounds']) < 3:
            gate = 70
        elif not f['red_done']:
            gate = 40 if f['red'] is not None else 69
        else:
            gate = 30 if len(f['rounds']) < 6 else 0
        return min(hp, maximum * gate // 100)

    def point(self, slot, *, wire=False):
        return (*self.xy[slot], self.saved['ground'][slot][int(wire)], self.layer)

    def near(self, slot, point, radius):
        return inside_radius(self.point(slot), point, radius, height_cm=300)

    def cleanup(self):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query[0])
            self.query = None
        return self.view.clear()

    def open(self):
        terrain = self.r.terrain
        if self.query is None:
            points = [dict(key=f'tu:site:{i}', x=x, y=y, layer=self.layer) for i,(x,y) in enumerate(self.xy)]
            query = terrain.request(self.r.scene, self.r.mall.actor, self.mid, points, round(self.m.boss['wire'][2]))
            if query is not None:
                self.query = query, terrain.clock()+HEIGHT_QUERY_SECONDS
            return None
        ticket, due = self.query
        answer = terrain.take(ticket)
        if answer is None and terrain.clock() < due:
            return None
        terrain.cancel_height(ticket)
        self.query = None
        if answer is None or answer.get('timeout'):
            return None
        if answer['scene'] != self.r.scene:
            raise ValueError('屠娇娇救援地形场景变化')
        rows = {p['key']:p for p in answer['points']}
        ground = []
        for i,xy in enumerate(self.xy):
            row = rows[f'tu:site:{i}']
            if not row['ok']:
                return None
            if (row['x'],row['y']) != xy:
                raise ValueError('屠娇娇救援地形落点变化')
            ground.append([row['physical_z'],round(row['wire_z'])])
        f = dict(ground=ground, color=YIN if self.mid==202541 else YANG, poison=True, partners=[100]*3,
                 contact=-1, until=0, next=self.m.at_ms()+INTERVAL, white=None, pulse=0,
                 rounds=[], rescue=None, red=None, red_at=0, red_done=False)
        return self.commit('poison_start',f)

    def commit(self, kind, after, point=None, percent=0):
        if percent:
            return self.m.field_hit(kind, after, point, percent)

        def change(draft):
            draft.travel['instance']['tujiaojiao']['field'] = after
        return self.m.marker(kind, change)

    def rescue(self, f, point, now):
        index = len(f['rounds'])
        active = f['rescue']
        if active is None:
            active = dict(due=now+WINDOW, mask=0, puppet=0)
            return self.commit('rescue_start', dict(f, rescue=active, poison=False, contact=-1, until=0, red=None))
        if now >= self.view.rescue_due:
            result = dict(mask=active['mask'], puppet=active['puppet'])
            lost = COUNTS[index] - result['mask'].bit_count()
            return self.commit('lost' if lost else 'rescued', dict(f, rounds=f['rounds']+[result], rescue=None),
                               point, lost*5)
        helper = puppet_position(self.m)
        mask, puppet = active['mask'], active['puppet']
        for i in range(COUNTS[index]):
            flag = 1 << i
            if mask & flag:
                continue
            if self.near(6+i, point, RING):
                mask |= flag
            elif helper is not None and self.near(6+i, helper, RING):
                mask |= flag
                puppet |= flag
        if mask != active['mask']:
            return self.commit('rescue_touch',dict(f,rescue=dict(active, mask=mask, puppet=puppet)))
        return None

    def poison(self, f, point, now):
        if now >= f['next']:
            return self.commit('fusion', dict(f, next=now+INTERVAL, until=now+FORBID, poison=True,
                                              partners=[100]*3, contact=-1))
        if f['until'] and now >= self.view.fusion_due:
            return self.commit('separate', dict(f,until=0))
        if not f['poison']:
            return None
        index = next((i for i,hp in enumerate(f['partners']) if hp and self.near(i,point,CONTACT)), -1)
        if index == f['contact']:
            return None
        if index < 0:
            return self.commit('leave_contact', dict(f,contact=-1))
        if not f['until'] and index != 0:
            return self.commit('cure', dict(f,poison=False,contact=-1))
        # 玩家和0号同色，1、2号异色。禁碰期异色也受伤，不能消毒。
        percent = (25 if index==0 else 0) + (15 if f['until'] else 0)
        partners = f['partners'].copy()
        partners[index] = max(0, partners[index]-percent)
        return self.commit('clash' if f['until'] else 'poison', dict(f,contact=index,partners=partners),
                           point, percent)

    def needles(self, f, point, now):
        if f['white'] is None:
            return self.commit('needle_start', dict(f,white=0,pulse=now+TICK))
        for i in range(self.count):
            if f['white'] & (1<<i) or not self.near(3+i,point,NEEDLE):
                continue
            if i != 1:
                return self.commit('needle_press',dict(f,white=f['white'] | (1<<i)))
            if now >= f['pulse']:
                return self.commit('needle',dict(f,pulse=now+TICK), point, 5)
        return None

    def poll(self, point, wire):
        f = self.saved
        if f is None:
            return self.open()
        hp, maximum = self.m.boss['hp']
        now = self.m.at_ms()
        rounds = len(f['rounds'])
        if rounds < 3 and hp*10 <= maximum*7 or rounds < 6 and hp*10 <= maximum*3:
            return self.rescue(f,point,now)
        if rounds < 3:
            packets = self.poison(f,point,now)
            if packets is not None:
                return packets
            if hp*10 < maximum*9:
                return self.needles(f,point,now)
        elif f['red'] is not None:
            if now >= self.view.red_due:
                inside = inside_radius(f['red'][:4],point,RED_RANGE,height_cm=300)
                return self.commit('red' if inside else 'red_avoid',
                                   dict(f,red=None,red_at=now+RED_INTERVAL,red_done=True),point,12 if inside else 0)
        elif maximum*4 < hp*10 < maximum*7 and now >= f['red_at']:
            return self.commit('red_start',dict(f,red=[*point,round(wire[2])],red_at=now+RED_CAST))
        return None
