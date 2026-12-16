"""鏖战郡王府赵允弼：副将同步击杀、交替箭雨、半场灭杀绝。"""
from dataclasses import dataclass, replace
from functools import lru_cache
import copy
import math
import re
from uuid import uuid4

from native_all_dungeon_content import PATH as CONTENT
from native_dungeon_hazard import HazardHit
from native_dungeon_packets import build_unit_powers
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe

BOSSES = {10894: 20907214, 10898: 20907033, 10896: 20907133}
SAVE_VERSION = 252
GENERAL_IDS = (924, 925, 926)
# DesignerStats 的 924–926；原始 NPC 属性来自对应保留片段。
GENERALS = {
    10894: ((20907254,184672356,181149,329980),(20907255,184677600,179840,331116),(20907256,184682844,182456,331129)),
    10898: ((20907181,184428747,181149,329980),(20907182,184433994,179840,331116),(20907183,184439241,182456,331129)),
    10896: ((20907184,184444488,181145,329965),(20907185,184449718,179830,331089),(20907186,184454948,182434,331058)),
}
DOCUMENT_HP = (160000, 130000, 100000)
GENERAL_MELEE = 72025
SYNC_WINDOW = 8.0
INNER = 800
OUTER = 1750
HEIGHT = 300
RAIN_FIRST = 8.0
RAIN_INTERVAL = 12.0
RAIN_WINDUP = 2.0
EXECUTE_HP = 25
EXECUTE_WINDUP = 2.5


def validate_state(context):
    from native_dungeon_runtime import actor_id
    data = context['zhaoyunbi']
    if (context['map_id'] not in BOSSES or context['phase'] != 'active'
            or type(data) is not dict or data.keys() != {'deadline_ms', 'rain_outer', 'executed'}):
        raise ValueError('无效赵允弼场次状态')
    deadline = data['deadline_ms']
    if type(deadline) is not int or not 0 <= deadline < 2**63:
        raise ValueError('无效副将同步截止时间')
    if type(data['rain_outer']) is not bool or type(data['executed']) is not bool:
        raise ValueError('无效赵允弼机关进度')
    ids = tuple(actor_id(context['id'], i) for i in GENERAL_IDS)
    hp = context['hp']
    if any(str(actor) not in hp or hp[str(actor)][1] <= 0
           or (hp[str(actor)][0] == 0) != (actor in context['dead']) for actor in ids):
        raise ValueError('赵允弼副将血量与击倒记录不符')
    fallen = sum(actor in context['dead'] for actor in ids)
    if bool(deadline) != (0 < fallen < len(ids)) or (data['executed'] and fallen != len(ids)):
        raise ValueError('赵允弼副将同步进度不符')


@lru_cache(maxsize=9)
def _attributes(template, offset):
    file = CONTENT.parent/'all_sources'/f'all_npc_{template}_{offset}.fragment.xml'
    attrs = dict(re.findall(r'(\w+)="([^"]*)"', file.read_text(encoding='utf8')))
    if int(attrs['dwNpcID']) != template:
        raise ValueError('赵允弼副将模板与原资源不符')
    return attrs


@dataclass(frozen=True)
class ZhaoHit(HazardHit):
    kind: str = 'rain'

    @property
    def receipt(self):
        m = self.controller
        return f'zhaoyunbi:{m.r.instance}:{m.token}:{self.serial}:{self.kind}'

    def validate(self):
        m = self.controller
        if m.r.document_mechanics is not m or not m.active() or self.serial != m.serial:
            raise ValueError('赵允弼来袭不属于当前战斗')
        if self.actors != (self.source_actor,) or not m.contact(self.kind,self.position,self.source_actor):
            raise ValueError('赵允弼来袭范围或单位已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        plan = super().quote(defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        if self.ordinary_skill:
            plan['notes'] = [*plan['notes'], '副将使用原AI收录的72025与原属性结算。']
        else:
            plan['notes'] = ['赵允弼按离线补充的范围及最大气血比例结算。']
        return plan

    def stage(self, context):
        if self.kind != 'basic':
            self.controller.complete_cast(context, self.kind)

    def committed(self):
        m = self.controller
        if self.receipt not in m.r.context['casts']:
            raise ValueError('赵允弼来袭尚未提交')
        m.serial += 1


class Zhaoyunbi:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.mid = runtime.context['map_id']
        if self.boss['row']['template_id'] != BOSSES[self.mid]:
            raise ValueError('赵允弼首领模板与原资源不符')
        from native_dungeon_runtime import actor_id
        self.ids = tuple(actor_id(runtime.instance,i) for i in GENERAL_IDS)
        self.nodes = {}
        self.token = uuid4().hex
        self.pending = None
        self.spawn_retry = 0.
        self.unlocked = self.cleared
        self.serial = 1
        self.rain_roots = (72601,72604) if self.mid == 10896 else (72287,72290)
        self.rain_next = None
        self.cast = None

    @property
    def cleared(self):
        return all(actor in self.r.context['dead'] for actor in self.ids)

    @property
    def saved(self):
        return self.r.context['zhaoyunbi']

    def wall_ms(self):
        return round(self.r.store.wall_clock()*1000)

    def active(self):
        r = self.r
        return (r.active() and r.boss is self.boss and self.boss['hp'][0]>0
                and r.store.state.powers[0][0]>0)

    def open_stage(self,job,position):
        return None, []

    def inside(self,job,position):
        if job is None:
            return True
        stage = job['stages'][job['index']]
        return not stage['cast_ms'] or self.r.attack_provider.inside_windup(
            stage['skill_id'],self.boss['physical'],position,job['direction'])

    def block(self,job,position,plan):
        return None

    def cleanup(self):
        cast = self.cast
        self.cast = None
        self.pending = None
        return [] if cast is None else [build_cast_visual_probe(
            cast['visual'],self.boss['actor'],cast['flow'],routine=0x200,caster_direction=cast['angle'])]

    def clear_saved(self,context):
        context.pop('zhaoyunbi',None)
        context['dead'][:] = [actor for actor in context['dead'] if actor not in self.ids]
        for actor in self.ids:
            context['hp'].pop(str(actor),None)

    def holding(self):
        return not self.cleared or self.cast is not None or self.execute_ready()

    def execute_ready(self):
        hp,maximum = self.boss['hp']
        return (self.cleared and not self.saved['executed']
                and 0<hp<=max(1,maximum*EXECUTE_HP//100))

    def quote(self,skill,attacker,defender,*,policy,rng,now,**kwargs):
        from native_dungeon_damage import quote_npc_attack
        return quote_npc_attack(skill,attacker,defender,policy=policy,rng=rng,
                                catalog_data=self.r._npc_data(),**kwargs)

    def project(self, combatant):
        if combatant.actor_id == self.boss['actor'] and not self.cleared:
            return replace(combatant,hp_floor=combatant.hp)
        if combatant.actor_id in self.nodes and combatant.hp>0:
            deadline = self.saved['deadline_ms']
            if deadline and self.wall_ms()>deadline:
                return replace(combatant,hp_floor=combatant.hp)
        if combatant.actor_id == self.boss['actor'] and not self.saved['executed']:
            floor = max(1,combatant.max_hp*EXECUTE_HP//100)
            return replace(combatant,hp_floor=min(combatant.hp,floor))
        return combatant

    def _make_general(self,i,p):
        template,offset,x,y = GENERALS[self.mid][i]
        attrs = _attributes(template,offset)
        hp = DOCUMENT_HP[i] if self.mid != 10894 else int(attrs['nMAX_HP'])
        dp = int(attrs['nMAX_DINGLI'])
        wire = (x,y,round(p['wire_z']),self.boss['wire'][3])
        ground = (x,y,p['physical_z'],wire[3])
        row = dict(boss_id=924+i,template_id=template,name=attrs['szName'],level=int(attrs['nLevel']),
                   max_hp=hp,skills=[GENERAL_MELEE],original_definition={'attributes':attrs},
                   position=dict(x=x,y=y,z=wire[2],layer=wire[3]))
        actor = self.ids[i]
        health = tuple(self.r.context['hp'].get(str(actor),(hp,hp)))
        return dict(actor=actor,row=row,hp=health,dingli=(int(attrs['nINIT_DINGLI']),dp),
                    physical=ground,wire=wire,spawn_physical=ground,spawn_wire=wire,step=None,aggro=True,
                    phase=0,next_attack=self.r.clock()+1,skill_ready={},skill_index=0,last_move=self.r.clock(),
                    owned_facing_radians=0.,owned_facing_verified=True,enemy=True,visible=health[0]>0,
                    owned_facing_origin='赵允弼原副将出生点')

    @staticmethod
    def _spawn_packets(n):
        row = n['row']
        attrs = row['original_definition']['attributes']
        x,y,z,layer = n['wire']
        spawn = NpcSpawn(n['actor'],row['template_id'],x,y,z,layer=layer,name=row['name'],level=row['level'],
                         hp=n['hp'],camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))
        return [build_npc_spawn(spawn),build_unit_powers(n['actor'],hp=n['hp'],dingli=n['dingli'])]

    def _poll_spawn(self,sample,now):
        r = self.r
        if self.pending is None:
            if now>=self.spawn_retry:
                layer = self.boss['wire'][3]
                layout = [dict(key=f'zyb:{self.token}:{i}',x=x,y=y,layer=layer)
                          for i,(_,_,x,y) in enumerate(GENERALS[self.mid])]
                rid = r.terrain.request(r.scene,r.mall.actor,self.mid,layout,sample[1][2])
                if rid:
                    self.pending = rid,now+4.,layout
                self.spawn_retry = now+1.
            return []
        rid,expires,layout = self.pending
        result = r.terrain.take(rid)
        if result is None:
            if now>=expires:
                self.pending = None
            return []
        if result.get('scene',r.scene) != r.scene:
            self.pending = None
            return []
        points = {p['key']:p for p in result['points'] if p['ok']}
        if any(p['key'] not in points for p in layout):
            self.pending = None
            return []
        nodes = [self._make_general(i,points[p['key']]) for i,p in enumerate(layout)]
        draft = copy.deepcopy(r.store.state)
        ctx = draft.travel['instance']
        if 'zhaoyunbi' not in ctx:
            ctx['zhaoyunbi'] = dict(deadline_ms=0,rain_outer=False,executed=False)
            ctx['hp'].update({str(n['actor']):list(n['hp']) for n in nodes})
            try:
                r._commit(draft)
            except Exception:
                # Terrain results are consumed; release the request so the next poll can obtain fresh ground.
                self.pending = None
                raise
        self.pending = None
        self.nodes = {n['actor']:n for n in nodes}
        r.dungeon_units.update(self.nodes)
        self.rain_next = now+RAIN_FIRST
        packets = [p for n in nodes if n['visible'] for p in self._spawn_packets(n)]
        return packets if self.cleared else [*packets,*r._notice(
            f'赵允弼：击倒三名副将，第一名倒下后须在{SYNC_WINDOW:g}秒内击倒其余两名。')]

    def stage_death(self,context,node):
        if node is self.boss:
            self.clear_saved(context)
        elif node['actor'] in self.ids:
            saved = context['zhaoyunbi']
            deadline = saved['deadline_ms']
            if deadline and self.wall_ms()>deadline:
                raise ValueError('赵允弼副将同步窗口在命中提交前已结束')
            if all(actor in context['dead'] for actor in self.ids):
                saved['deadline_ms'] = 0
            elif not deadline:
                saved['deadline_ms'] = self.wall_ms()+round(SYNC_WINDOW*1000)

    def hit_committed(self,node):
        if node is self.boss:
            if node['hp'][0] <= 0:
                packets = self.cleanup()
                for n in self.nodes.values():
                    if n['visible']:
                        packets.append(build_npc_leave(n['actor']))
                        n['visible'] = False
                return packets
            return []
        if self.unlocked or node['actor'] not in self.nodes or node['hp'][0]>0:
            return []
        r = self.r
        fallen = [actor for actor in self.ids if actor in r.context['dead']]
        if len(fallen) == len(self.ids):
            self.unlocked = True
            self.boss['next_attack'] = r.clock()+1.
            r.emit('dungeon_zhaoyunbi_generals_completed',instance=r.instance)
            return r._notice('赵允弼：三副将同步击倒，本体解除保护。')
        if fallen == [node['actor']]:
            return r._notice(f'赵允弼：{SYNC_WINDOW:g}秒内击倒剩余副将，否则倒下的副将将满血复活。')
        return []

    def _revive(self,now):
        r = self.r
        fallen = [node for node in self.nodes.values() if node['hp'][0]==0]
        draft = copy.deepcopy(r.store.state)
        ctx = draft.travel['instance']
        fallen_ids = {n['actor'] for n in fallen}
        ctx['dead'] = [actor for actor in ctx['dead'] if actor not in fallen_ids]
        for n in fallen:
            ctx['hp'][str(n['actor'])] = [n['hp'][1],n['hp'][1]]
        ctx['zhaoyunbi']['deadline_ms'] = 0
        r._commit(draft)
        packets = []
        for n in fallen:
            n['hp'] = (n['hp'][1],n['hp'][1])
            n['dingli'] = (int(n['row']['original_definition']['attributes']['nINIT_DINGLI']),n['dingli'][1])
            n['next_attack'] = now+1.
            if n['visible']:
                packets.append(build_npc_leave(n['actor']))
            n['visible'] = True
            packets.extend(self._spawn_packets(n))
        r.emit('dungeon_zhaoyunbi_generals_recovered',instance=r.instance,actors=tuple(sorted(fallen_ids)))
        return [*packets,*r._notice('赵允弼：同步击杀超时，倒下的副将已满血复活。')]

    def contact(self,kind,p,actor):
        if kind=='basic':
            node = self.nodes[actor]
            origin = node['physical']
            return node['hp'][0]>0 and p[3]==origin[3] and math.dist(p[:3],origin[:3])<=350
        cast = self.cast
        if cast is None or cast['kind']!=kind or actor!=self.boss['actor']:
            return False
        origin = cast['origin']
        if p[3]!=origin[3] or abs(p[2]-origin[2])>HEIGHT:
            return False
        dx,dy = p[0]-origin[0],p[1]-origin[1]
        distance = math.hypot(dx,dy)
        if kind=='rain':
            return INNER<distance<=OUTER if cast['outer'] else distance<=INNER
        return distance<=OUTER and dx*math.cos(cast['angle'])+dy*math.sin(cast['angle'])>=-1.e-8

    def _begin(self,kind,p,now):
        r = self.r
        r._cancel_walk_query()
        if kind=='rain':
            # 锁定原场地中心，避免本体移动改变已给出的安全站位。
            outer = self.saved['rain_outer']
            root = self.rain_roots[outer]
            self.cast = dict(kind=kind,origin=self.boss['spawn_physical'],outer=outer,due=now+RAIN_WINDUP,
                             visual=root,angle=self.boss['owned_facing_radians'],skill=root+2)
            safe = '距场地中心8米内' if outer else '距场地中心8到17.5米'
            danger = '外圈' if outer else '内圈'
            message = f'赵允弼：箭雨{danger}危险！2秒内移到{safe}。'
        else:
            origin = self.boss['spawn_physical']
            dx,dy = p[0]-origin[0],p[1]-origin[1]
            angle = math.atan2(dy,dx) if dx or dy else self.boss['owned_facing_radians']
            # 72296 属于三图原技能集。只借用动作载体，未认定它是资料技能的原ID。
            self.cast = dict(kind=kind,origin=origin,angle=angle,due=now+EXECUTE_WINDUP,
                             visual=72296,skill=72296)
            message = '赵允弼：灭杀绝！2.5秒后打击锁定方向的半场，绕到对侧或减伤。'
        r.flow=(r.flow+1)&65535
        self.cast['flow'] = r.flow
        return [build_cast_visual_probe(self.cast['visual'],self.boss['actor'],r.flow,routine=0x21,
                                        caster_direction=self.cast['angle']),*r._notice(message)]

    @staticmethod
    def complete_cast(context,kind):
        saved = context['zhaoyunbi']
        if kind=='rain':
            saved['rain_outer'] = not saved['rain_outer']
        else:
            saved['executed'] = True

    def _finish_cast(self,p,now):
        r = self.r
        kind = self.cast['kind']
        actor = self.boss['actor']
        packets = []
        if self.contact(kind,p,actor):
            if kind=='rain':
                ratio = .25 if self.mid==10896 else .18
            else:
                ratio = .80 if self.mid==10896 else .65
            maximum = r.store.state.powers[0][1]
            hit = ZhaoHit(self,self.serial,(actor,),tuple(p),max(1,round(maximum*ratio)),
                          skill_id=self.cast['skill'],source_actor=actor,kind=kind)
            packets = r._attack(p,environment=hit)
            if hit.receipt not in r.context['casts']:
                return packets
        else:
            draft = copy.deepcopy(r.store.state)
            self.complete_cast(draft.travel['instance'],kind)
            r._commit(draft)
        if kind=='rain':
            self.rain_next = now+RAIN_INTERVAL
        cast,self.cast = self.cast,None
        packets += [build_cast_visual_probe(cast['visual'],actor,cast['flow'],routine=0x200,
                                            caster_direction=cast['angle'])]
        self.boss['next_attack'] = max(self.boss['next_attack'],now+1.)
        return packets

    def poll(self):
        if not self.active() or not self.boss['aggro']:
            return []
        r = self.r
        sample = r._sample()
        if sample is None:
            return []
        now = r.clock()
        p = sample[0]
        if not self.nodes:
            return self._poll_spawn(sample,now)
        deadline = self.saved['deadline_ms']
        if deadline and self.wall_ms()>deadline:
            return self._revive(now)
        if self.cast is not None:
            return self._finish_cast(p,now) if now>=self.cast['due'] else []
        if self.boss['step'] is None and self.boss.get('battle_sequence') is None and p[3]==self.boss['physical'][3]:
            if self.execute_ready():
                return self._begin('execute',p,now)
            if now>=self.rain_next:
                return self._begin('rain',p,now)
        if not self.cleared:
            for actor,n in self.nodes.items():
                if now>=n['next_attack'] and self.contact('basic',p,actor):
                    hit = ZhaoHit(self,self.serial,(actor,),tuple(p),0,skill_id=GENERAL_MELEE,
                                  source_actor=actor,ordinary_skill=GENERAL_MELEE,kind='basic')
                    packets = r._attack(p,environment=hit)
                    if hit.receipt in r.context['casts']:
                        n['next_attack'] = now+2.5
                    return packets
        return []
