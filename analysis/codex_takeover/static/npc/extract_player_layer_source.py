"""Extract saved native layer evidence without attaching to or executing the game."""
from pathlib import Path
import hashlib
import json
import sys

sys.dont_write_bytecode = True
STATIC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STATIC))
import current_listen_static as c

ROOT = STATIC.parents[2]
CANONICAL = STATIC.parent
OUTPUT = Path(__file__).with_name('player_layer_source_audit.json')


def evidence(key, va, size, meaning):
    for region in c.MAP['regions']:
        delta = va - region['va']
        if 0 <= delta and delta + size <= region['size']:
            path, offset = c.DUMP_PATH, region['off'] + delta
            break
    else:
        rva = va - c.IB
        section = next(s for s in c.PE.sections if
                       0 <= rva - s.VirtualAddress and
                       rva - s.VirtualAddress + size <= s.SizeOfRawData)
        path = c.EXE_PATH
        offset = section.PointerToRawData + rva - section.VirtualAddress
    with path.open('rb') as source:
        source.seek(offset)
        raw = source.read(size)
    assert len(raw) == size and raw == c.rd(va, size), key
    return dict(id=key, meaning=meaning, va=hex(va), size=size,
                source=str(path), file_offset=offset, file_offset_hex=hex(offset),
                raw_hex=raw.hex(), sha256=hashlib.sha256(raw).hexdigest(),
                instructions=[dict(va=hex(i.address), raw_hex=i.bytes.hex(),
                                   mnemonic=i.mnemonic, operands=i.op_str)
                              for i in c.MD.disasm(raw, va)] if key != 'E03' else [])


specs = [
    ('E01', 0x1ab5e10, 7, 'secondary+F0 value getter: uint32 at this+5BC; this=actor+20, hence actor+5DC'),
    ('E02', 0x1ab5f40, 8, 'secondary+F8 pointer getter: address this+5BC'),
    ('E03', 0x54af630, 24, 'secondary vtable 54AF540 slots F0/F8/100: 1AB5E10, 1AB5F40, 1A49F70; little-endian qwords'),
    ('E04', 0x1a49f70, 0x77, 'secondary+100 setter: copies input dwords to this+5BC/+5C0; conditional linked-actor propagation uses same virtual slot'),
    ('E05', 0x2f59197, 0xc2, 'native movement sync producer: actor+20 E8 physical XYZ, F8 metadata, ECX=[metadata], then CL -> controller+2B6 after XYZ at +2AA/+2AE/+2B2'),
    ('E06', 0x2f594a3, 0x1c, 'native sync producer copies 13-byte path records, including byte +C, stride 0D'),
    ('E07', 0x2f59555, 0x16, 'sync producer calls dispatcher 1D4F150 with message 5; this evidence is NOT a claim this exact function sends request 4'),
    ('E08', 0x3922ae0, 0x69, '13-byte encoder: three dwords then raw byte structure+C'),
    ('E09', 0x3922b50, 0x128, '13-byte decoder: three big-endian dwords then raw byte -> structure+C; bounds fail with -2'),
    ('E10', 0x393e550, 0x24, 'move path encoder: stride13, positions at object+4+i*13, call3922AE0'),
    ('E11', 0x393e6d0, 0x26, 'move path decoder loop: stride13, positions at object+4+i*13, call393E6E1 ->3922B50'),
    ('E12', 0x1a8e7d0, 0x3e, 'secondary+E8 selects alternate physics view, then view vtable+1E8'),
    ('E13', 0x182d240, 0xe, 'physical getter returns [view+100]+9C: only XYZ, no layer read'),
    ('E14', 0x2f60df4, 0x66, 'native movement target calculation: secondary+F0 result ->R11D ->R9D of navigation provider virtual+10'),
]
records = [evidence(*spec) for spec in specs]
assert c.rd(0x1ab5e10, 7).hex() == '8b81bc050000c3'
assert c.rd(0x1ab5f40, 8).hex() == '488d81bc050000c3'
assert c.rd(0x1a49f7b, 6).hex() == '8981bc050000'
assert c.rd(0x2f591ca, 2).hex() == '8b08'
assert c.rd(0x2f59253, 6).hex() == '888bb6020000'
assert c.rd(0x3922c67, 4).hex() == '4188490c'
assert c.rd(0x3922b29, 5).hex() == '410fb6430c'

source_ranges = [
    ('static/npc/terrain_bridge.js', 17, 24),
    ('static/npc/terrain_bridge.js', 295, 322),
    ('npc_terrain.py', 230, 243),
    ('native_world_npcs.py', 464, 472),
    ('native_dungeon_runtime.py', 224, 238),
    ('native_movement_state.py', 22, 66),
    ('career_session.py', 1237, 1250),
]
excerpts = []
for name, first, last in source_ranges:
    path = CANONICAL / name
    lines = path.read_text(encoding='utf-8').splitlines()
    excerpts.append(dict(path=str(path), first_line=first, last_line=last,
                         text='\n'.join(lines[first-1:last])))
paths = [c.EXE_PATH, c.DUMP_PATH, c.MAP_PATH, STATIC/'current_listen_static.py',
         Path(__file__), CANONICAL/'observe_movement.py', CANONICAL/'observe_movement.js']
paths += [CANONICAL/name for name, _, _ in source_ranges]
paths += [STATIC/'protocol'/name for name in ('move_position_setter.txt',
          'move_position_setter_tail.txt', 'move_vec_full.txt', 'move_fields_names.txt',
          'move_codec_review.txt', 'move_position_decoders.txt')]
identities = [dict(path=str(p), size=p.stat().st_size,
                   sha256=hashlib.sha256(p.read_bytes()).hexdigest())
              for p in dict.fromkeys(paths)]
report = dict(
    task='真实客户端玩家layer只读源审计', date='2026-11-25', canonical=str(CANONICAL),
    status='static_native_read_source_identified_runtime_layer1_unverified',
    conclusion={
        'read_source': 'actor+0x5DC holds a 32-bit native metadata value; its low byte is explicitly copied into the current native movement position layer. No Z/XY inference.',
        'value_getter': 'secondary=(actor+0x20); vtable+0xF0 ->0x1AB5E10; returns DWORD [secondary+0x5BC]',
        'pointer_getter': 'secondary vtable+0xF8 ->0x1AB5F40; returns secondary+0x5BC',
        'setter': 'secondary vtable+0x100 ->0x1A49F70; first input DWORD ->secondary+0x5BC; next DWORD ->secondary+0x5C0. Second field semantics not established.',
        'read_write_status': 'Same-address setter/getters and native movement layer read are byte-verified; the callers that maintain this field on every terrain-layer transition have not been fully recovered.',
        'evidence_ids': ['E01','E02','E03','E04','E05','E14'],
    },
    root_cause={
        'producer': 'terrain_bridge.js makePlayerSample line22 invents zero after reading only physical XYZ.',
        'receiver': 'npc_terrain.py lines239/242 require and recompute zero. Merely relaxing validation does not provide an actual native layer.',
        'consumers': 'NativeWorldNpcs._refresh_native_position copies sample.position verbatim; DungeonRuntime.entry_sample returns terrain.player_sample (except scoped entry-pose override), _sample carries its layer into physical tuple.',
        'runtime_reproduction': 'Parent user reports authentic 12314 MEET blocked at layer0 and copied sample injection allows full0->8. This agent did not perform or independently replay that run.',
    },
    movement_fallback={
        'wire_contract': 'MovementState checks size/opcode/selector and selected actor. 0xC: exactly41-byte inner, position >iiiB at28, layer byte40. 0x4: count0..20 at28, length50+13*count; first position at32, first layer byte44; later positions are destinations. Count0 supplies no sample.',
        'native_codec_evidence': ['E08','E09','E10','E11'],
        'fresh_association': False,
        'reason': 'MovementState has no timestamp, scene/map/epoch binding or terrain source_sequence. sampled persists after receipt; a move first point is historical start, not continuously updated physics. Same actor and recent receive time alone cannot establish same-frame layer.',
        'boundary': '0xC proves its own reported stop point/layer; 0x4 proves its own first start point/layer. Neither is authorized evidence to graft the layer onto an unrelated fresh TerrainBridge XYZ.',
        'observe_movement': 'observe_movement.py loads a Frida Interceptor script and is not a passive offline source. Existing script reads controller/input/mode, not this layer field; neither script was executed.',
    },
    minimal_repair_guidance={
        'scope': 'Guidance only; no production change made.',
        'source': 'Read the verified native field alongside the existing owned actor/physics sample. Verify secondary F0/F8 slot target and getter bytes for this build. Native byte-equivalent is actor.add(0x5DC).readU8(); full getter returns uint32 and observed valid domain outside layer0/1 is not runtime established.',
        'coherence': 'Keep existing actor/RID/world/view identity guards. Capture layer in the same client tick as physical XYZ; reject changed identity or unavailable/mismatched source instead of substituting0. Re-read field/identity around XYZ if needed; static evidence does not guarantee an atomic multi-field snapshot.',
        'receiver': 'Carry sourced layer end-to-end; update both zero-specific receiver checks with a native byte contract and retain XYZ/Z-scale validation. No change to quest-required layer1.',
        'required_runtime_check': 'On a separately authorized real layer1 run compare sampled native+5DC/getter, same-actor movement 4/C layer bytes where available, and fresh TerrainBridge sample. No real layer1 values were observed by this audit.',
    },
    provenance_limits=[
        'Code bytes come from historical client_text_nr2.bin and its explicit map; they are not asserted to equal the current on-disk protected text or any running process.',
        'Vtable bytes come from the supplied EXE raw sections; image preferred base is0x400000. Runtime absolute addresses require module.base+(VA-0x400000).',
        'No IDA open/retry, installation, process injection, launch, attach, network lookup, or production edit occurred. REA binary_session only reported no open target; unavailable Ghidra and previously failed IDA were not attempted.',
        'Bounded review covered supplied sampling/consumer/codec sources, nearby getter/setter vtables and native movement producer/target paths. It does not establish every writer, every transport/alternate physics case, or a runtime transition.',
    ],
    artifacts=identities, native_evidence=records, source_excerpts=excerpts,
)
OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
print(json.dumps(dict(output=str(OUTPUT), native_records=len(records),
                      result=report['status']), ensure_ascii=False))
