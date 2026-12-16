"""Saved-artifact-only identity proof. Never opens a process or executes native code."""
from pathlib import Path
import contextlib
import hashlib
import io
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import current_listen_static as saved

# Code/RVA-only guards are safe under image relocation. Vtable absolute pointers
# are checked separately against relocated addresses, never as fixed raw bytes.
GUARDS = {
    'runtime_constructor_owner_and_sn': (0x29F8280, '488951084c894110'),
    'skill_animation_constructor_base_call': (0x29FB2C8, 'e893cfffff'),
    'skill_animation_constructor_vtable': (0x29FB2D4, '488d0525b7c502488906'),
    'skill_animation_definition_copy': (0x29FB2E8, '488d4e50488bd7e8acc2f2fd'),
    'embedded_definition_copy_vtable': (0x9275CC, '488d0d6d8ba504488908'),
    'caller_original_actor_rid': (0x3711287, '498b16498bceff92b0000000488bd0'),
    'caller_sn_and_animation_definition': (0x37112B2, '4c8bcb4d8bc5488bcfe8c09f2eff'),
    'curve_owner_rid_load': (0x29FD826, '488b4e08'),
    'curve_owner_rid_resolver_call': (0x29FD830, 'e84bffc5ff488bf8'),
    'self_actor_from_world': (0x265DA22, '488bbb300100004885ff74b7'),
    'self_actor_rid_getter_call': (0x265DA2E, '488b4720488d4f20ff90b0000000483be8'),
    'self_actor_available': (0x265DA41, '4438bf910e0000488bf7490f45f7'),
    'actor_interface_rid_getter': (0x1AB6100, '488b81e8040000c3'),
    'runtime_definition_signature_copy': (0x937093, '0fb7490866894808'),
    'definition_signature_offset': (0x4A62BE4, '4883c108'),
    'definition_signature_name': (0x4A62C06, '488d15d3777c00'),
    'definition_signature_text': (0x522A3E0, b'm_nSignature\0'.hex()),
    'definition_signature_u16': (0x4A62C32, '41b802000000'),
    'begin_log_sn_argument': (0x29FC266, '488b53104889542428488b53084889542420'),
    'activation_context_sn_argument': (0x3710FC2, '4c8bea4c8bf1'),
    'activation_context_lookup': (0x3710FE4, '498bd5498bcee8f1eaffff'),
    'context_behavior_to_original_lookup': (0x37110F1, '418b5f10'),
    'context_behavior_id_load': (0x3711106, '418b4f0ce8417a5aff'),
    'phase_descriptor_context_sn': (0x3718F80, '498b9db0000000'),
    'phase_context_lookup_by_full_sn': (0x3718FA0, '488bd3488bc8e8356bffff'),
    'phase_context_behavior_id_assignment': (0x37195FB, '418b859400000089430c'),
    'context_map_buckets_count_key': (0x370FAE9, '448b49304c8d59204c8b51284c8bc2'),
    'context_map_exact_u64_key_next': (0x370FB10, '4c3b00740b488b40104885c075f2'),
    'context_map_value_return': (0x370FB61, '488b40084883c458c3'),
    'skill_animation_rtti': (0x6534A28, b'.?AVCSkillAnimBehavior@@\0'.hex()),
    'begin_original_format': (0x564BEB0, b'Animation: player %llu sn %llu begin base %d extra %d\0'.hex()),
}


def verify():
    for name, (va, expected) in GUARDS.items():
        actual = saved.rd(va, len(bytes.fromhex(expected)))
        if actual.hex() != expected:
            raise AssertionError((name, hex(va), actual.hex(), expected))
    def q(va):
        return struct.unpack('<Q', saved.rd(va, 8))[0]
    assert q(0x5656A00 + 0xA0) == 0x29FDD10
    assert q(0x5656A00 + 0xB0) == 0x18DE920
    assert q(0x54AF540 + 0xB0) == 0x1AB6100
    for vt, expected_offset, expected_name in [
        (0x5656A00, 0, b'.?AVCSkillAnimBehavior@@'),
        (0x54AEE18, 0, b'.?AVManPlayer@@'),
        (0x54AF540, 0x20, b'.?AVManPlayer@@'),
    ]:
        col = q(vt - 8)
        words = struct.unpack('<6I', saved.rd(col, 24))
        assert words[0:3] == (1, expected_offset, 0)
        assert saved.rd(saved.IB + words[3] + 16, len(expected_name)) == expected_name
    return True


def report():
    verify()
    sources = {str(p): dict(bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest())
               for p in (saved.DUMP_PATH, saved.MAP_PATH, saved.EXE_PATH)}
    return dict(schema='saved-native-animation-instance-identity-v1', read_only=True,
        loaded=False, method='saved plaintext Capstone + PE RTTI; NOT REA Evidence', sources=sources,
        guards={n: dict(va=hex(v), bytes=b) for n, (v, b) in GUARDS.items()},
        runtime=dict(class_name='CSkillAnimBehavior', vtable='0x5656a00', constructor='0x29fb280',
            base_constructor='0x29f8260', virtual_A0='0x29fdd10', virtual_B0='0x18de920'),
        owner_08=dict(type='original actor RID, not pointer',
            construction='29f8280 stores RDX; 3711287 calls original Actor interface virtual+B0 then supplies return as RDX to 29fb280',
            use='29fd826 loads runtime+08 then 29fd830 calls265d780 typed RID resolver',
            exact_self_readonly='world[6ee5058]+130 -> complete ManPlayer; rootVT54aee18; secondaryVT54af540; secondary+B0=1ab6100 reads interface+4e8=root+508; availability root+e91==0; RID equality and stable reread'),
        context_sn_10=dict(type='original skill behavior context SN/key, not original definition pointer',
            construction='29f8284 stores R8; caller preserves input RDX as R13 and passes R13 to constructor R8',
            use='370fae0 original context map lookup; Begin log explicitly names second u64 argument sn',
            learned_root_or_protocol_flow_known=False,
            exact_behavior_id='Guarded original map370fae0, runtime SN full-u64 equality; context+0c is assigned original descriptor+94 in371195fb, then consumed as behavior ID by3711106/2cb8b50',
            protocol_flow_relation='UNPROVEN. Original descriptor+90 u16 flow matches request separately from descriptor+b0 u64 SN. Never truncate SN to flow.'),
        definition=dict(type='embedded COPY of stAnimationBehavior', offset='0x50',
            signature_u16_offset='0x58', signature_name='m_nSignature',
            construction='29fb2e8 passes this+50 and original R9 to original copy9275a0; copy chain935da0/935e30/937070 copies u16+8',
            metadata='4a62be4 +8, 4a62c06 m_nSignature, 4a62c32 size2',
            signature_is_fullskill_behavior_id=False, original_definition_pointer_retained=False),
        corrections=['The graph receiver is the complete Actor returned by265d780; renderView was an unjustified label.',
            '1a8f150+5c8 remains an original receiver cache; do not assume it equals current per-curve graph output.',
            'A confirmed runtime class/getter and local definition signature do not identify a learned root, paid flow, or original FullSkill behavior ID.'],
        missing=['exact context SN -> FullSkill/current paid root/phase mapping',
            'source-qualified original animation multiplier wire or behavior producer',
            'native XMM2 direct observation (not fabricated from time or server hold)'])


if __name__ == '__main__':
    result = report()
    (HERE / 'native_animation_instance_identity_audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        for va, count in [(0x29F8260, 0x70), (0x29FB280, 0x75), (0x3710F80, 0x70),
                          (0x3711287, 0x40), (0x29FC240, 0x40), (0x29FD818, 0x45),
                          (0x265DA19, 0x60), (0x1AB6100, 8), (0x937070, 0x42),
                          (0x4A62BDF, 0x6B), (0x37110F1, 0x40), (0x3718F80, 0x4A),
                          (0x37195FB, 0x18), (0x370FAE0, 0x90)]:
            saved.dis(va, count)
    (HERE / 'native_animation_instance_identity_asm.txt').write_text(output.getvalue(), encoding='utf8')
    print(json.dumps(dict(verified=True, loaded=False, guards=len(GUARDS))))
