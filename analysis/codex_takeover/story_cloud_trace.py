"""18811 原资源与动作回放；服务端调度缺失时不结算2902。"""
import json
import math
from pathlib import Path

from intro_protocol import build_generic_event
from static.dungeons.designer_event_protocol import actor_membership, full_data


SOURCE = json.loads((Path(__file__).parent / 'static/cloud_trace_sources.json').read_text('utf8'))
MAP, QUEST, EVENT = 10046, 2902, 18811
PREVIOUS, NEXT = 2901, 2903
COMPLETE_BITS = None
ACTIONS = {name: row['cue'] for name, row in SOURCE['actions'].items()}


def require_complete(row):
    if row['quest'] != QUEST:
        raise ValueError('神秘踪迹交付任务不符')
    raise ValueError(SOURCE['completion']['reason'])


def add_npcs(catalog):
    manifest, functions = catalog.setdefault(
        MAP, (dict(map_id=MAP, npcs=[], definitions={}), dict(npcs={})))
    placement = SOURCE['placements']['1107']
    attrs = SOURCE['definitions']['10150003']['attributes']
    point = dict(instance_id=1107, template_id=10150003,
                 position={axis: int(placement['Pos' + axis.upper()]) for axis in ('x', 'y', 'z')},
                 heading=math.radians(int(placement['Direction'])),
                 layer=int(placement['AlignedLayer']), story_stage=QUEST)
    existing = next((p for p in manifest['npcs'] if p['instance_id'] == 1107), None)
    if existing is None:
        manifest['npcs'].append(point)
    elif (existing['template_id'], existing['position']) != (point['template_id'], point['position']):
        raise ValueError('神秘踪迹原尸体点1107冲突')
    else:
        existing.update(point)
    manifest['definitions']['10150003'] = dict(
        id=10150003, name=attrs['szName'], type=1, level=int(attrs['nLevel']),
        avatar_id=int(attrs['iAvatarID']), selectable=0)
    functions['npcs'].setdefault('10150003', dict(unconditional_roots=[]))


class CloudTrace:
    def __init__(self, quick):
        self.quick = quick
        self.scene = None
        self.camera = False

    def valid(self, row):
        c, state = self.quick.c, self.quick.mall.store.state
        return (row.get('quest') == QUEST and c.scene_ready
                and c.npcs.map_id == c.travel.location['map_id'] == MAP
                and not state.travel['instance'] and not state.travel['pending']
                and state.powers[0][0] > 0)

    def replay(self, action):
        """内部诊断/原服务端动作入口；不从导航或客户端请求推断动作。"""
        cue = ACTIONS[action]
        row = self.quick.mall.store.state.story_opening
        if not self.valid(row):
            return self.cancel()
        packets = self.poll(row)
        if self.scene is None:
            self.scene = self.quick.c.npcs.scene
            packets.extend((full_data(EVENT, int(self.quick.clock())),
                            actor_membership(self.quick.mall.actor, EVENT)))
        if action == 'camera_start':
            self.camera = True
        elif action == 'camera_stop':
            self.camera = False
        packets.append(build_generic_event(0, EVENT, cue))
        return packets

    def cancel(self):
        if self.scene is None:
            return []
        packets = []
        if self.camera:
            packets.append(build_generic_event(0, EVENT, ACTIONS['camera_stop']))
        packets.append(actor_membership(self.quick.mall.actor, EVENT, leave=True))
        self.scene, self.camera = None, False
        return packets

    def poll(self, row):
        if not self.valid(row) or self.scene != self.quick.c.npcs.scene:
            return self.cancel()
        return []
