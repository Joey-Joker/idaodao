"""挑战大宫主。以文档两条血线触发，五韵凝霜读条结束时检查冰封同伴遮挡。"""
import copy
from dataclasses import dataclass, replace
import hashlib
import math

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_damage import POLICY, quote_npc_attack
from native_dungeon_units import position as npc_position
from native_dungeon_yaoyue_cold import FREEZE
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe


CHALLENGE = 202582
WINDUP, IMPACT, READ_MS = 20260410, 20260411, 11000
COMPANION, COVER_RADIUS = 20258110, 100
DAMAGE = {'nodes': {str(IMPACT): {
    'fields': {'m_eLifeDamageType': 8, 'm_fLifeDamageFactor': 24.0},
    'selection': {'range': math.hypot(9999, 3000)},
}}}


def validate_saved(state, context):
    if (context['map_id'] != CHALLENGE or type(state) is not dict or set(state) != {'earned','done','cast'}
            or type(state['earned']) is not int or type(state['done']) is not int
            or not 0 <= state['done'] <= state['earned'] <= 2):
        raise ValueError('极寒侵袭轮次不符')
    cast = state['cast']
    if cast is None:
        return
    if (state['done'] == state['earned'] or type(cast) is not dict
            or set(cast) != {'due','decoy','partner','fake','ice'}
            or type(cast['due']) is not int or cast['due'] < READ_MS
            or any(type(cast[k]) is not int or cast[k] <= 0 for k in ('decoy','partner'))
            or cast['decoy'] == cast['partner'] or str(cast['decoy']) not in context['hp']):
        raise ValueError('极寒侵袭读条或分身不符')
    for key in ('fake','ice'):
        p = cast[key]
        if (type(p) is not list or len(p) != 5 or any(type(v) not in (float,int) or not math.isfinite(v) for v in p)
                or any(type(p[i]) is not int for i in (0,1,3,4)) or not 0 <= p[4] < 2**24):
            raise ValueError('极寒侵袭落点不符')


def stage(context, hp, alive):
    if context['map_id'] != CHALLENGE:
        return
    saved = context['yaoyue']
    if not alive or not hp[0]:
        discard(context)
        return
    earned = sum(hp[0]*100 <= threshold*hp[1] for threshold in (90,60))
    if earned:
        q = saved.setdefault('winter', dict(earned=0, done=0, cast=None))
        q['earned'] = max(q['earned'], earned)


def discard(context):
    s = context['yaoyue'].pop('winter', None)
    if s and s['cast']:
        context['hp'].pop(str(s['cast']['decoy']), None)


def finish(context):
    s = context['yaoyue']['winter']
    del context['hp'][str(s['cast']['decoy'])]
    s.update(done=s['done']+1, cast=None)


def sheltered(source, cover, player):
    if (source[3] != cover[3] or player[3] != cover[3] or abs(cover[2]-player[2]) > 300):
        return False
    vx, vy = cover[0]-source[0], cover[1]-source[1]
    px, py = player[0]-cover[0], player[1]-cover[1]
    length = math.hypot(vx, vy)
    return (length > 0 and vx*px + vy*py > 0
            and abs(vx*py - vy*px) <= COVER_RADIUS*length)


@dataclass(frozen=True)
class IceStrike:
    controller: object
    due: int
    receipt: str
    origin: tuple
    safe: bool

    skill_id = ordinary_skill = IMPACT

    @property
    def source(self):
        return self.controller.m.boss

    @property
    def actors(self):
        return (self.source['actor'],)

    def validate(self):
        w = self.controller
        if (w.strike is not self or not w.m.active() or w.saved['cast']['due'] != self.due
                or self.due > w.m.wall_ms()):
            raise ValueError('极寒侵袭场次或截止时刻不符')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        caster = replace(r._npc(self.source), position=self.origin, learned_skills=(IMPACT,))
        plan = quote_npc_attack(IMPACT, caster, defender, policy=POLICY, rng=r.rng,
                                catalog_data=DAMAGE, aggregate_combo=False, incoming=incoming,
                                incoming_modifiers=incoming_modifiers, now=r.clock())
        plan.update(document_receipt=self.receipt, hazard_actors=self.actors)
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('五韵凝霜伤害缺少回执')


class Winter:
    def __init__(self, m):
        self.m, self.r = m, m.r
        self.query = self.fake = self.strike = self.shown = None

    @property
    def saved(self):
        return self.m.saved.get('winter')

    def floor(self):
        return int(self.r.context['map_id'] == CHALLENGE and (not self.saved or self.saved['done'] < 2))

    def origin(self):
        return npc_position(self.m.boss,self.r.clock())[0]

    def ground(self):
        q = self.saved
        if self.query is None:
            x,y,_,layer = self.origin()
            cx,cy = self.m.boss['spawn_physical'][:2]
            # 向场内布置。出生点附近两轮交替东西两侧。
            angle = math.atan2(cy-y,cx-x) if math.hypot(cx-x,cy-y)>500 else math.pi*q['done']
            dx,dy = math.cos(angle), math.sin(angle)
            points = [dict(key='ice',x=round(x+450*dx),y=round(y+450*dy),layer=layer),
                      dict(key='fake',x=round(x+450*dx-600*dy),y=round(y+450*dy+600*dx),layer=layer)]
            self.query = self.r.terrain.request(self.r.scene,self.m.actor,CHALLENGE,points,self.m.boss['wire'][2])
            return []
        answer = self.r.terrain.take(self.query)
        if answer is None:
            return []
        self.query = None
        if answer.get('timeout') or answer['scene'] != self.r.scene or not all(p['ok'] for p in answer['points']):
            return []
        layer = self.m.boss['spawn_physical'][3]
        positions = {p['key']:[p['x'],p['y'],p['physical_z'],layer,round(p['wire_z'])] for p in answer['points']}
        key = f'yaoyue:{self.r.instance}:{self.m.saved["attempt"]}:winter:{q["done"]}'
        actors = [(2<<48)|int.from_bytes(hashlib.sha256((key+kind).encode()).digest()[:6],'big')
                  for kind in ('fake','ice')]
        draft = copy.deepcopy(self.r.store.state)
        ctx = draft.travel['instance']
        ctx['hp'][str(actors[0])] = list(self.m.boss['hp'])
        ctx['yaoyue']['winter']['cast'] = dict(decoy=actors[0],partner=actors[1],
            due=self.m.wall_ms()+READ_MS,**positions)
        return self.r._commit(draft) + self.show()

    def show(self):
        cast = self.saved['cast']
        boss = self.m.boss
        actor,partner = cast['decoy'],cast['partner']
        x,y,z,layer,wz = cast['fake']
        p = (x,y,z,layer)
        wire = (x,y,wz,layer)
        hp = tuple(self.r.context['hp'][str(actor)])
        self.fake = dict(actor=actor, row=boss['row'], hp=hp, dingli=boss['dingli'],
            physical=p, wire=wire, spawn_physical=p, spawn_wire=wire, visible=True, enemy=True,
            service=False, target_is_boss=False, aggro=False, phase=0, step=None, next_attack=0,
            last_move=self.r.clock(), skill_ready={}, skill_index=0, owned_facing_radians=0.,
            owned_facing_verified=True, owned_facing_origin='LOCAL static direction')
        self.r.dungeon_units[actor] = self.fake
        ix,iy,_,_,iwz = cast['ice']
        packets = [build_npc_spawn(NpcSpawn(actor,boss['row']['template_id'],x,y,wz,layer=layer,
                            name=boss['row']['name'],level=boss['row']['level'],hp=hp,camp=9,nature=2)),
                   build_npc_spawn(NpcSpawn(partner,COMPANION,ix,iy,iwz,layer=layer,name='冰封同伴',level=155)),
                   build_buff_add(partner,FREEZE,boss['actor'],FREEZE,max(1,cast['due']-self.m.wall_ms()))]
        self.shown = dict(partner=partner, flows={})
        for source in (actor,boss['actor']):
            self.r.flow = (self.r.flow+1)&65535
            self.shown['flows'][source] = self.r.flow
            packets.append(build_cast_visual_probe(WINDUP,source,self.r.flow,routine=0x21))
        return packets+self.r._notice(f'极寒侵袭第{self.saved["done"]+1}轮。认准真身，在冰封同伴身后躲避五韵凝霜。')

    def clear(self, *, resolved=False, leave_fake=True):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query)
            self.query = None
        self.strike = None
        if not self.shown:
            return []
        actor,partner = self.fake['actor'],self.shown['partner']
        packets = [build_cast_visual_probe(WINDUP,source,flow,routine=0x400 if resolved and source!=actor else 0x200)
                   for source,flow in self.shown['flows'].items()]
        packets += [build_buff_remove(partner,FREEZE,FREEZE),build_npc_leave(partner)]
        if leave_fake:
            packets.append(build_npc_leave(actor))
        self.r.dungeon_units.pop(actor)
        self.fake = self.shown = None
        return packets

    def poll(self,point):
        q = self.saved
        if not q or q['done'] == q['earned']:
            return self.clear()
        cast = q['cast']
        if not cast:
            return self.ground()
        packets = [] if self.shown else self.show()
        if self.m.wall_ms() < cast['due'] or point is None:
            return packets
        if self.strike is None:
            origin = self.origin()
            receipt = f'yaoyue:{self.r.instance}:{self.m.saved["attempt"]}:ice:{q["done"]}:{cast["due"]}'
            self.strike = IceStrike(self,cast['due'],receipt,origin,sheltered(origin,cast['ice'],point))
        hit = self.strike
        if hit.safe:
            draft = copy.deepcopy(self.r.store.state)
            ctx = draft.travel['instance']
            finish(ctx)
            ctx['casts'] = (ctx['casts']+[hit.receipt])[-256:]
            packets += self.r._commit(draft)
            packets += self.r._notice('冰封同伴挡下了五韵凝霜。')
        else:
            # 重试保留到点时的遮挡判定，职业受击仍须使用本次玩家采样。
            packets += self.r._attack(point,environment=hit)
            if hit.receipt not in self.r.context['casts']:
                return packets
        self.r.emit('dungeon_yaoyue_ice', receipt=hit.receipt, sheltered=hit.safe)
        return packets+self.clear(resolved=True)

    def geometry(self):
        q = self.saved
        if not q or not q['cast']:
            return None
        sample = self.r._sample()
        if sample is None:
            return None
        cast = q['cast']
        p,source,ice = sample[0],self.origin(),cast['ice'][:4]
        safe = sheltered(source,ice,p)
        remaining = max(0,cast['due']-self.m.wall_ms())
        sites = [dict(key='partner',position=ice,radius=COVER_RADIUS,kind='next',label='冰封同伴'),
                 dict(key='real',position=source,radius=110,kind='red',label='真身'),
                 dict(key='fake',position=cast['fake'][:4],radius=110,kind='column',label='幻影')]
        if remaining > 3000:
            for site in sites[1:]:
                site.update(kind='column',label='大宫主')
        return dict(kind='winter',sites=sites,player=p,safe=safe,remaining_ms=remaining,
                    guidance=f'极寒侵袭 {q["done"]+1}/2 · {remaining/1000:.1f}秒 · '+
                    ('已被同伴遮挡' if safe else '让冰封同伴站在你和真身之间'))
