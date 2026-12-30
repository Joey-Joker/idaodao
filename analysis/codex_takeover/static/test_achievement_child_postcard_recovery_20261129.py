"""明信片旧档经真实冷登录恢复；仅使用临时角色档与合成登录包。"""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static')]


class ChildPostcardRecoveryTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix='achievement_postcard_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.audit_active = True
        self.blocked = []

        def audit(event, args):
            if not self.audit_active:
                return
            if ((event == 'import' and args[0] == 'current_listen_static')
                    or event in ('subprocess.Popen', 'os.system', 'os.startfile')):
                self.blocked.append(event)
                raise PermissionError('明信片回归禁止原生 oracle 或进程启动')

        def finish_audit():
            self.audit_active = False
            self.assertEqual(self.blocked, [])
            self.assertNotIn('current_listen_static', sys.modules)

        self.addCleanup(finish_audit)
        sys.addaudithook(audit)
        self.assertNotIn('current_listen_static', sys.modules)
        import native_gameplay
        from build_create_role_probe import cs
        from build_scene_probe import decode_scene
        from native_role_protocol import build_enter_response
        from native_role_store import save_roles
        from skill_protocol import build_learn_all, response

        self.enterContext(patch.object(native_gameplay, 'HERE', self.root))
        self.now = 1795838400
        self.uid, self.actor, self.flow = 12345, 0x10000034fa080, 0
        self.role = dict(actor_id=self.actor, name='明信片回归', model=bytes(264).hex(),
                         career=5, level=150, map_id=10001, map_x=269200, map_y=362800,
                         create_time=self.now, newbie_flag=0)
        save_roles(self.root / 'offline_roles.json', [self.role])
        snapshot = Path('static/feature_resources/runtime_20261029_103807/skills.json')
        (self.root / snapshot).parent.mkdir(parents=True)
        shutil.copyfile(CORE / snapshot, self.root / snapshot)
        name = self.role['name'].encode()
        scene = response(0x3fd, struct.pack('>IiIQ', self.uid, 0, self.uid, self.actor)
            + cs(name) + bytes.fromhex(self.role['model'])
            + struct.pack('>i6i15i', self.role['career'], *([0] * 21))
            + struct.pack('>iQi', self.role['level'], 0, self.role['map_id'])
            + struct.pack('>3i', 0, 0, 0)
            + struct.pack('>iiif', self.role['map_x'], self.role['map_y'], 0, 0.)
            + struct.pack('>iiQiB', self.now, 0, 0, 0, 0) + cs(b'')
            + struct.pack('>13Q', *([0] * 13)) + struct.pack('>i', self.now)
            + struct.pack('>ii', 0, 0) + cs(name) + struct.pack('>i', 0)
            + struct.pack('>iiQB', 0, 0, 0, 0)
            + struct.pack('>169i', *([0] * 169)) + struct.pack('>ii', 0, self.now))
        self.assertEqual(decode_scene(scene)['actor'], self.actor)
        records = [(0x320, 1, self.request(0x320, struct.pack('>IQ', self.uid, self.actor)
                                             + cs(b'') + bytes(8))),
                   (0x32b, 0, build_enter_response(self.uid, self.actor, bytes(8))),
                   (0x3fd, 0, scene), (0x187, 0, build_learn_all(self.actor, []))]
        self.candidate = self.root / 'postcard-replay.fixture'
        self.candidate.write_bytes(b''.join(struct.pack('<hiB', mid, len(raw), direction) + raw
                                             for mid, direction, raw in records))
        self.login()

    def request(self, mid, body):
        self.flow += 1
        return struct.pack('>IIQQI', 28 + len(body), mid, self.flow, self.actor, mid) + body

    def send(self, mid, body):
        return self.session.handle_request(mid, self.request(mid, body))

    def login(self):
        from build_create_role_probe import cs
        from career_session import create_career_handlers
        self.session = create_career_handlers(self.candidate, lambda *args, **kwargs: None)[0]
        self.addCleanup(self.session.close)
        self.send(0x2e4, struct.pack('>II', self.uid, 0))
        packets = self.send(0x320, struct.pack('>IQ', self.uid, self.actor) + cs(b'') + bytes(8))
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x3fd for p in packets))
        self.store = self.session.active[2].store
        self.assertTrue(self.store.path.is_relative_to(self.root))
        self.store.wall_clock = lambda: self.now
        self.send(0xd47, struct.pack('>III', self.session.travel.location['map_id'], 0, 0))
        self.assertTrue(self.session.scene_ready)

    def cold_login(self):
        previous = self.store
        self.session.close()
        self.login()
        self.assertIsNot(self.store, previous)
        self.assertIsNot(self.store.state, previous.state)

    def old_postcards(self, entries, *, counter=None, pupils=()):
        from achievement_progress import completed
        from achievement_state import initial
        from native_child_catalog import index
        from native_purchase_store import PurchaseStore
        self.session.close()
        for card in entries:
            self.assertIn(card['id'], index('postcards'))
        document = json.loads(self.store.path.read_bytes())
        document['children']['cards']['entries'] = deepcopy(entries)
        document['children']['children'] = deepcopy(list(pupils))
        document['achievements'] = initial()
        if counter is not None:
            document['achievements']['counters']['2655'] = counter
        self.store.path.write_text(json.dumps(document), encoding='utf-8')
        saved = self.store.path.read_bytes()
        persisted = PurchaseStore(self.store.path, self.actor, self.store.policies)
        self.assertEqual(persisted.state.children['cards']['entries'], entries)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertNotIn(7309, completed(persisted.state))
        if counter is None:
            self.assertNotIn('2655', persisted.state.achievements['counters'])
        else:
            self.assertEqual(persisted.state.achievements['counters']['2655'], counter)
        self.login()
        self.assertIsNot(self.store, persisted)
        self.assertEqual(self.store.state.children['cards']['entries'], entries)
        self.assertEqual(self.store.state.achievements['counters'].get('2655'), counter)

    def value(self):
        from achievement_catalog import catalog
        from achievement_progress import Conditions
        return Conditions(self.store.state, self.role).value(catalog()['requirements']['2655'])

    def snapshot(self):
        return deepcopy(self.store.state), self.store.path.read_bytes()

    def result(self, packets, mid=0x1d6e, offset=16):
        packet, = [p for p in packets if int.from_bytes(p[4:8], 'big') == mid]
        return struct.unpack_from('>i', packet, offset)[0]

    def claim(self):
        return self.send(0x1d6d, struct.pack('>I', 7309))

    def assert_claim_persisted(self, expected):
        from achievement_progress import completed
        from native_purchase_store import PurchaseStore
        self.assertEqual(self.result(self.claim()), 0)
        cold = PurchaseStore(self.store.path, self.actor, self.store.policies)
        self.assertIn(7309, completed(cold.state))
        self.assertEqual(cold.state, self.store.state)
        self.assertEqual(self.value(), expected)

    def test_old_child_postcard_without_sources_restores_on_cold_login(self):
        self.old_postcards([dict(id=103101, sources=[])])
        with self.subTest(check='condition_2655'):
            self.assertEqual(self.value(), 1)
        with self.subTest(check='claim_7309'):
            self.assert_claim_persisted(1)

    def test_old_child_postcard_multiple_sources_count_once_on_cold_login(self):
        self.old_postcards([dict(id=103101, sources=[[1, self.now], [2, self.now + 1]])])
        with self.subTest(check='condition_2655'):
            self.assertEqual(self.value(), 1)
        with self.subTest(check='claim_7309'):
            self.assert_claim_persisted(1)

    def test_old_child_postcard_higher_counter_survives_cold_login_and_claim(self):
        self.old_postcards([dict(id=103101, sources=[])], counter=7)
        with self.subTest(check='condition_2655'):
            self.assertEqual(self.value(), 7)
        with self.subTest(check='claim_7309'):
            self.assert_claim_persisted(7)
            self.assertEqual(self.store.state.achievements['counters']['2655'], 7)

    def test_old_child_postcard_distinct_ids_and_queries_are_readonly(self):
        from achievement_catalog import catalog
        from achievement_progress import Conditions
        from native_child_catalog import index
        second = next(card for card in index('postcards') if card != 103101)
        self.old_postcards([dict(id=103101, sources=[[1, self.now]]),
                           dict(id=103101, sources=[[2, self.now + 1]]),
                           dict(id=second, sources=[])], counter=1)
        before = self.snapshot()
        for _ in range(2):
            self.assertEqual(self.value(), 2)
            self.assertTrue(Conditions(self.store.state, self.role).eligible(
                catalog()['definitions']['7309'], self.now))
            self.assertTrue(self.send(0x1d6f, struct.pack('>Q', self.actor)))
            self.assertTrue(self.send(0x1d72, b'\0'))
            self.assertTrue(self.session.cultivation._condition_state_sent)
            self.session.achievements.sync(force=True)
            self.assertEqual(self.session.achievements.values[2655], 2)
            self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.store.state.achievements['counters']['2655'], 1)

    def test_old_child_postcard_claim_failure_retry_and_replays_are_idempotent(self):
        from achievement_progress import completed
        self.old_postcards([dict(id=103101, sources=[])])
        raw = self.request(0x1d6d, struct.pack('>I', 7309))
        before = self.snapshot()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('postcard claim write')) as write:
            self.assertNotEqual(self.result(self.session.handle_request(0x1d6d, raw)), 0)
        write.assert_called_once()
        self.assertEqual(self.snapshot(), before)
        self.assertNotIn(7309, completed(self.store.state))
        self.assertEqual(self.result(self.session.handle_request(0x1d6d, raw)), 0)
        self.assertIn(7309, completed(self.store.state))
        self.assertNotIn('2655', self.store.state.achievements['counters'])
        claimed = self.snapshot()
        self.assertEqual(self.result(self.session.handle_request(0x1d6d, raw)), 0)
        self.assertEqual(self.result(self.claim()), 0)
        self.assertEqual(self.snapshot(), claimed)
        self.cold_login()
        self.assertEqual(completed(self.store.state)[7309], completed(claimed[0])[7309])
        after_login = self.snapshot()
        self.assertEqual(self.result(self.session.handle_request(0x1d6d, raw)), 0)
        self.assertEqual(self.result(self.claim()), 0)
        self.assertEqual(self.snapshot(), after_login)
        self.assertEqual(self.value(), 1)

    def test_old_child_postcard_source_cleanup_failure_retry_and_replay_keep_card(self):
        import child_adoption
        import child_protocol as child
        pupil = child_adoption.new_child(dict(name='旧卡来源', nickname='师兄', trend=3, powers=[6, 9]),
            slot=1, rid=123, now=self.now, career=self.role['career'])
        self.old_postcards([dict(id=103101, sources=[[1, self.now]])], pupils=[pupil])
        raw = self.request(child.ABANDON_REQ, struct.pack('>i', 1))
        before = self.snapshot()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('postcard source cleanup')) as write:
            replies = self.session.handle_request(child.ABANDON_REQ, raw)
        write.assert_called_once()
        self.assertNotEqual(self.result(replies, child.ABANDON_RSP, 12), 0)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.result(self.session.handle_request(child.ABANDON_REQ, raw),
                                     child.ABANDON_RSP, 12), 0)
        self.assertEqual(self.store.state.children['children'], [])
        self.assertEqual(self.store.state.children['cards']['entries'], [dict(id=103101, sources=[])])
        self.assertNotIn('2655', self.store.state.achievements['counters'])
        cleaned = self.snapshot()
        self.assertEqual(self.result(self.session.handle_request(child.ABANDON_REQ, raw),
                                     child.ABANDON_RSP, 12), 0)
        self.assertEqual(self.snapshot(), cleaned)
        self.cold_login()
        self.assertEqual(self.value(), 1)
        self.assert_claim_persisted(1)

    def test_postcard_tour_commit_failure_retry_and_two_sources_count_once(self):
        import child_adoption
        import child_adventures
        import child_protocol as child
        draft = deepcopy(self.store.state)
        for slot in (1, 2):
            pupil = child_adoption.new_child(dict(name='游历来源' + str(slot), nickname='师兄',
                trend=3, powers=[6, 9]), slot=slot, rid=122 + slot, now=self.now, career=self.role['career'])
            pupil['powers'][0][0] = 51
            draft.children['children'].append(pupil)
        self.store._commit(draft)
        self.session.active[2]._restore()
        rule = next(row for row in child_adventures.groups() if row.get('m_iTreeId') == '1031')
        for slot in (1, 2):
            with patch('child_adventures.groups', return_value=[rule]):
                self.send(child.TREE_GROUP_REQ, struct.pack('>2i', slot, 1))
            for node in range(1, 5):
                raw = self.request(child.TREE_SELECT_REQ, struct.pack('>4i', slot, 1031, node, node + 1))
                if node == 4:
                    before = self.snapshot()
                    with patch('native_inventory_store.atomic_replace', side_effect=OSError('postcard tour write')) as write:
                        replies = self.session.handle_request(child.TREE_SELECT_REQ, raw)
                    write.assert_called_once()
                    self.assertNotEqual(self.result(replies, child.TREE_SELECT_RSP, 28), 0)
                    self.assertEqual(self.snapshot(), before)
                replies = self.session.handle_request(child.TREE_SELECT_REQ, raw)
                self.assertEqual(self.result(replies, child.TREE_SELECT_RSP, 28), 0)
            saved = self.snapshot()
            self.assertEqual(self.result(self.session.handle_request(child.TREE_SELECT_REQ, raw),
                                         child.TREE_SELECT_RSP, 28), 0)
            self.assertEqual(self.snapshot(), saved)
            self.assertEqual(self.store.state.achievements['counters']['2655'], 1)
            cards = self.store.state.children['cards']['entries']
            self.assertEqual([card['id'] for card in cards], [103101])
            self.assertEqual([source[0] for source in cards[0]['sources']], list(range(1, slot + 1)))
        self.cold_login()
        self.assertEqual(self.value(), 1)
        self.assert_claim_persisted(1)


if __name__ == '__main__':
    unittest.main()
