"""Exact original hunter behavior1113, supplied-read callback only.

No process APIs, target execution, case selection, hooks, or writes. Every
observed owner/header/hash/payload is compared again before a result is returned.
"""
import hashlib
import struct

BEHAVIOR_ID = 1113
STATE_CATEGORY = 44
MAX_ADDRESS = 0x800000000000


def read_hunting_radar_behavior(rd, base, *, byte_limit=4 * 1024 * 1024):
    if type(base) is not int or not 0x10000 <= base < MAX_ADDRESS:
        raise ValueError('hunter radar module base')
    if type(byte_limit) is not int or not 1 <= byte_limit <= 16 * 1024 * 1024:
        raise ValueError('hunter radar byte budget')
    remaining = byte_limit
    observed = {}

    def read(address, size):
        nonlocal remaining
        if (type(address) is not int or not 0x10000 <= address < MAX_ADDRESS
                or type(size) is not int or not 0 < size <= 65536
                or address + size > MAX_ADDRESS or size > remaining):
            raise ValueError('hunter radar read bounds/budget')
        remaining -= size
        raw = rd(address, size)
        if type(raw) is not bytes or len(raw) != size:
            raise ValueError('hunter radar short read/type')
        return raw

    def watch(address, size):
        raw = read(address, size)
        key = (address, size)
        if key in observed and observed[key] != raw:
            raise ValueError('hunter radar observed bytes changed')
        observed[key] = raw
        return raw

    def pointer(address):
        value = struct.unpack('<Q', watch(address, 8))[0]
        if not 0x10000 <= value < MAX_ADDRESS:
            raise ValueError('hunter radar null/invalid owner pointer')
        return value

    def vector(raw, offset, stride, maximum):
        begin, end, cap = struct.unpack_from('<QQQ', raw, offset)
        if begin == end == cap == 0:
            return 0, 0
        if (not 0x10000 <= begin <= end <= cap < MAX_ADDRESS
                or (end - begin) % stride or (cap - begin) % stride
                or end - begin > stride * maximum
                or cap - begin > stride * maximum * 4):
            raise ValueError('hunter radar vector bounds')
        return begin, (end - begin) // stride

    def payload(address, size):
        return b''.join(watch(address + offset, min(65536, size - offset))
                        for offset in range(0, size, 65536))

    def atom(address):
        if not 0x10000 <= address < MAX_ADDRESS:
            raise ValueError('hunter radar state atom pointer')
        raw = b''
        for offset in range(0, 128, 16):
            chunk = watch(address + offset, 16)
            raw += chunk
            if b'\0' in chunk:
                try:
                    return raw.split(b'\0', 1)[0].decode('utf-8', 'strict')
                except UnicodeDecodeError as error:
                    raise ValueError('hunter radar invalid state atom UTF8') from error
        raise ValueError('hunter radar unterminated state atom')

    world = pointer(base + 0x6ee5058 - 0x400000)
    table = pointer(world + 0x398)
    header = watch(table, 0xb0)
    begin, count = vector(header, 0x78, 0x78, 600000)
    buckets = struct.unpack_from('<Q', header, 0x98)[0]
    bucket_count = struct.unpack_from('<I', header, 0xa0)[0]
    if (not 0x10000 <= buckets < MAX_ADDRESS or not 1 <= bucket_count <= 1000000
            or buckets + (bucket_count + 1) * 8 > MAX_ADDRESS):
        raise ValueError('hunter radar hash bounds')
    bucket = BEHAVIOR_ID % bucket_count
    node = struct.unpack('<Q', watch(buckets + bucket * 8, 8))[0]
    seen = set()
    found = None
    chain = []
    while node:
        if node in seen or len(seen) >= 4096:
            raise ValueError('hunter radar hash chain/cycle bounds')
        seen.add(node)
        raw = watch(node, 16)
        key, index, following = struct.unpack('<iIQ', raw)
        chain.append(dict(pointer=hex(node), raw=raw.hex(), key=key, index=index))
        if key == BEHAVIOR_ID:
            if found is not None:
                raise ValueError('hunter radar duplicate hash key')
            found = index
        node = following
    result = dict(schema='original-hunter-radar-behavior-v2', read_only=True,
                  behavior_id=BEHAVIOR_ID, state_category=STATE_CATEGORY,
                  world=hex(world), table=hex(table), table_header=header.hex(),
                  table_header_sha256=hashlib.sha256(header).hexdigest(),
                  element_count=count, hash_bucket=bucket, hash_bucket_count=bucket_count,
                  hash_chain=chain, missing=found is None, cases=[])
    if found is not None:
        if found >= count:
            raise ValueError('hunter radar hash element index bounds')
        address = begin + found * 0x78
        raw = watch(address, 0x78)
        if struct.unpack_from('<I', raw, 0x20)[0] != BEHAVIOR_ID:
            raise ValueError('hunter radar hash/element ID mismatch')
        result['element'] = dict(pointer=hex(address), index=found, raw=raw.hex(),
                                 raw_sha256=hashlib.sha256(raw).hexdigest())
        cases, case_count = vector(raw, 0x58, 0xb0, 64)
        for case_index in range(case_count):
            address = cases + case_index * 0xb0
            case = watch(address, 0xb0)
            out = dict(index=case_index, pointer=hex(address), raw=case.hex(),
                       raw_sha256=hashlib.sha256(case).hexdigest(),
                       sex=struct.unpack_from('<I', case)[0],
                       size_flags=list(case[4:7]), redo_add_when_add_layer_raw=case[7],
                       selected=False, selection_policy='read all original cases; do not choose',
                       sections={})
            # Case has THREE original compact sections, each38B: add+8,
            # persist+40, remove+78 (reflection48C7212/7366/74BA). V1 read
            # only add and cannot prove absence of a persist/remove state.
            for phase, offset in (('add', 0x08), ('persist', 0x40), ('remove', 0x78)):
                ptr_begin, ptr_count = vector(case, offset + 8, 8, 4096)
                meta_begin, meta_count = vector(case, offset + 0x20, 4, 256)
                pointers = list(struct.unpack('<' + 'Q' * ptr_count,
                    payload(ptr_begin, ptr_count * 8))) if ptr_count else []
                metadata = payload(meta_begin, meta_count * 4) if meta_count else b''
                entries = list(struct.iter_unpack('<BBH', metadata))
                if sum(entry[2] for entry in entries) != ptr_count:
                    raise ValueError('hunter radar meta count/pointer count mismatch')
                section = dict(offset=offset, meta_raw=metadata.hex(), groups=[])
                out['sections'][phase] = section
                position = 0
                for kind, reserved, number in entries:
                    targets = pointers[position:position + number]
                    position += number
                    group = dict(type=kind, reserved=reserved, count=number,
                                 pointers=[hex(value) for value in targets], states=[])
                    if kind == STATE_CATEGORY:
                        if number > 64:
                            raise ValueError('hunter radar state referent count bounds')
                        for target in targets:
                            state = watch(target, 0x28)
                            state_name = atom(struct.unpack_from('<Q', state, 0x18)[0])
                            group['states'].append(dict(pointer=hex(target), raw=state.hex(),
                                raw_sha256=hashlib.sha256(state).hexdigest(), state=state_name,
                                recognized_radar_state=state_name in ('Radar', 'Radar_All')))
                    else:
                        group['unparsed'] = 'unknown/other native category; no referent read or execution'
                    section['groups'].append(group)
            result['cases'].append(out)
    # Check original raw owner pointers, vector headers, hash chain, parameters,
    # and strings again. A mixture of snapshots is never returned as evidence.
    stable_digest = hashlib.sha256()
    for (address, size), original in sorted(observed.items()):
        if read(address, size) != original:
            raise ValueError('hunter radar snapshot changed during read')
        stable_digest.update(struct.pack('<QQ', address, size))
        stable_digest.update(original)
    # Owner fences are checked last as well as during the payload pass, so a
    # role/world transition while checking heap payloads cannot publish them.
    for address, size in ((base + 0x6ee5058 - 0x400000, 8),
                          (world + 0x398, 8), (table, 0xb0),
                          (buckets + bucket * 8, 8)):
        if read(address, size) != observed[(address, size)]:
            raise ValueError('hunter radar final owner/hash fence changed')
    result['stable_observation_sha256'] = stable_digest.hexdigest()
    result['bytes_read'] = byte_limit - remaining
    result['native_evidence'] = dict(lookup='19FF7EB..19FF7FF world+398 ->48C54C0',
        hash='7DA420->729AD0 signed key;78EA80->6A9B00 modulo;7E5030 next+8',
        element='89FBD0/7E2120 stride78;48C55EB node+4 index;48C5471 element+20 ID',
        cases='48C59C0/77F8F0 strideB0;48C6C7D sex;6DD2/6EEA/7002 size;711A redoAdd',
        sections='48C7212 add+8;48C7366 persist+40;48C74BA remove+78',
        compact='4A025A0 ptrvector+8/meta+20;77F8D0/794180 meta stride4',
        category='19FC8C0 global6892CB0=(6892890+44*18);19FC91D->19FB240',
        state='19FB24D..2BF parameters+18 atom;714E40..E7C returns UTF8 charptr')
    return result
