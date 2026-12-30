"""Read-only saved-code feasibility assessment. This deliberately creates NO writer."""
from pathlib import Path
import contextlib
import hashlib
import io
import json
import struct
from static.skill_semantics.audit_native_animation_identity import saved

HERE = Path(__file__).resolve().parent
GUARDS = {
    'curve_index_unchanged_skip_graph': (0x29FD81A, '3b9e500100000f8498000000'),
    'curve_end_active_test': (0x29FD7DA, '83be50010000000f8cdd000000'),
    'curve_end_sets_inactive_before_reset': (0x29FD7E7, '488bcec78650010000ffffffffe8e7000000'),
    'curve_factor_getter_and_multiply': (0x29FD891, 'ff90b0000000f3410f59c0'),
    'curve_actor_graph_setter': (0x29FD89F, '488d153231e803488bcf0f28d0ff93e8010000'),
    'normal_reset_getter': (0x29FD940, '488b07488bcf488b1eff90b0000000'),
    'normal_reset_actor_graph_setter': (0x29FD952, '488d157f30e8030f28d0488bceff93e8010000'),
    'on_end_resets_only_active_curve': (0x29FD323, '83bf50010000007c08488bcfe8ac050000'),
    'own_actor_graph_component': (0x1A68153, '488b8978050000'),
    'own_actor_graph_dynamic_component_call': (0x1A68182, '41b904000000488b01ff90d0030000'),
    'slot_setter_overwrites_product': (0x29FDD27, 'c741380000803ff30f104130f30f114138f30f594134f30f114138'),
    'base_update_getter': (0x29F853B, 'ff90b0000000'),
    'base_update_scaled_delta': (0x29F8544, 'f3440f59c0'),
}


def verify():
    for name, (va, data) in GUARDS.items():
        actual = saved.rd(va, len(bytes.fromhex(data)))
        if actual.hex() != data:
            raise AssertionError((name, hex(va), actual.hex(), data))
    assert struct.unpack('<Q', saved.rd(0x54AEE18 + 0x1E8, 8))[0] == 0x1A68140
    assert struct.unpack('<Q', saved.rd(0x5656A00 + 8, 8))[0] == 0x29FCF60
    assert struct.unpack('<Q', saved.rd(0x5656A00 + 0xB0, 8))[0] == 0x18DE920
    return True


def f32(n):
    return struct.unpack('<f', struct.pack('<f', n))[0]


def curve_end_counterexample(base=1.0, multiplier=1.3):
    """Abstract call-effect trace from guarded branch predicates, not native execution.

    The graph call is modelled as receiving its exact original getter argument.
    No assertion about actual native render success is needed: the candidate
    cannot promise its original graph reset argument equals the baseline.
    """
    verify()
    before = f32(base)
    during = f32(before * f32(multiplier))
    # 29fd7ea sets index=-1 BEFORE calling the original normal-reset helper.
    curve_index = -1
    reset_graph_argument = during  # 29fd949 getter,29fd959 XMM2,29fd95f setter.
    after_field_CAS_restore = before
    # 29fd32a jl skips the reset when the curve was previously exhausted.
    on_end_repeats_reset = curve_index >= 0
    return dict(abstract_not_native_execution=True, product_before=before,
        temporary_product=during, reset_graph_argument=reset_graph_argument,
        product_after_CAS_restore=after_field_CAS_restore, curve_index=curve_index,
        on_end_repeats_reset=on_end_repeats_reset,
        baseline_reset_guaranteed=reset_graph_argument == before or on_end_repeats_reset)


def evidence():
    verify()
    return dict(schema='native-animation-temporary-product-candidate-assessment-v1',
        read_only=True, loaded=False, decision='DO NOT IMPLEMENT current temporary+38 writer',
        sources={str(p): dict(bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest())
                 for p in (saved.DUMP_PATH, saved.MAP_PATH, saved.EXE_PATH)},
        guards={n: dict(va=hex(v), bytes=b) for n, (v, b) in GUARDS.items()},
        proved=dict(product_getter='CSkillAnimBehavior vtable+B0=18de920 reads f32+38',
            curve_method='29fd760 is a curve-edge updater, not entire native behavior Update',
            base_update='vtable+08=29fcf60 jumps29f8500; original29f853b getter also drives native behavior delta/time',
            graph_setter='exact own ManPlayer rootVT54aee18+1e8=1a68140; component[actor+578] virtual3d0 and children remain dynamic',
            direct_product_store_in_curve_body=False),
        blocking_source_paths=[
            '29fd81a/820: unchanged original curve index skips graph setter; many Update invocations will not apply a new grant at all.',
            '29fd7ea writes active index=-1, then29fd7f4 calls29fd8e0 normal reset. A temporarily boosted+38 changes the original NORMAL reset argument too.',
            'Restoring+38 does not undo the already-issued graph parameter.29fd323/32a only calls normal reset on OnEnd when index>=0; exhausted index=-1 skips it.',
            'Grant expiry/revocation can occur while index is unchanged, so a later unboosted29fd760 call need not write the graph baseline.',
            'The transitive dynamic graph/component/child call tree lacks a proved no-reentry/no-free lifetime guarantee; Frida onLeave is not a proved destructor/exception-finally safety boundary.',
            'Original29fdd10 can overwrite+38 from slots30/34. CAS avoids clobbering a distinct new value but cannot prove object lifetime, detect same-value ABA, or undo graph side effects.',
            'Boosting only29fd760 leaves native behavior delta29f8500 unchanged; it is not evidence of a complete native animation/behavior rate update.'
        ],
        counterexample=curve_end_counterexample(),
        candidate_only_future_API=dict(status='design only; no capability class/writer/IPC installed', enabled=False,
            prepare='prepare_animation_phase_grant(real_installed_paid_phase, actual_send_receipt) -> sealed one-use grant',
            required_server_fields=['exact connection/scene/role scope','actor RID','exact wire replySkillID (separate learned root)',
                'u16 original request flow','actual reply behavior ID and routine','actual paid generation/ordinal/profile fingerprint',
                'unforgeable nonce/once receipt','source-qualified literal rate and end/revoke condition'],
            native_match='only actual guarded original descriptor-consumption receipt; same ownActor+fullSN+currentcontext+behavior; never time window/low16 equality',
            revoke='replacement/new cast/profile/scene/death/source expiry or cancellation revokes server grant. A native baseline-restoration path must be proven BEFORE enabling a writer.',
            still_required=['non-ambiguous server grant->actual original descriptor instance binding',
                'stable native runtime lifetime across all setter calls/reentry/exceptions',
                'original reversible graph lifecycle including unchanged/empty/exhausted curve and no-further-callback cases',
                'source-qualified exact rate numeric policy, with LOCAL label when current description gives no percentage']),
        math=dict(literal_30_percent=dict(rate=1.3, duration_multiplier=1/1.3),
            literal_100_percent=dict(rate=2, duration_multiplier=.5),
            old_LOCAL_hold_point7='not mathematically equivalent to literal+30%; 1/.7-1=42.857...% speedup. Existing timing approximation is not changed by this static assessment.',
            current_verified_shendao_text='current captured texts say 施展速度加快/更快接续 without native multiplier; do not promote .7/.5 into original playback parameters'),
        implementation=dict(native_writer_added=False, backend_grant_API_implemented=False,
            shared_changed=False, diagnostic_v3_unchanged=True, process_contact=False, native_rate_restored=False))


if __name__ == '__main__':
    result = evidence()
    (HERE/'native_animation_rate_candidate_assessment.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    asm = io.StringIO()
    with contextlib.redirect_stdout(asm):
        for va, n in [(0x29FD760, 0x17E), (0x29FD8E0, 0xA5), (0x29FD30C, 0x28),
                      (0x29F853B, 0x3E), (0x1A68140, 0x55), (0x29FDD27, 0x1B)]:
            saved.dis(va, n)
    (HERE/'native_animation_rate_candidate_asm.txt').write_text(asm.getvalue(), encoding='utf8')
    print(json.dumps(dict(decision=result['decision'], guards=len(GUARDS), loaded=False, writer=False)))
