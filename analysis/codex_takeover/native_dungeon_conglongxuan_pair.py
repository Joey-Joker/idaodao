"""从龙玄单人四大皆喜。本人占一位，余下点名由同伴代位。"""
import hashlib
import math

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_packets import build_unit_powers
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from skill_protocol import build_cast_visual_probe

NAMES = ('水','火','地','风')
COUNTS = (4,6,8,8)
SKILLS = {11626:(295070,295071,295072),11627:(295035,295046,295047)}
CONTACT = 400
POSITIONS = tuple((round(1200*math.cos(i*math.pi/4)),round(1200*math.sin(i*math.pi/4))) for i in range(8))


def validate(pair,stage):
    slots,elements = pair['slots'],pair['elements']
    if (type(slots) is not list or len(slots)!=COUNTS[stage]-1
            or any(type(i) is not int or not 0<=i<8 for i in slots) or len(set(slots))!=len(slots)
            or type(elements) is not list or len(elements)!=COUNTS[stage]
            or any(type(i) is not int or not 0<=i<4 for i in elements)
            or elements.count(0)!=elements.count(1) or elements.count(2)!=elements.count(3)):
        raise ValueError('从龙玄四大皆喜点名不符')


class FourElements:
    def __init__(self,m,rules):
        self.m,self.r = m,m.r
        self.mid = self.r.context['map_id']
        self.scope = f'{self.r.instance}:{m.token}:element'
        self.period,self.window = rules['pair_period_ms'],rules['pair_window_ms']
        self.height = rules['hazard_height_cm']
        self.shown = None
        self.visible_end = self.next_at = self.red_until = 0
        self.red = []

    def ground_points(self):
        x,y,_,layer = self.m.boss['spawn_physical']
        return [dict(key=f'element{i}',x=round(x+dx),y=round(y+dy),layer=layer)
                for i,(dx,dy) in enumerate(POSITIONS)]

    def actor(self,key):
        scope = f'{self.scope}:{key}'
        return (2<<48)|int.from_bytes(hashlib.sha256(scope.encode()).digest()[:6],'big')

    def spot(self,slot):
        return self.m.ground[f'element{slot}']

    @property
    def skill(self):
        return SKILLS[self.mid][min(self.m.saved['stage'],2)]

    def begin(self,point):
        m = self.m
        now = m.at_ms()
        size = COUNTS[m.saved['stage']]
        # 留空最近的站位，避免同伴生成时在原地自动消除或误碰。
        nearest = min(range(8),key=lambda i:math.dist(point[:2],self.spot(i)['position'][:2]))
        slots = [(nearest+round(i*8/size))%8 for i in range(1,size)]
        elements = list(range(4))*(size//4)
        if size%4:
            base = self.r.rng.randrange(2)*2
            elements.extend((base,base+1))
        self.r.rng.shuffle(elements)
        def change(draft):
            state = draft.travel['instance']['conglongxuan']
            state['pair'] = dict(at_ms=now,due_ms=now+self.window,status='pending',
                                 participants=[self.r.mall.actor],slots=slots,elements=elements)
            state['pair_next_ms'] = now+self.period
        return m.marker('pair_begin',change)

    def resolve(self,sample):
        pair = self.m.saved['pair']
        point,wire = sample[:2]
        if 'slots' not in pair:return self.begin(point)
        if self.m.at_ms()>=max(pair['due_ms'],self.visible_end):
            return self.m.issue('pair_timeout','timeout',point,skill=self.skill,wire=wire)
        for i,slot in enumerate(pair['slots']):
            p = self.spot(slot)['position']
            if point[3]!=p[3] or abs(point[2]-p[2])>self.height or math.dist(point[:2],p[:2])>CONTACT:continue
            if pair['elements'][i+1]==(pair['elements'][0]^1):
                return self.m.marker('pair_match',lambda d:d.travel['instance']['conglongxuan'].update(pair=None))
            return self.m.issue('pair_wrong',str(slot),point,skill=self.skill,wire=wire)
        return None

    def text(self):
        pair = self.m.saved['pair']
        if pair and 'elements' in pair:
            own = pair['elements'][0]
            ms = max(0,max(pair['due_ms'],self.visible_end)-self.m.at_ms())
            return f'四大皆喜 · {len(pair["elements"])}人。你是{NAMES[own]}，{ms/1000:.1f}秒内靠近{NAMES[own^1]}字同伴至4米内。'
        return '取木槌后靠近编钟，移出攻击预警。四大皆喜时水火相碰，地风相碰。'

    def geometry(self):
        pair = self.m.saved['pair']
        if (not pair or 'elements' not in pair) and not self.red:return None
        sample = self.r._sample()
        if sample is None:return None
        sites = []
        if pair and 'elements' in pair:
            for slot,element in zip(pair['slots'],pair['elements'][1:]):
                sites.append(dict(key=f'element{slot}',position=self.spot(slot)['position'],label=NAMES[element],
                                  kind='next' if element==(pair['elements'][0]^1) else 'ring',radius=CONTACT))
        for actor,position in self.red:
            sites.append(dict(key=str(actor),position=position,label='爆炸',kind='burst',radius=CONTACT))
        return dict(kind='elements',player=list(sample[0]),sites=sites)

    def spawn(self,actor,wire,name):
        from native_dungeon_wanchunliu import resources
        attrs = resources()['npcs']['20258110']['attributes']
        return build_npc_spawn(NpcSpawn(actor,20258110,*wire[:3],layer=wire[3],name=name,
            level=int(attrs['nLevel']),hp=(100,100),camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude'])))

    def clear_red(self):
        packets = [build_npc_leave(actor) for actor,_ in self.red]
        self.red.clear()
        return packets

    def clear(self):
        packets = self.clear_red()
        if self.shown:
            buff = 43006+self.shown['elements'][0]
            packets.append(build_buff_remove(self.r.mall.actor,buff,buff))
            packets.extend(build_npc_leave(self.actor(slot)) for slot in self.shown['slots'])
            self.shown = None
        return packets

    def burst(self,packets,position,wire):
        actor = self.actor(f'red{len(self.red)}')
        self.red.append((actor,list(position)))
        packets.extend([self.spawn(actor,wire,'四大皆喜'),build_buff_add(actor,43403,actor,43403,1000)])
        self.red_until = self.m.at_ms()+1000

    def installed(self,proposal):
        m = self.m
        kind = proposal['kind']
        before = proposal['before'].travel['instance']['conglongxuan']
        if m.saved['phase'] in ('done','closed'):return self.clear()
        if m.saved['pair_next_ms']!=before['pair_next_ms']:
            self.next_at = m.at_ms()+self.period
        if kind=='pair_begin':
            pair = self.shown = m.saved['pair']
            self.visible_end = m.at_ms()+self.window
            buff = 43006+pair['elements'][0]
            packets = [build_cast_visual_probe(self.skill,m.boss['actor'],self.r.flow,routine=0x101,caster_direction=0.),
                       build_buff_add(self.r.mall.actor,buff,m.boss['actor'],buff,0,run_forever=True)]
            for slot,element in zip(pair['slots'],pair['elements'][1:]):
                actor = self.actor(slot)
                packets.extend([self.spawn(actor,self.spot(slot)['wire'],NAMES[element]),
                    build_buff_add(actor,43006+element,actor,43006+element,0,run_forever=True)])
            return packets+self.r._notice(self.text())
        if not self.shown or m.saved['pair']:return []
        packets = self.clear()
        if kind=='pair_match':return packets+self.r._notice('四大皆喜，配对成功。')
        if kind in ('pair_wrong','pair_timeout'):
            hit = proposal['hit']
            self.burst(packets,hit.position,hit.pair_wire)
            if kind=='pair_wrong':
                slot = int(hit.key)
                site = self.spot(slot)
                packets.insert(0,build_unit_powers(self.actor(slot),hp=(60,100),dingli=(0,0)))
                self.burst(packets,site['position'],site['wire'])
                packets.extend(self.r._notice('属性配错，双方脚下爆炸。'))
            else:packets.extend(self.r._notice('四大皆喜超时，脚下爆炸。'))
        return packets
