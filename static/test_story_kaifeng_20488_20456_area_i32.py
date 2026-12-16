"""20488整数半径候选与20456正确区域；保留正式前置道具门槛。"""
import copy
import hashlib
import json
from math import trunc
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET

import quest_protocol as quest
import story_opening as main
from identity_fishing_regions import RegionCatalog, contains_row
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_world_npcs import WorldNpcs
from npc_terrain import TerrainBridge
from static.audit_story_career_modern_bridge import CHILD, HEADER, REQUEST_HEADER, attrs


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_kaifeng_final_20488_20456'
AREA_FILE = ROOT / 'static/identity/fishing_regions/map10012_AreaCfg.xml_54691773.bin'
AREA_SHA256 = 'bcf96121daefeea061e32d63e856c3f5b8c1ffa80aed0b4eab56eb918f615994'
SPECS = {
    20488: dict(parent=19825, chapter=663, offset=1665202602, end=1665217107,
        sha256='c0fe6d96629b5b24c233773dbefe72d53397130b616404e7cef508bb7a6d1958',
        area=80013, instance=300014, raw_radius='2022.770264',
        trace='[PathEnt,罗汉寨,10012,300014]',
        region=dict(x=193780, y=33518, z=4345, layer=0, shape='AREA_SHAPE_CIRCLE', radius=2022)),
    20456: dict(parent=19833, chapter=664, offset=1665310237, end=1665324191,
        sha256='3d42592537bd56b74480990e0ed967fe3edc595b9ff0d36457f7669020d64053',
        area=80046, instance=300488, raw_radius='500',
        trace='[PathNpc,罗汉殿,10012,300488]',
        region=dict(x=310703, y=82787, z=6856, layer=0, shape='AREA_SHAPE_CIRCLE', radius=500)),
}
ITEM_POLICY = MallCatalog().policies[10512004]
MEASUREMENTS = []


def poll(qid, position, *, layer=0, map_id=10012):
    # 20456的GATHER_REPORTS检查必须持有原20454道具；不改门槛或伪造前置完成。
    policies = {10512004: ITEM_POLICY} if qid == 20456 else {}
    initial = (NormalItem(10512004, 0x7000000000000001, 1, 0),) if qid == 20456 else ()
    path = main.SCHOOL_PATHS[3]
    row = dict(quest=qid, bits=0, since=1000, route=3, receipt=[
        'a' * 32 + '.' + format(q, '064x') for q in path[:path.index(qid)] if q in main.PAID])
    (WORK / 'tmp').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f'area_{qid}_', dir=WORK / 'tmp') as directory:
        store = PurchaseStore(Path(directory) / 'isolated_actor.json', 900000000000008, policies, initial_items=initial)
        state = copy.deepcopy(store.state)
        state.story_opening = row
        store._commit(state)
        before = copy.deepcopy(store.state)
        saved = store.path.read_bytes()
        scene = 'b' * 32
        terrain = TerrainBridge(clock=lambda: 1000)
        terrain.activate(scene, store.actor, map_id)
        sample = dict(kind='npc_player_sample', scene=scene, actor=str(store.actor), map_id=map_id,
            position=[trunc(position[0]), trunc(position[1]), trunc(position[2] / 2), layer],
            physical_position=list(position), z_factor=2)
        assert terrain.receive(sample), '样本必须通过正式TerrainBridge接收契约'
        npcs = SimpleNamespace(map_id=map_id, terrain=terrain, scene=scene, owner=store.actor,
            ready=True, position=tuple(sample['position']), physical_position=None)
        npcs._refresh_native_position = lambda: WorldNpcs._refresh_native_position(npcs)
        quick = SimpleNamespace(c=SimpleNamespace(npcs=npcs), mall=SimpleNamespace(store=store, actor=store.actor),
                                clock=lambda: 1000)
        story = main.StoryOpening(quick)
        packets = story.school_poll(store.state.story_opening)
        duplicate = story.school_poll(store.state.story_opening)
        restored = PurchaseStore(store.path, store.actor, store.policies).state
        assert restored.story_opening['quest'] == qid, '前置物品检查不得回退此有效检查点'
        result = dict(stage=qid, index=2, position=position, layer=layer, map_id=map_id,
            before_bits=0, after_bits=restored.story_opening['bits'],
            advanced=main.school_counts(qid, restored.story_opening['bits'])[0],
            opcodes=[int.from_bytes(p[4:8], 'big') for p in packets],
            duplicate_opcodes=[int.from_bytes(p[4:8], 'big') for p in duplicate],
            persisted=restored.story_opening == store.state.story_opening,
            save_unchanged=store.path.read_bytes() == saved, sample_boundary_accepted=True,
            inventory_unchanged=restored.items == before.items,
            fixture_required_item_count=sum(i.count for i in before.items if i.template_id == 10512004),
            rewards_unchanged=(restored.wallets == before.wallets and restored.actor_experience == before.actor_experience
                               and restored.story_opening['receipt'] == before.story_opening['receipt']))
    MEASUREMENTS.append(result)
    return result


class Kaifeng20488And20456AreaTests(unittest.TestCase):
    def assert_result(self, result, accepted):
        self.assertTrue(result['sample_boundary_accepted'], result)
        self.assertEqual(result['advanced'], int(accepted), result)
        self.assertEqual(result['save_unchanged'], not accepted, result)
        self.assertTrue(result['persisted'], result)
        self.assertTrue(result['rewards_unchanged'], result)
        self.assertTrue(result['inventory_unchanged'], result)
        self.assertEqual(result['fixture_required_item_count'], int(result['stage'] == 20456), result)
        self.assertEqual(result['opcodes'].count(quest.EVENT_NOTIFY), int(accepted), result)
        self.assertNotIn(quest.EVENT_NOTIFY, result['duplicate_opcodes'], result)

    def test_original_bindings_i32_layers_and_single_instances(self):
        area = AREA_FILE.read_bytes()
        self.assertEqual(hashlib.sha256(area).hexdigest(), AREA_SHA256)
        for qid, spec in SPECS.items():
            with self.subTest(quest=qid):
                with (ROOT.parent / 'server_build/out/tablebin_decomp.bin').open('rb') as stream:
                    stream.seek(spec['offset'])
                    raw = stream.read(spec['end'] - spec['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), spec['sha256'])
                parent = attrs(HEADER.match(raw)[0])
                self.assertEqual((int(parent['dwQuestID']), int(parent['dwGroupID'])), (spec['parent'], spec['chapter']))
                child, = [m[0] for m in CHILD.finditer(raw) if attrs(m[0])['nID'] == str(qid)]
                self.assertEqual(re.findall(rb'<vecRequestIndex v="([0-9]+)"/>', child), [b'2'])
                req, = [attrs(m[0]) for m in REQUEST_HEADER.finditer(raw) if attrs(m[0])['requestIndex'] == '2']
                self.assertEqual(tuple(req[k] for k in ('enumGoal', 'dwGoalParam1', 'nGoalParam2', 'szTraceText')),
                    ('QRT_ENTER_AREA', '10012', str(spec['area']), spec['trace']))
                row, = [ET.fromstring(m[0]).attrib for m in re.finditer(rb'<m_vecArea\s+[^<>]*/>', area)
                        if ET.fromstring(m[0]).attrib['AreaID'] == str(spec['area'])]
                self.assertEqual((int(row['InstanceID']), row['LRange'], row['AreaType'], row['AlignedLayer'], row['EnableRH']),
                    (spec['instance'], spec['raw_radius'], 'AREA_SHAPE_CIRCLE', '0', 'false'))
                normalized, = RegionCatalog().regions(10012, spec['area'])
                self.assertEqual(normalized['raw'], row)
                self.assertEqual(normalized['radius'], int(float(row['LRange'])))
                target, = main.SCHOOL_TARGETS[qid]
                self.assertEqual((target['index'], target['target'], target['second'], target['layer']), (2, 10012, spec['area'], 0))
                self.assertEqual(target['region'], spec['region'])

    def test_20456_fixture_satisfies_original_required_item(self):
        spec = SPECS[20456]
        with (ROOT.parent / 'server_build/out/tablebin_decomp.bin').open('rb') as stream:
            stream.seek(spec['offset'])
            raw = stream.read(spec['end'] - spec['offset'])
        req, = [attrs(m[0]) for m in REQUEST_HEADER.finditer(raw) if attrs(m[0])['requestIndex'] == '0']
        self.assertEqual((req['enumGoal'], req['dwGoalParam1'], req['nGoalParam2']), ('QRT_GET_ITEM', '10512004', '1'))
        self.assertEqual(main.GATHER_REPORTS[20456], (20454,))
        self.assertEqual((ITEM_POLICY.kind, ITEM_POLICY.stack_limit, ITEM_POLICY.use_count), ('normal', 1, 0))
        self.assertIn(0, ITEM_POLICY.allowed_flags)

    def test_candidate_changes_only_20488_radius_and_keeps_20456(self):
        current = json.loads((ROOT / 'static/story_jiangnan.json').read_bytes())
        expected = copy.deepcopy(current['20488']['targets'])
        expected[0]['region']['radius'] = 2022
        self.assertEqual(main.SCHOOL_TARGETS[20488], expected)
        self.assertEqual(main.SCHOOL_TARGETS[20456], current['20456']['targets'])

    def test_20488_fractional_exterior_rejects(self):
        self.assert_result(poll(20488, (195802.25, 33518, 4345)), False)

    def test_20488_other_boundaries_and_interiors(self):
        for dx, dy, accepted in ((-2022.25, 0, False), (0, 2022.25, False), (0, -2022.25, False),
                (2022, 0, False), (-2022, 0, False), (0, 2022, False), (0, -2022, False),
                (2021.75, 0, True), (0, -2021.75, True)):
            with self.subTest(dx=dx, dy=dy):
                pos = (193780 + dx, 33518 + dy, 4345)
                self.assertEqual(contains_row(SPECS[20488]['region'], pos), accepted)
                self.assert_result(poll(20488, pos), accepted)

    def test_20456_unchanged_circle_boundaries(self):
        for dx, dy, accepted in ((0, 0, True), (499.75, 0, True), (500, 0, False),
                (0, -500, False), (500.25, 0, False), (400, 400, False)):
            with self.subTest(dx=dx, dy=dy):
                pos = (310703 + dx, 82787 + dy, 6856)
                self.assertEqual(contains_row(SPECS[20456]['region'], pos), accepted)
                self.assert_result(poll(20456, pos), accepted)

    def test_wrong_map_and_layer_reject_both(self):
        for qid, spec in SPECS.items():
            r = spec['region']
            for fields in (dict(map_id=10010), dict(layer=1)):
                with self.subTest(quest=qid, fields=fields):
                    self.assert_result(poll(qid, (r['x'], r['y'], r['z']), **fields), False)


if __name__ == '__main__':
    unittest.main()
