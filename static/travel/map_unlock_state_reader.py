"""只读地图解锁状态；rd(绝对地址, 长度) -> bytes，base 为模块加载基址。"""

import struct


def read_unlock_state(rd, base):
    read_bytes = 0

    def read(address, size):
        nonlocal read_bytes
        read_bytes += size
        if not 0x10000 <= address <= 0x7FFFFFFFFFFF - size:
            raise ValueError(f'invalid address: {address:#x}')
        if read_bytes > 32 * 1024 * 1024:
            raise ValueError('map state exceeds 32 MiB read budget')
        data = rd(address, size)
        if len(data) != size:
            raise ValueError(f'short read at {address:#x}: {len(data)} != {size}')
        return data

    def q(address):
        return struct.unpack('<Q', read(address, 8))[0]

    def manager(va):
        return q(base + va - 0x400000)

    def tree(header, limit):
        data = read(header, 0x24)
        root = struct.unpack_from('<Q', data, 0x10)[0]
        count = struct.unpack_from('<I', data, 0x20)[0]
        if count > limit:
            raise ValueError(f'tree count {count} exceeds {limit} at {header:#x}')
        stack = [root] if root else []
        seen = set()
        entries = {}
        while stack:
            node = stack.pop()
            if node in seen or len(seen) >= count:
                raise ValueError(f'tree cycle or count mismatch at {header:#x}')
            seen.add(node)
            data = read(node, 0x24)
            child0, child1 = struct.unpack_from('<QQ', data)
            key = struct.unpack_from('<i', data, 0x20)[0]
            if key in entries:
                raise ValueError(f'duplicate tree key {key} at {header:#x}')
            entries[key] = node
            stack.extend(child for child in (child0, child1) if child)
        if len(entries) != count:
            raise ValueError(f'tree count mismatch at {header:#x}: {len(entries)} != {count}')
        return entries

    fog_manager = manager(0x67EFA50)
    fog_data = read(fog_manager, 0x185)
    buckets = struct.unpack_from('<Q', fog_data, 0x48)[0]
    bucket_count = struct.unpack_from('<I', fog_data, 0x50)[0]
    if not 1 <= bucket_count <= 65536:
        raise ValueError(f'invalid fog bucket count: {bucket_count}')
    heads = struct.unpack(f'<{bucket_count + 1}Q', read(buckets, (bucket_count + 1) * 8))
    sentinel = heads[-1]
    seen = set()
    fog_maps = {}
    island_slots = {}
    for head in heads[:-1]:
        node = head
        while node and node != sentinel:
            if node in seen or len(seen) >= 8192:
                raise ValueError('fog map cycle, duplicate node or count exceeds 8192')
            seen.add(node)
            data = read(node, 0x60)
            map_id = struct.unpack_from('<i', data)[0]
            key = str(map_id)
            if key in fog_maps:
                raise ValueError(f'duplicate fog map: {map_id}')
            fog_maps[key] = sorted(tree(node + 8, 4096))
            island_slots[key] = sorted(tree(node + 0x30, 4096))
            node = struct.unpack_from('<Q', data, 0x58)[0]

    blueprint_manager = manager(0x67F0780)
    blueprint_maps = {
        str(map_id): sorted(tree(node + 0x28, 8192))
        for map_id, node in sorted(tree(blueprint_manager + 0x108, 8192).items())
    }
    sailing_manager = manager(0x67F0AB8)
    sailing_data = read(sailing_manager + 0x740, 13)
    island_id, position_x, position_y, can_unlock = struct.unpack('<iffB', sailing_data)
    sea_grid_ids = fog_maps.get('10052', [])
    return {
        'fog': {
            'current_map': struct.unpack_from('<i', fog_data, 0x180)[0],
            'layer0_state': struct.unpack_from('<i', fog_data, 0x38)[0],
            'can_unlock': bool(fog_data[0x184]),
            'maps': dict(sorted(fog_maps.items(), key=lambda pair: int(pair[0]))),
        },
        'blueprint': {
            'ready': bool(read(blueprint_manager + 0x161, 1)[0]),
            'maps': blueprint_maps,
        },
        'sea': {
            'map_id': 10052,
            'grid_ids': sea_grid_ids,
            'grid_count': len(sea_grid_ids),
            'open_island_slots': island_slots.get('10052', []),
            'sailing': {
                'island_id': island_id,
                'position': [position_x, position_y],
                'can_unlock': bool(can_unlock),
            },
        },
    }
