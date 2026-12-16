"""雪子与陆栖梧的单人连线。同伴不进入攻击目标表，位置与受伤和玩家使用同一次存档。"""
import hashlib
import math

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_packets import build_npc_move, build_unit_powers
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave

# 手册仅给出雪子安全区和陆栖梧持续时间。断线距离、重连时间和每秒扣血按单人补足。
BREAK, PUSH, REJOIN, TICK = 600, 300, 3000, 1000
FIELDS = {'position','wire','hp','red','far','tick','resume','until'}


def validate_pair(pair):
    if pair is None:return
    if (type(pair) is not dict or set(pair)!=FIELDS or type(pair['hp']) is not int or not 0<=pair['hp']<=100
            or any(type(pair[k]) is not bool for k in ('red','far'))
            or any(type(pair[k]) is not int or pair[k]<0 for k in ('tick','resume','until'))):
        raise ValueError('话本连线时刻或状态不符')
    p,w = pair['position'],pair['wire']
    if (type(p) is not list or len(p)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in p)
            or type(w) is not list or len(w)!=4 or any(type(v) is not int for v in w)
            or not 0<=w[2]<2**24 or [round(p[0]),round(p[1]),p[3]]!=[w[0],w[1],w[3]]):
        raise ValueError('话本连线同伴坐标不符')


class SoloLink:
    def __init__(self,m,section,hit_type,skill,band,duration=0):
        self.m,self.r,self.section = m,m.r,section
        self.hit_type,self.skill = hit_type,skill
        self.lo,self.hi = band
        self.duration = duration
        self.title = '心有灵犀' if duration else '相邻连线'
        key = f'{self.r.instance}:{m.token}:pair'
        self.actor = (2<<48)|int.from_bytes(hashlib.sha256(key.encode()).digest()[:6],'big')
        self.shown = None
        self.visible_at = 0

    @property
    def saved(self):
        return self.m.saved.get('pair')

    def remaining(self):
        return max(0,max(self.visible_at+self.duration,self.saved['until'])-self.m.at_ms())

    def geometry(self):
        t = self.saved
        if not t:return None
        sample = self.r._sample()
        if not sample:return None
        p = sample[0]
        return dict(kind='pair',name=self.title,player=list(p),peer=t['position'],hp=t['hp'],
                    low=self.lo,high=self.hi,red=t['red'],distance=round(math.dist(p[:2],t['position'][:2])),
                    remaining=self.remaining() if self.duration else None,broken=bool(t['resume']))

    def text(self):
        t = self.saved
        if not t:return ''
        if t['resume']:return '相邻连线断开，回到盾牌旁等候重连。'
        color = '红线掉血' if t['red'] else '距离安全'
        if self.duration:
            return f'心有灵犀还剩{math.ceil(self.remaining()/1000)}秒，{color}。同伴跟随你，保持3米以内。'
        return f'相邻连线，{color}。和盾旁同伴保持2至3米，越过6米会弹开。'

    def marker(self,kind,after):
        def change(draft):
            draft.travel['instance'][self.section]['pair'] = after
        return self.m.marker(kind,change)

    def start(self,sample,now):
        if self.duration:
            pos = sample[0]
            wire = [round(pos[0]),round(pos[1]),round(sample[1][2]),pos[3]]
        else:
            pos = self.m.point('shield')
            if pos is None:return None
            wire = self.m.link_wire['shield',0]
        d = math.dist(pos[:2],sample[0][:2])
        hp = self.saved['hp'] if self.saved and self.saved['hp'] else 100
        t = dict(position=list(pos),wire=list(wire),hp=hp,tick=now+TICK,resume=0,far=d>BREAK,
                 red=not self.lo<=d<=self.hi,until=now+self.duration if self.duration else 0)
        return self.marker('pair_start',t)

    def hit(self,kind,point,t,now,percent):
        m = self.m
        origin = tuple(self.saved['position'])
        t['hp'] = max(0,t['hp']-percent)
        if not t['hp']:t['resume'] = now+REJOIN
        damage = max(1,self.r.store.state.powers[0][1]*percent//100)
        hit = self.hit_type(m,m.saved['serial'],(m.boss['actor'],),tuple(point),damage,
            skill_id=self.skill,source_actor=m.boss['actor'],at=self.r.clock(),token=m.token,round=m.saved['round'],
            kind=kind,pair_after=t,origin=origin,environment_note=self.title+'单人连线，按气血上限比例结算。')
        from native_juezhi_event_read import capture
        capture(m,hit)
        m.issued = hit
        return self.r._attack(hit.position,environment=hit)

    def poll(self,sample):
        now = self.m.at_ms()
        t = self.saved
        if t is None:
            if 'pair' in self.m.saved:return None
            return self.start(sample,now)
        if self.duration and not self.remaining():return self.marker('pair_end',None)
        if t['resume']:
            if now>=t['resume']:return self.start(sample,now)
            return None
        p,q = sample[0],t['position']
        same = p[3]==q[3] and abs(p[2]-q[2])<=300
        d = math.dist(p[:2],q[:2])
        far = d>BREAK
        red = not (same and self.lo<=d<=self.hi)
        after = dict(t,red=red,far=far)
        if not self.duration and far and not t['far'] and same:
            angle = math.atan2(q[1]-p[1],q[0]-p[0])
            i = round(angle*4/math.pi)%8
            after.update(resume=now+REJOIN,position=list(self.m.point('push',i)),
                         wire=list(self.m.link_wire['push',i]))
            return self.hit('pair_break',p,after,now,5)
        if red!=t['red']:
            after['tick'] = now+TICK
            return self.marker('pair_color',after)
        if now>=max(t['tick'],self.visible_at+TICK):
            after['tick'] = now+TICK
            if self.duration and same and d>100:
                # 跟到上一次实际采样的落脚点，避免在场地外另造高度。
                after.update(position=list(p),wire=[round(p[0]),round(p[1]),round(sample[1][2]),p[3]],red=False,far=False)
            if red:return self.hit('pair_tick',p,after,now,3 if self.duration else 2)
            if after['position']!=q:return self.marker('pair_follow',after)
        if not self.duration and far!=t['far']:return self.marker('pair_distance',after)
        return None

    def effects(self,t):
        if not t or t['resume']:return set()
        player = self.r.mall.actor
        if self.duration:
            marks = {(player,41730),(self.actor,41731)}
            if t['red']:marks.update(((player,41739),(self.actor,41739)))
            return marks
        return {(self.actor,43403 if t['red'] else 43404)}

    def clear(self):
        if self.shown is None:return []
        packets = [build_buff_remove(a,b,b) for a,b in sorted(self.effects(self.shown))]
        packets.append(build_npc_leave(self.actor))
        self.shown = None
        return packets

    def sync(self,kind):
        t,old = self.saved,self.shown
        if not t:return self.clear()
        if old==t:return []
        if kind=='pair_start':self.visible_at = self.m.at_ms()
        packets = []
        wire = t['wire']
        if not old:
            from native_dungeon_wanchunliu import resources
            attrs = resources()['npcs']['20258110']['attributes']
            packets.append(build_npc_spawn(NpcSpawn(self.actor,20258110,*wire[:3],layer=wire[3],name='连线同伴',
                level=int(attrs['nLevel']),hp=(t['hp'],100),camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))))
        else:
            before = old['wire']
            if before!=wire:
                angle = math.atan2(wire[1]-before[1],wire[0]-before[0])
                speed = max(600,round(math.dist(before[:2],wire[:2])*2))
                packets.append(build_npc_move(self.actor,tuple(before),tuple(wire),angle,speed=speed))
            if old['hp']!=t['hp']:packets.append(build_unit_powers(self.actor,hp=(t['hp'],100),dingli=(0,0)))
        prev,wanted = self.effects(old),self.effects(t)
        packets.extend(build_buff_remove(a,b,b) for a,b in sorted(prev-wanted))
        packets.extend(build_buff_add(a,b,self.m.boss['actor'],b,0,run_forever=True) for a,b in sorted(wanted-prev))
        if kind in ('pair_start','pair_color','pair_break') or not old or t['red']!=old['red']:
            packets.extend(self.r._notice(self.text()))
        self.shown = t
        return packets
