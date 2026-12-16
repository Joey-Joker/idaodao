"""原药架取寒/热技能入口；原药材Buff，既有单人取药判定与Store提交。"""
import hashlib
import math

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from skill_protocol import decode_cast_request, build_cast_visual_probe
from skill_support import build_cast_failure

PICKUP = {20258546: ('cold', 55526), 20258547: ('hot', 55527)}
MATERIAL_BUFF = {'cold': 55535, 'hot': 55536}


def handle_request(coordinator, mid, inner):
    from native_dungeon_wanchunliu_medicine_input import SKILLS
    if mid != 0x172 or len(inner) < 39 or int.from_bytes(inner[32:36], 'big') not in PICKUP.keys() | SKILLS:
        return None
    from native_dungeon_wanchunliu import current
    m = current(coordinator.dungeon) if coordinator.dungeon is not None else None
    if m is None:
        return [build_cast_failure(int.from_bytes(inner[32:36], 'big'), int.from_bytes(inner[36:38], 'big'))]
    if int.from_bytes(inner[32:36], 'big') in SKILLS:
        return m.native_medicine.request(inner)
    return m.native_pickup.request(inner)


class NativePickup:
    def __init__(self, mechanic):
        self.m, self.r = mechanic, mechanic.r
        self.challenge = self.r.context['map_id'] == 202542
        self.granted = set()
        self.material_buff = None

    def clear(self):
        packets = []
        if self.granted:
            packets.append(build_buff_remove(self.r.mall.actor, 55528, 55528))
        for skill in sorted(self.granted):
            buff = PICKUP[skill][1]
            packets += [build_buff_remove(self.r.mall.actor, buff, buff),
                        build_skill_change(skill, forget=True, source_type=1)]
        self.granted.clear()
        if self.material_buff is not None:
            packets.append(build_buff_remove(self.r.mall.actor, self.material_buff, self.material_buff))
            if self.challenge:
                packets.append(build_buff_remove(self.r.mall.actor, 55565, 55565))
            self.material_buff = None
        return packets

    def available(self):
        if not self.m.active() or self.m.saved['phase'] != 'fight' or (self.r.intros and self.r.intros.blocked(2)):
            return set()
        sample = self.r.entry_sample(self.r.scene, self.r.mall.actor, self.r.context['map_id'])
        point = None if sample is None else (*sample['physical_position'], sample['position'][3])
        operations = self.m.operations(point, self.m.medicine_sites())
        return {skill for skill, (color, _) in PICKUP.items()
                if any(op['id'] == 'wanchunliu_pick_'+color and op['enabled'] for op in operations)}

    def sync(self):
        if not self.m.active() or self.m.saved['phase'] != 'fight':
            return self.clear()
        # 尚未完整提交的原提案保持已安装资格和药材表现。
        if self.m.pending is not None or self.m.command is not None:
            return []
        wanted = self.available()
        packets = []
        if bool(wanted) != bool(self.granted):
            # 两个原取药技能的NeedsStatusFunc均要求EventSource持有55528。
            packets.append(build_buff_add(self.r.mall.actor, 55528, self.r.mall.actor, 55528, 0, run_forever=True)
                if wanted else build_buff_remove(self.r.mall.actor, 55528, 55528))
        for skill in sorted(self.granted-wanted):
            buff = PICKUP[skill][1]
            packets += [build_buff_remove(self.r.mall.actor, buff, buff),
                        build_skill_change(skill, forget=True, source_type=1)]
        for skill in sorted(wanted-self.granted):
            buff = PICKUP[skill][1]
            packets += [build_skill_change(skill, forget=False, source_type=1),
                        build_buff_add(self.r.mall.actor, buff, self.r.mall.actor, buff, 0, run_forever=True)]
        self.granted = wanted
        material = MATERIAL_BUFF.get(self.m.saved['material'])
        if material != self.material_buff:
            if self.challenge and (material is None) != (self.material_buff is None):
                packets.append(build_buff_add(self.r.mall.actor, 55565, self.r.mall.actor, 55565, 0, run_forever=True)
                    if material is not None else build_buff_remove(self.r.mall.actor, 55565, 55565))
            if self.material_buff is not None:
                packets.append(build_buff_remove(self.r.mall.actor, self.material_buff, self.material_buff))
            if material is not None:
                packets.append(build_buff_add(self.r.mall.actor, material, self.r.mall.actor, material, 0, run_forever=True))
            self.material_buff = material
        return packets

    def request(self, inner):
        if int.from_bytes(inner[16:24], 'big') != self.r.mall.actor:
            return []
        req = decode_cast_request(inner)
        skill, flow = req['spell_id'], req['request_flow']
        cid = hashlib.sha256(self.m.token.encode()+inner).hexdigest()[:32]
        if cid in self.m.saved['commands'] or self.m.command is not None and self.m.command['command_id'] == cid:
            return []
        rack = next((node for node in self.m.saved['nodes'].values() if node['kind'] == 'rack'), None)
        actors = {0, self.r.mall.actor} if rack is None else {0, self.r.mall.actor, rack['actor']}
        target = int(req['target_raw'], 16) if req['target_type'] in (1, 5) else 0
        if (req['sequence_id'] not in (0, skill) or req['target_type'] not in (0, 1, 3, 5, 6)
                or target not in actors or req['interact_positions']
                or not math.isfinite(req['caster_direction']) or not math.isfinite(req['caster_level_direction'])
                or skill not in self.granted or skill not in self.available()):
            return [build_cast_failure(skill, flow)]
        color = PICKUP[skill][0]
        self.m.enqueue(dict(command_id=cid, operation='wanchunliu_pick_'+color,
            mechanic_token=self.m.token, mechanic_round=self.m.saved['round'],
            native_pickup=dict(skill=skill, flow=flow, direction=req['caster_direction'])))
        self.r.emit('wanchunliu_native_pickup_queued', command_id=cid, skill=skill, flow=flow,
                    origin='native_172', target=target)
        return []

    def complete(self, command, status):
        if 'native_pickup' not in command:
            return []
        request = command['native_pickup']
        if status != 'executed':
            return [build_cast_failure(request['skill'], request['flow'])]
        return [build_cast_visual_probe(request['skill'], self.r.mall.actor, request['flow'],
                                       routine=0x101, caster_direction=request['direction'])]
