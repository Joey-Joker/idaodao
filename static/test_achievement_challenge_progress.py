from copy import deepcopy
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from achievement_catalog import catalog, referenced_requirement_ids
from achievement_progress import Conditions
from achievement_state import initial
import native_medal_challenges as challenges
import native_medals
from native_items import NormalItem
from native_purchase_store import ItemPolicy, PurchaseStore


class ChallengeAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.groups, self.rows = challenges.catalogue()
        self.row = self.rows[6021]
        self.now = int(self.groups[self.row.group][1]) + 3600
        policies = {challenges.TICKET: ItemPolicy('normal', 9999),
                    2460216: ItemPolicy('normal', 9999)}
        self.store = PurchaseStore(Path(self.tmp.name) / 'role.json', 73, policies,
                                   initial_items=[NormalItem(challenges.TICKET, 1001, 10, 0)],
                                   wall_clock=lambda: self.now)
        proposed = deepcopy(self.store.state)
        proposed.achievements = initial()
        proposed.achievements['login_days'] = 3
        proposed.achievements['counters'] = {'3': 7, '256': 9, '16102': 2}
        self.store._commit(proposed)
        self.achievements = deepcopy(self.store.state.achievements)
        self.mall = SimpleNamespace(store=self.store, actor=73, _restore=lambda: None,
                                    snapshot_packets=lambda: [], money=lambda: b'')
        self.requirements = [row for row in catalog()['requirements'].values()
                             if row['eAchvReqType'] == 349
                             and row['dwAchvReqId'] in referenced_requirement_ids()]

    def send(self, message, challenge=6021):
        request = struct.pack('>IIIIQIi', 32, message, 0, 0, 73, message, challenge)
        packets = challenges.handle_request(self.mall, message, request)
        reply_mid = challenges.QUICK_RSP if message == challenges.QUICK_REQ else challenges.REWARD_RSP
        reply = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == reply_mid)
        return struct.unpack_from('>ii', reply, 12)[1]

    def assert_achievements_unchanged(self):
        for store in (self.store, PurchaseStore(self.store.path, 73,
                                                 {challenges.TICKET: ItemPolicy('normal', 9999),
                                                  2460216: ItemPolicy('normal', 9999)},
                                                 wall_clock=lambda: self.now)):
            self.assertEqual(store.state.achievements, self.achievements)
            conditions = Conditions(store.state, dict(career=5, level=130))
            for row in self.requirements:
                self.assertEqual(conditions.value(row), 2 if row['dwAchvReqId'] == 16102 else None,
                                 row['dwAchvReqId'])

    def test_type349_and_medal_catalogues_have_no_exact_mapping(self):
        parameters = {row['iAchvReqParam1'] for row in self.requirements}
        self.assertEqual((len(parameters), len(self.rows)), (138, 78))
        self.assertFalse(parameters & self.rows.keys())
        rows = json.loads((native_medals.RESOURCE / 'MedalChallengeTable_93912756.xml.rows.json').read_bytes())['rows']
        old = {int(entry['attributes']['iID']): entry['attributes'] for entry in rows if 'iID' in entry['attributes']}
        for challenge, hours, name in ((36, 108, '于百石'), (37, 111, '金煞·黄陶朱'),
                                       (38, 114, '银煞·白邓通')):
            row = next(row for row in self.requirements if row['iAchvReqParam1'] == challenge)
            self.assertEqual(row['strDesc'], name)
            self.assertEqual(old[challenge]['szChallengeDesc'], f'在线时间达{hours}小时')

    def test_quick_and_claim_keep_achievements_and_grant_once(self):
        self.assertEqual(self.send(challenges.QUICK_REQ), 0)
        self.assertEqual(self.store.state.medal_challenges['6021'], challenges.COMPLETE)
        self.assertEqual(self.store.state.items[0].count, 9)
        self.assertEqual(self.send(challenges.QUICK_REQ), 0)
        self.assertEqual(self.send(challenges.REWARD_REQ), 0)
        self.assertEqual(self.store.state.medal_challenges['6021'], challenges.CLAIMED)
        self.assertEqual(self.store.state.medals[self.row.medal]['experience'], self.row.experience)
        self.assertEqual(self.send(challenges.REWARD_REQ), 0)
        self.assert_achievements_unchanged()

    def test_write_failure_retries_without_losing_or_double_granting(self):
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture write failed')):
            with self.assertRaises(OSError):
                self.send(challenges.QUICK_REQ)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.send(challenges.QUICK_REQ), 0)
        self.assertEqual(self.send(challenges.REWARD_REQ), 0)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.send(challenges.REWARD_REQ), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assert_achievements_unchanged()

    def test_natural_statistic_completion_does_not_count_type349(self):
        proposed = deepcopy(self.store.state)
        challenges.record_statistics(proposed, {self.row.statistic: self.row.target}, self.now)
        self.store._commit(proposed)
        self.assertEqual(self.store.state.medal_challenges['6021'], challenges.COMPLETE)
        self.assertEqual(self.send(challenges.REWARD_REQ), 0)
        self.assert_achievements_unchanged()


if __name__ == '__main__':
    unittest.main()
