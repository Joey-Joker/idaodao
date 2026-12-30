"""皎皎明月和 1197 系列绘板礼包的临时档成就交易回归。"""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from achievement_catalog import catalog as achievement_catalog
from achievement_progress import Conditions, levels, totals
from achievement_protocol import COMPLETE_REQ, build_achievement_complete, build_charm_sync
from native_achievements import REJECTED, handle_completion
from native_gifts import Gifts
from native_hair_palette import apply_gift_rules, item_palettes
from native_items import build_update, response
from native_purchase_store import ItemPolicy, Offer, PurchaseStore
from wardrobe_achievements import role_charm

ACTOR = 0x10000034FA033
PALETTE_ITEMS = {3000778: 1195, 3000783: 1197, 3000790: 1199, 3000791: 1200, 3000797: 1201}


def packet(mid, body, tick):
    return struct.pack('>IIIIQI', len(body) + 28, mid, 0, tick, ACTOR, mid) + body


class HairPaletteAchievementTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = {'items': {}, 'unsupported': {}}
        apply_gift_rules(source)
        cls.catalog = {'items': {str(item): source['items'][str(item)] for item in PALETTE_ITEMS},
                       'unsupported': {}}
        cls.requirements = achievement_catalog()['requirements']

    def connect(self, path, policies, wall):
        self.store = PurchaseStore(path, ACTOR, policies, wall_clock=lambda: wall)
        bag = SimpleNamespace(items={})
        items = SimpleNamespace(bag=bag, actor=ACTOR, equipment=list(self.store.state.equipped))

        def restore():
            bag.items = {(item.container, item.position): item for item in self.store.state.items}

        restore()
        self.mall = SimpleNamespace(store=self.store, actor=ACTOR, items=items, _restore=restore,
                                    snapshot_packets=lambda: [build_update(self.store.state.items)],
                                    money=lambda: response(0x6F5, b''))
        role = {'actor_id': ACTOR, 'name': '临时绘板角色', 'career': 5, 'level': 150,
                'model': bytes(4).hex()}
        self.gifts = Gifts(self.mall, role, 'achievement-hair-palette-1197',
                           lambda event, **data: None, catalog=self.catalog)
        self.role = role

    def deliver_palette_item(self, template):
        proposed = deepcopy(self.store.state)
        offer = Offer(f'hair.palette.fixture.{template}', template, 1, 'points', 0, 1)
        self.store._deliver(proposed, offer, 1)
        self.store._commit(proposed)
        self.mall._restore()

    def gift_request(self, template, tick):
        source = next(item for item in self.store.state.items if item.template_id == template)
        body = struct.pack('>BBHBIHHHi', 3, 2, source.position, 0, 0, 0, 0, 0, tick)
        return packet(0x3E80, body, tick)

    def apply(self, raw):
        replies = self.gifts.handle_request(0x3E80, raw)
        ack = next(reply for reply in replies if int.from_bytes(reply[4:8], 'big') == 0x3E81)
        return struct.unpack_from('>i', ack, 13)[0]

    def complete_achievement(self, raw):
        return handle_completion(self.mall, self.role, lambda event, **data: None, COMPLETE_REQ, raw)

    def test_each_palette_item_consumes_once_and_restores_its_type460_condition(self):
        self.assertEqual({item: item_palettes()[item][0] for item in PALETTE_ITEMS}, PALETTE_ITEMS)
        moon_requirement = self.requirements['30286']
        self.assertEqual((moon_requirement['dwAchvReqId'], moon_requirement['eAchvReqType'],
                          moon_requirement['iAchvReqParam1']), (30286, 460, 1195))
        with tempfile.TemporaryDirectory(prefix='achievement_hair_palette_1197_20261130_') as directory:
            path = Path(directory) / 'temporary_role.json'
            policies = {item: ItemPolicy('normal', 9999, allowed_flags=(0, 1))
                        for item in PALETTE_ITEMS}
            self.connect(path, policies, 1796053600)
            for tick, (template, board) in enumerate(PALETTE_ITEMS.items(), 700):
                with self.subTest(template=template, board=board):
                    requirement, = [row for row in self.requirements.values()
                                    if row['eAchvReqType'] == 460
                                    and row['iAchvReqParam1'] == board]
                    requirement_id = str(requirement['dwAchvReqId'])
                    self.deliver_palette_item(template)

                    expected_palettes = self.store.state.fashion_palettes.copy()
                    self.assertEqual(sum(item.count for item in self.store.state.items
                                         if item.template_id == template), 1)
                    self.assertEqual(Conditions(self.store.state, self.role).value(requirement), 0)
                    raw = self.gift_request(template, tick)
                    self.assertEqual(self.apply(raw), 0)
                    self.assertEqual(sum(item.count for item in self.store.state.items
                                         if item.template_id == template), 0)
                    new_rids = self.store.state.fashion_palettes.keys() - expected_palettes.keys()
                    self.assertEqual(len(new_rids), 1)
                    rid, = new_rids
                    expected_palettes[rid] = board
                    self.assertEqual(self.store.state.fashion_palettes, expected_palettes)
                    self.assertEqual(self.store.state.achievements['counters'][requirement_id], 1)
                    self.assertEqual(Conditions(self.store.state, self.role).value(requirement), 1)

                    self.connect(path, policies, 1796053600)
                    self.assertEqual(sum(item.count for item in self.store.state.items
                                         if item.template_id == template), 0)
                    self.assertEqual(self.store.state.fashion_palettes, expected_palettes)
                    self.assertEqual(self.store.state.achievements['counters'][requirement_id], 1)
                    self.assertEqual(Conditions(self.store.state, self.role).value(requirement), 1)
                    before_replay = path.read_bytes()
                    self.assertEqual(self.apply(raw), 0)
                    self.assertEqual(path.read_bytes(), before_replay)
                    self.assertEqual(sum(item.count for item in self.store.state.items
                                         if item.template_id == template), 0)
                    self.assertEqual(self.store.state.fashion_palettes, expected_palettes)
                    self.assertEqual(self.store.state.achievements['counters'][requirement_id], 1)
                    self.assertEqual(Conditions(self.store.state, self.role).value(requirement), 1)

    def test_moon_palette_achievement_awards_charm_once(self):
        achievement = achievement_catalog()['definitions']['37769']
        self.assertEqual(achievement['terms'], ((30286, 1),))
        self.assertEqual(achievement['rewards'], ((10, 120, 0),))

        template = 3000778
        stamp = 1796053600
        with tempfile.TemporaryDirectory(prefix='achievement_hair_palette_1195_claim_') as directory:
            path = Path(directory) / 'temporary_role.json'
            policies = {template: ItemPolicy('normal', 9999, allowed_flags=(0, 1))}
            self.connect(path, policies, stamp)
            self.deliver_palette_item(template)
            body = struct.pack('>I', 37769)
            points, score = totals(self.store.state)
            ranks = levels(self.store.state)
            initial_charm = role_charm(self.store.state)
            before_claim = path.read_bytes()
            self.assertEqual(self.complete_achievement(packet(COMPLETE_REQ, body, 800)), [
                build_achievement_complete(37769, 0, error=REJECTED, total_points=points,
                                           total_score=score, levels=ranks)])
            self.assertEqual(path.read_bytes(), before_claim)
            self.assertNotIn('37769', self.store.state.achievements.get('completed', {}))

            self.assertEqual(self.apply(self.gift_request(template, 801)), 0)
            self.assertEqual(self.store.state.achievements['counters']['30286'], 1)
            self.assertTrue(Conditions(self.store.state, self.role).eligible(achievement, stamp))
            self.assertEqual(role_charm(self.store.state), initial_charm)

            claim = packet(COMPLETE_REQ, body, 802)
            completion = build_achievement_complete(37769, stamp, total_points=points,
                                                    total_score=score, levels=ranks)
            expected_charm = initial_charm + 120
            replies = self.complete_achievement(claim)
            self.assertEqual(replies[0], completion)
            self.assertEqual([reply for reply in replies if int.from_bytes(reply[4:8], 'big') == 0x11F6],
                             [build_charm_sync(120, expected_charm)])
            self.assertEqual(self.store.state.achievements['completed']['37769'], stamp)
            self.assertEqual(role_charm(self.store.state), expected_charm)

            self.connect(path, policies, stamp + 1)
            self.assertEqual(self.store.state.achievements['counters']['30286'], 1)
            self.assertEqual(self.store.state.achievements['completed']['37769'], stamp)
            self.assertEqual(role_charm(self.store.state), expected_charm)
            before_replay = path.read_bytes()
            self.assertEqual(self.complete_achievement(claim), [completion, build_charm_sync(0, expected_charm)])
            self.assertEqual(path.read_bytes(), before_replay)
            self.assertEqual(role_charm(self.store.state), expected_charm)


if __name__ == '__main__':
    unittest.main()
