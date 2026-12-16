from pathlib import Path
import hashlib
import json
import re
import struct
import sys
import unittest

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
OUT_DIR = HERE / 'partner_promotion_video_id_20261126'
OUT = OUT_DIR / 'partner_promotion_video_id_20261126.json'
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(HERE),
               str(HERE.parent / 'mall'), str(HERE.parent / 'skills')]

import test_partner_promotion_display_20261125 as display
import static.test_career_session_integration as integration
import quest_protocol
from verify_partner_video_session_20261126 import native_request

ROOT = CORE.parents[1]
EVIDENCE = HERE
CASES = ((1, 10898, 122), (2, 3847, 205), (4, 10895, 123),
         (5, 3844, 206), (7, 10938, 103), (8, 10901, 104))


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def artifact(path):
    data = path.read_bytes()
    return {'path': str(path), 'sha256': sha256(data), 'size': len(data)}


def check_resource_goals():
    source = EVIDENCE / 'partner_promotion_display_resource_evidence_20261125.json'
    resources = json.loads(source.read_text(encoding='utf-8'))
    observed = []
    for partner_id, quest_id, video_id in CASES:
        hits = []
        needle = f'dwQuestID="{quest_id}"'
        for group_id, group in resources['groups'].items():
            xml = group['xml']
            pos = xml.find(needle)
            if pos < 0:
                continue
            request = re.search(r'<request\b[^>]*enumGoal="QRT_PARTNER_PROMOTE_WATCH_VIDEO"[^>]*/>',
                                xml[pos:pos + 5000])
            if request:
                attrs = dict(re.findall(r'([A-Za-z_][A-Za-z_0-9]*)="([^"]*)"', request.group()))
                hits.append((group_id, attrs))
        assert len(hits) == 1, (quest_id, hits)
        group_id, attrs = hits[0]
        assert int(attrs['dwGoalParam1']) == partner_id, (quest_id, attrs)
        assert int(attrs['nGoalParam2']) == video_id, (quest_id, attrs)
        source_group = resources['groups'][group_id]
        observed.append({'partner_id': partner_id, 'quest_id': quest_id,
                         'group_id': int(group_id), 'goal': attrs['enumGoal'],
                         'nGoalParam1': int(attrs['dwGoalParam1']),
                         'nGoalParam2': int(attrs['nGoalParam2']),
                         'resource_evidence_id': source_group['evidence_id'],
                         'resource_offset': source_group['offset'],
                         'resource_size': source_group['size'],
                         'resource_sha256': source_group['sha256']})
    return source, observed


def check_original_carriers():
    bridge = EVIDENCE / 'partner_native_bridge_20261126'
    callback = EVIDENCE / 'partner_video_callback_20261125'
    client = ROOT / 'analysis' / 'protect' / 'out' / 'client_text_nr2.bin'
    native = client.read_bytes()
    assert sha256(native) == 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'

    projection = (bridge / 'projection_complete_native_bridge_20261126.txt').read_text(encoding='utf-8')
    projection_offset, projection_size, projection_va = 49507536, 0x2a0, 0x3337cd0
    projection_bytes = native[projection_offset:projection_offset + projection_size]
    assert sha256(projection_bytes) == 'db8e71e3c658b17bbc3c12f31a8e80c3ad9a8733ff7dc9a174f61ac35a156c4f'
    for address, expected in ((0x3337d5a, '83780478'),
                              (0x3337d81, '448b680c'),
                              (0x3337e29, '44892b')):
        assert native[projection_offset + address - projection_va:
                      projection_offset + address - projection_va + len(bytes.fromhex(expected))] == bytes.fromhex(expected)
    assert "0x56427c8 'videoId'" in projection
    assert '03337d5a 83780478' in projection
    assert '03337d81 448b680c' in projection
    assert '03337e29 44892b' in projection

    fields = (bridge / 'goal_fields_native_bridge_20261126.txt').read_text(encoding='utf-8')
    fields_offset, fields_size, fields_va = 76687008, 0xdbf, 0x4d236a0
    fields_bytes = native[fields_offset:fields_offset + fields_size]
    assert sha256(fields_bytes) == '417443b767599f41faa78d9e314d964e5ba23f2c97e9b1fd2548d0d963f67e0d'
    for address, expected in ((0x4d23ae3, '4883c10c'),
                              (0x4d23b05, '488d155c125900')):
        assert native[fields_offset + address - fields_va:
                      fields_offset + address - fields_va + len(bytes.fromhex(expected))] == bytes.fromhex(expected)
    assert "0x52b4d68 'nGoalParam2'" in fields
    assert '4d23ae3 4883c10c' in fields
    assert '4d23b05 488d155c125900' in fields

    abc = callback / 'UI_312477859_video_callback_20261125.bin'
    abc_bytes = abc.read_bytes()
    method = abc_bytes[47176:47176 + 93]
    assert len(method) == 93
    assert method.hex() == ('f18c05f043d030ef01e0030043f0456013762a120a000029d066ab01669e0226ab12350000'
                            'f04760ff0266860360136687034f880301f04860136689032400141700006083032c9805'
                            '2ca0056013668a0360136687034f850304f04a47')
    listing = (callback / 'promotion_calls_video_callback_20261125.txt').read_text(encoding='utf-8')
    for text in ('METHOD 184 DECODED_OFFSET 47176 LENGTH 93',
                 'OpenWebBrowserWithUrl', 'QSUIPartnerPromoteQuestPanel',
                 'RequestWatchVideo', 'getproperty        [391]              videoId',
                 'getproperty        [394]              questId'):
        assert text in listing, text

    findings = (bridge / 'findings_native_bridge_20261126.txt').read_text(encoding='utf-8')
    for text in ('QMI_REQ_COMMIT 0x1B78', 'videoId字段', 'kind0/mask0',
                 '0x35A0221', '0x2443E40'):
        assert text in findings, text
    return [artifact(client), artifact(abc),
            artifact(bridge / 'projection_complete_native_bridge_20261126.txt'),
            artifact(bridge / 'goal_fields_native_bridge_20261126.txt'),
            artifact(callback / 'promotion_calls_video_callback_20261125.txt')]


def run_career_session_cases():
    fixture = display.PartnerPromotionDisplayTests()
    fixture.setUp()
    results = []
    try:
        store = fixture.prepare(mask=1, watched=0, materials=0)
        actor = fixture.session.role['actor_id']
        for sequence, (partner_id, quest_id, video_id) in enumerate(CASES, 1):
            request = native_request(quest_id, actor, sequence)
            decoded = quest_protocol.decode_request(request, actor)
            assert decoded == (quest_protocol.COMMIT_REQ, quest_id, (0, ()), 0), decoded
            assert request[4:8] == struct.pack('>I', 0x1b78)
            assert video_id.to_bytes(4, 'big') not in request[28:]
            before = store.state.partners['promotion_quests'][str(partner_id)].copy()
            packets = fixture.session.handle_request(quest_protocol.COMMIT_REQ, request)
            response = next(packet for packet in packets
                            if integration.op(packet) == quest_protocol.COMMIT_RSP)
            assert int.from_bytes(response[16:20], 'big', signed=True) == 0
            after = store.state.partners['promotion_quests'][str(partner_id)]
            assert (after['video_watched'], after['reward_mask']) == (1, 3), (partner_id, after)
            results.append({'partner_id': partner_id, 'quest_id': quest_id,
                            'video_id_ui_argument': video_id, 'opcode': '0x1b78',
                            'entry': [0, []], 'reward_mask': 0,
                            'video_id_in_commit_payload': False,
                            'result': 0, 'video_watched_after': after['video_watched'],
                            'reward_mask_after': after['reward_mask'],
                            'prior_state': before})
    finally:
        fixture.tearDown()
    return results


def main():
    resource, goals = check_resource_goals()
    carriers = check_original_carriers()
    cases = run_career_session_cases()
    code_files = (CORE / 'career_session.py', CORE / 'partner_promotion_quests.py',
                  CORE / 'quest_protocol.py', Path(__file__).resolve())
    report = {
        'result': 'PASS',
        'finding': {
            'assignment': 'Original goal type 0x78 is QRT_PARTNER_PROMOTE_WATCH_VIDEO; the host projection reads the goal object dword at +0x0c (nGoalParam2) and writes it into renderer data.videoId.',
            'ui_action': 'The renderer reads data.videoId for OpenWebBrowserWithUrl and, while questState is 0, directly calls RequestWatchVideo(questId, videoId).',
            'current_career_session_branch': 'The current offline CareerSession dispatches this task through QMI_REQ_COMMIT (0x1b78) to partner_promotion_quests.handle_request. The tested ordinary snapshot branch is entry kind 0, empty entry, reward mask 0.',
            'wire_boundary': 'The original decoded commit body contains questId, entry kind/union, and reward mask; it has no videoId field. videoId remains an input to the native watch handler/local trigger path.',
            'role_state_boundary': 'The kind-0 result is verified for the current CareerSession/default 6C3 snapshot and six isolated cases. Original quick-role state can select conditional kind 5/6 paths; this evidence does not claim all live character states always select kind 0.',
        },
        'original_tasks': goals,
        'evidence_spans': {
            'goal_projection': {'carrier': str(ROOT / 'analysis/protect/out/client_text_nr2.bin',),
                                'file_offset': 49507536, 'virtual_address': '0x3337cd0',
                                'length': 0x2a0,
                                'instructions': {'0x3337d5a': 'cmp dword ptr [rax+4],0x78',
                                                 '0x3337d81': 'mov r13d,dword ptr [rax+0xc]',
                                                 '0x3337e29': 'mov dword ptr [rbx],r13d'},
                                'destination_key': "0x56427c8 'videoId'"},
            'goal_field_identity': {'carrier': str(ROOT / 'analysis/protect/out/client_text_nr2.bin'),
                                    'file_offset': 76687008, 'virtual_address': '0x4d236a0',
                                    'length': 0xdbf,
                                    'instructions': {'0x4d23ae3': 'add rcx,0xc',
                                                     '0x4d23b05': "lea nGoalParam2 key at 0x52b4d68"}},
            'ui_renderer': {'carrier': str(EVIDENCE / 'partner_video_callback_20261125/UI_312477859_video_callback_20261125.bin'),
                            'method': 'ABC method 184 / PartnerPromoteUIListRender.onWatchVideoClick',
                            'decoded_offset': 47176, 'length': 93},
            'ui_direct_call': 'promotion_calls_video_callback_20261125.txt, method 184 offsets 0x27..0x56',
            'career_session_dispatch': str(CORE / 'career_session.py') + ':1523-1526; quest_protocol.py COMMIT_REQ=0x1b78; partner_promotion_quests.py:88-160',
        },
        'career_session_cases': cases,
        'carrier_inputs': carriers,
        'resource_input': artifact(resource),
        'current_code_inputs': [artifact(path) for path in code_files],
        'scope': 'Offline evidence and temporary CareerSession test fixture only; no production edits, old evidence edits, game/server/GM/Ghidra startup, account access, or media access.'
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'result': 'PASS', 'task_rows': len(goals),
                      'career_session_cases': len(cases), 'evidence': str(OUT)}, ensure_ascii=False))


class PartnerPromotionVideoIdTests(unittest.TestCase):
    def test_original_tasks_bind_the_video_goal_arguments(self):
        _, goals = check_resource_goals()
        self.assertEqual(len(goals), len(CASES))

    def test_original_video_id_carriers_match_saved_bytes(self):
        self.assertEqual(len(check_original_carriers()), 5)

    def test_career_session_video_commit_uses_native_request_shape(self):
        cases = run_career_session_cases()
        self.assertEqual(len(cases), len(CASES))
        self.assertTrue(all(row['result'] == 0 and row['video_watched_after'] == 1
                            for row in cases))


if __name__ == '__main__':
    main()
