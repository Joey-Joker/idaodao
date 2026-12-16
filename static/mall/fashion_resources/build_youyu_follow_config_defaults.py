"""Fixed original fashion config and ACL source evidence, static only."""
from pathlib import Path
import hashlib
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parents[1] / 'world_mobs'))
import current_listen_static as s
from probe_original_sources import path_hash

STEM = 'youyu_follow_config_defaults_20261112'
SPANS = [
    ('fashion_config_global_init', 0x1C9C930, 0x54),
    ('fashion_config_constructor', 0x1B7B7E0, 0x25D),
    ('fashion_config_xml_load', 0x1B7BB00, 0x138),
    ('knot_and_turnlimit_reflection_defaults', 0x1B7B5D3, 0x20D),
    ('default_100_double', 0x582F1F8, 8),
    ('default_turn_half_double', 0x582EBE8, 8),
    ('vec2_xy_names_data', 0x5363840, 8),
    ('float_property_factory', 0x70BB60, 0x90),
    ('float_property_vtable_data', 0x5360420, 0x260),
    ('float_is_integer_false', 0x6BA510, 3),
    ('float_default_setter', 0x70CE50, 0xD),
    ('acl_constructor', 0x26C03C0, 0x182),
    ('acl_all_rules_consumer', 0x26C06C0, 0x1C9),
    ('acl_modify_rules_consumer', 0x26C0DA0, 0x28B),
    ('acl_packet_wrappers', 0x224CFF0, 0x27),
    ('acl_opcode_registration', 0x1D5A45B, 0x28),
    ('follow_mode_selection', 0x2E3D879, 0x52),
    ('negative_knot_uses_config', 0x2E3BAD1, 0x6B),
]

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def main():
    base_path = HERE / 'youyu_follow_coordinate_addendum_20261112.json'
    assert sha(base_path.read_bytes()) == '58f64d5e80a9f27ed7f4f3355972b7ee64f184952f7f657052fe4978b0f6841f'
    blob = bytearray()
    asm = []
    segments = []
    strings = {}
    for name, va, length in SPANS:
        raw = s.rd(va, length)
        assert len(raw) == length
        segments.append(dict(label=name, va=hex(va), length=length, blob_offset=len(blob), sha256=sha(raw)))
        blob.extend(raw)
        asm.append(f'\n[{name}] {va:#x} +{length:#x} SHA256={sha(raw)}\n')
        if name.endswith('_double'):
            asm.append(f'{va:#x} {raw.hex()} = {struct.unpack("<d",raw)[0]}\n')
        elif name.endswith('_data'):
            asm.append(raw.hex() + '\n')
        else:
            for i in s.MD.disasm(raw, va):
                notes = []
                for op in i.operands:
                    if op.type == s.X86_OP_MEM and op.mem.base == s.X86_REG_RIP:
                        target = i.address + i.size + op.mem.disp
                        value = s.string(target)
                        if value:
                            b = value.encode('ascii') + b'\0'
                            strings[hex(target)] = dict(text=value, hex=b.hex(), sha256=sha(b))
                            notes.append(f'{target:#x} {value}')
                asm.append(f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic:8} {i.op_str} {"; ".join(notes)}\n')
    bp = HERE / (STEM + '.bin')
    ap = HERE / (STEM + '.asm.txt')
    bp.write_bytes(blob)
    ap.write_text(''.join(asm), encoding='utf-8')
    rtti = []
    for vt in (0x54D8000,0x560C368,0x5360420):
        col = struct.unpack('<Q',s.rd(vt-8,8))[0]
        td = s.IB + struct.unpack('<I',s.rd(col+12,4))[0]
        text = s.rd(td+16,120).split(b'\0')[0]
        rtti.append(dict(vtable=hex(vt),col=hex(col),col_hex=s.rd(col,24).hex(),type_descriptor=hex(td),
                         type_name=text.decode('ascii'),type_name_hex=(text+b'\0').hex(),type_name_sha256=sha(text+b'\0')))
    paths = [r'Data\Config\QSFashionInteractConfig.xml',
             r'Data\Config\QSFashionInteractConfig.bin',
             r'Data\Config\QSFashionInteractConfig.xml.bin',
             r'Cache\Data\Config\QSFashionInteractConfig.bin']
    probes = []
    for relative in ('SFC/TableBin.sfc', 'Cache/otherbin.sfc'):
        archive = ROOT / relative
        with archive.open('rb') as stream:
            header = stream.read(12)
            magic, version, count = struct.unpack('<III', header)
            assert (magic, version) == (0x1A434653, 4)
            raw_index = stream.read(count*12)
        index = dict(struct.iter_unpack('<QI', raw_index))
        probes.append(dict(archive=str(archive.resolve()), archive_bytes=archive.stat().st_size,
                           index_count=count, index_sha256=sha(raw_index),
                           exact_paths=[dict(path=p, path_hash=hex(path_hash(p)), offset=index.get(path_hash(p))) for p in paths]))
    retained = []
    for relative in ('analysis/codex_takeover/static/dungeons/event_chain/all_vfs_names.jsonl', 'analysis/vfs/out/manifest.jsonl'):
        p = ROOT / relative
        raw = p.read_bytes()
        matches = [line.decode('utf-8') for line in raw.splitlines() if b'QSFASHIONINTERACTCONFIG' in line.upper()]
        retained.append(dict(path=str(p.resolve()), bytes=len(raw), sha256=sha(raw), exact_name_matches=matches))
    f = {
        'schema': 'original-youyu-follow-config-defaults-v1',
        'method': 'Static saved original EXE/text, exact two SFC resource index lookups and two retained VFS name indexes only. No Table.bin body scan, RPM, native execution, resource load, client restart or production edits.',
        'source_addendum': dict(path=str(base_path.resolve()), sha256=sha(base_path.read_bytes())),
        'native_sources': [dict(path=str(p.resolve()), sha256=sha(p.read_bytes())) for p in (s.EXE_PATH,s.DUMP_PATH,s.MAP_PATH)],
        'native_blob': dict(path=str(bp.resolve()), bytes=len(blob), sha256=sha(blob)),
        'assembly': dict(path=str(ap.resolve()), sha256=sha(ap.read_bytes())),
        'native_segments': segments,
        'original_strings': strings,
        'original_class_rtti': rtti,
        'fashion_config': {
            'global': '0x67ef898', 'original_class': 'QSFashionInteractConfig',
            'lifecycle': '0x1c9c930 allocates0x258 bytes and calls0x1b7b7e0. Constructor primary VT0x54d8000 identifies the class; it calls0x1b7bb00, whose0x1b7bb4f names Data\\Config\\QSFashionInteractConfig.xml and calls inherited load slot+C8.',
            'knot': {'name': 'mKnotOffset', 'type': 'QSVec2f', 'offset': '0x24c',
                     'registered_defaults': {'X': 0.0, 'Y': 100.0},
                     'proof': '0x1b7b5d3..b62d registers QSVec2f mKnotOffset at+24C,size8. Original lowercase x/y names at0x5363840/44. Nested float member offset0 (x) gets0 via xorps xmm1 at0x1b7b6a7; nested offset4 (y) gets exact double100 from0x582f1f8 at0x1b7b729. Factory0x70bb60 installs FloatProperty VT0x5360420, whose+200 is false and+258 converts double default to f32 metadata+48.'},
            'turn_limit': {'name': 'mTrainTurnLimit', 'type':'float', 'offset': '0x254', 'registered_default': 0.5, 'constructor_initial_value_before_load':0,
                           'proof': '0x1b7b747 names field;0x1b7b75a registers+254 using same FloatProperty factory. VT+200=0x6ba510 returns false, so0x1b7b7be loads double0.5 constant0x582ebe8 and calls VT+258=0x70ce50, which converts to f32 and stores metadata+48. Constructor initially zeros+254 at0x1b7ba0b before XML load; this is distinct from reflected default0.5.'},
            'consumer': '0x2e3bb0d..bb2d replaces BOTH supplied knot components if either is negative, reading config mKnotOffset.X/Y at+24C/+250; it then reads mTrainTurnLimit+254. Nonnegative zero is not replaced.',
            'defaults_boundary': 'These are recovered original reflection/schema defaults. The XML loader may override them. Original XML body and live post-load values were not recovered, so do not label0/100 as measured/live configured values.',
        },
        'acl_rule_source': {
            'global': '0x6ee5078', 'original_class': 'QSACLManager',
            'constructor': '0x26c03c0 assigns global and VT0x560c368; list begin/end/capacity+10/+18/+20 are initially zero. Its complete constructor through0x26c0541 initializes collections and does not populate the follow selector triplet.',
            'message_registration': [{'opcode':'0x537d','handler':'0x224cff0','consumer':'0x26c06c0'}, {'opcode':'0x537e','handler':'0x224d000','consumer':'0x26c0da0'}],
            'registration_proof': '0x1d5a45b..a482 registers the two handler pointers and opcodes.0x224cff0/d000 obtains QSACLManager global and passes message body+4 to its consumer.',
            'full_update': '0x26c06c0 clears existing list; body count at+0 drives copying0x29-byte entries from body+4 into manager+10/+18/+20. Thus the triplet matching rule is supplied by the original message state, not a hardcoded static record.',
            'incremental_update': '0x26c0da0 updates the same0x29-byte entry collection with add/remove/clear branches. This task identifies the source without inventing protocol field names or a full537E codec.',
            'follow_gate': '0x2e3d879..d8ca scans list entries for first three i32 values1,0xBB,0x11; match selects new manager, otherwise old; null global uses cached byte0x71e2b98.',
            'initial_default': 'A newly constructed non-null QSACLManager has an empty rule vector, so this follow handler selects old until state is populated with the matching triplet. Static evidence does not determine what original server537D/E has delivered in any running session.',
            'resource_boundary': 'No static config value is assigned to this triplet by the inspected constructor. The required actual value is the retained/live original537D/E state, not an assumed ACL XML default. No original server packet capture establishing presence/absence of1,BB,11 was read in this task.',
        },
        'bounded_resource_lookup': {'sfc_indexes': probes, 'retained_vfs_indexes': retained,
                                    'loose_original_xml_exists': (ROOT / 'Data/Config/QSFashionInteractConfig.xml').is_file(),
                                    'boundary': 'The exact XML, BIN and established Cache BIN candidates above have no entry in these two original archive indexes, and exact config name has no entry in these two retained VFS name inventories. This does not prove global resource absence or exhaust unindexed package carriers.'},
        'practical_boundary': 'Original schema0/100 is usable only when explicitly described as recovered default policy or when the real XML config is established to use it. New-mode follower destination trajectories still require per-ownRID valid target snapshots; none of these defaults recovers original server FollowLink queue generation.',
    }
    assert struct.unpack('<d',s.rd(0x582F1F8,8))[0] == 100.0
    assert struct.unpack('<d',s.rd(0x582EBE8,8))[0] == 0.5
    assert struct.unpack('<Q',s.rd(0x5360420+0x200,8))[0] == 0x6BA510
    assert struct.unpack('<Q',s.rd(0x5360420+0x258,8))[0] == 0x70CE50
    assert all(x['offset'] is None for p in probes for x in p['exact_paths'])
    out = HERE / (STEM + '.json')
    out.write_text(json.dumps(f,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(path=str(out.resolve()), sha256=sha(out.read_bytes()), spans=len(segments), bytes=len(blob)),ensure_ascii=False))

if __name__ == '__main__':
    main()
