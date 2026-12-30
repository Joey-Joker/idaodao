"""丐帮折叠父任务的原子顺序及旧档继续；不冒充恢复子任务协议。"""
import copy
from math import prod
import struct
import unittest

import quest_protocol as quest
import story_opening as main
from native_purchase_store import PurchaseStore
from static import test_story_opening as opening
from static.probe_story_classic_four_objectives import build_audit
from static.test_career_session_integration import op


class GaibangObjectiveOrderTests(unittest.TestCase):
    def test_all_original_child_boundaries_require_previous_requests(self):
        audit = build_audit()
        parents = [r for r in audit["parents"] if r["career"] == 3 and r["differences"]]
        self.assertEqual(len(parents), 0)
        self.assertEqual(sum(len(r["source_children"]) for r in parents), 0)
        for row in parents:
            qid = row["quest"]
            targets = main.SCHOOL_TARGETS[qid]
            positions = {t["index"]: i for i, t in enumerate(targets)}
            earlier = []
            for child in row["source_child_requests"]:
                for index in child["request_indices"]:
                    target = targets[positions[index]]
                    complete = prod(main.SCHOOL_RADICES[qid]) - 1
                    self.assertTrue(main.objective_ready(qid, complete, target))
                    for missing in earlier:
                        bits = complete - prod(main.SCHOOL_RADICES[qid][:positions[missing]])
                        with self.subTest(quest=qid, child=child["quest"], request=index, missing=missing):
                            self.assertFalse(main.objective_ready(qid, bits, target))
                earlier.extend(child["request_indices"])

    def test_later_public_kills_do_not_spawn_or_credit_before_original_area(self):
        for area, kills in ((28895, 28896), (28897, 28898)):
            map_id = main.SCHOOL_MAPS[area]
            target = main.SCHOOL_TARGETS[kills][0]
            point = next(k for k, v in main.STORY_MOBS[map_id].items() if v[0] == target["target"])
            for bits in (0, 1):
                row = dict(quest=area, bits=bits)
                with self.subTest(quest=area, bits=bits):
                    self.assertEqual(main.active_story_groups(row, map_id), set())
                    main.credit_school_kill(row, map_id, point, target["target"])
                    self.assertEqual(row["bits"], bits)
            row = dict(quest=kills, bits=0)
            self.assertIn(point, main.active_story_groups(row, map_id))
            main.credit_school_kill(row, map_id, point, target["target"])
            self.assertEqual(main.school_counts(kills, row["bits"])[0], 1)


class GaibangObjectiveSessionTests(unittest.TestCase):
    def start_checkpoint(self, qid, bits):
        flow = opening.OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        self.addCleanup(lambda: flow.session.close())
        flow.start(3)
        state = copy.deepcopy(flow.store.state)
        path = main.SCHOOL_PATHS[3]
        state.story_opening.update(quest=qid, bits=bits, receipt=[f"{'a' * 32}.{q:064x}"
            for q in path[:path.index(qid)] if q in main.PAID])
        state.story_opening = main.restore_saved_story(state.story_opening)
        flow.store._commit(state)
        school = main.SCHOOLS[3]
        flow.session.travel.story_transfer(school["transfer"], school["destination"])
        flow.send(0xd47, struct.pack(">III", school["destination"]["map_id"], 0, 0))
        return flow

    def test_28811_rejects_later_talk_before_area_and_first_speaker(self):
        flow = self.start_checkpoint(28871, 0)
        before = copy.deepcopy(flow.store.state)

        def talk(qid, index, npc, layer=None):
            world = flow.session.npcs
            point = world.points[str(npc)]
            world.position = point["x"], point["y"], 3252, point["layer"] if layer is None else layer
            world.height_details[str(npc)] = dict(wire_z=3252, physical_z=6504, z_factor=2)
            world.visible.add(point["actor"])
            flow.send(0xcdc, struct.pack(">Q", point["actor"]))
            return flow.send(quest.NPC_TALK_REQ, struct.pack(">IQi", qid, point["actor"], index))

        def unchanged(action):
            live = flow.store.state
            saved = flow.store.path.read_bytes()
            state = copy.deepcopy(live)
            packets = action()
            self.assertNotIn(quest.EVENT_NOTIFY, map(op, packets))
            for qid in (28871, 28872, 28873, 28811):
                self.assertNotIn(quest.build_result(quest.COMMIT_RSP, qid, 0), packets)
            self.assertIs(flow.store.state, live)
            self.assertEqual(flow.store.state, state)
            self.assertEqual(flow.store.path.read_bytes(), saved)

        for qid in (28871, 28872, 28873, 28811):
            unchanged(lambda qid=qid: flow.submit(qid, -1))
        for qid, index, npc in ((28872, 1, 11), (28873, 2, 13)):
            unchanged(lambda qid=qid, index=index, npc=npc: talk(qid, index, npc))
        with flow.area_sample(202761, 157946, 6504, 1):
            unchanged(flow.session.calendar.story.poll)
        with flow.area_sample(202761, 157946, 6504, 0):
            self.assertIn(quest.EVENT_NOTIFY, map(op, flow.session.calendar.story.poll()))
            unchanged(flow.session.calendar.story.poll)
        self.assertEqual((flow.store.state.story_opening["quest"], flow.store.state.story_opening["bits"]), (28871, 1))
        unchanged(lambda: talk(28872, 1, 11))
        unchanged(lambda: talk(28873, 2, 13))
        unchanged(lambda: flow.submit(28872, -1))
        unchanged(lambda: flow.submit(28873, -1))
        unchanged(lambda: flow.submit(28811, -1))
        flow.submit(28871)
        self.assertEqual((flow.store.state.story_opening["quest"], flow.store.state.story_opening["bits"]), (28872, 0))
        unchanged(lambda: flow.submit(28871, -1))
        unchanged(lambda: flow.submit(28872, -1))
        unchanged(lambda: flow.submit(28811, -1))
        unchanged(lambda: talk(28872, 0, 11))
        unchanged(lambda: talk(28872, 1, 11, layer=0))
        unchanged(lambda: talk(28873, 2, 13))
        self.assertIn(quest.EVENT_NOTIFY, map(op, talk(28872, 1, 11)))
        self.assertEqual((flow.store.state.story_opening["quest"], flow.store.state.story_opening["bits"]), (28872, 1))
        unchanged(lambda: talk(28872, 1, 11))
        unchanged(lambda: talk(28873, 2, 13))
        unchanged(lambda: flow.submit(28873, -1))
        unchanged(lambda: flow.submit(28811, -1))
        flow.submit(28872)
        self.assertEqual((flow.store.state.story_opening["quest"], flow.store.state.story_opening["bits"]), (28873, 0))
        unchanged(lambda: flow.submit(28872, -1))
        unchanged(lambda: flow.submit(28873, -1))
        unchanged(lambda: flow.submit(28811, -1))
        unchanged(lambda: talk(28873, 1, 13))
        self.assertIn(quest.EVENT_NOTIFY, map(op, talk(28873, 2, 13)))
        self.assertEqual((flow.store.state.story_opening["quest"], flow.store.state.story_opening["bits"]), (28873, 1))
        unchanged(lambda: talk(28873, 2, 13))
        unchanged(lambda: flow.submit(28811, -1))
        flow.submit(28873)
        completed = copy.deepcopy(flow.store.state)
        self.assertEqual((completed.story_opening["quest"], completed.story_opening["bits"]), (28811, 0))
        self.assertIs(completed.story_opening["gaibang_28811_reported"], True)
        held, done = main.rows(completed.story_opening, flow.store.actor, completed.story_opening["since"])
        self.assertEqual(next(row for row in held if row.quest_id == 28811).counters, (1, 1, 1, 0, 0, 0, 0, 0))
        self.assertTrue({28871, 28872, 28873} <= done)
        for qid in (28871, 28872, 28873):
            unchanged(lambda qid=qid: flow.submit(qid, -1))
        loaded = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual(loaded, completed)
        for field in ("wallets", "actor_experience", "items", "equipped"):
            self.assertEqual(getattr(loaded, field), getattr(before, field))
        self.assertEqual(loaded.story_opening["receipt"], before.story_opening["receipt"])

    def test_legacy_partial_kills_reload_and_survive_original_area_unlock(self):
        flow = self.start_checkpoint(28826, 34)
        before = copy.deepcopy(flow.store.state)
        self.assertEqual((before.story_opening["quest"], before.story_opening["bits"], before.story_opening["gaibang_28826_carry"]), (28895, 0, 17))
        loaded = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual(loaded, before)
        self.assertEqual(main.active_story_groups(loaded.story_opening, 10003), set())
        with flow.area_sample(87720, 69658):
            self.assertIn(quest.EVENT_NOTIFY, map(op, flow.session.calendar.story.poll()))
        area_done = copy.deepcopy(flow.store.state)
        self.assertEqual(main.school_counts(28895, area_done.story_opening["bits"]), [1])
        self.assertEqual(area_done.story_opening["gaibang_28826_carry"], 17)
        self.assertEqual(main.active_story_groups(area_done.story_opening, 10003), set())
        flow.submit(28895)
        completed = copy.deepcopy(flow.store.state)
        self.assertEqual(completed.story_opening["quest"], 28896)
        self.assertEqual(main.school_counts(28896, completed.story_opening["bits"]), [1, 1])
        self.assertNotIn("gaibang_28826_carry", completed.story_opening)
        self.assertTrue(main.active_story_groups(completed.story_opening, 10003))
        self.assertEqual(completed.wallets, before.wallets)
        self.assertEqual(completed.actor_experience, before.actor_experience)
        self.assertEqual(completed.story_opening["receipt"], before.story_opening["receipt"])
        self.assertEqual(PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state, completed)


if __name__ == "__main__":
    unittest.main()
