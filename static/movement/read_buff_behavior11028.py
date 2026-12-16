"""Fixed, bounded pure read callback for the original mount Buff behavior.

No process opening, calls, hooks, writes, or arbitrary ID/address arguments.
The caller owns and verifies the process, role and scene before/after this call.
"""
from pathlib import Path
import hashlib
import json
import math
import struct
import time

EVIDENCE = Path(__file__).with_name('buff_behavior11028_layout.json')
REQUESTED_ID = 11028
BYTE_LIMIT = 65536


def read_buff_behavior11028(rd, base, *, max_seconds=10):
    if type(base) is not int or base < 0x10000:
        raise ValueError('module base')
    if not isinstance(max_seconds, (int, float)) or not 0 < max_seconds <= 10:
        raise ValueError('read deadline must be <=10s')
    started = time.monotonic()
    used = 0
    tracked = {}
    evidence = json.loads(EVIDENCE.read_text(encoding='utf8'))
    delta = base - 0x400000

    def read(address, size, *, track=True):
        nonlocal used
        if time.monotonic() - started > max_seconds:
            raise ValueError('BuffBehavior deadline')
        if (type(address) is not int or not 0x10000 <= address < 0x800000000000
                or not 0 < size <= BYTE_LIMIT or used + size > BYTE_LIMIT):
            raise ValueError('BuffBehavior address/byte budget')
        data = rd(address, size)
        used += size
        if not isinstance(data, bytes) or len(data) != size:
            raise ValueError('BuffBehavior short read')
        if track:
            old = tracked.setdefault((address, size), data)
            if old != data:
                raise ValueError('BuffBehavior changed during read')
        return data

    def q(address): return struct.unpack('<Q', read(address, 8))[0]

    def c_string(address):
        # BehaviorState passes this exact qword as %s at19FBB50/76.
        if not address:
            return None
        value = bytearray()
        for _ in range(96):
            byte = read(address + len(value), 1)
            if byte == b'\0':
                return value.decode('utf8', errors='replace')
            value += byte
        raise ValueError('BuffBehavior string bound')

    def vector(address, stride, cap):
        raw = read(address, 24)
        begin, end, capacity = struct.unpack('<QQQ', raw)
        if not (begin <= end <= capacity and (end - begin) % stride == 0
                and (capacity - begin) % stride == 0 and (end - begin) // stride <= cap):
            raise ValueError('BuffBehavior vector bound')
        return begin, (end - begin) // stride, raw

    for guard in evidence['guards']:
        if read(int(guard['va'], 16) + delta, 16, track=False).hex() != guard['expected_hex']:
            raise ValueError('BuffBehavior native guard ' + guard['va'])
    world = q(0x6EE5058 + delta)
    manager = q(world + 0x398)
    header = read(manager + 0x78, 0x2C)
    definitions, definitions_end, definitions_cap = struct.unpack_from('<QQQ', header)
    buckets = struct.unpack_from('<Q', header, 0x20)[0]
    bucket_count = struct.unpack_from('<I', header, 0x28)[0]
    if not (definitions <= definitions_end <= definitions_cap
            and (definitions_end - definitions) % 0x78 == 0
            and 0 < bucket_count <= 1000000):
        raise ValueError('BuffBehavior manager layout')
    head = q(buckets + REQUESTED_ID % bucket_count * 8)
    node = head
    seen = set()
    index = None
    for _ in range(128):
        if not node:
            break
        if node in seen:
            raise ValueError('BuffBehavior cyclic hash chain')
        seen.add(node)
        raw = read(node, 16)
        key, row_index, next_node = struct.unpack('<iIQ', raw)
        if key == REQUESTED_ID:
            index = row_index
            break
        node = next_node
    else:
        raise ValueError('BuffBehavior hash chain bound')
    if index is None:
        raise ValueError('Original BuffBehavior11028 missing in manager+398')
    if index >= (definitions_end - definitions) // 0x78:
        raise ValueError('BuffBehavior definition index')
    definition_address = definitions + index * 0x78
    definition = read(definition_address, 0x78)
    if (struct.unpack_from('<Q', definition)[0] != 0x5385170 + delta
            or struct.unpack_from('<i', definition, 0x20)[0] != REQUESTED_ID):
        raise ValueError('BuffBehavior definition type/id')
    cases, count, _ = vector(definition_address + 0x58, 0xB0, 32)
    events = []
    compact_events = []
    case_rows = []
    for case_index in range(count):
        address = cases + case_index * 0xB0
        raw = read(address, 0xB0)
        case = dict(index=case_index, address=hex(address), raw_hex=raw.hex(),
                    sex=struct.unpack_from('<i', raw)[0],
                    size_flags=list(raw[4:7]), phases=[])
        for phase_name, phase_offset in (('first', 8), ('second', 0x40), ('third', 0x78)):
            block = address + phase_offset
            pointers, pointer_count, _ = vector(block + 8, 8, 512)
            counts, type_count, _ = vector(block + 0x20, 4, 145)
            type_raw = read(counts, type_count * 4) if type_count else b''
            accumulated = 0
            records = []
            for entry_index in range(type_count):
                kind, reserved, number = struct.unpack_from('<BBH', type_raw, entry_index * 4)
                if accumulated + number > pointer_count:
                    raise ValueError('BuffBehavior compact count exceeds pointer vector')
                records.append(dict(type=kind, count=number, start=accumulated))
                if kind in (41, 11, 44):
                    if number > 4:
                        raise ValueError('Fixed locomotion event count bound')
                    event_size = {41: 0x1C, 11: 0x50, 44: 0x28}[kind]
                    for i in range(number):
                        event_address = q(pointers + (accumulated + i) * 8)
                        event = read(event_address, event_size)
                        left = struct.unpack_from('<f', event, 0xC)[0]
                        if not math.isfinite(left):
                            raise ValueError('Locomotion event nonfinite left time')
                        item = dict(type=kind, case_index=case_index, phase=phase_name,
                            pointer=hex(event_address), resource_vtable=hex(struct.unpack_from('<Q', event)[0]),
                            raw_size=event_size, raw_hex=event.hex(),
                            raw_sha256=hashlib.sha256(event).hexdigest(),
                            signature=struct.unpack_from('<H', event, 8)[0],
                            enabled=event[0xA], left_time=left)
                        if kind == 41:
                            item.update(source_skill=struct.unpack_from('<i', event, 0x10)[0],
                                destination_skill=struct.unpack_from('<i', event, 0x14)[0],
                                refresh_skill_input=event[0x18])
                        else:
                            duration = struct.unpack_from('<f', event, 0x10)[0]
                            if not math.isfinite(duration):
                                raise ValueError('Locomotion event nonfinite duration')
                            item['time'] = duration
                            if kind == 44:
                                name_pointer = struct.unpack_from('<Q', event, 0x18)[0]
                                item.update(state_name_pointer=hex(name_pointer),
                                    state_name=c_string(name_pointer),
                                    role_filter=struct.unpack_from('<i', event, 0x20)[0])
                            else:
                                item.update(sound_type=struct.unpack_from('<i', event, 0x14)[0],
                                    eve_path_key=hex(struct.unpack_from('<Q', event, 0x18)[0]),
                                    loop=event[0x38], use_key_off=event[0x39],
                                    use_sound_event_group=event[0x3A], add_on_transport=event[0x3B])
                        compact_events.append(item)
                if kind == 47:
                    if number > 16:
                        raise ValueError('AvatarComponent count bound')
                    for i in range(number):
                        event_address = q(pointers + (accumulated + i) * 8)
                        event = read(event_address, 0x30)
                        signature = struct.unpack_from('<H', event, 8)[0]
                        left, duration = struct.unpack_from('<ff', event, 0xC)
                        if not math.isfinite(left) or not math.isfinite(duration):
                            raise ValueError('AvatarComponent nonfinite timing')
                        events.append(dict(case_index=case_index, phase=phase_name,
                            pointer=hex(event_address), raw_hex=event.hex(),
                            raw_sha256=hashlib.sha256(event).hexdigest(),
                            signature=signature, enabled=event[0xA], left_time=left,
                            time=duration, avatar_type_key=hex(struct.unpack_from('<Q', event, 0x18)[0]),
                            avatar_name_key=hex(struct.unpack_from('<Q', event, 0x20)[0]),
                            disable_equip=event[0x28]))
                accumulated += number
            if accumulated != pointer_count:
                raise ValueError('BuffBehavior compact pointer/count mismatch')
            case['phases'].append(dict(name=phase_name, compact_offset=hex(phase_offset),
                event_pointer_count=pointer_count, type_counts=records))
        case_rows.append(case)

    # Original1A00EDE/F10: world+3F8, manager+48 vector, 90-byte config rows;
    # exact raw name-key equality event+20 == config+8 yields config ID+0.
    transport_matches = []
    if events:
        transport_manager = q(world + 0x3F8)
        configs, config_count, _ = vector(transport_manager + 0x48, 0x90, 1024)
        names = {int(event['avatar_name_key'], 16) for event in events}
        for i in range(config_count):
            address = configs + i * 0x90
            raw = read(address, 16)
            config_id, name_key = struct.unpack_from('<i', raw)[0], struct.unpack_from('<Q', raw, 8)[0]
            if name_key in names:
                full = read(address, 0x90)
                transport_matches.append(dict(id=config_id, name_key=hex(name_key),
                    index=i, address=hex(address), raw_hex=full.hex(),
                    raw_sha256=hashlib.sha256(full).hexdigest()))
        for event in events:
            event['original_transport_ids'] = [row['id'] for row in transport_matches
                if row['name_key'] == event['avatar_name_key']]
    for (address, size), old in tuple(tracked.items()):
        if read(address, size, track=False) != old:
            raise ValueError('BuffBehavior unstable final read')
    return dict(schema='owned-pure-buff-behavior11028-v1', read_only=True,
        requested=[REQUESTED_ID], stable=True, byte_limit=BYTE_LIMIT, read_bytes=used,
        elapsed_seconds=time.monotonic() - started, world=hex(world), manager=hex(manager),
        definition=dict(address=hex(definition_address), index=index, raw_hex=definition.hex(),
                        raw_sha256=hashlib.sha256(definition).hexdigest()),
        cases=case_rows, compact_events=compact_events,
        avatar_components=events, original_transport_matches=transport_matches,
        evidence_sha256=hashlib.sha256(EVIDENCE.read_bytes()).hexdigest(),
        boundary='Original resources only; no transport/state calls, guessed IDs or gameplay writes.')
