"""只读提取原导师定义及其开始条件明确引用的Buff4130；不操作界面。"""
from pathlib import Path
import argparse
import hashlib
import json
import struct
import sys
import types

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
sys.path.insert(0, str(CORE))
import read_entry_buff_conditions as owned
import read_fashion_buff_resources as buffs
from identity_contract_npc_reader import read_npc_metadata

MAX_BYTES, MAX_SECONDS = 144 * 1024 * 1024, 45


def request():
    path = HERE / 'resources_mpdz_npc_graph.json'
    raw = path.read_bytes()
    graph = json.loads(raw)
    condition = graph['npcs']['20104735']['conditions']['196']
    if int(condition['attributes']['iType']) != 33 or condition['arrays']['data'][0] != 4130:
        raise ValueError('原门派打坐开始条件发生变化')
    return dict(exact_buff_ids=[4130], exact_npc_ids=sorted(map(int, graph['npcs'])),
                source=dict(path=path.relative_to(CORE).as_posix(), sha256=hashlib.sha256(raw).hexdigest()))


def capture(rd, base, proof, exe_hash, req):
    owned.validate_code_guards(rd, base, proof, exe_hash)
    definitions = buffs.capture(rd, base, proof, exe_hash, req)['conditions']
    npcs = read_npc_metadata(rd, base, ids=req['exact_npc_ids'])
    strings = {}

    def text(pointer):
        if not pointer:
            return None
        result = b''
        for offset in range(0, 4096, 16):
            raw = rd(pointer + offset, 16)
            strings[pointer + offset] = raw
            result += raw
            if b'\0' in raw:
                return result.split(b'\0', 1)[0].decode('utf-8', 'strict')
        raise ValueError('导师资源字符串越界')

    begin = struct.unpack('<Q', bytes.fromhex(npcs['header'])[:8])[0]
    for row in npcs['rows']:
        raw = bytes.fromhex(row['raw_hex'])
        for key, offset in (('title', 0x18), ('default_dialog', 0x178),
                            ('default_subtitle', 0x180), ('hide_condition', 0x190)):
            row[key] = text(struct.unpack_from('<Q', raw, offset)[0])
        for key, offset in (('gender', 0x20), ('show_type', 0x34), ('interactive_type', 0x1f4)):
            row[key] = struct.unpack_from('<i', raw, offset)[0]
        for key, offset in (('offset_z', 0xc8), ('scale_xy', 0xe0), ('scale_z', 0xe4)):
            row[key] = struct.unpack_from('<f', raw, offset)[0]
        row['use_position_directly'] = raw[0x228]
        if rd(begin + row['source_index'] * npcs['stride'], npcs['stride']) != raw:
            raise ValueError('导师原资源在提取期间发生变化')
    for address, raw in strings.items():
        if rd(address, len(raw)) != raw:
            raise ValueError('导师资源字符串在提取期间发生变化')
    world = struct.unpack('<Q', rd(base + 0x6ee5058 - 0x400000, 8))[0]
    table = struct.unpack('<Q', rd(world + 0x2f8, 8))[0]
    if rd(table + 0x78, 24).hex() != npcs['header']:
        raise ValueError('导师表头在提取期间发生变化')
    owned.validate_code_guards(rd, base, proof, exe_hash)
    complete = definitions['capture_complete'] and not npcs['missing']
    return dict(conditions=dict(definitions=definitions, npcs=npcs, capture_complete=complete))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True)
    args = parser.parse_args()
    owned.validate_session(args.session)
    req = request()
    paths = (Path(__file__), Path(owned.__file__), Path(buffs.__file__),
             CORE / 'identity_contract_npc_reader.py', CORE / req['source']['path'],
             owned.PROOF, CORE / 'read_tiger_tail_skill_conditions.py',
             CORE / 'static/combat/entry_buff_condition_reader.py',
             CORE / 'static/combat/basic_attack_motion_reader.py')
    hashes = lambda req: {p.relative_to(CORE).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    namespace = dict(owned.BoundedRead.__call__.__globals__, MAX_BYTES=MAX_BYTES, MAX_SECONDS=MAX_SECONDS)
    init = types.FunctionType(owned.BoundedRead.__init__.__code__, namespace)
    init.__kwdefaults__ = owned.BoundedRead.__init__.__kwdefaults__
    bounded = type('MpdzRead', (), {'__init__': init, '__call__': types.FunctionType(owned.BoundedRead.__call__.__code__, namespace)})
    runner = types.FunctionType(owned.run.__code__, dict(owned.run.__globals__, load_request=lambda: req,
        source_hashes=hashes, capture=capture, BoundedRead=bounded, MAX_BYTES=MAX_BYTES, MAX_SECONDS=MAX_SECONDS))
    destination = HERE / (args.session + '_mpdz_resources.json')
    if destination.exists():
        raise FileExistsError('该会话已有门派打坐原资源快照')
    result = runner(args.session)
    result['schema'] = 'owned-fixed-mpdz-resources-v1'
    with destination.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(json.dumps(dict(path=str(destination), complete=result['capture_complete'], bytes_read=result['bytes_read'])))


if __name__ == '__main__':
    main()
