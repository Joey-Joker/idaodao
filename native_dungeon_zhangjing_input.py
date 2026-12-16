"""动态绊马技能的会话入口，使用张菁已有挂索事务。"""
import hashlib
import math

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from skill_protocol import build_cast_visual_probe, decode_cast_request
from skill_support import build_cast_failure


ROPE_SKILL = 20260075
LEARN_BUFF = 57029
CAST_BUFF = 57030


def handle_request(coordinator, mid, inner):
    if mid != 0x172 or len(inner) < 38 or int.from_bytes(inner[32:36], 'big') != ROPE_SKILL:
        return None
    from native_dungeon_zhangjing import current
    mechanic = current(coordinator.dungeon)
    if mechanic is None:
        return [build_cast_failure(ROPE_SKILL, int.from_bytes(inner[36:38], 'big'))]
    return mechanic.native_rope.request(inner)


class NativeRope:
    def __init__(self, mechanic):
        self.m = mechanic
        self.actor = mechanic.r.mall.actor
        self.granted = False
        self.marker_until_ms = 0
        self.completed = set()

    def sync(self):
        if not self.m.active() or self.m.saved['phase'] != 'mounted':
            return self.clear()
        if self.granted:
            return []
        self.granted = True
        # 57029 持续段授予技能，表现 57021 按选中目标显示 DynamicSkill。
        return [build_skill_change(ROPE_SKILL, forget=False, source_type=1),
                build_buff_add(self.actor, LEARN_BUFF, self.actor, LEARN_BUFF, 0, run_forever=True)]

    def clear(self):
        packets = []
        if self.granted:
            packets.extend([build_buff_remove(self.actor, LEARN_BUFF, LEARN_BUFF),
                            build_skill_change(ROPE_SKILL, forget=True, source_type=1)])
        if self.marker_until_ms > self.m.at_ms(self.m.r.clock()):
            packets.append(build_buff_remove(self.actor, CAST_BUFF, CAST_BUFF))
        self.granted = False
        self.marker_until_ms = 0
        return packets

    def request(self, inner):
        if int.from_bytes(inner[16:24], 'big') != self.actor:
            return []
        flow = int.from_bytes(inner[36:38], 'big')
        try:
            cast = decode_cast_request(inner)
        except ValueError:
            return [build_cast_failure(ROPE_SKILL, flow)]
        if not self.m.active():
            return [build_cast_failure(ROPE_SKILL, flow)]
        command_id = hashlib.sha256(self.m.token.encode() + inner).hexdigest()[:32]
        pending = self.m.command
        if command_id in self.completed or pending is not None and pending['command_id'] == command_id:
            return []
        if (not self.granted or pending is not None or self.m.pending is not None
                or cast['sequence_id'] not in (0, ROPE_SKILL) or cast['target_type'] not in (0, 1, 3, 5, 6)
                or cast['interact_positions'] or not math.isfinite(cast['caster_direction'])
                or not math.isfinite(cast['caster_level_direction'])):
            return [build_cast_failure(ROPE_SKILL, flow)]
        selected = cast['selected_target_id']
        explicit = int(cast['target_raw'], 16) if cast['target_type'] in (1, 5) else 0
        target = explicit or selected
        node = self.m.nodes.get(target)
        if node is None or not node['visible'] or selected not in (0, target):
            return [build_cast_failure(ROPE_SKILL, flow)]
        post = self.m.saved['nodes'][node['key']]
        sample = self.m.r._sample()
        if sample is None or not self.m.can_rope(post, sample[0], self.m.at_ms()):
            return [build_cast_failure(ROPE_SKILL, flow)]
        self.m.enqueue(dict(command_id=command_id, actor=str(self.actor), mechanic_token=self.m.token,
            mechanic_round=self.m.saved['round'], operation='zhang.rope.' + node['key'],
            native=dict(flow=flow, direction=cast['caster_direction'], target=target)))
        return []

    def complete(self, command, success):
        packets = []
        native = command.get('native')
        if native is not None:
            self.completed.add(command['command_id'])
            if not success:
                return [build_cast_failure(ROPE_SKILL, native['flow'])]
            packets.append(build_cast_visual_probe(ROPE_SKILL, self.actor, native['flow'], routine=0x101,
                            caster_direction=native['direction'], target=native['target']))
        if success:
            self.marker_until_ms = self.m.saved['rope_ready_ms']
            remaining = self.marker_until_ms - self.m.at_ms(self.m.r.clock())
            if remaining > 0:
                packets.append(build_buff_add(self.actor, CAST_BUFF, self.actor, CAST_BUFF, remaining))
        return packets
