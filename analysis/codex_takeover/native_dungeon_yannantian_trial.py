"""燕孤白单人协作。手册96、99页规定血线、黄圈和连穴时限，站位与重复间隔取本地值。"""
import copy
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

from npc_terrain import HEIGHT_QUERY_SECONDS

# 三名同伴、双黄圈、六个拼掌阵眼、内力幻形。
OFFSETS = ((-280,260),(280,260),(0,480),(-480,-390),(480,-390),
           (0,1050),(909,525),(909,-525),(0,-1050),(-909,-525),(-909,525),(0,-640))
GATES = (70,40,10)
COUNTS = (5,5,6)
YELLOW, RING, OPEN = 240, 170, 300
ALLY = ('甲','乙','丙')
CLOCKS = ('receive_at','transfer_at','heal_at','wall_at','wall_end','injury_at','stun_end',
          'yellow_at','yellow_end','punch_at','punch_end')
DAMAGE = dict(punch=20259029, injury=20259001, phantom=20259001)


@lru_cache(maxsize=1)
def templates():
    source = Path(__file__).parent/'static/dungeons/reference_mechanics/erengu_yannantian_source_draft_20261201'
    return {row['id']:row['attributes'] for row in json.loads((source/'npc_rows.json').read_bytes())['rows']
            if 20258303 <= row['id'] <= 20258308 or row['id']==20258320}


def initial(ground, learned):
    return dict(ground=ground, passed=3 if learned else 0, charged=-1, rage=0, rounds=0, link=None,
                injury=[], protected=0, treated=False, punched=False, **dict.fromkeys(CLOCKS,0))


def validate(t):
    if type(t) is not dict or t.keys()!=initial([],False).keys():
        raise ValueError('燕孤白协作字段不符')
    if (type(t['ground']) is not list or len(t['ground'])!=len(OFFSETS)
            or any(type(p) is not list or len(p)!=2 or type(p[0]) not in (int,float) or not math.isfinite(p[0])
                   or type(p[1]) is not int or not 0<=p[1]<2**24 for p in t['ground'])):
        raise ValueError('燕孤白阵眼地形不符')
    if (any(type(t[k]) is not int or t[k]<0 for k in CLOCKS)
            or any(type(t[k]) is not int or not lo<=t[k]<=hi for k,lo,hi in (
                ('passed',0,3),('charged',-1,1),('rage',0,2),('rounds',0,3),('protected',0,15)))
            or t['charged']>=0 and t['passed'] & (1<<t['charged'])
            or any(type(t[k]) is not bool for k in ('treated','punched'))
            or type(t['injury']) is not list or len(t['injury']) not in (0,4)
            or any(type(n) is not int or not 0<=n<=10 for n in t['injury'])):
        raise ValueError('燕孤白传功或内伤状态不符')
    link = t['link']
    if link is None:return
    if (t['rounds']==3 or type(link) is not dict or t['yellow_end']
            or set(link)!={'order','step','due','slot','entered','pulse'}):
        raise ValueError('燕孤白连穴轮次不符')
    n = COUNTS[t['rounds']]
    if (type(link['order']) is not list or any(type(i) is not int for i in link['order'])
            or sorted(link['order'])!=list(range(n))
            or any(type(link[k]) is not int or link[k]<0 for k in ('step','due','entered','pulse'))
            or link['step']>=n or type(link['slot']) is not int or not -1<=link['slot']<n):
        raise ValueError('燕孤白连穴顺序不符')


class Trial:
    def __init__(self,m):
        self.m,self.r = m,m.r
        self.mid = self.r.context['map_id']
        x,y,_,self.layer = m.boss['spawn_physical']
        self.xy = [(round(x+dx),round(y+dy)) for dx,dy in OFFSETS]
        self.scope = f'{self.r.instance}:{m.token}'
        self.query = self.still = None
        self.visible = {}
        from native_dungeon_yannantian_view import TrialView
        self.view = TrialView(self)

    @property
    def saved(self):
        return self.m.saved.get('trial')

    def actor(self,key):
        return (2<<48) | int.from_bytes(hashlib.sha256(f'{self.scope}:trial:{key}'.encode()).digest()[:6],'big')

    def floor(self,hp,maximum):
        t = self.saved
        if not t or t['passed']!=3:gate = 89
        elif t['rounds']==0:gate = 70
        elif not t['injury'] or not (t['treated'] and t['punched']):gate = 69
        elif t['rounds']==1:gate = 40
        elif not self.m.saved['batch'] or self.m.saved['batch']==1 and self.m.saved['ground_task']:gate = 39
        elif t['rounds']==2:gate = 10
        else:gate = 0
        return min(hp, maximum*gate//100)

    def point(self,slot,wire=False):
        return (*self.xy[slot],self.saved['ground'][slot][int(wire)],self.layer)

    def near(self,slot,point,radius):
        return self.m.native_power.near(point,self.point(slot),radius,300)

    def clear(self):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query[0])
            self.query = None
        return self.view.clear()

    def open(self):
        terrain = self.r.terrain
        if self.query is None:
            points = [dict(key=f'yan:site:{i}',x=x,y=y,layer=self.layer) for i,(x,y) in enumerate(self.xy)]
            ticket = terrain.request(self.r.scene,self.r.mall.actor,self.mid,points,round(self.m.boss['wire'][2]))
            if ticket is not None:self.query = ticket,terrain.clock()+HEIGHT_QUERY_SECONDS
            return None
        ticket,due = self.query
        answer = terrain.take(ticket)
        if answer is None and terrain.clock()<due:return None
        terrain.cancel_height(ticket)
        self.query = None
        if answer is None or answer.get('timeout'):return None
        if answer['scene']!=self.r.scene:raise ValueError('燕孤白协作地形场景变化')
        rows = {p['key']:p for p in answer['points']}
        ground = []
        for i,xy in enumerate(self.xy):
            row = rows[f'yan:site:{i}']
            if not row['ok']:return None
            if (row['x'],row['y'])!=xy:raise ValueError('燕孤白协作地形落点变化')
            ground.append([row['physical_z'],round(row['wire_z'])])
        t = initial(ground,self.m.native_power.saved['phase']=='learned')
        t['yellow_end'] = self.m.at_ms()+6000
        return self.commit('yellow_start',t)

    def commit(self,kind,t,point=None,percent=0):
        if percent:
            return self.m.trial_hit(kind,t,point,percent)
        def change(draft):
            draft.travel['instance']['yannantian']['trial'] = t
        return self.m.marker(kind,change)

    def installed(self,kind):
        # 读条按呈现时刻起算。存盘延迟不扣减当轮作答时间。
        now = self.m.at_ms()
        if kind=='yellow_start':
            self.visible['yellow'] = now+6000
            self.still = None
        if kind in ('link_start','link_wrong','link_timeout'):
            self.visible['link'] = now+45000
        if kind=='link_step':self.visible['entered'] = now
        if kind=='punch_start':self.visible['punch'] = now+4600
        if kind=='wall':self.visible['wall'] = now+3000
        if kind=='injury' and self.saved['stun_end']:self.visible['stun'] = now+3000
        return self.view.sync(kind)

    def due(self,key):
        t = self.saved
        end = t['link']['due'] if key=='link' else t[key+'_end']
        return max(end,self.visible.get(key,0)) if end else 0

    def active(self,key):
        return bool(self.saved and self.m.at_ms()<self.due(key))

    def opened(self,point):
        return any(s['kind']=='sword' and s['claimed'] and self.m.native_power.near(point,s['position'],OPEN,300)
                   for s in self.m.saved['nodes'].values())

    def yellow(self,t,point,now):
        if not self.near(4,point,YELLOW):
            self.still = None
        elif self.still is None or math.dist(self.still[0],point[:3])>10:
            self.still = tuple(point[:3]),now
        due = self.due('yellow')
        if now<due:return None
        success = self.still is not None and due-self.still[1]>=1000
        if not success:t['rage'] = min(2,t['rage']+1)
        t.update(yellow_end=0,yellow_at=now+24000)
        return self.commit('yellow_ok' if success else 'yellow_fail',t)

    def start_link(self,t,now,kind):
        index = t['rounds']
        order = list(range(COUNTS[index]))
        if self.mid==202542:self.r.rng.shuffle(order)
        t['link'] = dict(order=order,step=0,due=now+45000,slot=-1,entered=0,pulse=now+5000)
        if kind!='link_start':return self.commit(kind,t)
        key = f'phantom:{index}'
        actor = self.actor(key)
        def change(draft):
            context = draft.travel['instance']
            state = context['yannantian']
            state['trial'] = t
            hp = self.m.boss['hp'][1]//100
            context['hp'][str(actor)] = [hp,hp]
            state['nodes'][key] = dict(key=key,kind='phantom',actor=actor,template=20258320,
                claimed=False,born_ms=now,next_ms=now,position=list(self.point(11)),wire=list(self.point(11,True)))
        return self.m.marker(kind,change,self.m.refresh_nodes)

    def layers(self,link,now):
        if link['slot']<0:return 0
        return min(30,1+max(0,now-max(link['entered'],self.visible.get('entered',0)))//1000)

    def connect(self,t,point,now):
        if now>=self.due('link'):return self.start_link(t,now,'link_timeout')
        link = t['link']
        order,step = link['order'],link['step']
        slot = next((i for i in order[step:] if self.near(i+5,point,RING)),-1)
        key = f"phantom:{t['rounds']}"
        if link['slot']!=slot:
            if link['slot']>=0:
                if link['slot']!=order[step] or self.layers(link,now)!=step+1:
                    return self.start_link(t,now,'link_wrong')
                link['step'] += 1
                if link['step']==len(order):
                    t.update(link=None,rounds=t['rounds']+1,yellow_at=now+12000)
                    if t['injury']:t.update(injury_at=now+5000,punch_at=now+12000)
                    def change(draft):
                        context = draft.travel['instance']
                        state = context['yannantian']
                        state['trial'] = t
                        spec = state['nodes'][key]
                        spec['claimed'] = True
                        context['hp'][str(spec['actor'])][0] = 0
                    return self.m.marker('link_done',change,self.m.refresh_nodes)
            link.update(slot=slot,entered=now if slot>=0 else 0)
            return self.commit('link_step',t)
        if now>=max(link['pulse'],self.due('link')-40000) and not self.m.saved['nodes'][key]['claimed']:
            link['pulse'] = now+5000
            return self.commit('phantom',t,point,4)
        return self.view.sync('layers')

    def poll(self,point):
        s = self.m.saved
        if s['started_ms'] is None or not self.m.native_power.eligible():return None
        if self.saved is None:return self.open()
        t = copy.deepcopy(self.saved)
        now = self.m.at_ms()
        if t['link']:return self.connect(t,point,now)
        # 同一帧跨过重拳命中和铁壁结束时，按命中时的保护判定。
        if t['punch_end'] and now>=self.due('punch'):
            blocked = t['protected']&1 and self.due('punch')<self.due('wall')
            t.update(punched=True,punch_end=0,punch_at=now+25400)
            return self.commit('punch',t,point,0 if blocked else 20)
        if t['wall_end'] and now>=self.due('wall'):
            t.update(wall_end=0,protected=0)
            return self.commit('wall_end',t)
        if t['stun_end'] and now>=self.due('stun'):
            t.update(stun_end=0,injury=[4]*4,injury_at=now+5000)
            return self.commit('recover',t)
        if t['yellow_end']:
            result = self.yellow(t,point,now)
            if result is not None:return result
        hp,maximum = self.m.boss['hp']
        free = not (t['yellow_end'] or t['stun_end'] or t['punch_end'] or t['wall_end'] or self.m.command)
        if free and t['passed']==3:
            n = t['rounds']
            if n<3 and hp*100<=maximum*GATES[n] and (n==0 or t['treated'] and t['punched']):
                return self.start_link(t,now,'link_start')
            if n and not t['injury'] and hp*100<=maximum*69:
                t.update(injury=[4]*4,injury_at=now+5000,punch_at=now+5000)
                return self.commit('four',t)
        if t['injury'] and not t['stun_end']:
            if now>=t['injury_at']:
                t['injury'] = [v+1 for v in t['injury']]
                t['injury_at'] = now+5000
                if 10 in t['injury']:t.update(stun_end=now+3000,treated=True)
                return self.commit('injury',t,point,2)
            if free and now>=t['punch_at']:
                t['punch_end'] = now+4600
                return self.commit('punch_start',t)
        if free and now>=t['yellow_at'] and (not t['injury'] or now+6000<t['punch_at']):
            t['yellow_end'] = now+6000
            return self.commit('yellow_start',t)
        return None
