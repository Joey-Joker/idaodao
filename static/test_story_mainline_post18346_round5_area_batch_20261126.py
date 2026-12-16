"""六个燕云原始入区目标；仅独占候选与临时角色检查点。"""
from contextlib import contextmanager
import copy
from dataclasses import asdict
import hashlib
import json
from math import trunc
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_mainline_post18346_round5_area_batch_20261126'
MODE = os.environ.get('POST18346_MODE', 'candidate')
assert MODE in ('baseline', 'candidate', 'production')
RUNTIME_ROOT = ROOT if MODE == 'production' else WORK / MODE
sys.path[:0] = [str(ROOT)] if MODE == 'production' else [str(RUNTIME_ROOT), str(ROOT)]
import story_opening as main
import native_purchase_store as purchase
from native_purchase_store import ItemPolicy, PurchaseStore
from native_items import NormalItem
from native_world_npcs import WorldNpcs
from npc_terrain import TerrainBridge
from identity_fishing_regions import contains_row
import quest_protocol as quest
from static.audit_story_career_modern_bridge import HEADER, REQUEST_HEADER, CHILD, attrs

RUNTIME_SOURCES = {name: str(Path(sys.modules[name].__file__).resolve()) for name in (
    'story_opening', 'native_purchase_store', 'native_world_npcs', 'npc_terrain',
    'identity_fishing_regions', 'quest_protocol')}
assert Path(RUNTIME_SOURCES['story_opening']) == RUNTIME_ROOT / 'story_opening.py'
if MODE == 'production':
    assert all(Path(source).parent == ROOT for source in RUNTIME_SOURCES.values())

PREPARED = json.loads((WORK / 'prepared.json').read_bytes())
SPECS = {int(k):v for k,v in PREPARED['original_evidence'].items()}
MEASUREMENTS = []
(WORK / 'stores').mkdir(exist_ok=True)

def progress(qid):
    path = main.SCHOOL_PATHS[3]
    return dict(quest=qid, bits=0, since=1700000000, route=3, receipt=[
        'a' * 32 + '.' + format(q, '064x') for q in path[:path.index(qid)] if q in main.PAID])

def f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]

def native_circle(region, position):
    dx = f32(f32(position[0]) - f32(region['x']))
    dy = f32(f32(position[1]) - f32(region['y']))
    radius = f32(region['radius'])
    return radius >= 0 and f32(radius * radius) > f32(f32(dx * dx) + f32(dy * dy))

@contextmanager
def checkpoint(qid, position, *, map_id=10004, layer=0, sample=True):
    with tempfile.TemporaryDirectory(prefix=f'{MODE}_{qid}_', dir=WORK / 'stores') as directory:
        store = PurchaseStore(Path(directory) / 'isolated_actor.json', 900000000000043,
            {100:ItemPolicy('normal', 10)}, initial_wallets={'bound_silver':73},
            initial_items=(NormalItem(100, 1, 3, 0),))
        state = copy.deepcopy(store.state)
        state.story_opening = progress(qid)
        store._commit(state)
        store = PurchaseStore(store.path, store.actor, store.policies)
        store._commit(copy.deepcopy(store.state))
        terrain = TerrainBridge(clock=lambda:1700000000)
        scene = 'c' * 32
        terrain.activate(scene, store.actor, map_id)
        wire = [trunc(position[0]), trunc(position[1]), trunc(position[2] / 2), layer]
        if sample:
            assert terrain.receive(dict(kind='npc_player_sample', scene=scene, actor=str(store.actor),
                map_id=map_id, position=wire, physical_position=list(position), z_factor=2))
        npcs = SimpleNamespace(map_id=map_id, terrain=terrain, scene=scene, owner=store.actor,
            ready=True, position=tuple(wire), physical_position=None)
        npcs._refresh_native_position = lambda:WorldNpcs._refresh_native_position(npcs)
        quick = SimpleNamespace(c=SimpleNamespace(npcs=npcs), mall=SimpleNamespace(store=store, actor=store.actor),
            clock=lambda:1700000000)
        yield store, main.StoryOpening(quick)

def poll(qid, position, **fields):
    with checkpoint(qid, position, **fields) as (store, story):
        before, saved = copy.deepcopy(store.state), store.path.read_bytes()
        packets = story.school_poll(store.state.story_opening)
        duplicate = story.school_poll(store.state.story_opening)
        restored = PurchaseStore(store.path, store.actor, store.policies).state
        left, right = asdict(before), asdict(restored)
        left.pop('story_opening'); right.pop('story_opening')
        result = dict(mode=MODE, quest=qid, position=position, fields=fields,
            advanced=main.school_counts(qid, restored.story_opening['bits'])[0],
            opcodes=[int.from_bytes(p[4:8], 'big') for p in packets],
            duplicate_opcodes=[int.from_bytes(p[4:8], 'big') for p in duplicate],
            persisted=restored == store.state, save_unchanged=store.path.read_bytes() == saved,
            assets_unchanged=left == right, quest_unchanged=restored.story_opening['quest'] == qid,
            receipts_unchanged=restored.story_opening['receipt'] == before.story_opening['receipt'])
        MEASUREMENTS.append(result)
        return result


def native_row(row, position):
    if row['shape'] == 'AREA_SHAPE_CIRCLE':
        return native_circle(row, position)
    return (abs(f32(f32(position[0]) - f32(row['x']))) <= f32(row['half_x'])
        and abs(f32(f32(position[1]) - f32(row['y']))) <= f32(row['half_y']))

class Post18346SixAreaTests(unittest.TestCase):
    def assert_result(self, result, expected):
        self.assertEqual(result['advanced'], int(expected), result)
        self.assertEqual(result['save_unchanged'], not expected, result)
        for field in ('persisted', 'assets_unchanged', 'quest_unchanged', 'receipts_unchanged'):
            self.assertTrue(result[field], result)
        self.assertEqual(result['opcodes'].count(quest.EVENT_NOTIFY), int(expected), result)
        self.assertNotIn(quest.EVENT_NOTIFY, result['duplicate_opcodes'], result)

    def test_six_original_quest_bindings_nine_rows_and_i32_contract(self):
        from identity_fishing_regions import RegionCatalog
        import xml.etree.ElementTree as ET
        catalog = RegionCatalog()
        self.assertEqual(list(SPECS), [2002,2007,2016,2026,2033,2036])
        area = Path(PREPARED['area_source']['retained']).read_bytes()
        self.assertEqual(hashlib.sha256(area).hexdigest(), PREPARED['area_source']['sha256'])
        for qid, spec in SPECS.items():
            with self.subTest(quest=qid):
                with Path(PREPARED['source']['table']).open('rb') as stream:
                    stream.seek(spec['quest']['offset'])
                    raw = stream.read(spec['quest']['end_offset'] - spec['quest']['offset'])
                self.assertEqual(raw, (WORK / f'original_parent_{spec["parent"]}.bin').read_bytes())
                self.assertEqual(hashlib.sha256(raw).hexdigest(), spec['quest']['sha256'])
                self.assertEqual(attrs(HEADER.match(raw)[0])['dwGroupID'], '61')
                child, = [m for m in CHILD.finditer(raw) if attrs(m[0])['nID'] == str(qid)]
                indices = [int(v) for v in re.findall(rb'<vecRequestIndex v="([0-9]+)"/>', child[0])]
                target = spec['baseline_target']
                self.assertIn(target['index'], indices)
                request, = [attrs(m[0]) for m in REQUEST_HEADER.finditer(raw)
                    if attrs(m[0])['requestIndex'] == str(target['index'])]
                self.assertEqual(request['enumGoal'], 'QRT_ENTER_AREA')
                self.assertEqual((request['dwGoalParam1'], request['nGoalParam2']), ('10004', str(target['second'])))
                self.assertEqual(main.SCHOOL_TARGETS[qid][0]['layer'], 0)
                for row in spec['rows']:
                    retained = Path(row['retained']).read_bytes()
                    self.assertEqual(retained, area[row['offset']:row['end_offset']])
                    self.assertEqual(hashlib.sha256(retained).hexdigest(), row['sha256'])
                    fields = ET.fromstring(retained).attrib
                    self.assertEqual(fields, row['fields'])
                    self.assertEqual((fields['EnableRH'], fields['AlignedLayer']), ('false','0'))
                    expected = row['expected']
                    self.assertEqual([expected[k] for k in ('x','y','z')], [int(fields[k]) for k in ('PosX','PosY','PosZ')])
                    for value in (v for v in expected.values() if type(v) is int):
                        self.assertTrue(-2**31 <= value < 2**31)
                    normalized, = [r for r in catalog.regions(10004,target['second']) if r['instance_id'] == int(fields['InstanceID'])]
                    if expected['shape'] == 'AREA_SHAPE_CIRCLE':
                        self.assertEqual(expected['radius'], int(float(fields['LRange'])))
                    else:
                        self.assertEqual((expected['half_x'],expected['half_y']),
                            (int(float(fields['LHeight'])),int(float(fields['LWidth']))))
                    self.assertTrue(all(normalized[k] == v for k,v in expected.items() if k != 'layer'))
                if spec['changed']:
                    self.assertEqual(main.SCHOOL_TARGETS[qid][0]['region'], spec['rows'][0]['expected'])
                else:
                    self.assertEqual(main.SCHOOL_TARGETS[qid][0], target)

    def test_exact_four_field_diff_preserves_all_other_bytes_and_eol(self):
        before = (WORK / 'baseline/static/story_jiangnan.json').read_bytes()
        after = (WORK / 'candidate/static/story_jiangnan.json').read_bytes()
        expected = before
        replacements = json.loads((WORK / 'exact_replacements.json').read_bytes())
        self.assertEqual([r['quest'] for r in replacements], [2007,2026,2033,2036])
        for row in replacements:
            old, new = (row[k].encode('utf8') for k in ('old_block','new_block'))
            self.assertEqual(expected.count(old), 1)
            expected = expected.replace(old,new,1)
        self.assertEqual(expected, after)
        self.assertEqual(before.count(bytes([13,10])), after.count(bytes([13,10])))
        self.assertEqual(before.count(bytes([10])), after.count(bytes([10])))
        left, right = json.loads(before), json.loads(after)
        for qid in (2002,2016):
            self.assertEqual(left[str(qid)],right[str(qid)])
        for name, digest in PREPARED['frozen_inputs'].items():
            if name == 'story_jiangnan.json':
                continue
            path = WORK / 'candidate' / ('static' if name.endswith('.json') else '') / name
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def test_fractional_thin_exteriors_reject_in_all_four_directions(self):
        for qid, spec in SPECS.items():
            if not spec['changed']:
                continue
            r = spec['rows'][0]['expected']
            for dx,dy in ((r['radius']+.125,0),(-r['radius']-.125,0),(0,r['radius']+.125),(0,-r['radius']-.125)):
                with self.subTest(quest=qid,dx=dx,dy=dy):
                    position = (r['x']+dx,r['y']+dy,r['z'])
                    self.assertFalse(native_row(r,position))
                    self.assert_result(poll(qid,position),False)

    def test_all_nine_rows_four_axis_boundaries_and_union_members(self):
        unique_members = set()
        for qid,spec in SPECS.items():
            rows = [row['expected'] for row in spec['rows']]
            for number,r in enumerate(rows):
                for axis in (0,1):
                    radius = r['radius'] if r['shape'] == 'AREA_SHAPE_CIRCLE' else r[('half_x','half_y')[axis]]
                    for sign in (-1,1):
                        for gap in (-.25,0,.25):
                            with self.subTest(quest=qid,row=number,axis=axis,sign=sign,gap=gap):
                                position = [r['x'],r['y'],r['z']]
                                position[axis] += sign * (radius + gap)
                                expected_row = gap < 0 or (gap == 0 and r['shape'] == 'AREA_SHAPE_RECTANGLE')
                                self.assertEqual(native_row(r,position),expected_row)
                                self.assertEqual(contains_row(r,position),expected_row)
                                expected_union = any(native_row(member,position) for member in rows)
                                self.assert_result(poll(qid,position),expected_union)
                                if qid == 2002 and gap < 0 and not any(native_row(member,position)
                                        for index,member in enumerate(rows) if index != number):
                                    unique_members.add(number)
        self.assertEqual(unique_members,{0,1,2,3})

    def test_float32_rounding_excludes_mathematical_sub_ulp_interiors(self):
        for qid,spec in SPECS.items():
            if not spec['changed']:
                continue
            r = spec['rows'][0]['expected']
            for axis in (0,1):
                with self.subTest(quest=qid,axis=axis):
                    position = [r['x'],r['y'],r['z']]
                    position[axis] += r['radius'] - .001
                    self.assertLess((position[0]-r['x'])**2+(position[1]-r['y'])**2,r['radius']**2)
                    self.assertFalse(native_row(r,position))
                    self.assert_result(poll(qid,position),False)

    def test_wrong_map_and_layers_reject(self):
        for qid,spec in SPECS.items():
            r = spec['rows'][0]['expected']
            for fields in (dict(map_id=10009),dict(layer=1),dict(layer=255)):
                with self.subTest(quest=qid,fields=fields):
                    self.assert_result(poll(qid,(r['x'],r['y'],r['z']),**fields),False)

    def test_disabled_height_keeps_original_xy_and_layer(self):
        for qid,spec in SPECS.items():
            r = spec['rows'][0]['expected']
            for dz in (-50000,50000):
                with self.subTest(quest=qid,dz=dz):
                    self.assert_result(poll(qid,(r['x'],r['y'],r['z']+dz)),True)

    def test_missing_native_sample_does_not_advance(self):
        for qid,spec in SPECS.items():
            r = spec['rows'][0]['expected']
            with self.subTest(quest=qid):
                self.assert_result(poll(qid,(r['x'],r['y'],r['z']),sample=False),False)

    def test_atomic_write_failure_keeps_identity_disk_assets_then_retry(self):
        for qid,spec in SPECS.items():
            r = spec['rows'][0]['expected']
            with self.subTest(quest=qid),checkpoint(qid,(r['x'],r['y'],r['z'])) as (store,story):
                live,before,saved = store.state,copy.deepcopy(store.state),store.path.read_bytes()
                with patch.object(purchase,'_replace_purchase_bytes',side_effect=OSError('post18346 isolated write failure')) as write:
                    with self.assertRaisesRegex(OSError,'post18346 isolated write failure'):
                        story.school_poll(store.state.story_opening)
                    write.assert_called_once()
                self.assertIs(store.state,live)
                self.assertEqual(store.state,before)
                self.assertEqual(store.path.read_bytes(),saved)
                self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,before)
                packets = story.school_poll(store.state.story_opening)
                self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[quest.EVENT_NOTIFY])
                self.assertEqual(main.school_counts(qid,store.state.story_opening['bits']),[1])
                self.assertEqual(story.school_poll(store.state.story_opening),[])
                restored = PurchaseStore(store.path,store.actor,store.policies).state
                self.assertEqual(restored,store.state)
                left,right = asdict(before),asdict(restored)
                left.pop('story_opening');right.pop('story_opening')
                self.assertEqual(left,right)
                self.assertEqual(before.story_opening['receipt'],restored.story_opening['receipt'])
                MEASUREMENTS.append(dict(mode=MODE,quest=qid,atomic_failure=True,retry=True,duplicate=True,assets_unchanged=True,receipts_unchanged=True))

if __name__ == '__main__':
    program = unittest.main(exit=False, verbosity=2)
    (WORK / f'{MODE}_measurements.json').write_text(json.dumps(MEASUREMENTS,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    result = program.result
    (WORK / f'{MODE}_test_result.json').write_text(json.dumps(dict(mode=MODE,
        runtime_sources=RUNTIME_SOURCES, tests_run=result.testsRun,
        failures=len(result.failures),errors=len(result.errors),success=result.wasSuccessful(),
        failed_methods=[str(test) for test,_ in result.failures],
        error_methods=[str(test) for test,_ in result.errors]),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    raise SystemExit(not program.result.wasSuccessful())
