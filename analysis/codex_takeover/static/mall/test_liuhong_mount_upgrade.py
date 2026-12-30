"""Original mount upgrades and double-saddle exchanges."""
from copy import deepcopy
import json
import struct
import unittest
from unittest.mock import patch

from fashion_protocol import UPGRADE, UPGRADE_INFO, build_set_wire, decode_set_wire
from native_fashion_upgrade import ROLL_SCALE, SADDLE_MATERIAL, recipes, saddle_recipes
from native_purchase_store import Offer
from role_fashion_projection import project_role_fashion
from static import test_campaign_coin_exchange as exchange
from static import test_career_session_integration as roles
from static import test_huanyi_pity_gift as pity_wire
from static import test_native_market as market
from static import test_native_mall as mall
from static import test_sisi_niuyin_gifts as fixture
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.test_native_fashion_advance import collect, wardrobe_request


MOUNTS = ((13106, 4017403, 3587), (13107, 4017406, 3590), (13362, 4017424, 3983), (13363, 4017427, 3986))


class LiuhongMountUpgradeTests(unittest.TestCase):
    setUp = fixture.SisiNiuyinTests.setUp
    enter = fixture.SisiNiuyinTests.enter

    def packet(self, action, source, seq):
        return wardrobe_request(self.actor, action, struct.pack('>ii', source, seq+30000), seq)

    def reply(self, raw):
        packets = self.session.handle_request(0x48a, raw)
        ack = next(p for p in packets if roles.op(p)==0x48b and p[16]==raw[28])
        return struct.unpack_from('>iBiiii', ack, 12), ack

    def test_two_buckles_upgrade_all_mounts_and_keep_luck_through_relogin(self):
        shop = 4215
        feather, basic, advanced = 1801119, 1083952, 1083953
        required = 4*120 + 44*40 + 84*108
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer('fixture.liuhong-feathers', feather, required, 'points', 0, 1), 1)
        self.store._commit(proposed)
        self.session.active[2]._restore()
        self.session.handle_request(0x37de, exchange.request(self.actor, 1, shop))
        for seq, (shelf, count) in enumerate(((13108, 44), (13109, 84), *((m[0], 1) for m in MOUNTS)), 4000):
            order = exchange.request(self.actor, 2, shop, shelf=shelf, count=count, sequence=seq)
            replies = self.session.handle_request(0x37de, order)
            self.assertEqual(market.error(replies), 0, self.case.events[-1:])
        stock = pity_wire.stock(self.store.state)
        self.assertEqual((stock[feather], stock[basic], stock[advanced]), (0, 44, 84))
        # v151 不接收 SAVE_VERSION=248 的成就字段，其余旧档数据保留。
        old = {key: value for key, value in json.loads(self.store.path.read_bytes()).items()
               if key != 'achievements'}
        old['version'] = 151
        self.store.path.write_text(json.dumps(old), encoding='utf8')
        self.enter()
        self.assertEqual(self.store.state.fashion_upgrades, {})

        seq = 4020
        invalid = self.packet(UPGRADE, 3587, seq)
        saved = self.store.path.read_bytes()
        self.assertLess(self.reply(invalid)[0][0], 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        for _, template, source in MOUNTS:
            mount = next(i for i in self.store.state.items if i.template_id == template)
            self.assertEqual(collect(self.session.handle_request, self.actor, mount, seq+1)[:3], (0, 1, source))
            ids = [0]*35
            ids[13] = source
            equip = wardrobe_request(self.actor, 2, b'\x01'+build_set_wire(ids, name='坐骑进阶')+bytes(4), seq+2)
            ack = next(p for p in self.session.handle_request(0x48a, equip) if roles.op(p)==0x48b)
            self.assertEqual(struct.unpack_from('>i', ack, 12), (0,))
            seq += 3
            for current, material, maximum in ((source, basic, 10), (source+1, advanced, 20)):
                before = pity_wire.stock(self.store.state)[material]
                query = self.packet(UPGRADE_INFO, current, seq)
                result, ack = self.reply(query)
                self.assertEqual(result, (0, UPGRADE_INFO, current, 0, maximum, seq+30000))
                decoder = CPU(query[28:])
                self.assertEqual(decoder.run(0x3af99c0), (0, 9))
                self.assertEqual(decoder.read(OUTPUT+1, 4), current)
                self.assertEqual(CPU(ack[12:]).run(0x3afa730), (0, 21))
                for n in range(1, maximum+1):
                    seq += 1
                    miss = self.packet(UPGRADE, current, seq)
                    with patch('native_fashion_upgrade.randbelow', return_value=ROLL_SCALE-1) as rng:
                        self.assertEqual(self.reply(miss)[0], (0, UPGRADE, current, 0, 0, seq+30000))
                        rng.assert_called_once_with(ROLL_SCALE)
                    self.assertEqual(pity_wire.stock(self.store.state)[material], before-n)
                    self.assertNotIn(current+1, self.store.state.fashion_owned)
                self.enter()
                self.assertEqual(self.reply(query)[0][3:5], (maximum, maximum))
                seq += 1
                success = self.packet(UPGRADE, current, seq)
                saved = self.store.path.read_bytes()
                with patch('native_fashion_upgrade.randbelow', side_effect=AssertionError('full luck must not roll')):
                    with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated upgrade write failure')):
                        failed = self.session.handle_request(0x48a, success)
                        self.assertEqual([roles.op(p) for p in failed], [0x48b])
                        self.assertEqual(struct.unpack_from('>iBiiii', failed[0], 12),
                                         (-120008, UPGRADE, current, 0, 0, seq+30000))
                    self.assertEqual(self.store.path.read_bytes(), saved)
                    result, ack = self.reply(success)
                self.assertEqual(result, (0, UPGRADE, current, current+1, 0, seq+30000))
                self.assertEqual(CPU(ack[12:]).run(0x3afa730), (0, 21))
                self.assertEqual(pity_wire.stock(self.store.state)[material], before-maximum-1)
                source_set = decode_set_wire(bytes.fromhex(self.store.state.fashion_sets[1]))
                self.assertEqual(source_set['fashion_ids'][13], current+1)
                self.assertEqual(self.store.state.fashion_owned[current], 0)
                self.assertEqual(self.store.state.fashion_owned[current+1], 0)
                self.assertEqual(project_role_fashion(self.store.state)['equipment'][29],
                                 self.session.fashion.definitions[current+1]['item_id'])
                self.enter()
                saved = self.store.path.read_bytes()
                with patch('native_fashion_upgrade.randbelow', side_effect=AssertionError('replays must not roll')):
                    self.assertEqual(self.reply(success)[0], result)
                    self.assertEqual(self.reply(miss)[0][2:5], (current, 0, 0))
                self.assertLess(self.reply(self.packet(UPGRADE, current, seq+1))[0][0], 0)
                self.assertEqual(self.store.path.read_bytes(), saved)
                seq += 2
        stock = pity_wire.stock(self.store.state)
        self.assertEqual((stock[basic], stock[advanced]), (0, 0))
        self.assertEqual(set(self.store.state.fashion_upgrades), set(recipes()))

    def test_all_double_saddles_exchange_fixed_material_and_keep_collection(self):
        rules = saddle_recipes()
        self.assertEqual(len(rules), 31)
        wallet = self.store.state.wallets.copy()
        lines = [(589, 15, 15*22800, 0), (590, 16, 16*22800, 1),
                 (90, 1, 4800, 0), (344, 1, 16800, 1)]
        order = mall.request(lines, tick=4900, actor=self.actor)
        purchase = self.session.handle_request(0x3a6b, order)
        paid = next(p for p in purchase if roles.op(p)==0x3a6c)
        self.assertEqual(struct.unpack_from('>i', paid, 12), (0,))
        self.assertEqual(self.store.state.wallets['points'], wallet['points']-15*22800-4800)
        self.assertEqual(self.store.state.wallets['bound_points'], wallet['bound_points']-16*22800-16800)
        stock = lambda: pity_wire.stock(self.store.state)[SADDLE_MATERIAL]
        self.assertEqual(stock(), 31)
        originals = {2588: 4017008, 2597: 4017304}
        for seq, (fid, template) in enumerate(originals.items(), 4901):
            item = next(i for i in self.store.state.items if i.template_id==template)
            status = collect(self.session.handle_request, self.actor, item, seq)
            self.assertEqual(status[:3], (0, 1, fid))

        prior = self.store.path.read_bytes()
        attempt = self.packet(UPGRADE, 2588, 4998)
        self.session.fashion.role['level'] = 29
        self.assertLess(self.reply(attempt)[0][0], 0)
        self.assertEqual(self.store.path.read_bytes(), prior)
        self.session.fashion.role['level'] = 150

        def wear(fid, seq):
            ids = [0]*35
            ids[14] = fid
            request = wardrobe_request(self.actor, 2, b'\x01'+build_set_wire(ids, name='鞍具')+bytes(4), seq)
            result = next(p for p in self.session.handle_request(0x48a, request) if roles.op(p)==0x48b)
            self.assertEqual(struct.unpack_from('>i', result, 12), (0,))

        wear(2588, 4903)
        prior = self.store.path.read_bytes()
        self.assertLess(self.reply(attempt)[0][0], 0)
        self.assertEqual(self.store.path.read_bytes(), prior)
        self.assertEqual(stock(), 31)
        wear(0, 4904)
        prior = self.store.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=OSError('isolated double-saddle write failure')):
            failed = self.session.handle_request(0x48a, attempt)
            self.assertEqual([roles.op(p) for p in failed], [0x48b])
            self.assertEqual(struct.unpack_from('>iBiiii', failed[0], 12),
                             (-120008, UPGRADE, 2588, 0, 0, 34998))
        self.assertEqual(self.store.path.read_bytes(), prior)
        self.assertEqual(stock(), 31)
        self.assertNotIn(rules[2588]['target'], self.store.state.fashion_owned)

        draft = deepcopy(self.store.state)
        draft.fashion_owned.update(dict.fromkeys(rules, 0))
        self.store._commit(draft)
        replays = []
        with patch('native_fashion_upgrade.randbelow', side_effect=AssertionError('Double saddles do not roll')):
            for index, (fid, row) in enumerate(rules.items()):
                seq = 5000+index
                upgrade = self.packet(UPGRADE, fid, seq)
                result, response = self.reply(upgrade)
                self.assertEqual(result, (0, UPGRADE, fid, row['target'], 0, seq+30000))
                self.assertEqual(CPU(upgrade[28:]).run(0x3af99c0), (0, 9))
                self.assertEqual(CPU(response[12:]).run(0x3afa730), (0, 21))
                self.assertEqual(stock(), 30-index)
                self.assertEqual(self.store.state.fashion_owned[fid], 0)
                self.assertEqual(self.store.state.fashion_owned[row['target']], 0)
                replays.append((upgrade, result))
        target = rules[2588]['target']
        wear(target, 5090)
        equipment = self.session.fashion.definitions[target]['item_id']
        self.assertEqual(project_role_fashion(self.store.state)['equipment'][30], equipment)
        self.enter()
        prior = self.store.path.read_bytes()
        for upgrade, result in replays:
            self.assertEqual(self.reply(upgrade)[0], result)
        self.assertLess(self.reply(self.packet(UPGRADE, 2588, 5091))[0][0], 0)
        self.assertEqual(self.store.path.read_bytes(), prior)
        self.assertEqual(stock(), 0)
        self.assertEqual(project_role_fashion(self.store.state)['equipment'][30], equipment)

    def test_first_attempt_probability_and_shortage_at_original_boundary(self):
        proposed = deepcopy(self.store.state)
        proposed.fashion_owned[3587] = 0
        self.store._commit(proposed)
        saved = self.store.path.read_bytes()
        with patch('native_fashion_upgrade.randbelow', side_effect=AssertionError('no item available for roll')):
            self.assertLess(self.reply(self.packet(UPGRADE, 3587, 4500))[0][0], 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        for fid, material in ((3587, 1083952), (3588, 1083953)):
            proposed = deepcopy(self.store.state)
            self.store._deliver(proposed, Offer('fixture.upgrade-probability', material, 1, 'points', 0, 1), 1)
            self.store._commit(proposed)
            self.session.active[2]._restore()
            limit = (10000 if material==1083952 else 500)
            self.assertEqual(recipes()[fid]['probabilities'][0], limit)
            with patch('native_fashion_upgrade.randbelow', return_value=limit-1):
                self.assertEqual(self.reply(self.packet(UPGRADE, fid, 4501+fid))[0][3], fid+1)
