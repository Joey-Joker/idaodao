"""星罗棋布32414菜单进入及前两段对白恢复；隔离检查点，非fresh chain。"""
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
import story_xingluo as xingluo
from native_purchase_store import PurchaseStore
from npc_protocol import build_npc_talk_response, build_npc_function_response
from static import test_story_opening as support
from static.test_career_session_integration import op
from static.world_mobs.test_world_mob_runtime import Clock, Terrain

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tianxiang_32414_recovery_round8_20261126'
MODE = os.environ.get('TIANXIANG_32414_IMPL', 'candidate')


class Tianxiang32414SourceTests(unittest.TestCase):
    def test_original_parent_menu_event_and_first_dialogue_source(self):
        audit = json.loads((ROOT/'static/story_tianxiang_route_source_audit.json').read_text('utf8'))
        row = audit['source']['quests']['32414']
        with Path(audit['source']['table']).open('rb') as stream:
            stream.seek(row['offset'])
            raw = stream.read(row['end_offset']-row['offset'])
        self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
        self.assertEqual(row['children'], [])
        self.assertEqual(opening.STAGES.get(32414, ()), ())
        self.assertIn(b'enumGoal="QRT_COMPLETE_EVENT" dwGoalParam1="18022"', raw)
        self.assertEqual(audit['source_parent_order'][17:20], [32413, 32414, 32415])
        menu, = [m for m in audit['menus'] if m['stage'] == 32414]
        self.assertEqual((menu['leaf'], menu['condition_parent']), (1011904502, 32414))
        self.assertEqual(menu['actions'], [dict(type=3, params=[518302, 0, 0, 0])])
        binding_raw = (ROOT/'static/dungeons/event_chain/EventConfigTable_3942475.xml').read_bytes()
        fragment = re.search(rb'<m_Items EventID="18022".*?</m_Items>', binding_raw, re.S)
        self.assertIn(b'MapID="13902" PlayID="32"', fragment[0])
        with Path(audit['source']['table']).open('rb') as stream:
            stream.seek(3942475+fragment.start())
            self.assertEqual(stream.read(len(fragment[0])), fragment[0])
        lua = (ROOT/'static/dungeons/event_chain/common_logic/Common_15728595.lua').read_bytes()
        index = json.loads((ROOT/'static/dungeons/event_chain/common_logic/index.json').read_text('utf8'))
        extracted, = [r for r in index['lua_sources'] if r['file'] == 'Common_15728595.lua']
        self.assertEqual(hashlib.sha256(lua).hexdigest(), extracted['sha256'])
        from static import audit_story_bamboo_10200_completion as archive
        entries, _ = archive.read_index('SFC/Common.sfc')
        key, = [key for key, (_, off) in entries.items() if off+4 == extracted['frame']]
        original, _ = archive.frame('SFC/Common.sfc', key, entries)
        self.assertEqual(original, lua)
        self.assertIn(b'__eventId=18022', lua)
        first = re.search(rb'ClientFuncTable\.xlqb_stage01_EventFunc_72 = function.*?\r?\nend', lua, re.S)[0]
        self.assertIn('林师姐居然在同一个东瀛人对弈……'.encode('utf8'), first)
        self.assertIn(b', 3, 3, "voice_WJqifengduishou_a-01"', first)
        self.assertEqual(xingluo.LINES[xingluo.NOTICE][0], (3, 72, 0))
        interrupt = re.search(rb'ClientFuncTable\.xlqb_stage01_EventFunc_924 = function.*?\r?\nend', lua, re.S)[0]
        self.assertIn(b', 1, 7, "voice_qifengduishou_a-03"', interrupt)
        self.assertEqual(xingluo.LINES[xingluo.INTERRUPT][0], (7, 924, 2440))


class Tianxiang32414RecoveryTests(unittest.TestCase):
    def setUp(self):
        OUT.mkdir(exist_ok=True)
        if MODE == 'candidate':
            spec = importlib.util.spec_from_file_location('xingluo_round8_candidate', OUT/'candidate/story_xingluo.py')
            candidate = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(candidate)
            self.enterContext(patch.object(xingluo, 'XingluoStory', candidate.XingluoStory))
        elif MODE != 'production':
            raise ValueError('TIANXIANG_32414_IMPL must be candidate or production')
        self.flow = support.OpeningTests()
        with patch.object(tempfile, 'tempdir', str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.flow.use_expanded_dungeon_rules()
        self.flow.start(7)
        state = copy.deepcopy(self.flow.store.state)
        path = opening.story_path(32414)
        # 明确种入本父bits0；前章receipt为夹具，未宣称实玩前章。
        state.story_opening.update(quest=32414, bits=0, receipt=[
            f"{'a'*32}.{qid:064x}" for qid in path[:path.index(32414)] if qid in opening.PAID])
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
        self.d.terrain = self.world.terrain = self.terrain
        self.d.clock = self.world.clock = self.flow.session.travel.clock = self.clock

    def visible(self, x, y, layer=0):
        self.terrain.pos = (x, y, 1000, layer)
        self.clock.now = max(self.clock.now, self.world.retry_at)
        self.world.poll_replies()
        if self.world.pending:
            self.terrain.complete()
            self.world.poll_replies()

    def enter(self):
        point = self.world.points['2414']
        self.visible(point['x'], point['y'], point['layer'])
        self.assertIn(point['actor'], self.world.visible)
        packets = self.flow.send(0xcdc, struct.pack('>Q', point['actor']))
        self.assertIn(build_npc_talk_response(point['actor'], [1011904500], npc_type=1), packets)
        packets = self.flow.send(0x151a, struct.pack('>QiI', point['actor'], 1011904502, 0))
        self.assertIn(build_npc_function_response(point['actor'], 1011904502, error=0), packets)
        self.assertIn(0x3fd, map(op, packets))
        self.assertEqual(self.flow.store.state.travel['pending']['target']['map_id'], 13902)
        self.flow.send(0xd47, struct.pack('>III', 13902, 0, 0))
        return self.d.school_event

    def meet_chess(self):
        event = self.d.school_event
        for x, layer in ((149320, 1), (149320+2501, 0)):
            self.visible(x, 64274, layer)
            self.d.poll_replies()
            self.assertEqual(event.step, xingluo.MEET)
        self.visible(149320, 64274)
        self.d.poll_replies()
        self.assertEqual(event.step, xingluo.NOTICE)

    def begin(self):
        event = self.d.school_event
        step = event.step
        packets = []
        for _ in range(100):
            self.visible(149320, 64274)
            packets += self.d.poll_replies()
            self.assertEqual(event.step, step)
            if event.next_line:
                return packets
            self.clock.now += 5
        self.fail(f'原对白/路线未开始：step={step}')

    def drain(self):
        event = self.d.school_event
        packets = []
        while event.lines:
            self.clock.now = max(self.clock.now, event.next_line)
            packets += self.d.poll_replies()
        self.clock.now = max(self.clock.now, event.next_line)
        return packets

    def disk(self):
        store = self.flow.store
        return PurchaseStore(store.path, store.actor, store.policies).state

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

    def unchanged_assets(self):
        for name in ('items', 'equipped', 'wallets', 'actor_experience', 'powers'):
            self.assertEqual(getattr(self.flow.store.state, name), getattr(self.assets, name), name)
        self.assertEqual(self.flow.store.state.story_opening['receipt'], self.assets.story_opening['receipt'])

    def test_notice_and_interrupt_dialogue_failures_retry_without_replaying_cues(self):
        event = self.enter()
        self.meet_chess()
        for step in (xingluo.NOTICE, xingluo.INTERRUPT):
            self.begin()
            self.clock.now = event.next_line-0.001
            self.assertEqual(self.d.poll_replies(), [])
            self.assertEqual(event.step, step)
            self.drain()
            live, before, raw = self.flow.store.state, copy.deepcopy(self.flow.store.state), self.flow.store.path.read_bytes()
            deadline, panel = event.next_line, copy.deepcopy(event.panel)
            with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('棋局对白落盘失败')) as write:
                with self.assertRaises(OSError):
                    self.d.poll_replies()
            write.assert_called_once()
            self.assertIs(self.flow.store.state, live)
            self.assertEqual(self.flow.store.state, before)
            self.assertEqual(self.flow.store.path.read_bytes(), raw)
            self.assertEqual(self.disk(), before)
            self.assertEqual(event.panel, panel)
            retained = event.next_line
            packets = self.d.poll_replies()
            first = xingluo.LINES[step][0]
            actor = self.world.points[str(first[2])]['actor'] if first[2] else 0
            observed = dict(step=step, retry_step=event.step, deadline_before=deadline,
                            deadline_after_failure=retained, first_cue_replayed=event.cue(first[1], actor) in packets)
            print('dialogue_retry', MODE, json.dumps(observed))
            self.assertEqual(event.step, step+1, observed)
            self.assertEqual(retained, deadline)
            self.assertEqual(event.next_line, 0)
            for _, cue, slot in xingluo.LINES[step]:
                actor = self.world.points[str(slot)]['actor'] if slot else 0
                self.assertNotIn(event.cue(cue, actor), packets)
            self.assertEqual(self.disk().story_opening, self.flow.store.state.story_opening)
        self.assertEqual(event.step, xingluo.SCOUTS)
        self.assertEqual(self.d.dungeon_units, {})
        self.assertEqual(self.d.context['phase'], 'active')
        self.assertEqual(self.d.context['dead'], [])
        self.unchanged_assets()
        self.flow.submit(32414, -1)

    def test_cold_relogin_mid_notice_and_after_committed_notice(self):
        event = self.enter()
        self.meet_chess()
        self.assertIn(event.cue(72), self.begin())
        original = copy.deepcopy(self.flow.store.state.story_opening)
        self.cold()
        self.assertEqual(self.flow.store.state.story_opening, original)
        event = self.enter()
        self.assertEqual(event.step, xingluo.NOTICE)
        self.assertIn(event.cue(72), self.begin())
        self.drain()
        self.d.poll_replies()
        self.assertEqual(event.step, xingluo.INTERRUPT)
        committed = copy.deepcopy(self.flow.store.state.story_opening)
        self.cold()
        self.assertEqual(self.flow.store.state.story_opening, committed)
        event = self.enter()
        self.assertEqual(event.step, xingluo.INTERRUPT)
        packets = self.begin()
        self.assertNotIn(event.cue(72), packets)
        self.assertIn(event.cue(924, self.world.points['2440']['actor']), packets)
        self.unchanged_assets()
        self.flow.submit(32414, -1)

    def test_all_legal_old_counters_unchanged_and_real_store_boundary_samples(self):
        row = self.flow.store.state.story_opening
        for bits in range(xingluo.DONE+1):
            original = dict(row, bits=bits)
            saved = copy.deepcopy(original)
            self.assertIs(opening.restore_saved_story(original), original, bits)
            opening.validate(original)
            self.assertEqual(original, saved, bits)
        samples = {0, xingluo.DONE, xingluo.FAREWELL, *xingluo.LINES}
        for start, end in xingluo.WAVES:
            samples.update((start, start+1, end-1, end))
        for bits in sorted(samples):
            state = copy.deepcopy(self.flow.store.state)
            state.story_opening['bits'] = bits
            self.flow.store._commit(state)
            raw = self.flow.store.path.read_bytes()
            self.assertEqual(self.disk().story_opening, state.story_opening, bits)
            self.assertEqual(self.flow.store.path.read_bytes(), raw, bits)
            self.unchanged_assets()
        print('old_state_coverage', json.dumps(dict(pure_restore_validate=xingluo.DONE+1, real_store_samples=len(samples))))


if __name__ == '__main__':
    unittest.main()
