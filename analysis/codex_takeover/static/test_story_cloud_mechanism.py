"""1753原配置证据及隔离角色拒绝回放；未恢复的绑定不冒充成功路径。"""
import copy
import hashlib
import json
from pathlib import Path
import struct
import unittest


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'static/cloud_mechanism_runtime_evidence.json'


class MechanismSourceEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = json.loads(EVIDENCE.read_text('utf8'))

    def test_original_quest_target_bytes(self):
        source = self.evidence['table_source']
        row = self.evidence['quest_request']
        with Path(source['path']).open('rb') as stream:
            stream.seek(row['offset'])
            raw = stream.read(row['length'])
        self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
        self.assertEqual(raw.decode('utf8'), row['xml'])
        self.assertIn('enumGoal="QRT_FINISH_MECHANISM"', row['xml'])
        self.assertIn('dwGoalParam1="1753"', row['xml'])
        self.assertIn('nGoalParam2="10046"', row['xml'])

    def test_original_configuration_digests_and_binding_gap(self):
        from compression import zstd
        import xml.etree.ElementTree as ET

        for source in self.evidence['original_configuration']:
            with self.subTest(path=source['path']):
                with Path(source['archive']).open('rb') as stream:
                    stream.seek(source['frame'] - 4)
                    size = struct.unpack('<I', stream.read(4))[0]
                    raw = zstd.ZstdDecompressor().decompress(stream.read(size))
                self.assertEqual(size, source['compressed_size'])
                self.assertEqual(len(raw), source['decoded_size'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), source['sha256'])
                parsed = ET.fromstring(raw.replace(b' [XlsProp]="0"', b'')
                                       .replace(b' [XlsProp]="1"', b''))
                exact = [e for e in parsed.iter() if '1753' in e.attrib.values()]
                self.assertEqual(exact, [])
                self.assertEqual(source['exact_1753_rows'], [])

    def test_native_loader_and_generic_finish_bytes(self):
        native = self.evidence['native_configuration_evidence']
        for segment in native['ranges']:
            with self.subTest(segment=segment['id']):
                with Path(segment['source']).open('rb') as stream:
                    stream.seek(segment['source_offset'])
                    raw = stream.read(segment['length'])
                self.assertEqual(raw.hex(), segment['bytes'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), segment['sha256'])

    def test_incomplete_evidence_does_not_enable_a_success_hook(self):
        evidence = self.evidence
        self.assertFalse(evidence['can_complete_16502'])
        self.assertFalse(evidence['parent_integration']['enable'])
        self.assertTrue(evidence['parent_integration']['object_binding']['map10046_direct_binding_verified'])
        self.assertIsNone(evidence['parent_integration']['object_binding']['runtime_entity_rid'])
        self.assertIsNone(evidence['parent_integration']['success_callback'])
        self.assertEqual(evidence['table_catalog']['blueprint_table_classes'], {})
        self.assertEqual(evidence['unchanged_production']['current_sha256'],
                         evidence['unchanged_production']['baseline_sha256'])


    def test_recovered_object_and_map10046_direct_binding_bytes(self):
        from static.cloud_mechanism1753_resource_resolution import map_binding_evidence

        actual = map_binding_evidence()
        self.assertEqual(actual, self.evidence['map10046_cached_binary_evidence'])
        self.assertEqual(actual['resource']['archive_offset'], 160573603)
        self.assertEqual(actual['schema']['hash'], 993124928)
        self.assertEqual((actual['parsed']['row_count'], actual['parsed']['field_count']), (1487, 70))
        self.assertTrue(actual['parsed']['fully_consumed'])
        row = actual['map10046']
        self.assertEqual((row['ordinal'], row['plain_offset'], row['plain_size']), (1219, 325747, 282))
        self.assertEqual(row['sha256'], '9c46383fb9f263d17771b2733d28e3b3b18686fad48d46878f05f1dbb5c12aa2')
        self.assertEqual((row['fields']['m_dwMapId'], row['fields']['m_strRootDir'],
                          row['fields']['m_strConfigSubDir']), (10046, 'level_51DXY', 'planes_521520'))
        self.assertTrue(row['fields']['m_bForBluePrint'])
        self.assertEqual(actual['binding']['blueprint_resource']['archive_offset'], 800766)
        self.assertEqual(actual['binding']['mechanism_id'], 1753)
        self.assertEqual(len(actual['binding']['child_ids']), 14)
        self.assertEqual(actual['binding'], self.evidence['parent_integration']['object_binding'])
        self.assertIsNone(actual['actual_1753_success_callback'])
        self.assertFalse(actual['can_complete_16502'])
        audit = json.loads((ROOT / 'static/story_xueyi_1753_audit.json').read_text('utf8'))
        self.assertEqual(audit['decision']['status'], self.evidence['status'])
        self.assertTrue(audit['decision']['object_resource_identity_recovered'])
        self.assertTrue(audit['decision']['map10046_direct_binding_verified'])
        self.assertFalse(audit['decision']['implementation_gate_met'])
        historical = ROOT / 'static/cloud_mechanism1753_resource_resolution.json'
        self.assertEqual(hashlib.sha256(historical.read_bytes()).hexdigest(),
                         audit['confirmed_evidence']['recovered_object_resource']['source_sha256'])
        wake = ROOT / self.evidence['unchanged_production']['wake_path']
        self.assertEqual(hashlib.sha256(wake.read_bytes()).hexdigest(),
                         self.evidence['unchanged_production']['baseline_sha256'])

    def test_map_config_rejects_truncation_and_wrong_field_count(self):
        from static.cloud_mechanism1753_resource_resolution import (
            SCHEMAS, map_config_fields, parse_map_config, resource, unwrap)

        fields, _ = map_config_fields()
        SCHEMAS['MapConfigTable'] = self.evidence['map10046_cached_binary_evidence']['schema']['hash']
        source = self.evidence['map10046_cached_binary_evidence']['resource']
        _, encoded = resource(source['archive'],
                              {int(source['path_key'], 16): source['archive_offset']}, source['path'])
        plain, _ = unwrap(encoded, 'MapConfigTable')
        damaged = bytearray(plain)
        struct.pack_into('<H', damaged, 325747, 69)
        with self.assertRaisesRegex(ValueError, 'MapConfig字段数不符'):
            parse_map_config(damaged, fields)
        with self.assertRaisesRegex(ValueError, 'Truncated resource'):
            parse_map_config(plain[:-1], fields)
        with self.assertRaisesRegex(ValueError, 'CBC'):
            unwrap(encoded[:-1], 'MapConfigTable')


class MechanismRejectionReplayTests(unittest.TestCase):
    def setUp(self):
        from static.test_story_school_xueyi import XueyiOpeningTests

        self.case = XueyiOpeningTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.flow = self.case.flow

    def enter_swamp(self, checkpoint):
        from native_travel_catalog import tables, transfer_location

        self.case.checkpoint(checkpoint, 0)
        flow = self.flow
        flow.session.travel.story_transfer(1054, transfer_location(tables()[1][1054]))
        flow.send(0xd47, struct.pack('>III', 10046, 0, 0))
        return flow.session.calendar.force_quick

    def test_previous_wake_callback_cannot_credit_mechanism(self):
        from story_cloud_wake import PLAY_SECONDS, PREPARE_SECONDS, RESTORE_SECONDS

        quick = self.enter_swamp(16501)
        stamp = quick.clock()
        quick.clock = lambda: stamp
        with self.flow.area_sample(244086, 122374, 37264):
            self.assertTrue(quick.story.poll())
        self.assertIsNotNone(quick.story.swamp_wake.scene)
        self.case.checkpoint(16502, 0)
        expected = copy.deepcopy(self.flow.store.state.story_opening)
        stamp += PREPARE_SECONDS + PLAY_SECONDS + RESTORE_SECONDS + 1
        with self.flow.area_sample(241808, 148466, 37269):
            self.assertTrue(quick.story.poll())
            self.assertIsNone(quick.story.swamp_wake.scene)
            self.assertEqual(quick.story.poll(), [])
        self.assertEqual(self.flow.store.state.story_opening, expected)
        self.flow.submit(16502, -1)
        self.case.reconnect(10046)
        self.assertEqual(self.flow.store.state.story_opening, expected)

    def test_elapsed_time_and_neighbor_objects_are_not_success(self):
        from entity_protocol import ACTIVATE_REQ
        from native_purchase_store import PurchaseStore

        quick = self.enter_swamp(16502)
        quick.clock = lambda: 1000000
        flow = self.flow
        expected = copy.deepcopy(flow.store.state.story_opening)
        world = flow.session.npcs
        targets = [1753, *(world.points[str(slot)]['actor'] for slot in (39, 1028))]
        with flow.area_sample(241808, 148466, 37269):
            for target in targets:
                with self.subTest(target=target):
                    quick.story.poll()
                    flow.send(ACTIVATE_REQ, struct.pack('>iQQ', 1, target, flow.store.actor))
                    quick.story.poll()
                    self.assertEqual(flow.store.state.story_opening, expected)
                    flow.submit(16502, -1)
        saved = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies)
        self.assertEqual(saved.state.story_opening, expected)


if __name__ == '__main__':
    unittest.main()
