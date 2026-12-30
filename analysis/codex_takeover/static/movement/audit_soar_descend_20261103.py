"""Saved-PE only audit generator. Does not open or run a game process."""
from pathlib import Path
import contextlib
import hashlib
import io
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
sys.path.insert(0, str(CORE / 'static'))
import current_listen_static as native

RANGES = [
    (0x3BEC450, 0x200, '45 decoder'),
    (0x3BEC650, 0x140, '45 original field labels'),
    (0x3BEAD30, 0x180, '46 decoder'),
    (0x3BEAEB0, 0x109, '46 original field labels'),
    (0x2CC456A, 0x14B, '45 complete direct switch arm'),
    (0x2CC46B5, 0x180, '46 complete direct switch arm'),
    (0x1A32960, 0x59, 'MainPlayer onSkillSoar complete'),
    (0x37162D0, 0x85, 'pending slide dispatch'),
    (0x1A29C30, 0xCF, 'MainPlayer onSkillSlide guards and all call arguments'),
    (0x2F583F0, 0x192, 'original StartFloatDown complete'),
    (0x3716D79, 0x14E, 'Soar extractor and preprocessor fields'),
    (0x371781F, 0x17A, 'local Soar preprocessor start'),
    (0x3713A80, 0x27B, 'local behavior construction'),
    (0x37120A9, 0xCD, 'context mode and both scalar arguments to controller'),
    (0x2F5B1B0, 0x1C0, 'StartFloatUpWithJumpBehavior'),
    (0x2F53460, 0x2F2, 'height scaling and original move-parameter spans'),
    (0x2F5A5D0, 0x980, 'height-curve construction and sampled paths'),
    (0x2F540F3, 0xD2, 'one native integration branch (activation not attributed)'),
    (0x2F557D1, 0x38, 'vertical acceleration and terminal clamp'),
]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def produce():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        print('SAVED ORIGINAL PE/TEXT ONLY. NO NATIVE EXECUTION OR LIVE READS.')
        for va, size, label in RANGES:
            print('\nSECTION', label)
            native.dis(va, size)
    (HERE / 'soar_descend_native_20261103.txt').write_text(buf.getvalue(), encoding='utf-8')
    rows_path = HERE / 'native_jump_full_rows.json'
    rows = json.loads(rows_path.read_text(encoding='utf-8'))['rows']
    original = {}
    for row in rows:
        ops = [op for f in row['functions']['LogicFunc']['frames'] for op in f['operations']]
        original[str(row['id'])] = {
            'behavior': row['behaviorID'], 'costMP': row['costMP'],
            **{name: [a['value'] for a in next(o for o in ops if o['operation_name'] == name)['arguments']]
               for name in ('Soar', 'Slide')},
        }
    report = {
        'schema': 'saved-native-soar-descend-consumer-audit-v1',
        'read_only': True, 'live_executed': False, 'production_changed': False,
        'sources': {
            'exe_sha256': sha(native.EXE_PATH),
            'saved_text_sha256': sha(native.DUMP_PATH),
            'full_rows_sha256': sha(rows_path),
            'full_rows': str(rows_path.relative_to(CORE)),
        },
        'original_fixed3': original,
        'event45': {
            'wire': ['iHeight:i32', 'iDistance:i32', 'iSoarTime:i32', 'iSlideVelocitye:i32',
                     'iSlideVelocityMax:i32', 'iSlideGravity:i32', 'fSlideSpeedFactor:f32'],
            'payload_bytes': 28, 'decoder': '3BEC450',
            'consumer': '2CC456A..2CC46B4',
            'payload_read_offsets_in_direct_arm': [0],
            'goal': 'physical(currentX,currentY,currentZ+float(iHeight)); no wireZ*2 here',
            'mode': 1,
            'other_six': 'Decoded and named, but not read by this complete arm or its MainPlayer onSkillSoar callback.',
            'callback': '1A32960..9B8 only logs and saves flow to secondary+1580.',
            'neutral_fields_cause_short_jump': 'Not established; varying these six fields cannot change the proved direct-arm computation.',
        },
        'event46': {
            'wire': ['iGravity:i32', 'fSpeedFactor:f32', 'iVelocity:i32', 'iVelocityMax:i32', 'iStartTime:i32'],
            'payload_bytes': 20, 'decoder': '3BEAD30',
            'consumer': '2CC46B5..2CC4834',
            'multiplier': '-(2 - int(settings+225 != 0)): -2 or -1',
            'pending_offsets': {'14': 'float(gravity)*multiplier', '18': 'speedFactor (raw f32)',
                                '1C': 'float(velocity)*multiplier', '20': 'float(velocityMax)*multiplier',
                                '10': '0.0, then decremented by caller delta', '24': 'false', '28': '0'},
            'start_time': 'Decoded +10, not read in direct arm; pending delay is initialized to zero.',
            'activation': '1A29C5E..C9D: (flow matches secondary+1580 and IsAir) OR controller state80000 OR secondary+3510>0.',
            'main_callback': '1A29C9F..CEE passes gravity, decoded player speed*factor, velocity, max, false, freejump=false to vt240.',
            'controller': '56C8E80+240 -> 2F583F0; stores acceleration+264,horizontal speed+198,vertical velocity+19C,terminal+1A0; selects40003.',
            'integration': '2F557D1..55809: v=f32(v+f32(dt*g)); if terminal>v then v=terminal,g=0. Full collision/world selection is outside this scalar proof.',
            'six_arg_Slide_atom_to_wire': 'NOT PROVED. Similar labels/order are insufficient to assign Slide[0..5] to these five wire fields or recover scheduling.',
        },
        'local_Soar': {
            'A': '371788x..78F5 forward goal distance: A*(C?1:decoded(player+C64)/650).',
            'B': 'Effective height chosen by controller vt140 reuse check, otherwise original B; added to physicalZ.',
            'C': 'Extracted boolean equals numeric1; mode2 when true, mode1 when false; changes speed scaling and float-up branch.',
            'D': '3717965 -> 3713C41/58 context+14C -> 371210D/16 argument8 -> 2F5B229..24F: decoded speed * D -> controller+198.',
            'D_unit': 'Dimensionless horizontal speed multiplier in this proved path; NOT duration.',
            'duration': 'Not B/D or wire iSoarTime. 2F534FF..5352E takes original move parameter record+10 spans, sums them; 2F536EE..536F9 passes sum to2F5A5D0.',
            'curve': '2F535A8..5CA scales normalized record+1C by height and copies record+18, then builds cumulative double sample knots in2F5A760. 2F5A960/AB52/AB88 use original interpolation routines; exact curve requires actual move records.',
            'sample_interval': {'va': '582E464', 'f32': struct.unpack('<f', native.rd(0x582E464, 4))[0]},
            'prerequisites': 'behavior cache, context path and original movement-parameter collection must be populated; resource Soar literals alone do not prove execution.',
        },
        'recommendation': {
            'do_not': ['Fill unused45 distance/time fields expecting forward movement.',
                       'Interpret SoarD=1 as one second.',
                       'Translate Slide arguments into46 by name resemblance.',
                       'Claim ACK-only is correct without proving local preprocessor/path activation in the owned player.'],
            'bounded_next_validation': 'After sole-owner coordinated startup, compare exact native context/flags/goal and fresh physical samples for the same cast with45 enabled vs ACK-only; one variable, preserve original cost/flow/gates. No test was run here.',
            'candidate_hypothesis': '45 replaces the context path goal with currentXY while local prediction supplied A/speed. Standard mode1 then passes height delta to2F53460 rather than goalXY directly; whether this causes physical interference is NOT established. Do not turn this context write into a claimed pullback cause.',
            'unresolved': ['Actual current standard/alternate controller and local Soar preprocessor activation.',
                           'Actual11023/11024/11025 movement parameter records and behavior curve spans.',
                           'Original authoritative Slide producer/scheduling and wire iStartTime intended semantics.',
                           'Full controller collision/gravity mode dispatch for the current owned actor.'],
        },
        'guards': [{'va': hex(va), 'length': 16, 'hex': native.rd(va, 16).hex()}
                   for va in (0x2CC4629, 0x2CC47BB, 0x1A3299B, 0x1A29CC4, 0x2F5B229,
                              0x3713C41, 0x2F53509, 0x2F557D1)],
    }
    (HERE / 'soar_descend_audit_20261103.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    produce()
    print('Saved fixed3 Soar/45/46 audit. No production or live process changes.')
