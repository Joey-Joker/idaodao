"""Prove original descriptor association from saved code, not temporal guesses."""
from pathlib import Path
import contextlib
import hashlib
import io
import json
from static.skill_semantics.audit_native_animation_identity import saved

HERE = Path(__file__).resolve().parent
GUARDS = {
    'descriptor_consumer_parameters': (0x3718C10, '488954241048894c2408'),
    'descriptor_consumer_caller_args': (0x3718334, '488d5580498bcee8d0080000'),
    'descriptor_packet_skill_copy': (0x371A6BC, '4c8bf98b09898a88000000'),
    'descriptor_packet_request_flow_copy': (0x371A6DD, '410fb787150200004532c966898790000000'),
    'descriptor_packet_actor_copy': (0x371A946, '498b4704488bcf48894718'),
    'descriptor_actor_used_by_consumer': (0x3718C40, '4c8b7a184c897ddf'),
    'descriptor_request_skill_comparison': (0x3718CB9, '458b9588000000488b1144395204'),
    'descriptor_request_flow_comparison': (0x3718CC9, '410fb78590000000663902'),
    'request_record_argument_widths': (0x3714ACF, '450fb7f8448be2'),
    'request_record_skill_flow_stores': (0x3714B06, '6644893844896004'),
    'native_sn_actor_virtual': (0x3718282, '488b01488d5580ff9000020000'),
    'native_sn_local_fallback_counter': (0x3718297, '488b1db2afac0348ffc348891da8afac03'),
    'native_sn_descriptor_store': (0x37182C8, '48895d30'),
    'descriptor_initializer_parameter_location': (0x371821A, '488d5580498bcee87a240000'),
    'decoded_packet_skill_u32': (0x3BEFF00, '488bd1488bcbe8c584cfff'),
    'decoded_packet_actor_u64': (0x3BEFF13, '488d5204488bcbe81185cfff'),
    'decoded_packet_flow_u16': (0x3BEFFA5, '488d9715020000488bcbe8dc83cfff'),
}


def verify():
    for name, (va, data) in GUARDS.items():
        actual = saved.rd(va, len(bytes.fromhex(data)))
        if actual.hex() != data:
            raise AssertionError((name, hex(va), actual.hex(), data))
    return True


def evidence():
    verify()
    return dict(schema='saved-animation-exact-original-descriptor-association-v1',
        loaded=False, read_only=True, method='saved plaintext Capstone; NOT REA Evidence',
        sources={str(p): dict(bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest())
                 for p in (saved.DUMP_PATH, saved.MAP_PATH, saved.EXE_PATH)},
        guards={n: dict(va=hex(va), bytes=data) for n, (va, data) in GUARDS.items()},
        entry=dict(function='0x3718c10', original_unique_direct_caller='0x371833b',
            guarded_return_address='0x3718340', arg0_RCX='original decoded BC skill packet',
            arg1_RDX='original descriptor after initializer/event prepass/SN allocation'),
        fields=dict(actor='descriptor18 u64 directly from packet04; consumer then uses it as registry RID',
            request_skill='descriptor88 u32 directly from packet00; original request record compares +4',
            request_flow='descriptor90 u16 directly from packet215; original request record compares +0',
            actual_behavior='descriptor94 original FullSkill behavior or event59 override; later context+0c',
            full_SN='descriptorB0 u64 native context key; independent of request_flow'),
        native_SN_source=dict(owned_actor='original actor virtual+200 gets descriptor; its return used when nonzero',
            fallback='global71e3250 increment, not any truncation/extension of request flow',
            final_store='37182c8 [rbp+30] is descriptor [rbp-80]+B0'),
        collector_policy=dict(binding_key='exact stable current own Actor RID + full-u64 SN',
            activation='only after original consumer returns and actual current original context has matching behavior',
            sample_validation='same world/completeActor/secondaryVT/RID/availability, exact current context pointer, fullSN, behaviorID; no timestamp join',
            conflicts='same key but differing request skill/flow/ActorRoot/context is ambiguous until explicit sampler reset',
            quota='at most max_instances descriptor observations and keys per armed epoch, existing total/per-instance sample bounds retained',
            authority='original descriptor consumption observed only; not a server paid-cast capability or native playback success'),
        unknown=['server-side paid scope/generation/once authority', 'actual native graph XMM2',
            'original producer/wire that sets and restores speed slots'])


if __name__ == '__main__':
    report = evidence()
    (HERE/'native_animation_phase_identity_audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        for va, n in [(0x371A6BC, 0x36), (0x371A946, 0x18), (0x3718CB9, 0x2C),
                      (0x3714ACF, 0x8), (0x3714B06, 0x8), (0x3718282, 0x26),
                      (0x37182C8, 4), (0x3718334, 0xC), (0x3BEFF00, 0x23), (0x3BEFFA5, 0x17)]:
            saved.dis(va, n)
    (HERE/'native_animation_phase_identity_asm.txt').write_text(out.getvalue(), encoding='utf8')
    print(json.dumps(dict(verified=True, loaded=False, guards=len(GUARDS))))
