import copy
import struct
import unittest

import test_partner_session_delivery as fixture
from test_child_protocol import child as child_fixture
from test_offline_companion_progression import request
import child_care
import child_protocol
from native_purchase_store import PurchaseStore


class ChildIdleCareSessionTests(unittest.TestCase):
    setUp = fixture.PartnerSessionDeliveryTests.setUp
    tearDown = fixture.PartnerSessionDeliveryTests.tearDown
    fresh = fixture.PartnerSessionDeliveryTests.fresh
    login = fixture.PartnerSessionDeliveryTests.login
    select = fixture.PartnerSessionDeliveryTests.select

    def test_idle_queries_settle_before_the_first_world_poll_and_persist(self):
        session = self.session
        role = session.roles.roles[0]
        self.select(session, role)
        store = session.active[2].store
        boundary = child_care.daily_boundary(1795130000)
        now = boundary + 86400 + 1
        store.wall_clock = lambda: now
        self.assertFalse(session.scene_ready)

        for mid in (child_protocol.FULL_REQ, child_protocol.SINGLE_REQ):
            with self.subTest(mid=hex(mid)):
                pupil = child_fixture()
                pupil['fashion']['sets'] = [[0] * 35 for _ in range(30)]
                pupil['lesson'] = dict(start=0, cy=[], wy=[], cy_master=0, wy_master=0)
                pupil['quest']['entries'] = []
                pupil['powers'][child_care.TRUST][0] = 99
                pupil['flavor'] = child_care.new_flavor(now)
                draft = copy.deepcopy(store.state)
                draft.children['children'] = [pupil]
                draft.children['practice'] = 0
                draft.children['care_updated'] = {str(pupil['rid']): boundary}
                draft.children.pop('lesson_progress', None)
                store._commit(draft)
                body = bytes([0]) if mid == child_protocol.FULL_REQ else struct.pack('>i', pupil['index'])
                raw = request(mid, body, mid, actor=role['actor_id'])

                packets = session.handle_request(mid, raw)

                current = store.state.children['children'][0]
                self.assertEqual(current['powers'][child_care.TRUST][0], 94)
                self.assertEqual(store.state.children['care_updated'][str(pupil['rid'])], boundary + 86400)
                self.assertIn(child_protocol.build_power_change(pupil['index'], child_care.TRUST, 99, 94), packets)
                snapshot = session.children.initial() if mid == child_protocol.FULL_REQ else session.children._single(current)
                self.assertIn(snapshot, packets)
                saved = store.path.read_bytes()
                self.assertEqual(session.handle_request(mid, raw), [snapshot])
                self.assertEqual(store.path.read_bytes(), saved)
                cold = PurchaseStore(store.path, role['actor_id'], store.policies, wall_clock=lambda: now)
                self.assertEqual(cold.state.children, store.state.children)
                self.assertNotIn('lesson_progress', cold.state.children)


if __name__ == '__main__':
    unittest.main(verbosity=2)
