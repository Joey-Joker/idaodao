"""普通镇天牢蛇王的夺命伞、黑街之雨和落雷三闪。"""
import copy,math,uuid
from dataclasses import replace
from native_dungeon_hazard import HazardHit
from native_air_fact import project
from native_roll_completion import ROLLS
from native_buff_protocol import build_buff_add,build_buff_remove,build_buff_update
from skill_protocol import build_cast_visual_probe

MAPS=(11512,11520)
ROOTS=(76580,78580)
FLASH_GAP_MS=1000
ROLL_WINDOW=.5
UMBRELLA_ROOT=76648
UMBRELLA_CHILD=76649
UMBRELLA_BUFF=2961
UMBRELLA_CAST=.5
UMBRELLA_DURATION=32
UMBRELLA_REPEAT=9
UMBRELLA_GCD=3
UMBRELLA_RADIUS=400
UMBRELLA_POLICY='offline-shewang-solo-first-idle-p1-repeat9-refresh32-v1'


def attack_options(map_id,boss_id,options):
    if map_id not in MAPS or boss_id!=3:return options
    for option in options:
        if option['skill_id']not in ROOTS:continue
        warning,impact=option['stages']
        option['stages']=(dict(warning,after_ms=FLASH_GAP_MS),
                          dict(warning,after_ms=FLASH_GAP_MS),dict(impact))
        option['source_kind']='document_shewang_three_flash_offline_timing'
    return options


class Shewang:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.closed=False
        self.token=uuid.uuid4().hex;self.round=0
        self.scope=(runtime.instance,runtime.scene,runtime.mall.actor,runtime.context['map_id'])
        self.umbrella=None;self.umbrella_pending=None;self.next_umbrella=0
        self.peer_hp=[100]*4
        self.serial=int(self.token,16)
        self.next_damage=0.
        self.rain=None
        self.rain_count=0
        self.next_rain=None

    def active(self):
        return (not self.closed and self.r.document_mechanics is self
                and self.r.active()and self.r.boss is self.boss
                and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0)

    def project(self, combatant):
        if combatant.actor_id != self.boss['actor'] or self.rain_count >= 2:
            return combatant
        gate = combatant.max_hp // 5
        # 先挂一次伞。进入斩杀后仍可打出伤害和职业标记，两招结束前仅保留一点血。
        floor = gate + (self.round == 0) if combatant.hp > gate else 1
        return replace(combatant, hp_floor=max(combatant.hp_floor, min(combatant.hp, floor)))

    def partners(self, now):
        if self.umbrella is None or now >= self.umbrella['until']:
            return
        x, y, z, layer = self.boss['spawn_physical']
        for index, hp in enumerate(self.peer_hp):
            if hp:
                angle = index*math.pi/2 - (now-self.orbit_start)*math.tau/24
                yield index, (x+1000*math.cos(angle), y+1000*math.sin(angle), z, layer)

    def contacts(self, position):
        now = self.r.clock()
        if not self.active() or not self.boss['aggro']:
            return ()
        if self.boss['hp'][0]*5 <= self.boss['hp'][1]:
            rain = self.rain
            if rain is not None and now >= rain['due'] and position[3] == rain['center'][3]:
                if math.dist(position[:3], rain['center'][:3]) <= rain['radius']:
                    return (self.boss['actor'],)
            return ()
        if now < self.next_damage:
            return ()
        return tuple(i for i, p in self.partners(now)
                     if p[3] == position[3] and math.dist(p[:3], position[:3]) <= UMBRELLA_RADIUS)

    def hurt(self, point, actors, percent, skill, label):
        damage = max(1, self.r.store.state.powers[0][1] * percent // 100)
        return self.r._attack(point, environment=HazardHit(
            self, self.serial, actors, point, damage, skill_id=skill,
            environment_note=label+'按离线最大气血比例结算。'))

    def collide(self, point):
        peers = self.contacts(point)
        if not peers:
            return []
        serial = self.serial
        packets = self.hurt(point, peers, 10*len(peers), 76652, '夺命伞')
        if self.serial != serial:
            for i in peers:
                self.peer_hp[i] -= 10
            packets.extend(self.r._notice('夺命伞相撞，双方受伤，请保持四米以上间距。'))
        return packets

    def escape_pull(self, cast):
        q = self.rain
        if (q is None or not q['wind'] or not q['pull'] or cast['created'] < q['opened']
                or self.r.clock() >= q['due']):
            return []
        q['pull'] = False
        return self.r._notice('已解开风卷狂龙的牵引，继续远离蛇王。')

    def pull(self, position, wire, entry):
        from native_dungeon_control import HitControl, incoming_control_prevented
        q = self.rain
        center = q['center']
        distance = math.dist(position[:3], center[:3])
        if (position[3] != center[3] or abs(position[2]-center[2]) > 300 or not 1 < distance <= 1500
                or incoming_control_prevented(self.r, entry, None, self.r.clock())):
            q['pull'] = False
            return []
        direction = math.atan2(center[1]-position[1], center[0]-position[0])
        flow = (self.r.flow+1) & 65535
        packet = build_cast_visual_probe(76553, self.boss['actor'], flow,
            routine=0x101, caster_direction=direction, target=self.r.mall.actor)
        control = HitControl(self.r.document_control, (self.r.instance, id(self.boss), 76553, flow),
                             0, 0, (wire, q['wire']), direction, '风卷狂龙')
        packets = control.feedback([packet])
        self.r.flow = flow
        q['pull'] = False
        return packets

    def black_rain(self, sample, now, entry, blocked):
        point, wire = sample
        q = self.rain
        if q is None:
            if self.next_rain is None:
                self.next_rain = now+1
            if blocked or now < max(self.next_rain, self.boss['next_attack']):
                return []
            self.r._cancel_walk_query()
            wind = self.rain_count % 2 == 1
            self.rain = dict(wind=wind, pull=wind, opened=now, due=now+3,
                             center=self.boss['physical'] if wind else point,
                             wire=self.boss['wire'] if wind else wire, radius=500 if wind else 400)
            return self.r._notice('风卷狂龙，立即解控或离开十五米牵引范围，避开脚下爆发。' if wind else
                                  '辰星坠已锁定，三秒内离开落点。')
        if now < q['due']:
            if q['pull'] and now >= q['opened']+1.5:
                return self.pull(point, wire, entry)
            return []
        packets = []
        contacts = self.contacts(point)
        if contacts:
            serial = self.serial
            packets = (self.hurt(point, contacts, 25, 76556, '风卷狂龙') if q['wind'] else
                       self.hurt(point, contacts, 35, 76595, '辰星坠'))
            if self.serial == serial:
                return packets
        self.rain_count += 1
        self.rain = None
        self.next_rain = self.r.clock()+4
        return packets

    def snapshot(self):
        if not self.active() or not self.boss['aggro']:
            return None
        sample = self.r._sample()
        if not sample:
            return None
        now = self.r.clock()
        sites = []
        if self.boss['hp'][0]*5 > self.boss['hp'][1] and self.umbrella and now < self.umbrella['until']:
            for i, point in self.partners(now):
                sites.append(dict(key=f'peer{i}', label=f'伞{i+1} · {self.peer_hp[i]}%',
                                  position=point, radius=UMBRELLA_RADIUS, kind='red'))
            text = '夺命伞，四名同伴顺时针绕行。保持四米以上间距，碰撞双方每秒受伤。'
        elif self.rain:
            q = self.rain
            label = '风卷狂龙' if q['wind'] else '辰星坠'
            if q['pull']:
                sites.append(dict(key='pull', label='牵引', position=q['center'], radius=1500, kind='yellow'))
            sites.append(dict(key='impact', label=label, position=q['center'], radius=q['radius'], kind='red'))
            text = f'{label}还剩{max(0,q["due"]-now):.1f}秒。'
            text += '立刻解控或走出黄色牵引圈，远离红圈。' if q['pull'] else '离开红圈。'
        else:
            return None
        return dict(kind='shewang', title='蛇王', text=text, operations=[],
                    geometry=dict(kind='shewang', player=sample[0], sites=sites, guidance=text))

    def open_stage(self,job,position):
        if job['root']not in ROOTS:return None,[]
        return None,self.r._notice(('落雷第一闪：预警，不造成伤害。',
            '落雷第二闪：下一闪结算，请准备跳跃或翻滚。',
            '落雷第三闪！')[job['index']])

    def _rolled(self):
        r=self.r;entry=getattr(r.c.active[0],'entry_skills',None)
        if entry is None:return False
        for key,cast in r.casts.items():
            if key[0]not in ROLLS or not cast['charged']or not cast['accepted']:continue
            if (cast['instance']!=r.instance or cast['scene']!=r.scene
                or cast.get('entry_controller')!=id(entry)
                or cast.get('entry_generation')!=entry.generation):continue
            for raw,phase in entry.issued.items():
                if (phase['root']!=key[0]or phase['flow']!=key[1]or phase['kind']!='default'
                    or not phase.get('done')or entry.authorize(raw)is not phase):continue
                at=phase.get('ground_roll_committed_at')
                if at is None or phase['ground_roll_scope']!=entry.scope:continue
                receipt=f'entry:{cast["entry_prefix"]}:{phase["ordinal"]}:{phase["skill"]}'
                if receipt in r.context['casts']and 0<=r.clock()-at<=ROLL_WINDOW:return True
        return False

    def inside(self,job,position):
        if not job or job['root']not in ROOTS or job['index']!=2:return None
        if not self.active()or self.boss['hp'][0]*100>self.boss['hp'][1]*20:return False
        if self._rolled():return False
        r=self.r;sample=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if sample is not None and project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),sample).get('original_native_is_air')is True:
            return False
        # 留在地面时保留原技能范围、伤害系数和完整职业防御事务。
        return None

    def block(self,job,position,plan):return None
    def _cancel_umbrella(self):
        pending=self.umbrella_pending
        if pending is None:return []
        packet=build_cast_visual_probe(UMBRELLA_CHILD,self.boss['actor'],pending['flow'],
            routine=0x200,caster_direction=pending['direction'])
        self.umbrella_pending=None
        return [packet]

    def _remove_umbrella(self):
        mark=self.umbrella
        if mark is None:return []
        packet=build_buff_remove(mark['target'],UMBRELLA_BUFF,mark['serial'])
        self.umbrella=None
        return [packet]

    def maintain(self):
        r=self.r;b=self.boss;now=r.clock()
        if not self.active():return self.cleanup()
        if self.scope!=(r.instance,r.scene,r.mall.actor,r.context['map_id']):return self.cleanup()
        if not b['aggro'] or b['hp'][0]*5>b['hp'][1]:
            self.rain=None
            self.next_rain=None
        if not b['aggro'] or b['hp'][0]*5<=b['hp'][1]:
            return self._cancel_umbrella()+self._remove_umbrella()
        packets=self._remove_umbrella()if self.umbrella is not None and now>=self.umbrella['until']else []
        if self.umbrella_pending is not None and r._sample()is None:packets.extend(self._cancel_umbrella())
        return packets

    def poll(self):
        packets=self.maintain();r=self.r;b=self.boss;now=r.clock()
        if packets:return packets
        if not self.active() or not b['aggro']:return packets
        sample=r._sample()
        if sample is None:return packets
        position=sample[0];origin=b['physical']
        leash=max(3000,int(b['row']['original_definition']['attributes'].get('nChaseRange',8000)))
        if math.dist(position[:3],b.get('leash_center',b['spawn_physical'])[:3])>leash:
            return self._cancel_umbrella()
        storm=b['hp'][0]*5<=b['hp'][1]
        if not storm:
            if self.umbrella is not None:
                packets=self.collide(position)
                if packets or not self.active():return packets
            if self.umbrella_pending is None and now<max(self.next_umbrella,b['next_attack']):return packets
        entry=getattr(r.c.active[0],'entry_skills',None)
        from native_career_target_runtime import blocks_ai
        from native_zhenwu_visual_resources import npc_shangshan_skill_out
        from native_all_dungeon_attacks import damage_catalog,_geometry,inside_npc_shape
        blocked=(b['step']is not None or b.get('battle_sequence')is not None
            or r.intros is not None and r.intros.blocked(b['row']['boss_id'])
            or entry is not None and entry.controlled(b['actor'],include_npc_suppression=False)
            or blocks_ai(r,entry,b['actor'])
            or npc_shangshan_skill_out(b,damage_catalog()['nodes'][str(UMBRELLA_ROOT)],now)[0]=='All')
        if storm:
            return self.black_rain(sample,now,entry,blocked)
        pending=self.umbrella_pending
        if pending is not None and b.get('career_control_until',0)>pending['opened']:blocked=True
        if blocked:return packets+self._cancel_umbrella()
        direction=math.atan2(position[1]-origin[1],position[0]-origin[0])
        if not inside_npc_shape(_geometry(UMBRELLA_ROOT),origin,position,direction):
            return packets+self._cancel_umbrella()
        if self.umbrella_pending is None:
            flow=(r.flow+1)&65535
            visual=build_cast_visual_probe(UMBRELLA_CHILD,b['actor'],flow,routine=0x21,
                caster_direction=direction,target=r.mall.actor)
            r._cancel_walk_query()
            r.flow=flow
            self.umbrella_pending=dict(opened=now,due=now+UMBRELLA_CAST,direction=direction,flow=flow)
            return [*packets,visual]
        pending=self.umbrella_pending
        if now<pending['due']:return packets
        mark=self.umbrella
        serial=(r.shewang_buff_serial+1)&0xffffffff if mark is None else mark['serial']
        target=r.mall.actor
        visual=build_cast_visual_probe(UMBRELLA_CHILD,b['actor'],pending['flow'],routine=0x101,
            caster_direction=pending['direction'],target=target)
        finish=build_cast_visual_probe(UMBRELLA_CHILD,b['actor'],pending['flow'],routine=0x400,
            caster_direction=pending['direction'],target=target)
        buff=(build_buff_add(target,UMBRELLA_BUFF,target,serial,UMBRELLA_DURATION*1000,layers=1)
              if mark is None else build_buff_update(target,UMBRELLA_BUFF,serial,UMBRELLA_DURATION*1000,layers=1))
        receipt=f'shewang-umbrella:{self.token}:{self.round}:{target}'
        draft=copy.deepcopy(r.store.state)
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        def installed():
            committed=r.clock()
            if mark is None:
                r.shewang_buff_serial=serial
                self.orbit_start=committed
            self.umbrella=dict(target=target,serial=serial,until=committed+UMBRELLA_DURATION)
            self.umbrella_pending=None;self.next_umbrella=committed+UMBRELLA_REPEAT;self.round+=1
            b['next_attack']=max(b['next_attack'],pending['opened']+UMBRELLA_GCD)
        r._commit(draft,after_store=installed)
        r.emit('dungeon_shewang_umbrella',instance=r.instance,receipt=receipt,target=target,
            buff=UMBRELLA_BUFF,serial=serial,refresh=mark is not None,policy=UMBRELLA_POLICY,
            challenge_carrier_reused=r.context['map_id']==11517,multiplayer_damage_implemented=False)
        return [*packets,visual,finish,buff]

    def cleanup(self):
        self.closed=True
        self.rain=None
        return [*self._cancel_umbrella(),*self._remove_umbrella(),
                *self.r._interrupt_boss_stage(self.boss,self.r.clock())]
