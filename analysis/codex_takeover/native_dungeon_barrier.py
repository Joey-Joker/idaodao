"""话本原地图墙；仇恨启闭为离线规则，不向角色添加无念 Buff。"""
import struct
from native_items import response

# 原 AI 的 171 项、共享首领的 7 项和 LOCAL 唯一原区域的 31 项。
# 原 Fence/DYC 来源与绑定选择见 static/dungeons/barrier/expanded209_wall_selection_20261116.json。
# 后 31 项缺原启闭脚本，按用户授权使用同一离线仇恨规则；不改原几何。
WALLS = {
    10190: (500570, {1: 1, 2: 2, 3: 3}),
    10191: (500571, {1: 1, 2: 2}),
    10200: (500400, {1: 1, 2: 2, 3: 3}),
    10220: (500580, {1: 1, 2: 1}),
    10221: (500581, {1: 1, 2: 2}),
    10298: (500498, {1: 7, 2: 8, 3: 9}),
    10299: (500499, {1: 4, 2: 5, 3: 6}),
    10352: (501399, {1: 1, 2: 1, 3: 1, 4: 2}),
    10353: (501398, {1: 3, 2: 3, 3: 3, 4: 4, 5: 4}),
    10530: (502332, {1: 1, 2: 1, 3: 1, 4: 1, 5: 1}),
    10531: (502333, {1: 2, 2: 2, 3: 2, 4: 2, 5: 2}),
    10894: (506356, {1: 5, 2: 6, 3: 6}),
    10896: (503497, {1: 3, 2: 4, 3: 4}),
    10898: (503498, {1: 1, 2: 2, 3: 2}),
    10906: (504306, {1: 1, 2: 2, 3: 3, 4: 3}),
    10924: (504307, {1: 4, 2: 5, 3: 6, 4: 6}),
    10940: (504342, {1: 7, 2: 8, 3: 9}),
    11305: (508499, {1: 1, 2: 2, 3: 3}),
    11321: (508495, {1: 7, 2: 8, 3: 9}),
    11496: (508496, {1: 4, 2: 5, 3: 6}),
    11512: (511312, {1: 1, 2: 2, 3: 3}),
    11517: (511317, {1: 4, 2: 5, 3: 6}),
    11520: (511381, {1: 7, 2: 8, 3: 9}),
    11561: (511410, {1: 1, 2: 2, 3: 2}),
    11562: (511411, {1: 1, 2: 2, 3: 2, 4: 1, 5: 2}),
    11600: (512000, {1: 1, 2: 2, 3: 3, 4: 4}),
    11601: (512001, {1: 1, 2: 2, 3: 3, 4: 4}),
    11602: (512002, {1: 2, 2: 3, 3: 4, 4: 5}),
    11603: (512003, {1: 2, 2: 3, 3: 4, 4: 5}),
    11604: (512004, {1: 1, 2: 2, 3: 3, 4: 4}),
    11605: (512005, {1: 1, 2: 2, 3: 3, 4: 4}),
    11608: (512008, {1: 1, 2: 2, 3: 3, 4: 4}),
    11609: (512009, {1: 1, 2: 2, 3: 3, 4: 4}),
    11612: (512011, {1: 1, 2: 2, 3: 3, 5: 4}),
    11613: (512012, {1: 1, 2: 2, 3: 3, 5: 4}),
    11614: (512013, {1: 1, 2: 2, 3: 3, 5: 4}),
    11617: (512015, {1: 1, 2: 2, 3: 3}),
    11618: (512016, {1: 1, 2: 2, 3: 3}),
    11620: (512018, {1: 1, 2: 1, 3: 1, 4: 1, 5: 2, 6: 3}),
    11621: (512019, {1: 1, 2: 1, 3: 1, 4: 1, 5: 2, 6: 3}),
    11622: (512021, {1: 1, 2: 2, 3: 3}),
    11623: (512022, {1: 1, 2: 2, 3: 3}),
    11624: (512023, {1: 1, 2: 2, 3: 3}),
    11625: (512024, {1: 1, 2: 2, 3: 3}),
    11626: (512025, {1: 1, 2: 1, 3: 1}),
    11627: (512026, {1: 1, 2: 1, 3: 1}),
    11628: (512027, {1: 1, 2: 2, 3: 3}),
    11629: (512028, {1: 1, 2: 2, 3: 3}),
    16001: (502330, {1: 1, 2: 2, 3: 3, 4: 4}),
    16002: (502331, {1: 5, 2: 6, 3: 7, 4: 8, 5: 9}),
    16004: (502336, {1: 1}),
    202541: (202541, {1: 1, 2: 2, 3: 3, 4: 4}),
    202542: (202542, {1: 1, 2: 2, 3: 3, 4: 4}),
    202571: (202571, {1: 4, 2: 2, 3: 3}),
    202572: (202572, {1: 4, 2: 2, 3: 3}),
    202581: (202581, {1: 1, 2: 2, 3: 3, 4: 4}),
    202582: (202582, {1: 1, 2: 2, 3: 3, 4: 4}),
    202590: (202590, {1: 1, 2: 2, 3: 3, 4: 4}),
    202591: (202591, {1: 1, 2: 2, 3: 3, 4: 4}),
}


def build_map_wall(map_id, wall_id, enabled):
    for value in (map_id, wall_id):
        if type(value) is not int or not 0 < value < 2**31:
            raise ValueError('native map wall identity')
    if type(enabled) is not bool:
        raise ValueError('native map wall state')
    # response 的第三个 i32 已是原 3C20410 解码器的 union selector。
    # 单墙条目为 i32 ID + u8 info_type（本消费者不使用），末尾为地图 ID。
    return response(0x474b if enabled else 0x474c, struct.pack('>iBi', wall_id, 0, map_id))


class BossBarrier:
    def __init__(self, runtime):
        self.r = runtime
        self.active = None

    def clear(self, reason):
        if self.active is None:
            return []
        key, wall_id = self.active
        packet = build_map_wall(key[2], wall_id, False)
        self.active = None
        self.r.emit('dungeon_barrier_removed', instance=key[0], boss=key[4],
                    map_id=key[2], plane_id=key[3], wall_id=wall_id, reason=reason)
        return [packet]

    def sync(self):
        r = self.r
        b = r.boss
        fighting = (r.active() and b is not None and b['aggro'] and b['hp'][0] > 0
                    and r.store.state.powers[0][0] > 0)
        binding = WALLS.get(r.context['map_id']) if fighting else None
        if binding is None:
            return self.clear('encounter_changed_or_ended')
        map_id, plane_id = r.context['map_id'], r.context['plane_id']
        if plane_id != binding[0]:
            raise ValueError('dungeon map wall plane mismatch')
        wall_id = binding[1].get(b['row']['boss_id'])
        if wall_id is None:
            return self.clear('encounter_without_original_wall')
        key = (r.instance, r.scene, map_id, plane_id, b['actor'], id(b))
        if self.active == (key, wall_id):
            return []
        from native_dungeon_situyin import Situyin
        if type(r.document_mechanics) is Situyin and not r.document_mechanics.barrier_ready():
            return self.clear('awaiting_arena_entry')
        from native_dungeon_barrier_geometry import ready
        if not ready(r, wall_id):
            return self.clear('awaiting_arena_entry')
        packet = build_map_wall(map_id, wall_id, True)
        packets = self.clear('encounter_changed_or_ended')
        self.active = (key, wall_id)
        r.emit('dungeon_barrier_created', instance=r.instance, boss=b['actor'],
               map_id=map_id, plane_id=plane_id, wall_id=wall_id,
               policy='offline-aggro-arena-entry-original-map-wall-v3')
        return [*packets, packet]
