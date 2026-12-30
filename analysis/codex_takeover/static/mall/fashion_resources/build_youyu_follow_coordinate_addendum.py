"""Fixed direct-consumer coordinate follow-up; static saved files only."""
from pathlib import Path
import hashlib
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import current_listen_static as s

STEM = 'youyu_follow_coordinate_addendum_20261112'
BASE = HERE / 'youyu_follow_wire_static_20261112.json'
SPANS = [
    ('old_group_constructor', 0x2E38C70, 0x80),
    ('old_member_constructor', 0x2E3B1A0, 0x480),
    ('old_knot_transform', 0x2E3BAD1, 0x1A7),
    ('new_exact_rid_sample_match', 0x2E3EF20, 0xC0),
    ('new_raw_target_conversion', 0x2E3E3D0, 0x550),
    ('new_cached_own_rid_pose', 0x2E3E920, 0x600),
    ('new_group_and_member_creation', 0x2E3F120, 0x270),
    ('handler_mode_source', 0x2E3D840, 0x90),
    ('angular_thunks', 0x40B0702, 12),
    ('pi_f32', 0x582F064, 4),
    ('two_pi_f32', 0x582F958, 4),
    ('minus_two_pi_f32', 0x5830234, 4),
]

def sha(b):
    return hashlib.sha256(b).hexdigest()

def main():
    base = json.loads(BASE.read_text(encoding='utf-8'))
    assert sha(BASE.read_bytes()) == '7702db28dbe0a92e15e3edc03ea47a79ff839f97cdd3cab3db6272d6b9c90ca3'
    blob = bytearray()
    manifest = []
    asm = []
    for label, va, size in SPANS:
        raw = s.rd(va, size)
        assert len(raw) == size
        manifest.append(dict(label=label, va=hex(va), length=size, blob_offset=len(blob), sha256=sha(raw)))
        blob.extend(raw)
        asm.append(f'\n[{label}] {va:#x} +{size:#x} SHA256={sha(raw)}\n')
        if label.endswith('_f32'):
            asm.append(f'{va:#x}: {raw.hex()} = {struct.unpack("<f", raw)[0]}\n')
        else:
            for i in s.MD.disasm(raw, va):
                asm.append(f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic:8} {i.op_str}\n')
    bp = HERE / (STEM + '.bin')
    ap = HERE / (STEM + '.asm.txt')
    bp.write_bytes(blob)
    ap.write_text(''.join(asm), encoding='utf-8')
    f = {
        'schema': 'original-follow-link-direct-coordinate-consumer-addendum-v1',
        'method': 'Only previously saved original EXE/text. Fixed D41/D42 direct consumer dataflow and directly referenced constructors/constants. No RPM/native/resource load/restart or production mutation.',
        'base_facts': dict(path=str(BASE.resolve()), sha256=sha(BASE.read_bytes())),
        'original_sources': base['sources'],
        'native_blob': dict(path=str(bp.resolve()), size=len(blob), sha256=sha(blob)),
        'assembly': dict(path=str(ap.resolve()), sha256=sha(ap.read_bytes())),
        'native_segments': manifest,
        'coordinates': {
            'raw_world_xy': 'D41 iPos_x/y are absolute engine world XY, signed integer converted directly to float, scale1. No division/multiplication by100/1000 or addition of leader position in the direct consumers.',
            'old_evidence': '0x2e3c2ce..2ed initializes head group+28/+2C from row0 XY by cvtdq2ps; then passes these values to original terrain height/correction0x1812650/0x153b2b0.0x2e3c553..567 puts follower row XY directly in member+44/+48.',
            'new_evidence': '0x2e3ef9d/fa1 matches rowRID to member+8;0x2e3efc0..fce passes that own row direction/XY to0x2e3e3d0.0x2e3e4ea..500 performs signed i32->f32;0x2e3e7bb/c5 stores Y/X to member+3C/+38. The follower current height is retained separately, then original tick terrain correction may adjust it.',
            'new_cached_lookup': '0x2e3e9ac loads member ownRID(+8);0x2e3e9d9 compares it against each cached ALL row RID.0x2e3e9f5..ea2d copies the matching row XY directly to own target/current+38/+3C/+4C/+50 during visibility restore. It does not search first row/leader RID to derive follower target.',
            'physical_unit_boundary': 'Proved numerical unit is the same unit used by original actor/world/terrain coordinates, one wire integer equals one engine world unit. No independent evidence here identifies meters, centimeters, real-world distance or external UI map scaling.',
            'height_boundary': 'Wire has XY only, no Z. Do not synthesize world Z from either knot value; height comes from actor/terrain path.',
        },
        'knot_offsets': {
            'old_path': 'D41 header+4/+8 and D42+10/+14 convert signed i32 to f32 without scaling and are passed to member ctor0x2e3b1a0; constructor stores the float2 at member+88/+8C. They are local displacement components, not absolute world XY.',
            'old_relative_basis': '0x2e3b8c0 first obtains predecessor/head pose through0x2e3cc00 and direction through0x2e3cd90.0x2e3bad1..bc6e transforms the two knot components through a basis built from predecessor direction and adds the resulting displacement to predecessor XYZ. Thus offsets are relative to the chain predecessor frame; they are not added unrotated to the group leader world coordinates.',
            'old_negative_default': 'At0x2e3bb0d..bb2d, if either supplied float component is below zero, BOTH components are replaced by config object global0x67ef898 fields+0x24C/+0x250. Additional motion parameter reads+0x254. Actual values and semantic field names are not recovered in this bounded task; zero is retained, not replaced by this branch.',
            'axis_boundary': 'The fixed code proves a predecessor-relative two-axis displacement. No new label such as centimeters, required spacing, backward-vs-lateral sign convention or universal server parameter meaning is assigned without resolving the matrix helper/caller convention further.',
            'new_path': 'New MODIFY0x2e3f120 reads only leaderRID,targetRID,op to create/remove components. It does not use D42 knot offsets or supplied pose to establish the target. New ALL stores the header but direct member update/tick0x2e3e3d0/0x2e3e920 uses each ownRID row and does not apply knot offsets to derive follower XY.',
        },
        'direction': {
            'native_angular_scale': 'The new direct consumer adds f32 PI=3.1415927410125732 to wire fDirection and subtracts f32 2PI=6.2831854820251465 when above2PI. It then calls paired angular thunks0x40b0702/0x40b0708 to form the actor direction float2. This establishes a radian-valued angle convention at this consumer; no degree-to-radian conversion exists here.',
            'new_formula': 'theta = fDirection + PI; if theta > 2PI: theta -= 2PI.0x2e3e51e..53c and0x2e3ea08..34.',
            'old_formula': 'Old ALL passes raw fDirection to those same two angular thunks and stores their results as direction float2 for head(+34/+38) or follower(+50/+54). It does not add the new-path PI adjustment.',
            'import_name_boundary': 'Paired thunk import names are not resolved in the protected on-disk import carrier; do not claim independently recovered sin-versus-cos function names. PI/2PI constants and the actual add/wrap operations are original raw bytes.',
            'reference_zero_boundary': 'Exact world-axis zero, handedness, client-to-wire inverse and angle normalization below negative2PI are not generalized beyond the shown original arithmetic.',
            'constants': [dict(va=hex(va), hex=s.rd(va,4).hex(), f32=struct.unpack('<f',s.rd(va,4))[0]) for va in (0x582F064,0x582F958,0x5830234)],
        },
        'modes_and_defaults': {
            'manager_selection_source': 'D41 handler0x2e3d879 reads global0x6ee5078. Non-null config holds begin/end pointers+10/+18 to0x29-byte entries; a row whose first three i32 values are1,0xBB,0x11 selects new manager. If no matching row, selects old. Result is cached in byte0x71e2b98; null config uses cache.',
            'selection_default_boundary': 'Cache address0x71e2b98 lies in PE .std virtual zero-fill tail (section RVA0x5F8E000, virtual size0x2580AF8, raw size0x1FB600, byte delta0xE54B98). PE initial zero does not prove a live old-mode choice after original initializers/config loading. Config values and live cache are not read.',
            'fresh_group_remove_mode': 'Old group constructor0x2e38c70 sets+64=0 at0x2e38cdc. New group allocations in ALL and MODIFY set+28=0 at0x2e3f07c and0x2e3f2fe. Therefore fresh protocol-created groups start remove-mode0: follower-only unlink with successor reconnection, or head-target clear. Mode1 suffix removal is a supported branch, not the fresh constructor default.',
            'other_mode_boundary': 'No claim that every live group remains0 forever; the fixed source does not exhaust all possible mode writers. The boolean group+20 starts1; this is the view/control flag checked in tick, distinct from group removal-mode integer and global old/new manager selector.',
            'startup_order': 'In new MODIFY, a matching group with empty member vector returns at0x2e3f184 ->0x2e3f373. New ALL can create an empty head group. Therefore a first ALL that creates only a head group cannot be assumed equivalent to ADD-first. Fresh native new-path bootstrap needs ADD2 to construct member, then ALL with ownRID pose row to set+94 and activate tick.',
        },
        'required_snapshots_and_nonclaim': {
            'proven': 'New client advances its local actor pose between received target snapshots using per-member interpolation/catch-up. Its destination XY for a follower is supplied by that follower ownRID row, not computed from leader row plus spacing.',
            'necessary_payload': 'For each moving follower in new mode, the server/reconstruction must supply meaningful updated follower destination XY and direction under that follower RID in D41. Leader-only updates and repeated unchanged follower current-position samples do not provide a moving queue target to this consumer.',
            'stationary_sample_counterexample': 'If follower ownRID row repeats its present XY while the leader row changes, the consumer still selects the unchanged follower row; no leader offset is added. Such packets preserve/settle the follower at that XY and do not implement following.',
            'unknown_server_algorithm': 'Original server FollowLink target trajectory/spacing/collision/participant validation/sample cadence is not recovered. The client code neither recovers that algorithm nor proves per-render-frame server pushes are required. Any local formation-target algorithm must be explicitly called a reconstruction policy.',
            'old_mode_difference': 'Old member path computes targets from visible local predecessor/head pose and local knot displacement; this capability must not be attributed to the new per-ownRID snapshot path.',
            'normal_uplink': 'No additional proof of ordinary movement uplink in this addendum; prior bounded unknown remains.',
        },
    }
    # Assert the mode defaults directly from the saved original machine bytes.
    assert s.rd(0x2E38CDC,3) == bytes.fromhex('897b64')
    assert s.rd(0x2E3F2FE,3) == bytes.fromhex('897828')
    assert s.rd(0x2E3F07C,4) == bytes.fromhex('44896828')
    out = HERE / (STEM + '.json')
    out.write_text(json.dumps(f, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(path=str(out.resolve()), sha256=sha(out.read_bytes()), bytes=len(blob), segments=len(manifest)), ensure_ascii=False))

if __name__ == '__main__':
    main()
