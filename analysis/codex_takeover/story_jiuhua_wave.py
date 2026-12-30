"""九华私图整批出生与逐单位AI；死亡和完成仍由角色Store事务负责。"""
import copy
import math

from intro_protocol import build_generic_event
from native_dungeon_packets import build_npc_stop, build_unit_powers
from native_dungeon_runtime import actor_id
from native_system_chat import build_system_chat
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from story_dialogue import SceneWave


WAVE_SIZES = {10042: (24, 1, 12, 1, 1), 10041: (10, 8, 1, 6, 1),
              10043: (8, 1), 10044: (26, 3, 7, 1)}


def dead_in(d, start, stop):
    dead = set(d.context['dead'])
    return sum(actor_id(d.instance, row['boss_id']) in dead for row in d.rows[start:stop])


def spread_colocated(rows):
    colocated = {}
    for row in rows:
        p = row['position']
        colocated.setdefault((p['x'], p['y'], p['layer']), []).append(row)
    # 本地固定阵型：沿用原组中心与碰撞半径，同点成员分开站位。
    # 在过滤已死成员前展开，冷恢复不改变余怪的出生位置。
    for (x, y, _), members in colocated.items():
        if len(members) == 1:
            continue
        columns = math.ceil(math.sqrt(len(members)))
        lines = math.ceil(len(members) / columns)
        spacing = 2 * max(int(r['original_definition']['attributes']['nPhysicalRadius'])
                          for r in members) + 20
        for slot, row in enumerate(members):
            row['position'] = dict(row['position'],
                x=x + round((slot % columns - (columns - 1) / 2) * spacing),
                y=y + round((slot // columns - (lines - 1) / 2) * spacing))


class JiuhuaWave:
    def __init__(self, dungeon):
        self.d = dungeon
        self.wave = SceneWave(dungeon, 0.)
        spread_colocated(dungeon.rows)
        self.groups = []
        start = 0
        for count in WAVE_SIZES[dungeon.context['map_id']]:
            self.groups.append(dungeon.rows[start:start+count])
            start += count
        if start != len(dungeon.rows):
            raise ValueError('九华原目标数量与波次边界不符')
        self.select_live()

    def select_live(self):
        d = self.d
        dead = set(d.context['dead'])
        d.index = next((i for i, row in enumerate(d.rows)
                        if actor_id(d.instance, row['boss_id']) not in dead), len(d.rows))
        d.boss = next((d.dungeon_units[a] for a in sorted(d.dungeon_units)
                       if a not in dead and d.dungeon_units[a]['hp'][0] > 0), None)

    def _spawn(self, rows, wire_z, now):
        d = self.d
        fresh = any(str(actor_id(d.instance, row['boss_id'])) not in d.context['hp'] for row in rows)
        packets = self.wave.spawn(rows, wire_z)
        if not packets:
            return []
        for node in d.dungeon_units.values():
            node.update(spawn_wire=node['wire'], spawn_physical=node['physical'], phase=0,
                        next_attack=0, skill_ready={}, last_move=now, skill_index=0,
                        pending_height=None, retry_height=0)
        self.select_live()
        first = rows[0]['boss_id']
        mid = d.context['map_id']
        if fresh:
            cue = {(10042, 25): 186072, (10042, 38): 186075, (10042, 39): 186960,
                   (10043, 1): 72978, (10043, 9): 72347, (10044, 30): 256366}.get((mid, first))
            if cue:
                from story_places import SCENES
                packets.append(build_generic_event(0, SCENES[mid].event, cue))
            if mid == 10042 and first == 1:
                packets.append(build_system_chat('血玲珑拦住去路，认出你是八荒弟子，便命手下将你拦下，冷笑着离去。',
                                                  server_time=int(d.store.wall_clock())))
        packets.append(build_system_chat(f'【剧情迎敌】本批{len(rows)}名敌人。',
                                         server_time=int(d.store.wall_clock())))
        return packets

    def poll(self, physical, wire, entry, now):
        d = self.d
        packets = []
        dead = set(d.context['dead'])
        for actor, node in d.dungeon_units.items():
            if actor not in dead:
                continue
            if node['pending_height'] is not None:
                d.terrain.cancel_height(node['pending_height']['id'])
                node['pending_height'] = None
            until = node.setdefault('story_dead_until', now+3)
            if node['visible'] and now >= until:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        self.select_live()
        if d.boss is None:
            if any(n['visible'] for n in d.dungeon_units.values()):
                return packets
            if d.context['phase'] == 'complete' or d.index == len(d.rows):
                return packets
            remaining = next(([row for row in group if actor_id(d.instance, row['boss_id']) not in dead]
                              for group in self.groups
                              if any(actor_id(d.instance, row['boss_id']) not in dead for row in group)), [])
            if physical[3] != remaining[0]['position']['layer']:
                return packets
            if min(math.hypot(row['position']['x']-physical[0], row['position']['y']-physical[1])
                   for row in remaining) > 20000:
                return packets
            return packets+self._spawn(remaining, wire[2], now)
        for node in tuple(d.dungeon_units.values()):
            if node['actor'] in dead or node['hp'][0] <= 0:
                continue
            if d.store.state.powers[0][0] <= 0:
                break
            packets.extend(self.poll_node(node, physical, wire, entry, now))
        self.select_live()
        return packets

    def poll_node(self, node, physical, wire, entry, now):
        d = self.d
        previous = d.boss, d.index, d.pending_height, d.retry_height, d.next_stage
        d.boss = node
        d.index = next(i for i, row in enumerate(d.rows) if row['boss_id'] == node['row']['boss_id'])
        pending = node['pending_height']
        d.pending_height = None if pending is None else dict(pending, boss=node)
        d.retry_height = node['retry_height']
        d.next_stage = node.get('next_stage', 0)
        try:
            return d._poll_boss_ai(physical, wire, entry, now)
        finally:
            pending = d.pending_height
            node['pending_height'] = None if pending is None else {k: v for k, v in pending.items() if k != 'boss'}
            node['retry_height'], node['next_stage'] = d.retry_height, d.next_stage
            d.boss, d.index, d.pending_height, d.retry_height, d.next_stage = previous

    def reset_leash(self):
        d = self.d
        node = d.boss
        row = node['row']
        attrs = row['original_definition']['attributes']
        hp = (row['max_hp'],)*2
        dingli = (max(0,int(attrs.get('nMAX_DINGLI',0))),)*2
        proposed = copy.deepcopy(d.store.state)
        proposed.travel['instance']['hp'][str(node['actor'])] = list(hp)
        d._commit(proposed)
        if d.pending_height is not None:
            d.terrain.cancel_height(d.pending_height['id'])
        d.pending_height, d.retry_height = None, 0
        node.update(hp=hp, dingli=dingli, physical=node['spawn_physical'], wire=node['spawn_wire'],
                    aggro=False, phase=0, step=None, next_attack=0, skill_ready={}, skill_index=0)
        node.pop('battle_sequence', None)
        spawn = NpcSpawn(node['actor'], row['template_id'], *node['wire'][:3], layer=node['wire'][3],
                         name=row['name'], level=row['level'], instance_id=row['boss_id'], hp=hp,
                         camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']),
                         direction=node['owned_facing_radians'])
        d.emit('dungeon_boss_reset', instance=d.instance, stage=row['boss_id'], reason='leash')
        return [build_npc_leave(node['actor']), build_npc_spawn(spawn),
                build_unit_powers(node['actor'], hp=hp, dingli=dingli)]

    def retry(self):
        from native_dungeon_runtime import DungeonRuntime
        d = self.d
        previous = d.boss
        d.boss = None
        try:
            packets = DungeonRuntime._retry(d, preserve_encounter=False)
        finally:
            d.boss = previous
        return [*packets,*self.revived()]

    def revived(self):
        from native_dungeon_units import position
        d = self.d
        packets = []
        for node in d.dungeon_units.values():
            if node['pending_height'] is not None:
                d.terrain.cancel_height(node['pending_height']['id'])
                node['pending_height'] = None
            if node['hp'][0] > 0:
                node['physical'], node['wire'] = position(node, d.clock())
                if node['step']:
                    packets.append(build_npc_stop(node['actor'], node['wire'], node['owned_facing_radians']))
                node.update(step=None, aggro=False, next_attack=d.clock()+2, retry_height=0)
                node.pop('battle_sequence', None)
        self.select_live()
        return packets
