"""魏无牙的虎、龙、蛇傀儡与四种傀儡的阵亡召鼠。"""
from functools import lru_cache
import json
import math
from pathlib import Path

from native_dungeon_weiwuya_mare import within
from skill_protocol import build_cast_visual_probe


GUARDS = ('tiger', 'dragon', 'snake')
PUPPETS = ('mare', *GUARDS)
BROOD_PREFIX = 'small:puppet:'


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/yihua_weiwuya_puppets.json').read_bytes())


def brood_owner(key):
    if key.startswith(BROOD_PREFIX):
        return key[len(BROOD_PREFIX):].split(':', 1)[0]
    return None


def brood_keys(kind, count):
    return tuple(f'{BROOD_PREFIX}{kind}:{index}' for index in range(count))


def validate_saved(state, map_id):
    rule = resources()
    nodes = state['nodes']
    guards = state.get('guards')
    if guards is not None and (type(guards) is not dict or set(guards) != set(GUARDS)):
        raise ValueError('魏无牙傀儡存档种类不符')
    for kind in GUARDS:
        cast_state = None if guards is None else guards[kind]
        placed = f'{kind}:0' in nodes
        if placed != (cast_state is not None):
            raise ValueError('魏无牙傀儡出招记录与单位不符')
        if not placed:
            continue
        choices = {a['skill'] for a in rule['attacks'][kind]}
        if (type(cast_state) is not dict or set(cast_state) != {'cast', 'ready'}
                or type(cast_state['ready']) is not dict
                or set(cast_state['ready']) - {str(skill) for skill in choices}
                or any(type(due) is not int or due < 0 for due in cast_state['ready'].values())):
            raise ValueError('魏无牙傀儡出招存档不符')
        cast = cast_state['cast']
        if cast is not None and (type(cast) is not dict or set(cast) != {'skill', 'at_ms'}
                or cast['skill'] not in choices or type(cast['at_ms']) is not int or cast['at_ms'] < 0):
            raise ValueError('魏无牙傀儡读条存档不符')
    broods = state.get('broods', {})
    if type(broods) is not dict or set(broods) - set(PUPPETS):
        raise ValueError('魏无牙傀儡召鼠批次不符')
    count = rule['maps'][str(map_id)]['branch']['count']
    expected = set()
    for kind, batch in broods.items():
        if (type(batch) is not dict or set(batch) != {'stage', 'source', 'at_ms'}
                or batch['stage'] not in ('queued', 'hunt', 'finished')
                or type(batch['source']) is not int or batch['source'] <= 0
                or type(batch['at_ms']) is not int or batch['at_ms'] < 0):
            raise ValueError('魏无牙傀儡召鼠阶段不符')
        if batch['stage'] == 'hunt':
            expected.update(brood_keys(kind, count))
    if expected != {key for key in nodes if key.startswith(BROOD_PREFIX)}:
        raise ValueError('魏无牙傀儡召鼠名单不符')
    roar = state.get('dragon_roar')
    if roar is not None and (type(roar) is not dict or set(roar) != {'source', 'end_ms'}
            or any(type(value) is not int or value <= 0 for value in roar.values())):
        raise ValueError('魏无牙龙吼记录不符')


class PuppetGuard:
    def __init__(self, mechanic):
        self.m = mechanic
        self.rule = resources()
        self.mode = self.rule['maps'][str(mechanic.r.context['map_id'])]
        self.attacks = {a['skill']: a for options in self.rule['attacks'].values() for a in options}
        self.cast_installed = {}
        self.brood_installed = {}

    def stage_death(self, ctx, node):
        state = ctx['weiwuya']
        kind = node['kind']
        spec = state['nodes'][node['key']]
        index = PUPPETS.index(kind)
        actor = node['actor']
        actor_rule = self.m.actors[kind]
        if (spec['actor'] != actor or spec['template'] != node['row']['template_id']
                or actor_rule['birth_marker'] != self.mode['branch']['buff_ids'][index]
                or self.rule['death_marker'] not in actor_rule['birth_buffs']
                or ctx['hp'][str(actor)][0] != 0):
            raise ValueError('魏无牙阵亡傀儡身份或召鼠标记不符')
        broods = state.setdefault('broods', {})
        if kind not in broods:
            broods[kind] = dict(stage='queued', source=actor, at_ms=0)

    def brood_until(self, kind):
        batch = self.m.saved['broods'][kind]
        return max(batch['at_ms'], self.brood_installed.get(kind, 0)) + self.rule['brood_ms']

    def spawn_brood(self, kind, at):
        m = self.m
        origin = self.m.actors[kind]['position']
        nearby = sorted(m.mode['points']['small'], key=lambda xy: math.dist(xy, origin))
        keys = brood_keys(kind, self.mode['branch']['count'])
        source = f'brood:{kind}'
        points = [dict(key=key, x=xy[0], y=xy[1], layer=m.boss['physical'][3])
                  for key, xy in zip(keys, nearby)]
        ground = m.ground(source, points, round(m.boss['wire'][2]))
        if ground is None:
            return []

        def change(ctx, state):
            for key, point in ground.items():
                m.stage_node(ctx, state, key, point)
            state['goal'] = None
            state['broods'][kind].update(stage='hunt', at_ms=m.ms(at))

        def install():
            self.brood_installed[kind] = m.ms()
            m.r.emit('wei_puppet_rats_spawned', puppet=kind, source=m.saved['broods'][kind]['source'],
                     skill=self.rule['summon_skill'], template=self.mode['rat'], count=len(keys))
            name = m.actors[kind]['attributes']['szName']
            return m.r._notice(f'{name}阵亡，五只小鼠正追来。')

        return m.marker(f'wei_brood_spawn_{kind}', change, install)

    def poll_broods(self, at):
        m = self.m
        for kind, brood in m.saved.get('broods', {}).items():
            if brood['stage'] == 'queued':
                packets = self.spawn_brood(kind, at)
                if packets:
                    return packets
            elif brood['stage'] == 'hunt':
                keys = brood_keys(kind, self.mode['branch']['count'])
                live = any(m.r.context['hp'][str(m.saved['nodes'][key]['actor'])][0] > 0 for key in keys)
                if live and m.ms(at) < self.brood_until(kind):
                    continue
                from native_dungeon_weiwuya import retire

                def change(ctx, state):
                    retire(ctx, state, keys)
                    state['broods'][kind]['stage'] = 'finished'

                return m.marker(f'wei_brood_finished_{kind}', change)
        return []

    def spawn_guards(self):
        m = self.m
        points = [dict(key=f'{kind}:0', x=spec['position'][0], y=spec['position'][1],
                       layer=m.boss['physical'][3]) for kind, spec in self.mode['guards'].items()]
        ground = m.ground('puppet_guards', points, round(m.boss['wire'][2]))
        if ground is None:
            return []

        def change(ctx, state):
            for key, gp in ground.items():
                m.stage_node(ctx, state, key, gp)
            state['guards'] = {kind: dict(cast=None, ready={}) for kind in GUARDS}

        return m.marker('wei_puppet_guards_arrive', change)

    def windup(self, node, attack, at):
        m, kind = self.m, node['kind']
        skill = attack['skill']

        def change(ctx, state):
            state['guards'][kind]['cast'] = dict(skill=skill, at_ms=m.ms(at))

        def install():
            self.cast_installed[kind] = m.ms()
            m.r.flow = (m.r.flow + 1) & 65535
            return [build_cast_visual_probe(skill, node['actor'], m.r.flow, routine=0x101,
                                            target=m.r.mall.actor)]

        return m.marker(f'wei_puppet_windup_{kind}', change, install)

    def impact_at(self, kind, cast):
        return max(cast['at_ms'], self.cast_installed.get(kind, 0)) + self.attacks[cast['skill']]['cast_ms']

    def can_start(self, node, point, attack, at):
        guard = self.m.saved['guards'][node['kind']]
        ready = guard['ready'].get(str(attack['skill']), 0)
        shape = dict(radius_cm=attack['start_radius_cm'], height_cm=attack['height_cm'])
        return self.m.ms(at) >= ready and within(node, point, shape)

    def eligible(self, node, point, at, skill):
        kind = node['kind']
        attack = self.attacks[skill]
        if not any(option['skill'] == skill for option in self.rule['attacks'][kind]):
            return False
        cast = self.m.saved['guards'][kind]['cast']
        if cast is None:
            return attack['cast_ms'] == 0 and self.can_start(node, point, attack, at)
        return (cast['skill'] == skill and self.m.ms(at) >= self.impact_at(kind, cast)
                and within(node, point, attack))

    def settle(self, state, kind, skill, at_ms):
        guard = state['guards'][kind]
        guard['ready'][str(skill)] = at_ms + self.attacks[skill]['cooldown_ms']
        guard['cast'] = None

    def prepare_hit(self, state, hit, landed, now):
        skill, node = hit.skill_id, hit.source
        self.settle(state, node['kind'], skill, now)
        status = self.attacks[skill]['status']
        if landed and status is not None:
            state['dragon_roar'] = dict(source=node['actor'], end_ms=now + status['duration_ms'])

    def poll(self, point, at):
        m = self.m
        packets = self.poll_broods(at)
        if packets:
            return packets
        guards = m.saved.get('guards')
        if guards is None:
            return self.spawn_guards() if m.boss['aggro'] else []
        for kind, guard in guards.items():
            if guard is None:
                continue
            key = f'{kind}:0'
            actor = m.saved['nodes'][key]['actor']
            if m.r.context['hp'][str(actor)][0] == 0:
                from native_dungeon_weiwuya import retire

                def change(ctx, state):
                    retire(ctx, state, (key,))
                    state['guards'][kind] = None

                return m.marker(f'wei_puppet_defeated_{kind}', change)
            node = m.nodes[actor]
            cast = guard['cast']
            if cast is not None:
                now, skill = m.ms(at), cast['skill']
                if now < self.impact_at(kind, cast):
                    continue
                if self.eligible(node, point, at, skill):
                    return m.hit('puppet_attack', node, point, at, skill=skill)
                return m.marker(f'wei_puppet_evaded_{kind}', lambda ctx, state: self.settle(state, kind, skill, now))
            for attack in self.rule['attacks'][kind]:
                if self.can_start(node, point, attack, at):
                    if attack['cast_ms']:
                        return self.windup(node, attack, at)
                    return m.hit('puppet_attack', node, point, at, skill=attack['skill'])
        return []
