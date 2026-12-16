"""Fixed original follow-link codec/manager evidence; saved files only."""
from pathlib import Path
import hashlib
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import current_listen_static as s

STEM = 'youyu_follow_wire_static_20261112'
SPANS = [
    ('dispatch_inner', 0x3C3C6F0, 0x80),
    ('dispatch_d41_d42', 0x3C33C5C, 0x44),
    ('dispatch_c8c_da3_block', 0x3C3339B, 0x80),
    ('dispatch_d41_d42_indices_data', 0x3C355E5, 2),
    ('dispatch_d41_d42_target_data', 0x3C354F8, 8),
    ('all_unit_decode', 0x3AE7B90, 0xE0),
    ('all_unit_named_dump', 0x3AE7C70, 0x1A0),
    ('all_decode_and_named_dump', 0x3AE7E10, 0x380),
    ('modify_decode_and_named_dump', 0x3AE8190, 0x350),
    ('u64_decode', 0x38E8430, 0xA0),
    ('float_decode', 0x38E84D0, 0x80),
    ('all_handler', 0x2E3D840, 0x2B0),
    ('modify_handler', 0x2E3DAF0, 0x140),
    ('old_all', 0x2E3C210, 0x410),
    ('old_modify', 0x2E3C620, 0x3B0),
    ('old_remove', 0x2E3D010, 0x1A0),
    ('new_all', 0x2E3EF20, 0x200),
    ('new_modify', 0x2E3F120, 0x270),
    ('new_clear_head_group', 0x2E3F540, 0x130),
    ('new_remove', 0x2E3F670, 0x1A0),
    ('group_append', 0x2E3CEE0, 0x130),
    ('group_head_set', 0x2E3D1B0, 0x80),
    ('group_head_restore', 0x2E3D230, 0x50),
    ('old_manager_tick', 0x2E3CA20, 0x1E0),
    ('new_manager_tick', 0x2E3F3E0, 0x160),
    ('world_tick_callsite', 0x1CEB9C0, 0x4E),
    ('old_member_tick', 0x2E3B8C0, 0x950),
    ('old_read_predecessor_pose', 0x2E3CC00, 0x190),
    ('old_read_head_direction', 0x2E3CD90, 0x150),
    ('new_member_ctor', 0x2E3DC30, 0x240),
    ('new_member_destruct', 0x2E3DE70, 0x100),
    ('new_member_tick', 0x2E3DF70, 0x460),
    ('new_member_sample_update', 0x2E3E3D0, 0x550),
    ('new_member_cached_sample', 0x2E3E920, 0x600),
    ('actor_lookup_including_main', 0x265D780, 0x300),
    ('main_secondary_vtable', 0x54AF540, 0x108),
    ('server_link_component_vtable', 0x56B85D0, 0x48),
    ('position_setter', 0x1A70070, 0x1B0),
    ('position_storage', 0x1A1AB90, 0x100),
    ('direction_setter', 0x1A65100, 0x90),
    ('direction_view_forward', 0x1A8F260, 0x90),
    ('animation_update', 0x1A1ECC0, 0xD0),
    ('move_disable_refcount', 0x1A25CF0, 0x80),
]

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def main():
    native = bytearray()
    manifest = []
    assembly = []
    strings = {}
    for label, va, length in SPANS:
        raw = s.rd(va, length)
        assert len(raw) == length, label
        manifest.append(dict(label=label, va=hex(va), length=length,
                             blob_offset=len(native), sha256=digest(raw)))
        native.extend(raw)
        assembly.append(f'\n[{label}] {va:#x} +{length:#x} SHA256={digest(raw)}\n')
        if 'vtable' not in label and not label.endswith('_data'):
            for i in s.MD.disasm(raw, va):
                notes = []
                for op in i.operands:
                    if op.type == s.X86_OP_MEM and op.mem.base == s.X86_REG_RIP:
                        target = i.address + i.size + op.mem.disp
                        value = s.string(target)
                        if value:
                            text_bytes = value.encode('ascii') + b'\0'
                            strings[hex(target)] = dict(text=value, hex=text_bytes.hex(), sha256=digest(text_bytes))
                            notes.append(f'{target:#x} {value}')
                assembly.append(f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic:8} {i.op_str} {"; ".join(notes)}\n')
        else:
            for off in range(0, len(raw) - 7, 8):
                assembly.append(f'{va+off:08x} dq {struct.unpack_from("<Q",raw,off)[0]:#x}\n')
    native_path = HERE / (STEM + '.bin')
    asm_path = HERE / (STEM + '.asm.txt')
    native_path.write_bytes(native)
    asm_path.write_text(''.join(assembly), encoding='utf-8')
    source_paths = [s.EXE_PATH, s.DUMP_PATH, s.MAP_PATH,
                    HERE / 'youyu_duet_follow_native_facts_20261112.json']
    facts = {
        'schema': 'fixed-original-follow-link-wire-static-v1',
        'method': 'Pure static original saved EXE/text and previously retained source; no process access, native call, resource load, game restart, live traffic or production mutation.',
        'sources': [dict(path=str(p.resolve()), size=p.stat().st_size,
                         sha256=digest(p.read_bytes())) for p in source_paths],
        'native_blob': dict(path=str(native_path.resolve()), size=len(native), sha256=digest(native)),
        'assembly': dict(path=str(asm_path.resolve()), sha256=digest(asm_path.read_bytes())),
        'native_segments': manifest,
        'original_rip_strings': strings,
        'decoder_dispatch': 'Inner opcode decoder0x3c3c6f0 -> switch0x3c32070; normalized block0x3c3339b indexes opcode-0xC8C. D41/D42 sparse indices at0x3c355e5/6 are64/65; RVA table0x3c353f8+index*4 stores0x3833c5c/0x3833c7e. Add original image base0x400000 to obtain0x3c33c5c/0x3c33c7e ->0x3ae7e10/0x3ae8190.',
        'wire': {
            'endianness': 'big endian for every multibyte integer and IEEE754 float; chOp_type is one byte',
            'D41': {
                'name': 'FOLLOW_LINK_ALL_SYNC', 'decoder': '0x3ae7e10',
                'header': [dict(offset=0, name='iUnit_num', type='i32'),
                           dict(offset=4, name='iKnot_x_offset', type='i32'),
                           dict(offset=8, name='iKnot_y_offset', type='i32')],
                'array': dict(name='astUnit_info', offset=12, count='iUnit_num', stride=20,
                              fields=[dict(offset=0, name='ullUnit_rid', type='u64'),
                                      dict(offset=8, name='iPos_x', type='i32'),
                                      dict(offset=12, name='iPos_y', type='i32'),
                                      dict(offset=16, name='fDirection', type='f32')]),
                'body_length': '12 + 20*iUnit_num', 'reference_struct_format': '>iii followed by n times >Qiif',
                'array_limit': [0, 100],
                'decoder_errors': dict(negative_count=-6, count_above_100=-7, truncated_field=-2),
                'native_fixed_copy_bytes': 2012,
                'fixed_copy_boundary': '0x7DC is the expanded in-memory capacity (12+100*20); it is not the serialized wire length.',
                'names_evidence': '0x3ae7f80 named dump; 0x3ae7b90 nested decoder',
            },
            'D42': {
                'name': 'FOLLOW_LINK_MODIFY_SYNC', 'decoder': '0x3ae8190', 'body_length': 37,
                'reference_struct_format': '>QQiiBiif',
                'fields': [dict(offset=0, name='ullLeader_rid', type='u64'),
                           dict(offset=8, name='ullTarget_rid', type='u64'),
                           dict(offset=16, name='iKnot_x_offset', type='i32'),
                           dict(offset=20, name='iKnot_y_offset', type='i32'),
                           dict(offset=24, name='chOp_type', type='u8'),
                           dict(offset=25, name='iPos_x', type='i32'),
                           dict(offset=29, name='iPos_y', type='i32'),
                           dict(offset=33, name='fDirection', type='f32')],
                'op_types_consumed_by_both_managers': dict(ADD=2, REMOVE=1),
                'op_boundary': 'Codec reads arbitrary u8; managers have branches for 2/1 only. No other named op enum proved.',
                'names_evidence': '0x3ae8350 named dump',
            },
        },
        'direction_and_order': {
            'leader': 'D42 ullLeader_rid identifies the stable group head (group+0x18). It is not the immediately previous follower.',
            'target': 'D42 ADD creates a component whose own RID is ullTarget_rid (member+8); target is the follower joining the group.',
            'predecessor': 'First target predecessor=leader; later appended target predecessor=last member RID. member+0x10 is predecessor; member+0x18 is stable head.',
            'all_order': 'D41 astUnit_info[0] is head; rows 1..n-1 are followers in chain order in the old ALL builder.',
            'server_function_boundary': 'Client packet field direction is proved. Original server FollowLink(EventSource,EventTarget) argument-to-wire RID mapping is not present here; do not equate EventSource with follower/leader without separate evidence.',
        },
        'all_and_clear_semantics': {
            'n_zero': 'Both D41 handler branches return without manager call when iUnit_num<=0; valid n=0 does not clear anything.',
            'old_all': 'Updates/creates the head group, creates missing follower components from ordered rows, initializes poses and trims excess tail members to n-1. It does not rebuild/reorder every existing RID and is not a universal authoritative replace-all.',
            'old_n_one': 'Trims every follower from the named head group and restores their component state; the group container/head remains.',
            'new_all': 'Copies the last complete expanded snapshot at manager+0x18, updates existing members by RID using 0x2e3e3d0. n>1 creates only a missing head group if a listed actor is visible; no follower component allocation in this ALL routine.',
            'new_n_one': '0x2e3f540 destroys every component of the matching first-row head, restores head view state, frees the group and erases that group from the manager.',
            'remove_target': 'D42 REMOVE finds member own RID==target, or its head RID==target. Mode 0 removes a matching follower and reconnects the next predecessor; targeting the head through first member clears all followers. Mode 1 removes the matched member and every following member (suffix).',
            'mode_boundary': 'Old group mode at+0x64, new at+0x28. No wire field sets this mode in D41/D42; do not infer which runtime mode is active.',
            'remove_empty_group': 'After REMOVE leaves no members, both managers restore head state, erase group and destroy it.',
            'global_clear': 'Neither D41 n=0 nor this bounded D42 protocol proves an all-groups clear operation. Clear known groups individually, using original per-head semantics.',
        },
        'client_movement': {
            'tick_entry': 'World update 0x1ceb9da -> old manager accessor -> 0x2e3ca20; 0x1ceb9f4 -> new accessor ->0x2e3f3e0. Both get the frame float dt.',
            'old': '0x2e3ca20 calls each member 0x2e3b8c0. 0x2e3cc00 reads predecessor node pose or obtains visible head actor position via secondary vt+E8; 0x2e3cd90 reads head direction. Client computes and applies follower pose each frame.',
            'new': '0x2e3f3e0 calls member vt0=0x2e3df70 (ServerLinkComponent). Member consumes most recent D41 sample and performs time interpolation/catch-up; 0x2e3e920 reads manager+0x18 sample by member RID.',
            'new_startup_order': 'Constructor 0x2e3dc30 clears member+0x94; member tick returns while false. Existing-member D41 updater sets +0x94=1 at0x2e3e7dc. Thus use ADD2 to construct follower before D41 pose sample to activate it; a lone D41 does not construct a new follower in the new path.',
            'applied_pose': 'New tick 0x2e3e2ce uses actor+0x20 vt+D8 position, 0x2e3e30c vt+C8 direction, then0x1a1ecc0 movement animation; old tick has corresponding vt setters.',
            'main_player_included': 'Lookup 0x265d780 includes exact local main RID: 0x265da22 reads World+0x130, 0x265da36 gets its RID, equality returns it at0x265da41..4f if E91==0. This is not merely remote-actor animation.',
            'main_player_setter_edges': {'vtable': '0x54af540', '+D8': '0x1a70070 ->0x1a1ab90 position storage/view', '+C8': '0x1a65100 ->0x1a8f260 view direction', '+100': '0x1a49f70 auxiliary vector storage'},
            'lifecycle': 'Ctor sets actor+0x36cc=1 and increments MoveDisable through0x1a25cf0(true); member destructor restores view state, clears36cc and decrements MoveDisable(false).0x1a25cf0 uses refcount actor+EBC and names it MoveDisable in original debug text.',
            'outbound_movement_sync': 'UNPROVED within fixed handler/manager and directly reached setter layer: these setters update actor/view state, but no traced direct call is a proved movement network sender. Whether the regular local movement sender later observes/transmits the follow pose requires its separate tick/send gate chain or retained actual traffic.',
            'server_cadence': 'Old path proves client-local predecessor following. New path proves local interpolation of server pose samples, not perpetual following of leader from a single initial snapshot. Neither proves a required server update per render frame or a sufficient original update cadence.',
        },
        'unknown': [
            'Live selection of feature rule (type1,id0xBB,value0x11) and group removal mode are not read.',
            'Original server FollowLink argument mapping, validation, transport routing and snapshot cadence remain absent.',
            'No original units for knot offsets or independent network direction scale are generalized beyond concrete native numeric use.',
            'Normal movement uplink after client native follow pose update is not closed by this bounded static task.',
        ],
        'validation': {'reference_sizes': {'all_header': struct.calcsize('>iii'), 'all_row': struct.calcsize('>Qiif'), 'modify': struct.calcsize('>QQiiBiif')}, 'native_not_executed': True},
    }
    assert facts['validation']['reference_sizes'] == {'all_header': 12, 'all_row': 20, 'modify': 37}
    path = HERE / (STEM + '.json')
    path.write_text(json.dumps(facts, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    summary = ('有鱼 FollowLink 原协议静态结论\n'
               'D41: BE i32 count,knotX,knotY; count个20字节(Q,i32,i32,f32)，count=0..100。\n'
               'D42: BE QQiiBiif，37字节；leader为稳定队首，target为新增/移除跟随者，ADD=2 REMOVE=1。\n'
               'D41 count=0不清场；count=1按给定head清跟随者，新manager还销毁该group。\n'
               '新manager需先ADD建component，再ALL姿态样本激活+94；ALL单独不会建新followers。\n'
               '原World tick驱动两manager；旧模式读前驱/队首本地pose，新模式消费D41缓存做插值。\n'
               '已证包含本地主玩家并更新位置/朝向/移动动画；普通movement上行发送尚未闭合。\n'
               '仅静态原证，无进程访问/native执行/资源加载/客户端启停/生产修改。\n')
    (HERE / (STEM + '.txt')).write_text(summary, encoding='utf-8')
    print(json.dumps({'facts': str(path), 'sha256': digest(path.read_bytes()), 'segments': len(manifest), 'bytes': len(native)}, ensure_ascii=False))

if __name__ == '__main__':
    main()
