"""两个临时角色经原会话选人、送牌，师父在自己的轮询中收包并开盒。"""
import socket
import struct
import unittest

from gm_core import execute
from mentor_gift import BOX, KEY, LOCK, TOKEN
from native_raid_team import Registry
from native_role_store import save_roles
from static import test_career_session_integration as fixture
from static.test_native_gifts import request as use_item
from static.test_phase49_original_fixed_bindings import result


class MentorSessions(unittest.TestCase):
    def test_selected_target_and_recipient_inventory(self):
        case = fixture.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        original = case.session.roles.roles[0]
        student = dict(original, name='明月', level=61)
        master = dict(original, name='星河', level=70, actor_id=student['actor_id'] + 1)
        save_roles(case.root / 'offline_roles.json', [student, master])
        registry = Registry()
        sessions = []
        events = []
        for role in (student, master):
            server, client = socket.socketpair()
            self.addCleanup(server.close)
            self.addCleanup(client.close)
            session = fixture.create_career_handlers(fixture.CANDIDATE,
                lambda *args, **kw: events.append((args, kw)), team_registry=registry)[0]
            self.addCleanup(session.close)
            session.bind_connection(server)
            case.login(session)
            case.select(session, role)
            scene = struct.pack('>IIQQIIII', 40, 0xd47, 1, role['actor_id'], 0xd47, role['map_id'], 0, 0)
            session.handle_request(0xd47, scene)
            session.poll_replies()
            sessions.append(session)
        sender, teacher = sessions
        source, dest = [s.active[2] for s in sessions]
        execute(source, dict(action='set_mentor', master_name=master['name'], master_id=str(dest.actor)),
                'a'*32, role=student)
        execute(source, dict(action='grant', template_id=TOKEN, count=1, bound=1), 'b'*32, role=student)
        token, = [i for i in source.store.state.items if i.template_id == TOKEN]
        body = struct.pack('>BBHBQHHHi', 3, 2, token.position, 1, dest.actor, 1, 0, 0, 99)
        packet = struct.pack('>IIQQI', 28+len(body), 0x3e80, 307, source.actor, 0x3e80) + body
        self.assertEqual(result(sender.handle_request(0x3e80, packet)), 0, events[-3:])
        self.assertEqual([(i.count, i.flags) for i in source.store.state.items if i.template_id == LOCK], [(1,1)])
        self.assertFalse(any(i.template_id == TOKEN for i in source.store.state.items))
        self.assertEqual(dest.store.state.identity['activities'][KEY]['received'], 1)
        self.assertIn(0x3e82, map(fixture.op, teacher.poll_replies()))
        box, = [i for i in dest.items.bag.items.values() if i.template_id == BOX]
        self.assertEqual((box.count, box.flags), (1,1))
        self.assertEqual(result(sender.handle_request(0x3e80, packet)), 0)
        self.assertEqual(dest.store.state.identity['activities'][KEY]['received'], 1)
        teacher.gifts.randbelow = lambda n: 0
        opening = use_item(308, box.position, dest.actor)
        self.assertEqual(result(teacher.handle_request(0x3e80, opening)), 0, events[-3:])
        self.assertFalse(any(i.template_id == BOX for i in dest.store.state.items))
        self.assertTrue(any(i.template_id == 40103003 for i in dest.store.state.items))
