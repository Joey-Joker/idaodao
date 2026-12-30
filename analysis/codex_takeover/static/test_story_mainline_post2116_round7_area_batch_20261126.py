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
WORK = ROOT / 'tmp/story_mainline_post2116_round7_area_batch_20261126'
MODE = os.environ.get('POST2116_MODE', 'candidate')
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

PREPARED = json.loads((WORK / 'evidence.json').read_bytes())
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

class Post2116SixAreaTests(unittest.TestCase):
    def assert_result(self, result, expected):
        self.assertEqual(result['advanced'], int(expected), result)
        self.assertEqual(result['save_unchanged'], not expected, result)
        for field in ('persisted', 'assets_unchanged', 'quest_unchanged', 'receipts_unchanged'):
            self.assertTrue(result[field], result)
        self.assertEqual(result['opcodes'].count(quest.EVENT_NOTIFY), int(expected), result)
        self.assertNotIn(quest.EVENT_NOTIFY, result['duplicate_opcodes'], result)

    def test_original_bindings_and_singleton_i32_layer_contract(self):
        self.assertEqual(list(SPECS), [2132,2204,2212,2219,2223,2236])
        area_bytes = Path(PREPARED['area_source']['retained']).read_bytes()
        self.assertEqual(hashlib.sha256(area_bytes).hexdigest(), PREPARED['area_source']['sha256'])
        for qid, spec in SPECS.items():
            with self.subTest(quest=qid):
                with Path(PREPARED['source']['table']).open('rb') as stream:
                    stream.seek(spec['quest']['offset'])
                    raw = stream.read(spec['quest']['end_offset'] - spec['quest']['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), spec['quest']['sha256'])
                self.assertEqual(raw, (WORK / f'original_parent_{spec["parent"]}.bin').read_bytes())
                self.assertEqual(attrs(HEADER.match(raw)[0])['dwGroupID'], str(spec['chapter']))
                children = list(CHILD.finditer(raw))
                if qid == spec['parent']:
                    self.assertFalse(children)
                    self.assertEqual(spec['child']['binding'], 'direct_parent_request')
                    requests = list(REQUEST_HEADER.finditer(raw))
                    self.assertEqual(len(requests), 1)
                    indices = [int(attrs(requests[0][0])['requestIndex'])]
                else:
                    child, = [m for m in children if attrs(m[0])['nID'] == str(qid)]
                    self.assertEqual(spec['child']['binding'], 'vecQiaoduan')
                    indices = [int(v) for v in re.findall(rb'<vecRequestIndex v="([0-9]+)"/>', child[0])]
                self.assertIn(spec['baseline_target']['index'], indices)
                request, = [attrs(m[0]) for m in REQUEST_HEADER.finditer(raw)
                    if attrs(m[0])['requestIndex'] == str(spec['baseline_target']['index'])]
                self.assertEqual(request['enumGoal'], 'QRT_ENTER_AREA')
                self.assertEqual((request['dwGoalParam1'], request['nGoalParam2']),
                    ('10004', str(spec['baseline_target']['second'])))
                area = spec['area']
                retained = Path(area['retained']).read_bytes()
                self.assertEqual(retained, area_bytes[area['offset']:area['end_offset']])
                self.assertEqual(hashlib.sha256(retained).hexdigest(), area['sha256'])
                self.assertEqual(attrs(retained), area['fields'])
                self.assertEqual(spec['expected']['radius'], int(float(area['fields']['LRange'])))
                self.assertTrue(all(-2**31 <= value < 2**31 for value in spec['expected'].values() if type(value) is int))
                self.assertEqual(spec['area']['instance_count'], 1)
                self.assertEqual(spec['area']['fields']['EnableRH'], 'false')
                self.assertEqual(main.SCHOOL_TARGETS[qid][0]['region'], spec['expected'])
                self.assertEqual(main.SCHOOL_TARGETS[qid][0]['layer'], 0)

    def test_exact_six_field_diff_preserves_all_other_bytes_and_eol(self):
        before = (WORK / 'baseline/static/story_jiangnan.json').read_bytes()
        after = (WORK / 'candidate/static/story_jiangnan.json').read_bytes()
        expected = before
        replacements = json.loads((WORK / 'exact_replacements.json').read_bytes())
        self.assertEqual([r['quest'] for r in replacements], [2132,2204,2212,2219,2223,2236])
        for replacement in replacements:
            old, new = (replacement[k].encode() for k in ('old_block','new_block'))
            self.assertEqual(expected.count(old), 1)
            expected = expected.replace(old, new, 1)
        self.assertEqual(expected, after)
        self.assertEqual(before.count(b'\r\n'), after.count(b'\r\n'))
        self.assertEqual(before.count(b'\n'), after.count(b'\n'))
        for name, digest in PREPARED['frozen_inputs'].items():
            if name == 'story_jiangnan.json':
                continue
            target = WORK / 'candidate' / ('static' if name.endswith('.json') else '') / name
            self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), digest)

    def test_strict_circumference_rejects_in_all_four_directions(self):
        for qid, spec in SPECS.items():
            r = spec['expected']
            for axis in (0, 1):
                for sign in (-1, 1):
                    with self.subTest(quest=qid, axis=axis, sign=sign):
                        position = [r['x'], r['y'], r['z']]
                        position[axis] += sign * r['radius']
                        self.assertFalse(native_circle(r, position))
                        self.assertFalse(contains_row(r, position))
                        self.assert_result(poll(qid, position), False)

    def test_fractional_thin_exteriors_reject_in_all_four_directions(self):
        for qid, spec in SPECS.items():
            r = spec['expected']
            for dx, dy in ((r['radius']+.125,0),(-r['radius']-.125,0),(0,r['radius']+.125),(0,-r['radius']-.125)):
                with self.subTest(quest=qid, dx=dx, dy=dy):
                    position = (r['x']+dx,r['y']+dy,r['z'])
                    self.assertFalse(native_circle(r, position))
                    self.assert_result(poll(qid, position), False)

    def test_four_axis_interiors_circumferences_and_exteriors(self):
        for qid, spec in SPECS.items():
            r = spec['expected']
            for axis in (0,1):
                for sign in (-1,1):
                    for gap, expected in ((-.25,True),(0,False),(.25,False)):
                        with self.subTest(quest=qid,axis=axis,sign=sign,gap=gap):
                            position = [r['x'],r['y'],r['z']]
                            position[axis] += sign * (r['radius'] + gap)
                            self.assertEqual(native_circle(r, position), expected)
                            self.assertEqual(contains_row(r, position), expected)
                            self.assert_result(poll(qid, position), expected)

    def test_float32_rounding_excludes_mathematical_sub_ulp_interiors(self):
        for qid, spec in SPECS.items():
            r = spec['expected']
            for axis in (0,1):
                with self.subTest(quest=qid,axis=axis):
                    position = [r['x'],r['y'],r['z']]
                    position[axis] += r['radius'] - .001
                    self.assertLess((position[0]-r['x'])**2+(position[1]-r['y'])**2, r['radius']**2)
                    self.assertFalse(native_circle(r, position))
                    self.assert_result(poll(qid, position), False)

    def test_wrong_map_and_layers_reject(self):
        for qid, spec in SPECS.items():
            r = spec['expected']
            for fields in (dict(map_id=10012),dict(layer=1),dict(layer=255)):
                with self.subTest(quest=qid,fields=fields):
                    self.assert_result(poll(qid,(r['x'],r['y'],r['z']),**fields),False)

    def test_disabled_region_height_keeps_xy_and_layer_only(self):
        for qid, spec in SPECS.items():
            r = spec['expected']
            for dz in (-50000,50000):
                with self.subTest(quest=qid,dz=dz):
                    self.assert_result(poll(qid,(r['x'],r['y'],r['z']+dz)),True)

    def test_missing_native_sample_does_not_advance(self):
        for qid, spec in SPECS.items():
            r = spec['expected']
            with self.subTest(quest=qid):
                self.assert_result(poll(qid,(r['x'],r['y'],r['z']),sample=False),False)

    def test_atomic_write_failure_keeps_identity_disk_assets_then_retry(self):
        for qid, spec in SPECS.items():
            r = spec['expected']
            with self.subTest(quest=qid), checkpoint(qid,(r['x'],r['y'],r['z'])) as (store,story):
                live, before, saved = store.state, copy.deepcopy(store.state), store.path.read_bytes()
                with patch.object(purchase, '_replace_purchase_bytes', side_effect=OSError('post2116 isolated write failure')) as write:
                    with self.assertRaisesRegex(OSError,'post2116 isolated write failure'):
                        story.school_poll(store.state.story_opening)
                    write.assert_called_once()
                self.assertIs(store.state, live)
                self.assertEqual(store.state,before)
                self.assertEqual(store.path.read_bytes(),saved)
                self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,before)
                packets = story.school_poll(store.state.story_opening)
                self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[quest.EVENT_NOTIFY])
                self.assertEqual(main.school_counts(qid,store.state.story_opening['bits']),[1])
                self.assertEqual(story.school_poll(store.state.story_opening),[])
                self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,store.state)
                MEASUREMENTS.append(dict(mode=MODE,quest=qid,atomic_failure=True,retry=True,duplicate=True))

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
