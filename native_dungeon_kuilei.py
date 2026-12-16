"""傀儡杀场。十三号投食，清道者和杀戮者召唤并预告落点。"""
import copy
from dataclasses import replace
import math
import time
from uuid import uuid4

from native_all_dungeon_content import kuilei_arena
from native_dungeon_failure import prepare as prepare_failure, commit as commit_failure
from native_dungeon_hazard import HazardHit
from native_dungeon_packets import build_unit_dead, build_unit_powers
from native_dungeon_units import prepare_death, position
from native_dungeon_zhangjing import auxiliary_node, spawn_packets
from npc_protocol import build_npc_leave


FOOD_HP = 50000
TABLE_RANGE = 300
AREA = 400
CONTACT = 700


def near(a,b,radius):
    return a[3] == b[3] and math.dist(a[:3],b[:3]) <= radius


class KuileiArena:
    def __init__(self,runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.stage = self.boss['row']['boss_id']
        self.center = self.boss['spawn_physical']
        self.token = uuid4().hex
        self.serial = int(self.token,16)
        self.next_damage = 0.
        self.closed = False
        self.pending = self.warning = None
        self.summoned = self.resolved = False
        self.next_wave = self.next_attack = self.next_contact = 0.
        self.units = {}
        self.tables = kuilei_arena()['tables']
        self.cut = self.boss['hp'][1]*9//10

    def active(self):
        return (not self.closed and self.r.active() and self.r.document_mechanics is self
                and self.r.boss is self.boss and self.boss['hp'][0] > 0
                and self.r.store.state.powers[0][0] > 0)

    def block(self,job,player,plan):
        return None

    def feeding(self):
        return self.stage == 1 and self.boss['hp'][0] <= self.cut

    def project(self,c):
        if c.actor_id != self.boss['actor']:
            return c
        if self.stage == 1:
            # 首击只能压到90%，其后仅投食直接结算。
            return replace(c,hp_floor=max(c.hp_floor,min(self.cut,c.hp)))
        if not self.summoned or not self.resolved:
            return replace(c,hp_floor=max(c.hp_floor,1))
        return c

    def meal(self):
        done = (self.cut-self.boss['hp'][0])//FOOD_HP
        errors = self.r.context.get('kuilei_errors',0)
        return self.tables[(self.r.instance+done)%3],done+errors,errors

    def at_table(self,player,t):
        return (player[3] == self.center[3] and abs(player[2]-self.center[2]) <= 300
                and math.hypot(player[0]-t['x'],player[1]-t['y']) <= TABLE_RANGE)

    def interact(self,command):
        r,b = self.r,self.boss
        sample = r._sample()
        if not self.active() or not self.feeding() or not sample:
            raise ValueError('十三号当前不在投食阶段')
        wanted,turn,errors = self.meal()
        chosen = next((t for t in self.tables if command['operation']==f"kuilei:{t['slot']}"),None)
        if (command['mechanic_token'] != self.token or command['mechanic_round'] != turn
                or not chosen or not self.at_table(sample[0],chosen)):
            raise ValueError('投食轮次或站位已变化，请靠近本轮餐桌。')
        receipt = f'kuilei:{self.token}:{turn}:{chosen["slot"]}'
        wrong = chosen != wanted
        if wrong and errors == 3:
            return commit_failure(prepare_failure(r,self,receipt,'十三号第四次错投，全场失败'))
        draft = copy.deepcopy(r.store.state)
        ctx = draft.travel['instance']
        ctx['casts'] = (ctx['casts']+[receipt])[-256:]
        if wrong:
            ctx['kuilei_errors'] = errors+1
            return r._commit(draft)+r._notice(f'错投 {errors+1}/4，十三号还要{wanted["label"]}。')
        hp = ctx['hp'][str(b['actor'])]
        hp[0] = max(0,hp[0]-FOOD_HP)
        if not hp[0]:
            rng = copy.deepcopy(r.rng)
            prepare_death(r,draft,b,rng)
        packets = r._commit(draft)
        b['hp'] = tuple(hp)
        packets.append(build_unit_powers(b['actor'],hp=b['hp']))
        if not hp[0]:
            r.rng.setstate(rng.getstate())
            r.next_stage = r.clock()+3
            packets.append(build_unit_dead(b['actor'],timestamp=int(time.time())))
            return packets+r._notice('十三号已击败。')
        return packets+r._notice('投食成功，气血减少五万。下一份要'+self.meal()[0]['label']+'。')

    def summon(self,now):
        r = self.r
        if now < self.next_wave:
            return []
        if self.pending is None:
            limit = 1 if self.stage==1 else 3
            slot = next((i for i in range(limit) if i not in self.units or not self.units[i]['hp'][0]),None)
            if slot is None:
                return []
            x,y,_,layer = self.center
            dx,dy = ((550,0),(-550,0),(0,550))[slot]
            point = dict(key='minion',x=x+dx,y=y+dy,layer=layer)
            ticket = r.terrain.request(r.scene,r.mall.actor,10127,[point],self.boss['spawn_wire'][2])
            if ticket is not None:
                self.pending = dict(id=ticket,slot=slot,expires=now+3,answer=None)
            return []
        q = self.pending
        if q['answer'] is None:
            q['answer'] = r.terrain.take(q['id'])
        result = q['answer']
        if result is None and now < q['expires']:
            return []
        if (result is None or result['scene']!=r.scene or len(result['points'])!=1
                or not result['points'][0]['ok'] or result['points'][0]['key']!='minion'):
            r.terrain.cancel_height(q['id'])
            self.pending = None
            self.next_wave = now+1
            return []
        p = result['points'][0]
        attrs = kuilei_arena()['minion']['attributes']
        hp = int(attrs['nMAX_HP'])
        slot = q['slot']
        actor = (2<<48) | (uuid4().int & ((1<<48)-1))
        spec = dict(actor=actor,key=f'puppet{slot}',kind='puppet',template=int(attrs['dwNpcID']),
                    position=(p['x'],p['y'],p['physical_z'],p['layer']),
                    wire=(round(p['x']),round(p['y']),round(p['wire_z']),p['layer']))
        node = auxiliary_node(spec,attrs,(hp,hp),now)
        node.update(visible=True,enemy=True,control_immune=False,control_immune_source=None)
        node['row']['boss_id'] = self.stage
        draft = copy.deepcopy(r.store.state)
        ctx = draft.travel['instance']
        prior = self.units.get(slot)
        packets = []
        if prior:
            old = prior['actor']
            ctx['hp'].pop(str(old))
            ctx['dead'].remove(old)
            if prior['visible']:
                packets.append(build_npc_leave(old))
        ctx['hp'][str(actor)] = [hp,hp]
        packets += spawn_packets(node)
        r._commit(draft)
        if prior:
            r.dungeon_units.pop(old)
        r.dungeon_units[actor] = self.units[slot] = node
        self.pending = None
        self.summoned = True
        self.next_wave = now+(12 if self.stage==1 else 8)
        return packets+r._notice('傀儡自爆者出现，清掉小怪或远离七米。')

    def contacts(self,player):
        now = self.r.clock()
        if self.warning and now>=self.warning['due']:
            return (self.boss['actor'],) if near(self.warning['center'],player,AREA) else ()
        if self.stage==1 and not self.feeding():
            return (self.boss['actor'],) if near(self.center,player,600) else ()
        return tuple(n['actor'] for n in self.units.values()
                     if n['hp'][0] and near(position(n,now)[0],player,CONTACT))

    def damage(self,player,actors,percent,skill):
        amount = max(1,self.r.store.state.powers[0][1]*percent//100)
        return self.r._attack(player,environment=HazardHit(self,self.serial,actors,player,amount,
                source_actor=actors[0],skill_id=skill,environment_note='傀儡杀场按离线气血比例结算。'))

    def poll(self,player,now):
        r,b = self.r,self.boss
        if not b['aggro']:
            if not near(player,self.center,2000):
                return []
            b['aggro'] = True
        packets = r._phase_packets()
        if self.stage==1 and not self.feeding():
            if now >= self.next_attack and self.contacts(player):
                serial = self.serial
                packets += self.damage(player,(b['actor'],),5,262101)
                if serial!=self.serial:
                    self.next_attack = now+4
            return packets
        if self.stage>1:
            if self.warning and now>=self.warning['due']:
                actors = self.contacts(player)
                if actors:
                    serial = self.serial
                    packets += self.damage(player,actors,20,218524 if self.stage==2 else 276045)
                    if serial==self.serial:
                        return packets
                self.warning = None
                self.resolved = True
                self.next_attack = now+4
                return packets
            if not self.warning and now>=self.next_attack and near(player,self.center,3500):
                self.warning = dict(center=player,due=now+3)
                packets += r._notice('脚下红圈已锁定，三秒内离开四米范围。')
        packets += self.summon(now)
        if now >= self.next_contact:
            actors = self.contacts(player)
            if actors:
                serial = self.serial
                packets += self.damage(player,actors,5*len(actors),276065)
                if serial!=self.serial:
                    self.next_contact = now+2
        return packets

    def snapshot(self):
        if not self.active():
            return None
        sample = self.r._sample()
        if not sample:
            return None
        player = sample[0]
        now = self.r.clock()
        sites = [dict(key=n['key'],label='自爆者',position=position(n,now)[0],radius=CONTACT,kind='yellow')
                 for n in self.units.values() if n['hp'][0]]
        ops = []
        turn = 0
        if self.feeding():
            wanted,turn,errors = self.meal()
            text = f'十三号想吃{wanted["label"]}，靠近餐桌三米内投食。还需{math.ceil(self.boss["hp"][0]/FOOD_HP)}份，错投{errors}/4。'
            for t in self.tables:
                key = f"kuilei:{t['slot']}"
                sites.append(dict(key=key,label=t['label'],position=(t['x'],t['y'],*self.center[2:]),
                                  radius=TABLE_RANGE,kind='green' if t==wanted else 'column'))
                ops.append(dict(id=key,label='投喂'+t['label'],enabled=self.at_table(player,t)))
        elif self.stage==1:
            text = '正常攻击十三号，90%气血开始投食。'
        else:
            text = '优先清掉傀儡自爆者，避开脚下红圈。'
            if self.warning:
                sites.append(dict(key='area',label='落点',position=self.warning['center'],radius=AREA,kind='red'))
                text += f'红圈还剩{max(0,self.warning["due"]-now):.1f}秒。'
        return dict(token=self.token,round=turn,title=self.boss['row']['name'],text=text,operations=ops,
                    geometry=dict(kind='kuilei',player=player,sites=sites,guidance=text))

    def cleanup(self,*,send_leave=True):
        self.closed = True
        if self.pending and self.pending['answer'] is None:
            self.r.terrain.cancel_height(self.pending['id'])
        self.pending = self.warning = None
        packets = []
        for node in self.units.values():
            if node['visible']:
                node['visible'] = False
                if send_leave:
                    packets.append(build_npc_leave(node['actor']))
        return packets
