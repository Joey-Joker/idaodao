"""Bounded saved-code ABI evidence, not callable native wrappers or SDK declarations."""
from pathlib import Path
import hashlib
import json
import struct
from static.skill_semantics.audit_native_animation_identity import saved

HERE = Path(__file__).resolve().parent
GUARDS = {
    'graph_this_component': (0x1A68150, '488bd9488b8978050000'),
    'graph_float_slot3': (0x1A6815A, '0f28f2'),
    'graph_flag_slot4': (0x1A68161, '410fb6e94c8bf2'),
    'graph_key_reference': (0x1A6816D, '488b024d8d432049894308498d5308'),
    'graph_blob_f32_pointer_size4': (0x1A6817C, 'f3410f11732041b904000000488b01ff90d0030000'),
    'graph_child_propagation': (0x1A681CF, '488b01440fb6cd0f28d6498bd6ff90e8010000'),
    'graph_second_child_propagation': (0x1A68234, '488b01440fb6cd0f28d6498bd6ff90e8010000'),
    'graph_linked_actor_path': (0x1A68266, '488b8b50390000e80e55bf00'),
    'graph_linked_actor_tail_dispatch': (0x1A683B1, 'e80a603e01'),
    'cache_float_slot2_and_property': (0x1A8F171, '0f28f10f28d1f30f11b1c8050000'),
    'cache_forces_graph_propagation_flag': (0x1A8F16E, '41b101'),
    'cache_extra_component_float_slot2': (0x1A8F197, '0f28ceff9080030000'),
    'cache_recursive_child_call': (0x1A8F1C7, '0f28ce8bc6488b0cc1e87bffffff'),
    'cache_recursive_second_child_call': (0x1A8F21B, '0f28cee82dffffff'),
    'runtime_setter_index_and_float': (0x29FDD1B, '4863c2488bf1f30f11548130'),
    'runtime_setter_always_reapplies_graph': (0x29FDDE6, '488b06488bce498b1eff90b0000000f3410f59c0'),
    'runtime_get_slot0_f32': (0x18DE900, 'f30f104130c3'),
    'runtime_get_slot1_f32': (0x18DE910, 'f30f104134c3'),
    'runtime_get_product_f32': (0x18DE920, 'f30f104138c3'),
    'runtime_get_indexed_slot_f32': (0x2691960, '4863c2f30f10448130c3'),
    'runtime_curve_global_boolean': (0x29FDB06, '80b9bd00000000'),
}


def verify():
    for name, (va, data) in GUARDS.items():
        actual = saved.rd(va, len(bytes.fromhex(data)))
        if actual.hex() != data:
            raise AssertionError((name, hex(va), actual.hex(), data))
    q = lambda va: struct.unpack('<Q', saved.rd(va, 8))[0]
    assert q(0x5656A00 + 0xA0) == 0x29FDD10
    assert q(0x5656A00 + 0xA8) == 0x2691960
    assert q(0x5656A00 + 0xB0) == 0x18DE920
    assert q(0x54AEE18 + 0x1E8) == 0x1A68140
    return True


def evidence():
    verify()
    return dict(schema='saved-native-animation-rate-call-abi-evidence-v1', read_only=True,
        loaded=False, method='saved Capstone and exact original vtables; NOT declared native SDK signatures',
        saved_text_sha256=hashlib.sha256(saved.DUMP_PATH.read_bytes()).hexdigest(),
        guards={n: dict(va=hex(va), bytes=data) for n, (va, data) in GUARDS.items()},
        original_interfaces={
            'Actor virtual1e8 / own1a68140': dict(
                observed_arguments=['RCX complete Actor this', 'RDX reference to original interned-key QWORD',
                    'XMM2 scalar f32 (third logical Win64 argument)', 'R9B nonzero flag; forwards to eligible children'],
                extra_incoming_stack_arguments='none read in captured contiguous body; stack+78/+80 restore explicitly saved registers, not fifth/sixth args',
                component_call='[Actor+578] virtual3d0: RCX component, RDX stack key reference, R8 stack f32 pointer, R9D=4 byte length',
                return_type='declared return type UNKNOWN; audited original rate callers ignore return; arbitrary residual registers are not a proven float/boolean result',
                scope='Actor/component-wide key, propagates child lists528/530 and558/560 and linked actor3950; not isolated CSkillAnimBehavior',
                lifetime='dynamic component3d0, childvirtual1e8 and linkedactor2e4e3c0 remain transitive calls without proved no-reentry/no-free contract'),
            '1a8f150': dict(
                observed_arguments=['RCX complete Actor this', 'XMM1 scalar f32 (second logical Win64 argument)'],
                extra_incoming_stack_arguments='none read; stack restores home-saved RBX/RSI and saved XMM6',
                return_type='declared return type UNKNOWN; original recursive callers ignore return',
                effects='persist Actor+5c8; graphvirtual1e8 withR9B=1; componentvirtual380 withXMM1; recursively visits both child lists',
                eligible_for_current_behavior_only=False),
            'CSkillAnimBehavior virtuala0 /29fdd10': dict(
                observed_arguments=['RCX exact runtime this', 'EDX signed index (sign extended intoRAX)',
                    'XMM2 scalar f32 (third logical Win64 argument)'],
                bounds='native body does not validate index; known product reads slot0/1 at+30/+34 only',
                effects='writes selected slot, recomputes+38, resolvesActor RID and ALWAYS reapplies selected curve*product graph value even when curve is empty/unchanged',
                return_type='declared return type UNKNOWN; not promoted to callable wrapper',
                restoration='reinvoking original setter with original slot value would recompute native product/graph, but exact owner-slot ownership, current instance lifetime and source lifecycle remain unproved',
                eligible_for_production_now=False),
            'CSkillAnimBehavior virtuala8 /2691960': dict(observed_arguments=['RCX runtime this','EDX signed index'],
                return_type='XMM0 f32 at this+30+4*index; unchecked index'),
            'CSkillAnimBehavior virtualb0 /18de920': dict(observed_arguments=['RCX runtime this'],
                return_type='XMM0 f32 at this+38; exact three-instruction original getter'),
        },
        specific_skill_or_buff_source=dict(verified_rate_producer=False,
            known_data='stAnimationBehavior mSpeedScales vector contains original time/f32 scale pairs; mGlobalSpeedScale is a BOOLEAN, not a numeric property',
            missing='no captured source-qualified current Skill/Buff command binds numeric rate to these per-instance slots with an original reversible lifetime',
            not_reused=['movement SpeedWalk/SpeedBack fields','global SyncTimeScale','Actor5c8 raw write','original generic graph setter as if it were behavior-local']),
        conclusion='STOP: register argument positions are evidenced, but exact declared signatures/transitive lifetime and reversible source ownership are incomplete. No NativeFunction/replace/argument edit/object write is added.',
        disabled_grant_design='native_animation_rate_candidate_assessment.json candidate_only_future_API; design only, no installed authority or IPC',
        native_playback_rate_restored=False)


if __name__ == '__main__':
    report = evidence()
    path = HERE/'native_animation_rate_signature_audit.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(dict(output=str(path), guards=len(GUARDS), native_calls=False, writer=False)))
