"""天香32412开场检查点的真实Store/Session恢复；不含战斗或原服成功回调。"""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import struct
import tempfile
import unittest
from unittest.mock import patch

import story_opening as opening
import story_chonghua
from native_purchase_store import PurchaseStore
from static import test_story_opening as support
from static.test_career_session_integration import op
from static.world_mobs.test_world_mob_runtime import Clock, Terrain

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tianxiang_32412_recovery_round8_20261126'
MODE = os.environ.get('TIANXIANG_32412_IMPL', 'candidate')


class Tianxiang32412SourceTests(unittest.TestCase):
    def test_original_parent_event_binding_and_first_self_talk(self):
        source = json.loads((ROOT/'static/story_tianxiang_route_source_audit.json').read_text('utf8'))
        row = source['source']['quests']['32412']
        with Path(source['source']['table']).open('rb') as stream:
            stream.seek(row['offset'])
            raw = stream.read(row['end_offset']-row['offset'])
        self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
        self.assertEqual(row['children'], [])
        self.assertEqual(opening.STAGES.get(32412, ()), ())
        self.assertIn(b'enumGoal="QRT_COMPLETE_EVENT" dwGoalParam1="18021"', raw)
        self.assertEqual(source['source_parent_order'][15:18], [32411, 32412, 32413])
        binding = (ROOT/'static/dungeons/event_chain/EventConfigTable_3942475.xml').read_bytes()
        fragment = re.search(rb'<m_Items EventID="18021".*?</m_Items>', binding, re.S)
        self.assertIn(b'MapID="13901" PlayID="31"', fragment[0])
        with Path(source['source']['table']).open('rb') as stream:
            stream.seek(3942475+fragment.start())
            self.assertEqual(stream.read(len(fragment[0])), fragment[0])
        script = (ROOT/'static/dungeons/event_chain/common_logic/Common_24024036.lua').read_bytes()
        self.assertIn(b'__eventId=18021', script)
        first = re.search(rb'ClientFuncTable\.chlw_stage01_EventFunc_40 = function.*?\r?\nend', script, re.S)[0]
        self.assertIn('这里果然有很多东瀛人……快去帮忙！'.encode('utf8'), first)
        self.assertIn(b', 3, 3, "voice_WJchonghualuanwu_a-01"', first)
        self.assertEqual(story_chonghua.LINES[0], ((3, 40, 0),))


class Tianxiang32412RecoveryTests(unittest.TestCase):
    def setUp(self):
        OUT.mkdir(exist_ok=True)
        if MODE == 'candidate':
            spec = importlib.util.spec_from_file_location('chonghua_round8_candidate', OUT/'candidate/story_chonghua.py')
            candidate = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(candidate)
            self.enterContext(patch.object(story_chonghua, 'ChonghuaStory', candidate.ChonghuaStory))
        elif MODE != 'production':
            raise ValueError('TIANXIANG_32412_IMPL must be candidate or production')
        self.flow = support.OpeningTests()
        with patch.object(tempfile, 'tempdir', str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.flow.use_expanded_dungeon_rules()
        self.flow.start(7)
        state = copy.deepcopy(self.flow.store.state)
        path = opening.story_path(32412)
        # 显式事件入口检查点：前章receipt是夹具，本轮未实玩前章。
        state.story_opening.update(quest=32412, bits=0, receipt=[
            f"{'a'*32}.{qid:064x}" for qid in path[:path.index(32412)] if qid in opening.PAID])
        self.flow.store._commit(state)
        school = opening.SCHOOLS[7]
        self.flow.session.travel.story_transfer(school['transfer'], school['destination'])
        self.flow.send(0xd47, struct.pack('>III', 10002, 0, 0))
        self.clock = Clock()
        self.clock.now = 100.
        self.bind()
        self.assets = copy.deepcopy(self.flow.store.state)

    def bind(self):
        self.d = self.flow.session.dungeon
        self.world = self.flow.session.npcs
        self.terrain = Terrain()
        self.terrain.pos = (121884, 86036, 1095, 0)
        self.d.terrain = self.world.terrain = self.terrain
        self.d.clock = self.world.clock = self.flow.session.travel.clock = self.clock

    def enter(self):
        with self.flow.area_sample(121884, 86036, 1095):
            packets = self.flow.session.calendar.story.poll()
        self.assertIn(0x3fd, map(op, packets))
        self.flow.send(0xd47, struct.pack('>III', 13901, 0, 0))
        self.assertEqual(self.d.context['phase'], 'active')
        return self.d.school_event

    def cold(self):
        self.flow.session.close()
        self.flow.session = self.flow.fixture.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        packets = self.flow.fixture.select(self.flow.session, self.flow.role)
        from build_scene_probe import decode_scene
        scene = decode_scene(next(p for p in packets if op(p) == 0x3fd))
        self.flow.store = self.flow.session.active[2].store
        self.bind()
        self.flow.send(0xd47, struct.pack('>III', scene['map_id'], 0, 0))
        self.assertEqual(scene['map_id'], 10002)
        self.assertIsNone(self.flow.store.state.travel['instance'])

    def disk(self):
        store = self.flow.store
        return PurchaseStore(store.path, store.actor, store.policies).state

    def unchanged_assets(self):
        for name in ('items', 'equipped', 'wallets', 'actor_experience', 'powers'):
            self.assertEqual(getattr(self.flow.store.state, name), getattr(self.assets, name), name)
        self.assertEqual(self.flow.store.state.story_opening['receipt'], self.assets.story_opening['receipt'])

    def test_original_three_second_opening_save_failure_atomic_retry_without_replay(self):
        event = self.enter()
        self.assertIn(event.cue(40), self.d.poll_replies())
        self.assertEqual(event.step, 0)
        self.assertEqual(event.lines, [])
        deadline = event.next_line
        self.assertEqual(deadline-self.clock.now, 3)
        self.clock.now = deadline-.001
        self.assertEqual(self.d.poll_replies(), [])
        self.assertEqual(event.step, 0)
        self.clock.now = deadline
        live, before = self.flow.store.state, copy.deepcopy(self.flow.store.state)
        raw, panel = self.flow.store.path.read_bytes(), copy.deepcopy(event.panel)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('重华开场存档失败')) as write:
            with self.assertRaises(OSError):
                self.d.poll_replies()
        write.assert_called_once()
        self.assertIs(self.flow.store.state, live)
        self.assertEqual(self.flow.store.state, before)
        self.assertEqual(self.flow.store.path.read_bytes(), raw)
        self.assertEqual(self.disk(), before)
        self.assertEqual(event.panel, panel)
        retained_deadline = event.next_line
        packets = self.d.poll_replies()
        observed = dict(before_step=0, retry_step=event.step, deadline_before=deadline,
                        deadline_after_failure=retained_deadline, first_cue_40_replayed=event.cue(40) in packets)
        print('opening_retry', MODE, json.dumps(observed))
        self.assertEqual(event.step, story_chonghua.FARM, observed)
        self.assertEqual(retained_deadline, deadline)
        self.assertNotIn(event.cue(40), packets)
        self.assertEqual(event.next_line, 0)
        self.assertEqual(self.disk().story_opening, self.flow.store.state.story_opening)
        self.assertEqual(self.d.context['phase'], 'active')
        self.assertEqual(self.d.context['dead'], [])
        self.assertEqual(self.d.dungeon_units, {})
        self.terrain.have_sample = False
        self.assertNotIn(event.cue(40), self.d.poll_replies())
        self.assertEqual(event.step, story_chonghua.FARM)
        self.unchanged_assets()
        self.flow.submit(32412, -1)

    def test_cold_relogin_replays_uncommitted_opening_and_preserves_committed_farm(self):
        event = self.enter()
        self.assertIn(event.cue(40), self.d.poll_replies())
        before = copy.deepcopy(self.flow.store.state.story_opening)
        self.clock.now += 1
        self.cold()
        self.assertEqual(self.flow.store.state.story_opening, before)
        event = self.enter()
        self.assertIn(event.cue(40), self.d.poll_replies())
        self.clock.now = event.next_line
        self.assertNotIn(event.cue(40), self.d.poll_replies())
        self.assertEqual(event.step, story_chonghua.FARM)
        committed = copy.deepcopy(self.flow.store.state.story_opening)
        self.cold()
        self.assertEqual(self.flow.store.state.story_opening, committed)
        event = self.enter()
        self.assertEqual(event.step, story_chonghua.FARM)
        self.assertEqual((event.next_line, event.lines), (0, []))
        self.terrain.have_sample = False
        self.assertNotIn(event.cue(40), self.d.poll_replies())
        self.assertEqual(event.step, story_chonghua.FARM)
        self.unchanged_assets()
        self.flow.submit(32412, -1)

    def test_unchanged_layout_all_legal_counters_and_real_store_boundary_samples(self):
        row = self.flow.store.state.story_opening
        for bits in range(story_chonghua.DONE+1):
            original = dict(row, bits=bits)
            saved = copy.deepcopy(original)
            self.assertIs(opening.restore_saved_story(original), original, bits)
            opening.validate(original)
            self.assertEqual(original, saved, bits)
        samples = {0, story_chonghua.DONE, *story_chonghua.LINES, story_chonghua.FARM}
        for start, end in story_chonghua.WAVES:
            samples.update((start, start+1, end-1, end))
        for bits in sorted(samples):
            state = copy.deepcopy(self.flow.store.state)
            state.story_opening['bits'] = bits
            self.flow.store._commit(state)
            raw = self.flow.store.path.read_bytes()
            self.assertEqual(self.disk().story_opening, state.story_opening, bits)
            self.assertEqual(self.flow.store.path.read_bytes(), raw, bits)
            self.unchanged_assets()
        print('old_state_coverage', json.dumps(dict(pure_restore_validate=story_chonghua.DONE+1, real_store_samples=len(samples))))


if __name__ == '__main__':
    unittest.main()
