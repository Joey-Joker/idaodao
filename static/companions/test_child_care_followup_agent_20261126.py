import copy
import struct
import unittest

import child_care
import child_protocol as child
import test_companion_care as care_fixture
from native_items import NormalItem
from native_purchase_store import ItemPolicy
from test_offline_companion_progression import request, result


class ChildCareFollowupTests(unittest.TestCase):
    setUp = care_fixture.CompanionCareTests.setUp
    services = care_fixture.CompanionCareTests.services
    adopt = care_fixture.CompanionCareTests.adopt

    def test_gift_settles_overdue_daily_care_before_trust_change(self):
        store, service, _ = self.services()
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)

        draft = copy.deepcopy(store.state)
        row = draft.children['children'][0]
        row['powers'][child_care.TRUST][0] = 200
        store._commit(draft)
        store.policies[1090113] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = copy.deepcopy(store.state)
        draft.items.append(NormalItem(1090113, 9001, 1, 3, flags=1))
        store._commit(draft)

        self.now = child_care.daily_boundary(self.now) + 86400
        packets = service.handle_request(
            child.RAISE_REQ, request(child.RAISE_REQ, struct.pack('>3i', 1, 2, 3), 2))

        self.assertEqual(result(packets, child.RAISE_RSP), 0)
        row = store.state.children['children'][0]
        self.assertEqual(row['powers'][child_care.TRUST][0], 170)
        self.assertEqual(store.state.children['care_updated'][str(row['rid'])],
                         child_care.daily_boundary(self.now))
        self.assertEqual(sum(item.count for item in store.state.items if item.template_id == 1090113), 0)
        self.assertIn(child.build_power_change(1, child_care.TRUST, 160, 170), packets)


if __name__ == '__main__':
    unittest.main()
