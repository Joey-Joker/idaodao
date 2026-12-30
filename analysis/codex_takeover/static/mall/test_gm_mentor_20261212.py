"""本机内门师徒登记。只用临时角色和临时 GM 队列，不监听端口。"""
from copy import deepcopy
from io import BytesIO
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import gm_server
from gm_core import LiveGM, execute
from mentor_gift import KEY
from native_role_store import save_roles
from static import test_gm_tool as fixtures
from weekly_calendar_state import week_start


STUDENT = dict(fixtures.ROLE, model=bytes(264).hex(), map_id=1, map_x=0, map_y=0, create_time=1)
FIRST = dict(STUDENT, actor_id=2**53 + 1, name='明月')
SECOND = dict(STUDENT, actor_id=2**64 - 1, name='明月心')


def register(master):
    return dict(action='set_mentor', master_name=master['name'], master_id=str(master['actor_id']))


class MentorGMTests(unittest.TestCase):
    def setUp(self):
        f = self.fixture = fixtures.GMTests()
        f.setUp()
        self.addCleanup(f.tearDown)
        self.enterContext(patch.object(gm_server, 'HERE', f.root))
        self.roles_path = f.root / 'offline_roles.json'
        save_roles(self.roles_path, [STUDENT, FIRST, SECOND])
        self.app = gm_server.GMApp.__new__(gm_server.GMApp)
        self.app.catalog, self.app.bus, self.app.token = f.catalog, f.bus, 'isolated'
        self.app.profiles = {STUDENT['career']: fixtures.PROFILE}
        self.app.mall_for = lambda role: f.make_mall(role['actor_id'])
        self.app.composed_profile_for = lambda role, mall: fixtures.PROFILE
        self.app.worker_error = None

    def post(self, command, request_id='a'*32):
        # 在内存中调用正式入口，保留令牌、命令字段及角色范围校验。
        payload = json.dumps(dict(actor_id=str(fixtures.ACTOR), command=command, request_id=request_id)).encode()
        cls = gm_server.handler_class(self.app)
        handler = cls.__new__(cls)
        handler.server = SimpleNamespace(server_port=19490)
        handler.path, handler.rfile = '/api/command', BytesIO(payload)
        handler.headers = {'Host': '127.0.0.1:19490', 'Content-Length': str(len(payload)),
                           'Content-Type': 'application/json', 'X-GM-Token': self.app.token}
        handler.send = Mock()
        handler.do_POST()
        return handler.send.call_args.args

    def test_offline_name_selection_and_online_reassignment(self):
        f = self.fixture
        actor = str(fixtures.ACTOR)
        original_roles = self.roles_path.read_bytes()
        before = self.app.state(actor)
        self.assertEqual(before['selected']['master_id'], '')
        self.assertEqual(before['roles'][1]['actor_id'], str(FIRST['actor_id']))
        teacher = f.make_mall(FIRST['actor_id']).store
        draft = deepcopy(teacher.state)
        week = week_start(1796668800)
        draft.identity['activities'][KEY] = dict(master=0, week=week, received=3)
        teacher._commit(draft)
        teacher_bytes = teacher.path.read_bytes()
        self.assertEqual(self.post(register(FIRST))[0]['id'], 'a'*32)
        self.app.stopping = Mock()
        self.app.stopping.wait.side_effect = [False, True]
        self.app.offline_worker()
        self.assertIsNone(self.app.worker_error)
        self.assertEqual(f.bus.history()[0]['result']['delivery'], 'offline')
        self.assertEqual(self.app.state(actor)['selected']['master_id'], str(FIRST['actor_id']))
        mall = f.make_mall()
        record = mall.store.state.identity['activities'][KEY]
        self.assertEqual(record, dict(master=FIRST['actor_id'], week=0, received=0))

        # 徒弟也可担任他人的师父，改师不能清掉本人本周的接收次数。
        draft = deepcopy(mall.store.state)
        draft.identity['activities'][KEY].update(week=week, received=2)
        draft.social['personal_friends'] = {f"{FIRST['actor_id']:016x}": 50}
        mall.store._commit(draft)
        saved = mall.store.path.read_bytes()
        bridge = LiveGM(mall, STUDENT, fixtures.PROFILE, lambda *a, **kw: None)
        with gm_server.offline_lock(f.root) as held:
            self.assertTrue(held)
            f.bus.publish(bridge.snapshot())
            self.assertEqual(self.post(register(SECOND), 'b'*32)[0]['id'], 'b'*32)
            self.assertEqual(bridge.poll(), [])
        self.assertEqual(f.bus.history()[0]['result']['delivery'], 'online')
        self.assertEqual(f.bus.read_snapshot(fixtures.ACTOR)['master_id'], str(SECOND['actor_id']))
        cold = f.make_mall()
        self.assertEqual(cold.store.state.identity['activities'][KEY],
                         dict(master=SECOND['actor_id'], week=week, received=2))
        self.assertEqual(cold.store.state.social, draft.social)
        self.assertEqual(cold.store.state.items, draft.items)
        self.assertEqual(teacher.path.read_bytes(), teacher_bytes)
        self.assertEqual(self.roles_path.read_bytes(), original_roles)
        self.assertEqual((f.root / 'gm_backups' / f"{actor}_{'b'*32}.json").read_bytes(), saved)
        # 重放旧指令只能读到原回执，不能把新的师父改回去。
        saved = cold.store.path.read_bytes()
        result, packets = execute(cold, register(FIRST), 'a'*32, role=STUDENT)
        self.assertEqual((result['master_id'], packets), (str(FIRST['actor_id']), []))
        self.assertEqual(cold.store.path.read_bytes(), saved)

    def test_reject_wrong_name_id_self_and_malformed_command(self):
        f = self.fixture
        valid = register(FIRST)
        bad = [register(STUDENT), dict(valid, master_name=SECOND['name']), dict(valid, master_name='明'),
               dict(valid, master_name='不存在'), dict(valid, master_name=''), dict(valid, master_name='师'*11),
               dict(valid, master_name='名\0字'), dict(valid, received=0), dict(action='set_mentor', master_name='明月')]
        bad.extend(dict(valid, master_id=v) for v in (True, FIRST['actor_id'], '0', '-1', '01', str(2**64)))
        before = deepcopy(f.mall.store.state)
        for command in bad:
            with self.subTest(command=command):
                self.assertEqual(self.post(command)[1], 400)
                with self.assertRaises(ValueError):
                    execute(f.mall, command, 'a'*32, role=STUDENT)
        self.assertFalse(f.bus.pending())
        self.assertEqual(f.mall.store.state, before)

    def test_queued_name_reuse_and_old_live_bridge(self):
        f = self.fixture
        with gm_server.offline_lock(f.root) as held:
            self.assertTrue(held)
            f.bus.publish(dict(actor_id=str(fixtures.ACTOR), online=True, gm_version=9))
            self.assertEqual(self.post(register(FIRST))[1], 400)
        self.assertFalse(f.bus.pending())
        self.post(register(FIRST))
        save_roles(self.roles_path, [STUDENT, dict(FIRST, name='已改名'), dict(SECOND, name=FIRST['name'])])
        self.assertEqual(f.bus.process(f.mall, STUDENT, fixtures.PROFILE, False), [])
        self.assertEqual(f.bus.get('a'*32)['state'], 'error')
        self.assertNotIn(KEY, f.mall.store.state.identity['activities'])
        self.assertFalse(f.mall.store.state.gm_history)

    def test_failed_save_and_recovery_before_queue_ack(self):
        f = self.fixture
        f.mall.store._commit(deepcopy(f.mall.store.state))
        before = f.mall.store.path.read_bytes()
        command = register(FIRST)
        rid = f.bus.submit(fixtures.ACTOR, command)
        with patch('native_purchase_store.os.replace', side_effect=OSError('模拟提交中断')):
            with self.assertRaises(OSError):
                execute(f.mall, command, rid, role=STUDENT)
        self.assertEqual(f.mall.store.path.read_bytes(), before)
        self.assertNotIn(KEY, f.mall.store.state.identity['activities'])
        self.assertNotIn(rid, f.mall.store.state.gm_history)
        execute(f.mall, command, rid, role=STUDENT)
        committed = f.mall.store.path.read_bytes()
        cold = f.make_mall()
        self.assertEqual(f.bus.process(cold, STUDENT, fixtures.PROFILE, False), [])
        self.assertEqual(f.bus.get(rid)['state'], 'applied')
        self.assertEqual(cold.store.path.read_bytes(), committed)
        self.assertEqual(cold.store.state.identity['activities'][KEY]['master'], FIRST['actor_id'])
