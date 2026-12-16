from copy import deepcopy
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import achievement_protocol as wire
from achievement_catalog import catalog
from achievement_progress import Conditions
from achievement_state import ensure
from native_achievements import Achievements, handle_completion, initial_packets
from native_purchase_store import PurchaseStore, State, commit_family_saves, purchase_save_guard
from role_appearance_store import store_path
from story_opening import PAID, story_path, validate


ACTOR = (1 << 48) | 73
ROLE = dict(actor_id=ACTOR, career=1, level=150, model='00000000')


class QuestAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix='achievement_quest_')
        self.addCleanup(temporary.cleanup)
        self.path = store_path(Path(temporary.name), ACTOR)
        self.store = PurchaseStore(self.path, ACTOR, {}, wall_clock=lambda: 1900000000)

    def checkpoint(self, quest=3628):
        path = story_path(quest)
        progress = dict(quest=quest, since=1900000000, bits=0, receipt=[
            f"{'a' * 32}.{index:064x}" for index, qid in enumerate(path[:path.index(quest)])
            if qid in PAID])
        validate(progress)
        return progress

    def legacy(self, *, quest=3628, count=None):
        state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        state.story_opening = self.checkpoint(quest)
        ensure(state)['login_days'] = 2
        if count is not None:
            state.achievements['counters']['401'] = count
        self.path.write_bytes(self.store._serialize(state))
        self.store = self.cold()
        return self.store.state

    def cold(self):
        return PurchaseStore(self.path, ACTOR, {}, wall_clock=lambda: 1900000000)

    def value(self, state, rid=401):
        return Conditions(state, ROLE).value(catalog()['requirements'][str(rid)])

    @staticmethod
    def request(mid, body):
        return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 1, ACTOR, mid) + body

    def test_old_committed_checkpoint_restores_eligibility_without_writing(self):
        state = self.legacy()
        saved = self.path.read_bytes()
        before = deepcopy(state)
        self.assertEqual(self.value(state), 1)
        self.assertTrue(Conditions(state, ROLE).eligible(catalog()['definitions']['673'], 1900000000))
        self.assertEqual(state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.value(self.cold().state), 1)

    def test_accepted_completed_objective_and_other_school_do_not_count_as_delivery(self):
        state = self.legacy(quest=3625)
        self.assertEqual(state.story_opening['bits'], 0)
        self.assertEqual(self.value(state), 0)
        self.assertFalse(Conditions(state, ROLE).eligible(catalog()['definitions']['673'], 1900000000))
        self.assertEqual(self.value(state, 148), 0)
        state.story_opening = self.checkpoint(3628)
        self.assertEqual(self.value(state), 1)
        self.assertEqual(self.value(state, 148), 0)
        state.story_opening = {}
        self.assertEqual(self.value(state), 0)

    def test_higher_saved_history_is_preserved_and_repeated_commits_do_not_add(self):
        self.legacy(count=7)
        self.store._commit(deepcopy(self.store.state))
        self.assertEqual(self.value(self.store.state), 7)
        saved = self.path.read_bytes()
        self.store._commit(deepcopy(self.store.state))
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.value(self.cold().state), 7)

    def test_old_checkpoint_is_saved_before_removal_and_failed_write_can_retry(self):
        self.legacy()
        proposed = deepcopy(self.store.state)
        proposed.story_opening = {}
        before = deepcopy(self.store.state)
        proposal_before = deepcopy(proposed)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('quest save failed')):
            with self.assertRaisesRegex(OSError, 'quest save failed'):
                self.store._commit(proposed)
        self.assertEqual(self.store.state, before)
        self.assertEqual(proposed, proposal_before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.store._commit(proposed)
        self.assertEqual(self.value(self.store.state), 1)
        self.assertEqual(self.store.state.achievements['counters']['401'], 1)
        self.assertEqual(self.value(self.cold().state), 1)
        saved = self.path.read_bytes()
        self.store._commit(deepcopy(self.store.state))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_family_same_object_migration_synchronizes_peer_after_failed_retry(self):
        self.legacy()
        peer = self.cold()
        saved = self.path.read_bytes()
        before = deepcopy(self.store.state)
        with purchase_save_guard, patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('quest journal failed')):
            with self.assertRaisesRegex(OSError, 'quest journal failed'):
                commit_family_saves(self.path.parent, [(self.store, self.store.state)])
        self.assertEqual(self.store.state, before)
        self.assertEqual(peer.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        with purchase_save_guard:
            commit_family_saves(self.path.parent, [(self.store, self.store.state)])
        for store in (self.store, peer, self.cold()):
            self.assertEqual(store.state.achievements['counters']['401'], 1)
            self.assertEqual(self.value(store.state), 1)
        saved = self.path.read_bytes()
        self.store._commit(deepcopy(self.store.state))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_initial_sync_claim_replay_and_cold_load_use_the_same_completed_tasks(self):
        self.legacy()
        mall = SimpleNamespace(store=self.store, actor=ACTOR, _restore=lambda: None,
                               snapshot_packets=lambda: [], money=lambda: b'')
        coordinator = SimpleNamespace(
            scene_ready=True, cultivation=SimpleNamespace(_condition_state_sent=True),
            active=[None, None, mall], role=ROLE,
            profile=dict(_ratings=dict(gongli=0, zhanli=0), fight=[0] * 169),
            social=SimpleNamespace(achievement_family_context=lambda: (0, (False, False))),
            fitting_lottery=SimpleNamespace(shop=SimpleNamespace(completed_achievements=lambda: {})))
        packets = Achievements(coordinator, lambda *args, **kwargs: None).sync(force=True)
        self.assertIn(wire.build_requirement_value(401, 1), packets)
        ready = {rid for packet in initial_packets(self.store.state, ROLE, now=1900000000)
                 if int.from_bytes(packet[4:8], 'big') == 0x1d79
                 for rid in struct.unpack_from(f'>{struct.unpack_from(">i", packet, 12)[0]}I', packet, 16)}
        self.assertIn(401, ready)
        raw = struct.pack('>IIQQII', 32, wire.COMPLETE_REQ, 1, ACTOR, wire.COMPLETE_REQ, 673)
        packets = handle_completion(mall, ROLE, lambda *args, **kwargs: None, wire.COMPLETE_REQ, raw)
        self.assertEqual(struct.unpack_from('>IiI', packets[0], 12), (673, 0, 1900000000))
        saved = self.path.read_bytes()
        handle_completion(mall, ROLE, lambda *args, **kwargs: None, wire.COMPLETE_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        loaded = self.cold().state
        self.assertEqual(loaded.achievements['completed']['673'], 1900000000)
        self.assertEqual(loaded.achievements['counters']['401'], 1)
        self.assertEqual(loaded.achievements['titles']['6'], 1900000000)

    def test_sailing_commit_acknowledgement_and_legacy_achievement_progress(self):
        import quest_protocol as quest
        from native_force_calendar import ForceCalendar
        from native_force_quick import ForceQuick
        from native_sailing_atlas import completion_packets
        from native_sailing_quests import OFFICIALS, PREPARATION, TALKS

        now = int(self.store.wall_clock())
        draft = deepcopy(self.store.state)
        draft.sailing_quests = dict(quest=OFFICIALS, since=now, bits=0)
        self.store._commit(draft)
        mall = SimpleNamespace(store=self.store, actor=ACTOR, _restore=lambda: None,
                               snapshot_packets=lambda: [], money=lambda: b'')
        points = {}
        world = SimpleNamespace(map_id=10064, talking=0, interaction_point=points.get)
        emit = lambda *args, **kwargs: None
        coordinator = SimpleNamespace(scene_ready=True, npcs=world, travel=SimpleNamespace(location={'map_id': 10064}),
                                      calendar=SimpleNamespace(force=ForceCalendar(mall, ROLE, emit)))
        sailing = ForceQuick(coordinator, mall, ROLE, '7' * 32, emit, clock=lambda: now).sailing

        raw = self.request(quest.COMMIT_REQ, struct.pack('>IBI', OFFICIALS, 0, 0))
        success = quest.build_result(quest.COMMIT_RSP, OFFICIALS, 0)
        failure = quest.build_result(quest.COMMIT_RSP, OFFICIALS, -1)
        self.assertIn(failure, sailing.handle(quest.COMMIT_REQ, raw))
        for index, (_, instance_id, template_id) in TALKS[OFFICIALS].items():
            world.talking = 100 + index
            points[world.talking] = dict(instance_id=instance_id, template_id=template_id)
            talk = self.request(quest.NPC_TALK_REQ, struct.pack('>IQi', OFFICIALS, world.talking, index))
            events = quest.build_events([(1, (OFFICIALS, index, 1, None))])
            self.assertEqual(sailing.handle(quest.NPC_TALK_REQ, talk), [events])
        self.assertEqual(self.value(self.store.state, 14003), 0)
        before = self.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('sailing write failed')):
            self.assertIn(failure, sailing.handle(quest.COMMIT_REQ, raw))
        self.assertEqual(self.path.read_bytes(), before)

        with patch.object(mall, '_restore', side_effect=OSError('sailing refresh failed')):
            replies = sailing.handle(quest.COMMIT_REQ, raw)
        self.assertIn(success, replies)
        self.assertEqual(self.store.state.sailing_quests['quest'], PREPARATION)
        notification, = completion_packets(self.store.state, {14003: now})
        self.assertIn(notification, replies)
        saved = self.path.read_bytes()
        replayed = sailing.handle(quest.COMMIT_REQ, raw)
        self.assertIn(success, replayed)
        self.assertIn(notification, replayed)
        invalid = self.request(quest.COMMIT_REQ, struct.pack('>IBI', OFFICIALS, 0, 1))
        self.assertIn(failure, sailing.handle(quest.COMMIT_REQ, invalid))
        self.assertEqual(self.path.read_bytes(), saved)

        legacy = deepcopy(self.store.state)
        for rid in ('14001', '14002', '14003'):
            del legacy.achievements['counters'][rid]
        self.path.write_bytes(self.store._serialize(legacy))
        legacy_bytes = self.path.read_bytes()
        mall.store = self.cold()
        conditions = Conditions(mall.store.state, ROLE)
        self.assertTrue(conditions.eligible(catalog()['definitions']['14004'], now))
        self.assertEqual(self.value(mall.store.state, 14004), 0)
        self.assertEqual(self.path.read_bytes(), legacy_bytes)
        claim = self.request(wire.BATCH_COMPLETE_REQ, struct.pack('>II', 1, 14004))
        packets = handle_completion(mall, ROLE, emit, wire.BATCH_COMPLETE_REQ, claim)
        self.assertEqual(struct.unpack_from('>IiI', packets[0], 16), (14004, 0, now))
        loaded = self.cold().state
        self.assertEqual(loaded.achievements['completed']['14004'], now)
        self.assertEqual(loaded.achievements['counters']['14003'], 1)
        self.assertEqual(loaded.sailing_achievements[14003], now)

    def test_legacy_quick_story_commit_restores_the_original_school_achievement(self):
        import quest_protocol as quest
        from native_force_quick import ForceQuick
        from native_story_quick import handle
        from native_story_quick_effects import prepare

        now = int(self.store.wall_clock())
        role = dict(ROLE, career=3)
        qid, requirement_id, achievement_id = 28830, 1103, 676
        draft = deepcopy(self.store.state)
        draft.story_quick = dict(groups={'1003': dict(source=10610009, at=now)}, branch=0,
                                 quests={'28829': dict(accepted=now, finished=now, committed=now,
                                                       level=role['level'], career=role['career'],
                                                       receipt='7' * 32 + '.' + 'a' * 64)})
        prepare(None, draft, 28829, 'accept', now)
        prepare(None, draft, 28829, 'complete', now)
        self.store._commit(draft)
        mall = SimpleNamespace(store=self.store, actor=ACTOR, _restore=lambda: None,
                               snapshot_packets=lambda: [], money=lambda: b'')
        emit = lambda *args, **kwargs: None
        quick = ForceQuick(SimpleNamespace(scene_ready=True, experience=None), mall, role, '7' * 32, emit,
                           clock=lambda: now)
        story = SimpleNamespace(quick=quick, quick_buffs=SimpleNamespace(published=None), quick_effects_plots=None)
        accept = self.request(quest.ACCEPT_REQ, struct.pack('>IB', qid, 4))
        self.assertIn(quest.build_result(quest.ACCEPT_RSP, qid, 0), handle(story, quest.ACCEPT_REQ, accept))
        self.assertEqual(self.value(self.store.state, requirement_id), 0)
        commit = self.request(quest.COMMIT_REQ, struct.pack('>IBI', qid, 4, 0))
        self.assertIn(quest.build_result(quest.COMMIT_RSP, qid, 0), handle(story, quest.COMMIT_REQ, commit))
        self.assertEqual(self.value(self.store.state, requirement_id), 1)

        legacy = deepcopy(self.store.state)
        del legacy.achievements['counters'][str(requirement_id)]
        self.path.write_bytes(self.store._serialize(legacy))
        saved = self.path.read_bytes()
        mall.store = self.cold()
        self.assertFalse(mall.store.state.story_opening)
        self.assertTrue(Conditions(mall.store.state, role).eligible(catalog()['definitions'][str(achievement_id)], now))
        self.assertEqual(self.path.read_bytes(), saved)
        claim = self.request(wire.BATCH_COMPLETE_REQ, struct.pack('>II', 1, achievement_id))
        reply = handle_completion(mall, role, emit, wire.BATCH_COMPLETE_REQ, claim)
        self.assertEqual(struct.unpack_from('>IiI', reply[0], 16), (achievement_id, 0, now))
        loaded = self.cold().state
        self.assertEqual(loaded.achievements['counters'][str(requirement_id)], 1)
        self.assertEqual(loaded.achievements['completed'][str(achievement_id)], now)


if __name__ == '__main__':
    unittest.main()
