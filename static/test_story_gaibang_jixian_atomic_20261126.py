"""集贤楼同事件存盘失败恢复；真实控制器/路线/协议，轻量Store边界桩，无Session。"""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_gaibang_jixian_atomic_20261126'
MODE = os.environ.get('JIXIAN_ATOMIC_TEST_MODE', 'production')
SELECTED = ROOT / 'story_gaibang.py' if MODE == 'production' else WORK / MODE / 'story_gaibang.py'
spec = importlib.util.spec_from_file_location('jixian_atomic_selected', SELECTED)
gaibang = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gaibang)
from story_dialogue import SceneDialogue


class CommitBoundary:
    """只模拟提交的成功/抛错边界；不是PurchaseStore或原子写盘验收。"""
    def __init__(self, step):
        self.state = NS(story_opening=dict(quest=28809, bits=step),
                        travel=dict(pending=None, instance=dict(phase='active', created=100)),
                        powers={0: (100, 100)})
        self.attempts = 0
        self.successes = 0
        self.failures = 0

    def _commit(self, proposed):
        self.attempts += 1
        if self.failures:
            self.failures -= 1
            raise OSError('jixian lightweight commit boundary failure')
        self.state = proposed
        self.successes += 1


class JixianAtomicTests(unittest.TestCase):
    def scene(self, step):
        stage = json.loads((WORK / 'stage_28809_fixture.json').read_text('utf-8'))
        clock = NS(now=100.)
        store = CommitBoundary(step)
        points = {}
        for slot, route in stage['tracks'].items():
            x, y, z, layer, *_ = route[0]
            points[slot] = dict(actor=(2 << 48) | int(slot), x=x, y=y, layer=layer)
        world = NS(points=points, visible={p['actor'] for p in points.values()}, talking=None,
                   heights={k: 0 for k in points},
                   height_details={k: dict(z_factor=2, physical_z=0, wire_z=0) for k in points})
        world.interaction_point = lambda actor: points[next(k for k, p in points.items() if p['actor'] == actor)]
        leaves = []
        instances = NS(designer_instance=None, designer_logic=None,
                       _leave=lambda token: leaves.append(token) or [token])
        dungeon = NS(store=store, c=NS(npcs=world, instances=instances),
                     instance=1, context=store.state.travel['instance'], mall=NS(actor=(1 << 48) | 1),
                     dungeon_units={}, clock=lambda: clock.now, _camp=lambda rows=None: b'camp-fixture')
        event = gaibang.JixianHall.__new__(gaibang.JixianHall)
        SceneDialogue.__init__(event, dungeon, NS(quest=28809, event=12200, done=gaibang.HALL_DONE))
        event.panel = None
        event.tracks = None
        event.enemies = []
        event.incoming = stage['tracks']
        event.departure = stage['departure']
        # 绕过会导入战斗表的__init__；其非战斗定位契约原样恢复。
        if step >= gaibang.DISPUTE:
            for slot in ('1', '2', '3', '4'):
                event.place(slot, event.incoming[slot][-1])
        if step >= gaibang.LISTEN:
            event.place('11', event.incoming['11'][-1])
        return event, store, world, clock, leaves

    def fail_advance(self, event, store, world):
        state = store.state
        before = copy.deepcopy(state)
        world.talking = world.points['1']['actor']
        talking = world.talking
        store.failures = 1
        with self.assertRaisesRegex(OSError, '^jixian lightweight commit boundary failure$'):
            event.poll(lambda: [])
        self.assertIs(store.state, state)
        self.assertEqual(store.state, before)
        self.assertEqual(world.talking, talking)
        self.assertEqual((store.attempts, store.successes), (1, 0))

    def route_retry(self, step, slots, openings):
        event, store, world, clock, _ = self.scene(step)
        first = event.poll(lambda: [])
        for code, slot in openings:
            self.assertIn(event.cue(code, world.points[slot]['actor'] if slot else 0), first)
        tracks, started = event.tracks, event.track_started
        self.assertEqual(set(tracks.routes), set(slots))
        deadline = started + max(t[-1] for t in tracks.times.values())
        clock.now = deadline - 0.000001
        event.poll(lambda: [])
        self.assertEqual((event.step, store.attempts), (step, 0))
        clock.now = deadline + 0.000001
        self.fail_advance(event, store, world)
        # 同一控制器必须保留已走完的路线与起始时刻，不能退回起点重新计时。
        self.assertIs(event.tracks, tracks)
        self.assertEqual(event.track_started, started)
        points = copy.deepcopy(world.points)
        retry = event.poll(lambda: [])
        self.assertEqual(event.step, step + 1)
        self.assertEqual((store.attempts, store.successes), (2, 1))
        self.assertIsNone(event.tracks)
        self.assertIsNone(world.talking)
        self.assertEqual(world.points, points)
        for slot in slots:
            dest = tracks.routes[slot][-1]
            self.assertEqual(tuple(world.points[slot][k] for k in ('x', 'y', 'layer')),
                             (dest[0], dest[1], dest[3]))
        for code, slot in openings:
            self.assertNotIn(event.cue(code, world.points[slot]['actor'] if slot else 0), retry)
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') in (0x597, 7, 0xda3) for p in retry))
        self.assertEqual(store.state.travel['instance']['phase'], 'active')

    def lines_retry(self, step, lines, *, with_slot=None):
        event, store, world, clock, leaves = self.scene(step)
        if with_slot:
            world.talking = world.points[str(with_slot)]['actor']
        emitted = []
        for index, (delay, code, slot) in enumerate(lines):
            if index:
                before = event.next_line
                clock.now = before - 0.000001
                self.assertEqual(event.poll(lambda: []), [])
                self.assertEqual((event.step, store.attempts), (step, 0))
                clock.now = before
            emitted.extend(event.poll(lambda: []))
            self.assertIn(event.cue(code, world.points[str(slot)]['actor'] if slot else 0), emitted)
            self.assertAlmostEqual(event.next_line, clock.now + delay)
        deadline = event.next_line
        if lines[-1][0]:
            clock.now = deadline - 0.000001
            self.assertEqual(event.poll(lambda: []), [])
            self.assertEqual((event.step, store.attempts), (step, 0))
        clock.now = deadline
        self.fail_advance(event, store, world)
        self.assertEqual(event.lines, [])
        # 保留已到时的非零next_line，立即重试advance，不重播/不重新谈话/不再等5秒。
        self.assertEqual(event.next_line, deadline)
        retry = event.poll(lambda: [])
        self.assertEqual(event.step, step + 1)
        self.assertEqual((store.attempts, store.successes), (2, 1))
        self.assertEqual(event.next_line, 0)
        self.assertIsNone(world.talking)
        for _, code, slot in lines:
            self.assertNotIn(event.cue(code, world.points[str(slot)]['actor'] if slot else 0), retry)
        expected_phase = 'complete' if step + 1 == gaibang.HALL_DONE else 'active'
        self.assertEqual(store.state.travel['instance']['phase'], expected_phase)
        if expected_phase == 'complete':
            self.assertEqual(leaves, [])
            self.assertEqual(event.poll(lambda: []), [b'gaibang-jixian:1'])
            self.assertEqual(leaves, [b'gaibang-jixian:1'])
            self.assertEqual((store.attempts, store.successes), (2, 1))

    def test_approach_preserves_finished_tracks_after_commit_failure(self):
        self.route_retry(gaibang.APPROACH, ('1', '2', '3', '4'), ((1982, None),))

    def test_mo_arrival_preserves_finished_tracks_after_commit_failure(self):
        self.route_retry(gaibang.MO_ARRIVES, ('11',), ((2674, None), (2680, None)))

    def test_departure_preserves_finished_tracks_after_commit_failure(self):
        self.route_retry(gaibang.DEPART, ('11', '2'), ((2269, '2'), (2323, None)))

    def test_plea_preserves_due_line_after_commit_failure(self):
        self.lines_retry(gaibang.PLEAD, gaibang.PLEA, with_slot=1)

    def test_quarrel_preserves_due_line_after_commit_failure(self):
        self.lines_retry(gaibang.DISPUTE, gaibang.QUARREL)

    def test_aftermath_preserves_due_line_after_commit_failure(self):
        self.lines_retry(gaibang.AFTERMATH, ((2.411, 2084, 2), (1.502, 2090, 1)))

    def test_arrangement_preserves_due_line_after_commit_failure(self):
        self.lines_retry(gaibang.LISTEN, gaibang.ARRANGEMENT, with_slot=11)

    def test_original_five_seconds_and_final_phase_retry(self):
        self.lines_retry(gaibang.COUNTDOWN, ((5, 2293, 0),))

    def test_actual_route_retry_does_not_restart_clock_or_rewind(self):
        event, store, world, clock, _ = self.scene(gaibang.APPROACH)
        event.poll(lambda: [])
        started = event.track_started
        clock.now += max(t[-1] for t in event.tracks.times.values()) + 0.000001
        self.fail_advance(event, store, world)
        arrived = copy.deepcopy(world.points)
        retry = event.poll(lambda: [])
        self.assertEqual(event.step, gaibang.DISPUTE)
        self.assertEqual(event.track_started, started)
        self.assertEqual(world.points, arrived)
        self.assertNotIn(event.cue(1982), retry)
        self.assertEqual((store.attempts, store.successes), (2, 1))

    def test_actual_countdown_retry_does_not_wait_another_five_seconds(self):
        event, store, world, clock, _ = self.scene(gaibang.COUNTDOWN)
        self.assertIn(event.cue(2293), event.poll(lambda: []))
        clock.now = event.next_line
        self.fail_advance(event, store, world)
        retry = event.poll(lambda: [])
        self.assertEqual(event.step, gaibang.HALL_DONE)
        self.assertEqual(store.state.travel['instance']['phase'], 'complete')
        self.assertNotIn(event.cue(2293), retry)
        self.assertEqual((store.attempts, store.successes), (2, 1))

    def test_selected_controller_and_no_heavy_runtime_import(self):
        import sys
        self.assertEqual(Path(gaibang.JixianHall.poll.__code__.co_filename).resolve(), SELECTED.resolve())
        self.assertNotIn('offline_session', sys.modules)
        self.assertNotIn('native_dungeon_runtime', sys.modules)
        self.assertNotIn('story_dungeon', sys.modules)
        self.assertNotIn('static.test_story_opening', sys.modules)

    def test_recipe_is_minimal_rebasable_and_preserves_sibling_classes_and_newlines(self):
        spec = importlib.util.spec_from_file_location('jixian_atomic_recipe', WORK / 'apply_recipe.py')
        recipe = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(recipe)
        baseline = (WORK / 'baseline/story_gaibang.py').read_bytes()
        candidate = (WORK / 'candidate/story_gaibang.py').read_bytes()
        self.assertEqual(recipe.candidate_bytes(baseline), candidate)
        start = baseline.index(b'class JixianHall(SceneDialogue):')
        end = baseline.index(b'\nGREEN_ENTRANCE', start)
        self.assertEqual(baseline[:start], candidate[:start])
        self.assertEqual(baseline[end:], candidate[end:])
        self.assertEqual((len(baseline), baseline.count(b'\n'), baseline.count(b'\r\n')),
                         (len(candidate), candidate.count(b'\n'), candidate.count(b'\r\n')))
        prefix, suffix = b'# unrelated parent prefix\n', b'\n# unrelated parent suffix\n'
        self.assertEqual(recipe.candidate_bytes(prefix + baseline + suffix), prefix + candidate + suffix)
        self.assertEqual(recipe.candidate_bytes(baseline.replace(b'\n', b'\r\n')),
                         candidate.replace(b'\n', b'\r\n'))
        with self.assertRaisesRegex(ValueError, 'unique old anchor mismatch'):
            recipe.candidate_bytes(candidate)

    def test_original_source_mapping_paths_and_explicit_timing(self):
        source = json.loads((WORK / 'source_record.json').read_text('utf-8'))
        self.assertEqual(source['table']['event']['attributes']['EventIDName'], 'gb_jixianlou')
        self.assertEqual(source['table']['plane']['attributes']['dwMapId'], '11900')
        self.assertEqual(source['client_callbacks']['callbacks']['2293']['statements'], ['qs.DgnEventCountdown(5)'])
        self.assertEqual(source['verified_explicit_client_timing']['self_talk_seconds'],
                         {'1950': 3, '1964': 8, '1970': 6})
        for name, item in source['scene'].items():
            self.assertEqual(hashlib.sha256((WORK / 'original' / (name + '.xml')).read_bytes()).hexdigest(), item['sha256'])
        self.assertEqual(hashlib.sha256((WORK / 'original/Common_8532210.lua').read_bytes()).hexdigest(),
                         source['client_callbacks']['sha256'])
        self.assertEqual(hashlib.sha256((WORK / 'original/quest_28809.xml').read_bytes()).hexdigest(),
                         source['table']['quest']['sha256'])
        stage = json.loads((WORK / 'stage_28809_fixture.json').read_text('utf-8'))
        for group, routes in source['routes'].items():
            for slot, route in routes.items():
                self.assertEqual(stage[group][slot], route['adapter_points'])
        for name in ('PLEA', 'QUARREL', 'ARRANGEMENT'):
            self.assertEqual([list(line) for line in getattr(gaibang, name)], source['preserved_timing_constants'][name])


if __name__ == '__main__':
    unittest.main(verbosity=2)
