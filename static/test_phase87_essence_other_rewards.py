"""本批三个混合礼包的既有副奖励也经实际开盒后消费。"""
from copy import deepcopy
from dataclasses import asdict
import json
import struct
import unittest
from unittest.mock import patch

from gm_core import execute
from static import test_phase87_essence_bundles as core
from static import test_phase64_purple_xinfa_bundles as purple
from static import test_phase57_craft_bundles as craft_wire
from static.test_phase49_original_fixed_bindings import result


class OtherRewardTests(unittest.TestCase):
    make_fixture = core.EssenceBundleSessions.make_fixture
    enter = core.EssenceBundleSessions.enter
    packet = core.EssenceBundleSessions.packet
    cold = core.EssenceBundleSessions.cold
    open_source = core.EssenceBundleSessions.open_source
    unchanged = core.EssenceBundleSessions.unchanged
    ack = purple.PurpleXinfaBundleSessions.ack
    exchange_request = purple.PurpleXinfaBundleSessions.exchange_request
    exchange = purple.PurpleXinfaBundleSessions.exchange
    craft_request = craft_wire.CraftBundleSessionTests.craft_request

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(core.BASELINE.read_bytes())

    def feed_gem(self, fixture, session, mall, template):
        import jingmai_gems as gems
        before = deepcopy(mall.store.state)
        target = before.cultivation['jingmai']['gems'][0]
        fixture.mono[0] += 1
        fixture.use(session, mall, template)
        donor, = [g for g in mall.store.state.cultivation['jingmai']['gems'] if g['position'] != target['position']]
        self.assertTrue(donor['bound'])
        before = deepcopy(mall.store.state)
        command = dict(action='gem_upgrade', position=target['position'], gems=[donor['position']], items=[])
        plan = gems.upgrade_quote(dict(fixture.role, inventory=[asdict(i) for i in before.items]), before.cultivation['jingmai'], command, fixture.wall[0])
        raw = self.packet(fixture, 0x45A7, struct.pack('>4H', target['position'], 1, donor['position'], 0))
        replies = session.handle_request(0x45A7, raw)
        self.assertEqual(struct.unpack_from('>i', self.ack(replies, 0x45A8), 12)[0], 0)
        self.assertEqual(mall.store.state.cultivation['jingmai'], plan['progress'])
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        session.handle_request(0x45A7, raw)
        self.unchanged(mall, after, saved)

    def test_relief_actual_child_gifts_purple_stone_and_potential_page(self):
        fixture, session, mall, base = self.make_fixture()
        # 已有洞见心法通过原书学习；不将这本前置书算作礼包奖励。
        execute(mall, dict(action='grant', template_id=6313, count=1, bound=1), '87'*16)
        fixture.mono[0] += 1
        fixture.use(session, mall, 6313)
        session, mall = self.cold(fixture, session, mall)
        base = deepcopy(mall.store.state)
        for flags in (0, 1):
            self.open_source(fixture, session, mall, base, 2490323, flags)
            self.assertEqual(core.totals(mall.store.state.items)[150245], 15)
            self.exchange(fixture, session, mall)
            self.assertEqual(mall.store.state.cultivation['xinfa']['bag']['0']['peiyang_value'], 10)
            session.gifts.randbelow = lambda n: 0
            for template in (2490057, 1000725):
                before = core.totals(mall.store.state.items)
                fixture.mono[0] += 1
                raw = fixture.use(session, mall, template)
                self.assertEqual(core.totals(mall.store.state.items)[template], before[template]-1)
                state, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                with patch.object(session.gifts, 'randbelow', side_effect=AssertionError('礼包重放不得重抽')):
                    self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
                self.unchanged(mall, state, saved)
            self.assertEqual(core.totals(mall.store.state.items)[110602], 1)
            self.feed_gem(fixture, session, mall, 110602)
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_money_gift_actual_xiuwei_and_imported_gem_feed(self):
        fixture, session, mall, base = self.make_fixture()
        for flags in (0, 1):
            self.open_source(fixture, session, mall, base, 1001026, flags)
            before = deepcopy(mall.store.state)
            fixture.mono[0] += 1
            fixture.use(session, mall, 150021)
            self.assertEqual(mall.store.state.wallets['xiuwei'], before.wallets['xiuwei']+500000)
            self.feed_gem(fixture, session, mall, 140102)
            self.assertEqual(core.totals(mall.store.state.items)[140102], 19)
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_elite_actual_wood_and_leather_furniture_original_recipe_failure_and_cold(self):
        from identity_craft_catalog import catalog
        fixture, session, mall, base = self.make_fixture()
        c = catalog()
        rid = 17101
        materials, products = c.material_requirements(rid), c.products(rid)
        self.assertEqual({m['template_id']: m['amount'] for m in materials}, {550001:10, 550002:5, 550012:3, 560003:1})
        for flags in (0, 1):
            self.open_source(fixture, session, mall, base, 1001012, flags)
            # 另两种配方材料为明确前置；550002/550012只取真实礼包产物。
            for tid, count in ((550001, 10), (560003, 1)):
                execute(mall, dict(action='grant', template_id=tid, count=count, bound=1), f'{tid*100+flags:032x}')
            self.assertEqual({tid: core.totals(mall.store.state.items)[tid] for tid in (550002, 550012)}, {550002:100, 550012:100})
            self.assertEqual(mall.store.state.identity['craft']['skills']['17']['level'], 1)
            raw = self.craft_request(fixture, mall, rid, materials)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch.object(session.identity.rng, 'randrange', return_value=0):
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase87 craft save')) as failed:
                    with self.assertRaises(OSError):
                        session.handle_request(0x45CF, raw)
            self.assertTrue(failed.called)
            self.unchanged(mall, before, saved)
            with patch.object(session.identity.rng, 'randrange', return_value=0) as draw:
                replies = session.handle_request(0x45CF, raw)
            self.assertEqual(struct.unpack_from('>i', self.ack(replies, 0x45D0), 16)[0], 0, fixture.case.events[-2:])
            draw.assert_called_once_with(sum(row['weight'] for row in products))
            expected = core.totals(before.items)
            expected.subtract({m['template_id']: m['amount'] for m in materials})
            expected[products[0]['template_id']] += products[0]['amount']
            self.assertEqual(core.totals(mall.store.state.items), +expected)
            self.assertEqual(mall.store.state.wallets, dict(before.wallets, silver=before.wallets['silver']-int(c.raw_recipe(rid)['nMoneyCost'])))
            self.assertEqual(mall.store.state.identity['craft']['completed'][str(rid)], 1)
            after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch.object(session.identity.rng, 'randrange', side_effect=AssertionError('制作重放不得重抽')):
                session.handle_request(0x45CF, raw)
            self.unchanged(mall, after, saved)
            session, mall = self.cold(fixture, session, mall)
        session.close()
