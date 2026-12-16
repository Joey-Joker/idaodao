"""万象共游逐站退场、续接与完成出口的离线回放。"""
import copy
import struct
import unittest

from build_scene_probe import decode_scene
from native_purchase_store import PurchaseStore
from native_travel_catalog import tables, transfer_location
from npc_protocol import build_npc_function_response, build_npc_talk_response
import quest_protocol as q
from static import test_story_opening as opening
from static.test_career_session_integration import op
from story_wanxiang_main import TASKS
import story_wanxiang_visit as visit


class WanxiangVisitResumeTests(unittest.TestCase):
    def setUp(self):
        self.game = opening.OpeningTests()
        self.game.setUp()
        self.addCleanup(self.game.doCleanups)
        self.world, self.dungeon, self.terrain, self.clock = self.game.late_story_fixture(17959, 6, 1152)
        self.game.late_story_load(10097)
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'].update(quest=17188, bits=0)
        self.game.store._commit(state)
        self.stage = TASKS[17188]

    @property
    def event(self):
        return self.dungeon.school_event

    def poll(self):
        return self.game.late_story_poll(self.world, self.dungeon)

    def stand(self, place, layer_bias=0):
        self.terrain.pos = place['x'], place['y'], place['z'], place['layer'] + layer_bias
        return self.poll()

    def enter(self):
        self.stand(self.stage['guide'])
        actor = self.world.points['23']['actor']
        self.assertIn(build_npc_talk_response(actor, npc_type=1),
                      self.game.send(0xcdc, struct.pack('>Q', actor)))
        packets = self.game.send(0x151a, struct.pack('>QiI', actor, visit.ENTRY_FUNCTION, 0))
        self.assertIn(build_npc_function_response(actor, visit.ENTRY_FUNCTION, error=0), packets)
        self.assertIn(0x3fd, map(op, packets))
        landing = decode_scene(next(p for p in packets if op(p) == 0x3fd))
        opened = self.game.late_story_load(visit.MAP)
        return landing, opened

    def resume(self, step):
        event = self.event
        leaving = self.game.send(0x4e2f, struct.pack('>i', 0))
        self.assertIn(event.cue(652744), leaving)
        self.assertIn(0x3fd, map(op, leaving))
        self.assertEqual(self.game.store.state.story_opening['wanxiang']['bits'], step)
        self.game.late_story_load(10097)
        self.game.submit(17188, -1)
        landing, opened = self.enter()
        self.assertEqual(self.event.step, step)
        self.assertEqual(self.dungeon.context['phase'], 'active')
        self.assertFalse(self.event.next_line)
        target = (transfer_location(tables()[1][521722]) if step == visit.AUDIENCE
                  else self.stage['areas'][visit.STOPS[step]])
        self.assertEqual(tuple(landing[k] for k in ('map_id', 'x', 'y', 'layer')),
                         (visit.MAP, target['x'], target['y'], target['layer']))
        self.assertEqual(landing['z'], target['z'])
        self.assertEqual(self.event.cue(797905) in opened, step == visit.AUDIENCE)
        saved = PurchaseStore(self.game.store.path, self.game.store.actor, self.game.store.policies).state
        self.assertEqual(saved.story_opening, self.game.store.state.story_opening)
        self.assertEqual(saved.story_opening['quest'], 17959)

    def advance(self, step):
        return self.game.late_story_advance(self.world, self.dungeon, self.clock, step, maximum=95)

    def test_exit_and_resume_before_and_during_every_stop(self):
        self.enter()
        for step in range(visit.DONE):
            with self.subTest(checkpoint=visit.STOPS[step], step=step):
                self.resume(step)
                place = self.stage['areas'][visit.STOPS[step]]
                self.stand(place, 1)
                self.assertFalse(self.event.next_line)
                self.assertEqual(self.event.step, step)
                first = self.event.cue(visit.LINES[step][0][1])
                self.assertIn(first, self.stand(place))
                self.assertTrue(self.event.next_line)
                self.poll()
                self.assertEqual(self.event.step, step)
                self.resume(step)
                packets = [*self.stand(place), *self.advance(step + 1)]
                sequence = [self.event.cue(code, self.world.points[str(slot)]['actor'] if slot else 0)
                            for _, code, slot in visit.LINES[step]]
                self.assertEqual([packet for packet in packets if packet in set(sequence)], sequence)
                self.assertEqual(self.event.step, step + 1)
                for bindings in visit.MOVES.get(step, {}).values():
                    for slot, route in bindings.items():
                        expected = self.stage['tracks'][str(route)][-1]
                        point = self.world.points[str(slot)]
                        self.assertEqual((point['x'], point['y'], point['layer']),
                                         (expected[0], expected[1], expected[3]))
                self.assertEqual(self.dungeon.context['phase'],
                                 'complete' if step + 1 == visit.DONE else 'active')
        self.game.submit(17188, -1)
        event = self.event
        self.assertIn(0x3fd, map(op, self.poll()))
        self.assertEqual(event.poll(), [])
        returned = self.game.late_story_load(10097)
        story = self.game.session.calendar.force_quick.story
        notice = q.build_events([(1, (17188, 0, 1, None))])
        self.assertIn(notice, [*returned, *story.poll()])
        self.assertNotIn(notice, story.poll())
        self.assertEqual(self.game.session.travel.location,
                         transfer_location(tables()[1][1153]))
        self.stand(self.stage['guide'])
        actor = self.world.points['23']['actor']
        self.game.send(0xcdc, struct.pack('>Q', actor))
        self.assertIn(build_npc_function_response(actor, visit.ENTRY_FUNCTION, error=-1),
                      self.game.send(0x151a, struct.pack('>QiI', actor, visit.ENTRY_FUNCTION, 0)))
        self.game.submit(17188)
        self.assertEqual(self.game.store.state.story_opening['wanxiang']['quest'], 17189)

    def test_view_changes_preserve_checkpoint_layer_and_return_origin(self):
        self.enter()
        for step in range(visit.TOWER + 1):
            if step in (visit.LODGE_APPROACH, visit.TOWER):
                origin = copy.deepcopy(self.dungeon.context['origin'])
                event = self.event
                packets = self.poll()
                self.assertIn(0x3fd, map(op, packets))
                self.assertEqual(event.step, step)
                self.assertEqual(event.poll(), [])
                self.game.late_story_load(visit.MAP)
                self.assertEqual(self.event.step, step)
                self.assertEqual(self.dungeon.context['origin'], origin)
                place = self.stage['areas'][visit.STOPS[step]]
                self.assertEqual(tuple(self.dungeon.context['location'][k] for k in ('x', 'y', 'z', 'layer')),
                                 (place['x'], place['y'], 0, place['layer']))
            self.stand(self.stage['areas'][visit.STOPS[step]])
            self.advance(step + 1)

    def assert_grounded_view_does_not_reload(self, step):
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang']['bits'] = step
        self.game.store._commit(state)
        self.enter()
        place = self.stage['areas'][visit.STOPS[step]]
        travel = self.game.session.travel
        travel.terrain = self.terrain
        for layer_bias in (1, 0):
            offset = 0 if layer_bias else 1
            self.terrain.pos = (place['x'] + offset, place['y'] + offset,
                                place['z'], place['layer'] + layer_bias)
            travel.poll_replies()
            ticket = travel.height_request
            self.assertIsNotNone(ticket)
            self.terrain.results[ticket] = dict(scene=travel.scene, points=[dict(
                key='travel-ground', x=self.terrain.pos[0], y=self.terrain.pos[1],
                ok=True, physical_z=place['z'])])
            travel.poll_replies()
            self.assertFalse(travel.ground_pending)
            landing = self.dungeon.context['location']
            self.assertEqual((landing['x'], landing['y'], landing['layer']),
                             (self.terrain.pos[0], self.terrain.pos[1], self.terrain.pos[3]))
            event = self.event
            packets = self.poll()
            if layer_bias:
                self.assertIn(0x3fd, map(op, packets))
                self.game.late_story_load(visit.MAP)
                self.assertEqual(self.dungeon.context['location']['layer'], place['layer'])
                self.assertEqual(self.event.step, step)
                self.assertFalse(self.event.next_line)
            else:
                self.assertNotIn(0x3fd, map(op, packets))
                self.assertIn(event.cue(visit.LINES[step][0][1]), packets)
                self.assertEqual(event.step, step)
                self.assertTrue(event.next_line)

    def test_grounded_lodge_approach_does_not_reload(self):
        self.assert_grounded_view_does_not_reload(visit.LODGE_APPROACH)

    def test_grounded_tower_does_not_reload(self):
        self.assert_grounded_view_does_not_reload(visit.TOWER)

    def test_done_reload_and_voluntary_exit_keep_completion(self):
        destinations = []
        target = transfer_location(tables()[1][1153])
        for voluntary in (True, False):
            with self.subTest(voluntary=voluntary):
                state = copy.deepcopy(self.game.store.state)
                state.story_opening['wanxiang'].update(quest=17188, bits=visit.FAREWELL)
                self.game.store._commit(state)
                self.enter()
                self.stand(self.stage['areas'][visit.STOPS[visit.FAREWELL]])
                self.advance(visit.DONE)
                self.dungeon.reset()
                self.game.late_story_load(visit.MAP)
                self.assertEqual(self.event.step, visit.DONE)
                self.assertEqual(self.event.start(), [])
                event = self.event
                leaving = (self.game.send(0x4e2f, struct.pack('>i', 0)) if voluntary
                           else self.poll())
                self.assertIn(event.cue(652744), leaving)
                landing = decode_scene(next(p for p in leaving if op(p) == 0x3fd))
                destinations.append(tuple(landing[k] for k in ('map_id', 'x', 'y', 'z', 'layer', 'direction')))
                self.assertEqual(self.game.store.state.travel['pending']['target'], target)
                self.game.late_story_load(10097)
                self.assertEqual(self.game.session.travel.location, target)
                self.assertEqual(self.game.store.state.story_opening['wanxiang']['bits'], visit.DONE)
                self.game.submit(17188)
                self.assertEqual(self.game.store.state.story_opening['wanxiang']['quest'], 17189)
        self.assertEqual(destinations[0], destinations[1])


class WanxiangVisitReturnLocationTests(unittest.TestCase):
    def test_only_completed_matching_map_and_plane_use_moyaju(self):
        from story_places import return_location

        origin = dict(map_id=10097, x=202371, y=177088, z=20798, layer=0, direction=0.0)
        target = transfer_location(tables()[1][1153])
        for map_id, plane_id, phase in (
                (521722, 521722, 'complete'),
                (521722, 521722, 'active'),
                (521722, 521722, 'loading'),
                (10097, 521722, 'complete'),
                (521722, 521721, 'complete')):
            with self.subTest(map_id=map_id, plane_id=plane_id, phase=phase):
                context = dict(map_id=map_id, plane_id=plane_id, phase=phase, origin=origin)
                before = copy.deepcopy(context)
                self.assertEqual(return_location(context, story_quest=17959),
                                 target if (map_id, plane_id, phase) == (521722, 521722, 'complete') else origin)
                self.assertEqual(context, before)


if __name__ == '__main__':
    unittest.main()
