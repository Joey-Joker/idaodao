"""真实角色会话从驻地采集到饮用，使用临时存档。"""
import copy
import json
import random
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/world_mobs')]
import entity_protocol as entity
import family_brewing_state
import family_protocol as family_wire
import family_drunk_mail_protocol as mail_wire
import family_drunk_protocol as drunk_wire
import family_drunk_state as drunk_state
from family_protocol import ENTER_HOME_REQ, UPGRADE_REQ, UPGRADE_RSP
from family_wine_rewards import CELLAR_WINE, HELP_GIFT, WINE
from native_purchase_store import Offer, PurchaseError, PurchaseStore
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.social.test_social_session import fixtures, request
from static.world_mobs.test_world_mob_runtime import Clock, request as cast_request
from weekly_calendar_state import week_start


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class FamilyBrewingTests(unittest.TestCase):
    def setup_home(self, kind='2410003', *, career=5):
        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        deactivate = patch.object(base.terrain, 'deactivate', create=True)
        deactivate.start()
        self.addCleanup(deactivate.stop)
        role, _, _ = base.enter_world(career=career)
        c, actor = base.session, role['actor_id']
        mall = c.active[2]
        store = mall.store
        offset = family_brewing_state.TARGETS.index(kind) * family_brewing_state.WAVE_MS // 1000
        now = [week_start(store.wall_clock()) + 7 * 86400 + offset + 10]
        mono = [1000.0]
        store.wall_clock, store.mono_clock = lambda: now[0], lambda: mono[0]
        c.gifts.clock = store.mono_clock
        c.social.join_alliance(actor, 5)
        proposed = copy.deepcopy(store.state)
        store._deliver(proposed, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        proposed.wallets['bound_silver'] = 150000
        store._commit(proposed)
        c.social.create_family(actor, dict(name='采集测试', word='', logo=1, npc=0), request_key='a' * 64)
        self.assertFalse(any(i.template_id == WINE for i in store.state.items))
        self.assertEqual(c.family_brewing.poll(), [])
        c.handle_request(ENTER_HOME_REQ, request(ENTER_HOME_REQ, actor, b'\0'))
        loading = c.handle_request(0xd47, request(0xd47, actor, struct.pack('>III', 250014, 0, 0)))
        return base, actor, store, now, mono, loading

    def test_home_farm_opens_original_plots_after_level_and_research(self):
        from actor_activity_state import DAY
        import family_farm as farm

        base, actor, store, now, _, loading = self.setup_home()
        c = base.session
        guild = store.state.social['family_id']

        def decoded_plots(packets, expected):
            packet, = [p for p in packets if opcode(p) == farm.OPEN_BC]
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(0x39c09d0), (0, len(packet)-12))
            self.assertEqual(cpu.read(OUTPUT, 4), len(expected))
            seen = []
            for index in range(len(expected)):
                offset = OUTPUT+4+index*0x22e
                slot = cpu.read(offset, 8)
                self.assertEqual(cpu.read(offset+8, 8), farm.farm_rid(guild, slot))
                self.assertEqual(cpu.read(offset+0x10, 4), 2)
                self.assertEqual(cpu.read(offset+0x14, 4), farm.plots()[slot][0])
                self.assertEqual(cpu.read(offset+0x18, 4), 21)
                self.assertEqual(cpu.read(offset+0x1c, 8), guild)
                self.assertEqual(cpu.read(offset+0x24, 4), 0)
                seen.append(slot)
            self.assertEqual(seen, sorted(expected))

        first = [slot for slot, (kind, guild_level, _, rank, *_) in farm.plots().items()
                 if kind != 1 and guild_level <= 1 and rank == 0]
        self.assertEqual(len(first), 106)
        decoded_plots(loading, first)
        self.assertEqual(c.instances.poll_family_farm(), [])
        state = copy.deepcopy(store.state)
        state.social['owned_family'].update(level=3, money=20_000_000, tech={'55': [0, 1, 199]})
        store._commit(state)
        now[0] += 1
        economic = [slot for slot, (kind, guild_level, *_) in farm.plots().items() if kind == 2 and 1 < guild_level <= 3]
        self.assertEqual(len(economic), 10)
        decoded_plots(c.instances.poll_family_farm(), economic)
        now[0] += DAY
        c.social.maintain_family()
        self.assertEqual(store.state.social['owned_family']['tech']['55'], [1, 0, 0])
        scenery = [slot for slot, (kind, _, _, rank, *_) in farm.plots().items() if kind == 1 and rank == 1]
        self.assertEqual(len(scenery), 25)
        decoded_plots(c.instances.poll_family_farm(), scenery)
        self.assertEqual(c.instances.poll_family_farm(), [])

    def test_wish_tree_exchange_bless_wish_and_settle_guild_stock(self):
        import family_farm as farm
        import family_gift_depot as depot
        import family_wish as wish

        base, actor, store, now, _, _ = self.setup_home()
        c = base.session
        guild = store.state.social['family_id']
        plot, = [slot for slot, row in farm.plots().items() if row[0] == wish.KIND]
        base.terrain.pos = tuple(round(coord) for coord in farm.plots()[plot][4:7]) + (0,)
        draft = copy.deepcopy(store.state)
        draft.social['commission']['projects']['5'] = [1, 0, 0]
        draft.social['owned_family']['jade'] = 2*wish.SAPLING_JADE
        store._commit(draft)

        def send(mid, body, sequence=87):
            data = bytearray(request(mid, actor, body))
            struct.pack_into('>I', data, 12, sequence)
            return c.handle_request(mid, bytes(data))

        def single(packets, mid):
            packet, = [p for p in packets if opcode(p) == mid]
            return packet

        def decoded(packets, mid, codec):
            packet = single(packets, mid)
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(codec), (0, len(packet)-12))
            return cpu

        shop = struct.pack('>BQI', 1, 0, wish.SAPLING_SHOP)
        order = struct.pack('>BQIiI', 2, 0, wish.SAPLING_SHOP, wish.SAPLING_SHELF, 1)
        opened = single(send(0x37de, shop), 0x37dd)
        self.assertEqual(struct.unpack_from('>i', opened, 25)[0], 0)
        with patch.object(store, '_commit', side_effect=OSError('test wish exchange rollback')):
            denied = single(send(0x37de, order), 0x37dd)
        self.assertEqual(struct.unpack('>i', denied[-4:])[0], depot.LOCAL_REJECT)
        self.assertEqual(c.social.family_for(actor)['jade'], 2*wish.SAPLING_JADE)
        self.assertFalse(any(item.template_id == wish.SEED for item in store.state.items))
        for seq, expected in ((87, 0), (87, 0), (88, depot.LOCAL_REJECT)):
            reply = single(send(0x37de, order, seq), 0x37dd)
            self.assertEqual(struct.unpack('>i', reply[-4:])[0], expected)
        self.assertEqual(c.social.family_for(actor)['jade'], wish.SAPLING_JADE)
        seed, = [item for item in store.state.items if item.template_id == wish.SEED]
        self.assertEqual((seed.count, seed.flags), (1, 1))

        plant = struct.pack('>Q5i', farm.farm_rid(guild, plot), farm.FAMILY, plot, 0, 2, seed.position)
        planted = decoded(send(farm.PLANT_REQ, plant), farm.PLANT_RSP, 0x3c98230)
        self.assertEqual(planted.read(OUTPUT, 4), 0)
        rid = planted.read(OUTPUT+12, 8)
        key = f'{rid:016x}'
        body = struct.pack('>QiB', rid, wish.SEED, farm.FAMILY)
        self.assertEqual(struct.unpack_from('>i', single(send(wish.WISH_REQ, body), wish.WISH_REQ+1), 20)[0], -1)
        coins = store.state.wallets.get('tiankui', 0)
        blessed = send(wish.BLESS_REQ, body)
        self.assertEqual(decoded(blessed, wish.BLESS_REQ+1, 0x38f6bb0).read(OUTPUT+8, 4), 0)
        quota = decoded(blessed, farm.QUOTA_RSP, 0x3ad3e30)
        self.assertEqual((quota.read(OUTPUT+72, 4), quota.read(OUTPUT+76, 4)), (1, wish.GROUP))
        for seq, expected in ((87, 0), (88, -1)):
            result = single(send(wish.BLESS_REQ, body, seq), wish.BLESS_REQ+1)
            self.assertEqual(struct.unpack_from('>i', result, 20)[0], expected)
        self.assertEqual(store.state.wallets['tiankui'], coins + wish.BLESS_COINS)
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
        tree = cold.state.social['owned_family'][farm.LEDGER][key]
        self.assertEqual(tree['wish']['blessed'], {f'{actor:016x}': now[0]})

        now[0] += wish.CHILD_SECONDS + wish.GROW_SECONDS
        ripe = decoded(c.instances.poll_family_farm(), farm.CROP_BC, 0x39bd1a0)
        self.assertEqual((ripe.read(OUTPUT+0x18, 4), ripe.read(OUTPUT+0x2c, 4)), (wish.WISH, 2))
        for seq, expected in ((87, 0), (87, 0), (88, -1)):
            result = single(send(wish.WISH_REQ, body, seq), wish.WISH_REQ+1)
            self.assertEqual(struct.unpack_from('>i', result, 20)[0], expected)
        self.assertEqual(sum(item.count for item in store.state.items if item.template_id == wish.WISH_ITEM), 1)
        now[0] += wish.RIPE_SECONDS
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('test settlement rollback')):
            send(depot.LIST_REQ, bytes(4))
        self.assertIn(key, store.state.social['owned_family'][farm.LEDGER])
        self.assertNotIn(wish.GIFT_TOTAL, store.state.social['owned_family'])
        for _ in range(2):
            gifts = single(send(depot.LIST_REQ, bytes(4)), depot.LIST_RSP)
            self.assertEqual(struct.unpack_from('>iii', gifts, 12), (1, wish.GIFT_TEMPLATE, wish.GIFT_COUNTS[0]))
        gone = decoded(c.instances.poll_family_farm(), farm.REMOVE_BC, 0x39be880)
        self.assertEqual(gone.read(OUTPUT, 8), rid)
        self.assertNotIn(key, store.state.social['owned_family'][farm.LEDGER])
        self.assertEqual(store.state.social['owned_family'][wish.GIFT_TOTAL], 10)

        now[0] = week_start(now[0]) + 7*86400
        self.assertEqual(struct.unpack('>i', single(send(0x37de, order, 89), 0x37dd)[-4:])[0], 0)
        self.assertEqual(store.state.social['family_economy']['day'], week_start(now[0]))
        seed, = [item for item in store.state.items if item.template_id == wish.SEED]
        body = struct.pack('>Q5i', farm.farm_rid(guild, plot), farm.FAMILY, plot, 0, 2, seed.position)
        fast = decoded(send(farm.PLANT_REQ, body, 89), farm.PLANT_RSP, 0x3c98230)
        rid = fast.read(OUTPUT+12, 8)
        key = f'{rid:016x}'
        planted_at = now[0]
        state = copy.deepcopy(store.state)
        tree = state.social['owned_family'][farm.LEDGER][key]
        tree['wish']['blessed'] = {f'{actor+i:016x}': planted_at for i in range(1, wish.BLESS_LIMIT)}
        store._commit(state)
        now[0] += 10
        body = struct.pack('>QiB', rid, wish.SEED, farm.FAMILY)
        event = decoded(send(wish.BLESS_REQ, body, 89), farm.CROP_BC, 0x39bd1a0)
        self.assertEqual((event.read(OUTPUT+0x18, 4), event.read(OUTPUT+0x1c, 4), event.read(OUTPUT+0x24, 4),
                          event.read(OUTPUT+0x28, 4)), (wish.WISH, 100, 2, now[0]))
        self.assertEqual(struct.unpack_from('>i', single(send(wish.WISH_REQ, body, 89), wish.WISH_REQ+1), 20)[0], 0)
        self.assertEqual(sum(item.count for item in store.state.items if item.template_id == wish.WISH_ITEM), 4)
        now[0] += wish.RIPE_SECONDS
        ordinary_plot, ordinary_seed = 415, 40101301
        state = copy.deepcopy(store.state)
        store._deliver(state, Offer('test.wish.overlap', ordinary_seed, 1, 'points', 0), 1)
        store._commit(state)
        base.terrain.pos = tuple(round(coord) for coord in farm.plots()[ordinary_plot][4:7]) + (0,)
        slot = next(item.position for item in store.state.items if item.template_id == ordinary_seed)
        body = struct.pack('>Q5i', farm.farm_rid(guild, ordinary_plot), farm.FAMILY, ordinary_plot, 0, 2, slot)
        self.assertEqual(decoded(send(farm.PLANT_REQ, body, 90), farm.PLANT_RSP, 0x3c98230).read(OUTPUT, 4), 0)
        gifts = single(send(depot.LIST_REQ, bytes(4)), depot.LIST_RSP)
        self.assertEqual(struct.unpack_from('>iii', gifts, 12), (1, wish.GIFT_TEMPLATE, 40))
        self.assertNotIn(key, store.state.social['owned_family'][farm.LEDGER])
        distribute = struct.pack('>IQIiI', 1, actor, wish.GIFT_TEMPLATE, 1, 1) + b'\0'
        stock = single(send(depot.DISTRIBUTE_REQ, distribute), depot.LIST_RSP)
        self.assertEqual(struct.unpack_from('>iii', stock, 12), (1, wish.GIFT_TEMPLATE, 39))
        mail, = [row for row in c.social.gift_inbox(now[0]) if row.get('attachments') == ((wish.GIFT_TEMPLATE, 1),)]
        claim = struct.pack('>iQQi', mail_wire.MAIL_SOURCE, 0, mail['id'], mail_wire.CLAIM_ITEMS)
        claimed = single(send(mail_wire.CLAIM_REQ, claim), mail_wire.CLAIM_RSP)
        self.assertEqual(struct.unpack_from('>Qi', claimed, 12), (mail['id'], 0))
        self.assertEqual(sum(item.count for item in store.state.items if item.template_id == wish.GIFT_TEMPLATE), 1)

    def test_home_crop_plant_grow_harvest_replay_and_expire(self):
        import family_farm as farm

        base, actor, store, now, _, _ = self.setup_home()
        c = base.session
        guild = store.state.social['family_id']
        seed, plot = 40101301, 415
        state = copy.deepcopy(store.state)
        store._deliver(state, Offer('test.farm.seed', seed, 2, 'points', 0), 1)
        store._deliver(state, Offer('test.farm.shovel', farm.SHOVEL, 2, 'points', 0), 1)
        store._commit(state)
        c.active[2]._restore()
        bag_slot = next(item.position for item in state.items if item.template_id == seed)
        shovel_slot = next(item.position for item in state.items if item.template_id == farm.SHOVEL)

        def send(mid, body, sequence=87):
            data = bytearray(request(mid, actor, body))
            struct.pack_into('>I', data, 12, sequence)
            return c.handle_request(mid, bytes(data))

        def decoded(packets, mid, codec):
            packet, = [p for p in packets if opcode(p) == mid]
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(codec), (0, len(packet)-12))
            return cpu

        def count(tid, current=store):
            return sum(item.count for item in current.state.items if item.template_id == tid)

        plant_body = struct.pack('>Q5i', farm.farm_rid(guild, plot), farm.FAMILY, plot, 0, 2, bag_slot)
        far = decoded(send(farm.PLANT_REQ, plant_body), farm.PLANT_RSP, 0x3c98230)
        self.assertEqual(far.read(OUTPUT, 4), 0xffffffff)
        self.assertEqual(count(seed), 2)
        x, y, z = farm.plots()[plot][4:7]
        base.terrain.pos = (round(x), round(y), round(z), 0)
        planted_at = now[0]
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('test journal failure')):
            failed = decoded(send(farm.PLANT_REQ, plant_body), farm.PLANT_RSP, 0x3c98230)
        self.assertEqual(failed.read(OUTPUT, 4), 0xffffffff)
        self.assertEqual(count(seed), 2)
        self.assertNotIn(farm.LEDGER, store.state.social['owned_family'])

        planted = decoded(send(farm.PLANT_REQ, plant_body), farm.PLANT_RSP, 0x3c98230)
        self.assertEqual(planted.read(OUTPUT, 4), 0)
        self.assertEqual(planted.read(OUTPUT+4, 4), seed)
        rid = planted.read(OUTPUT+12, 8)
        self.assertEqual(planted.read(OUTPUT+20, 8), actor)
        self.assertEqual(planted.read(OUTPUT+0x38, 4), plot)
        self.assertEqual(count(seed), 1)
        self.assertEqual(c.active[2].items.bag.items[2, bag_slot].count, 1)
        replay = decoded(send(farm.PLANT_REQ, plant_body), farm.PLANT_RSP, 0x3c98230)
        self.assertEqual(replay.read(OUTPUT+12, 8), rid)
        self.assertEqual(count(seed), 1)
        collision = decoded(send(farm.PLANT_REQ, plant_body, 88), farm.PLANT_RSP, 0x3c98230)
        self.assertEqual(collision.read(OUTPUT, 4), 0xffffffff)
        self.assertEqual(count(seed), 1)

        reloaded = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
        self.assertEqual(count(seed, reloaded), 1)
        crop = reloaded.state.social['owned_family'][farm.LEDGER][f'{rid:016x}']
        self.assertEqual(crop, dict(seed=seed, owner=actor, plot=plot, slot=0, planted=planted_at, gathered=0))
        c.instances.farm_scene = None
        scene = decoded(c.instances.poll_family_farm(), farm.OPEN_BC, 0x39c09d0)
        index = sorted(c.instances.farm_slots).index(plot)
        row = OUTPUT+4+index*0x22e
        self.assertEqual(scene.read(row+0x24, 4), 1)
        self.assertEqual(scene.read(row+0x30, 8), rid)
        owned = decoded(send(farm.LIST_REQ, struct.pack('>Q', actor)), farm.LIST_RSP, 0x39bebe0)
        self.assertEqual(owned.read(OUTPUT, 1), 1)
        self.assertEqual(owned.read(OUTPUT+9, 8), rid)
        detail_body = struct.pack('>ii3QB', 91, 3, rid, 0, rid, farm.FAMILY)
        detail_input = CPU(detail_body)
        self.assertEqual(detail_input.run(0x39bdd30), (0, len(detail_body)))
        details = decoded(send(farm.DETAIL_REQ, detail_body), farm.DETAIL_RSP, 0x39be0d0)
        self.assertEqual((details.read(OUTPUT, 4), details.read(OUTPUT+4, 4)), (91, 1))
        self.assertEqual(details.read(OUTPUT+16, 8), rid)

        harvest_body = struct.pack('>BQiB', 0, rid, seed, farm.FAMILY)
        self.assertNotIn(farm.HARVEST_RSP, [opcode(p) for p in send(farm.HARVEST_REQ, harvest_body)])
        now[0] += farm.TODDLER_SECONDS
        growth = decoded(c.instances.poll_family_farm(), farm.CROP_BC, 0x39bd1a0)
        self.assertEqual(growth.read(OUTPUT+0x2c, 4), 1)
        now[0] += farm.GROW_SECONDS
        ripe = decoded(c.instances.poll_family_farm(), farm.CROP_BC, 0x39bd1a0)
        self.assertEqual(ripe.read(OUTPUT+0x2c, 4), 2)
        self.assertEqual(ripe.read(OUTPUT+0x18, 4), farm.PICK)
        claimed = decoded(send(farm.HARVEST_REQ, harvest_body), farm.HARVEST_RSP, 0x38f6bb0)
        self.assertEqual(claimed.read(OUTPUT, 8), actor)
        self.assertEqual(tuple(map(count, farm.SEEDS[seed][2])), (1, 1))
        send(farm.HARVEST_REQ, harvest_body)
        self.assertEqual(tuple(map(count, farm.SEEDS[seed][2])), (1, 1))
        harvested = decoded(send(farm.HARVEST_REQ, harvest_body, 88), farm.CROP_BC, 0x39bd1a0)
        self.assertEqual(harvested.read(OUTPUT+0x18, 4), farm.POST_RIPE)
        send(farm.HARVEST_REQ, harvest_body, 89)
        self.assertEqual(tuple(map(count, farm.SEEDS[seed][2])), (2, 2))

        now[0] += farm.RIPE_SECONDS
        expired = decoded(c.instances.poll_family_farm(), farm.REMOVE_BC, 0x39be880)
        self.assertEqual(expired.read(OUTPUT, 8), rid)
        self.assertEqual(c.instances.poll_family_farm(), [])
        empty = decoded(send(farm.LIST_REQ, struct.pack('>Q', actor)), farm.LIST_RSP, 0x39bebe0)
        self.assertEqual(empty.read(OUTPUT, 1), 0)
        replacement = decoded(send(farm.PLANT_REQ, plant_body, 89), farm.PLANT_RSP, 0x3c98230)
        self.assertEqual(replacement.read(OUTPUT, 4), 0)
        self.assertNotEqual(replacement.read(OUTPUT+12, 8), rid)
        self.assertEqual(count(seed), 0)
        self.assertEqual(len(store.state.social['owned_family'][farm.LEDGER]), 1)
        replacement_rid = replacement.read(OUTPUT+12, 8)
        removal_args = farm.farm_rid(guild, plot), farm.FAMILY, plot, 0, replacement_rid, 2
        wrong_tool = struct.pack('>Q3iQ2i', *removal_args, bag_slot)
        denied = decoded(send(farm.REMOVE_REQ, wrong_tool), farm.REMOVE_RSP, 0x3c986d0)
        self.assertEqual(denied.read(OUTPUT, 4), 0xffffffff)
        self.assertEqual(count(farm.SHOVEL), 2)
        removal = struct.pack('>Q3iQ2i', *removal_args, shovel_slot)
        removed = decoded(send(farm.REMOVE_REQ, removal), farm.REMOVE_RSP, 0x3c986d0)
        self.assertEqual(removed.read(OUTPUT, 4), 0)
        self.assertEqual(removed.read(OUTPUT+12, 8), replacement_rid)
        self.assertEqual(removed.read(OUTPUT+24, 4), plot)
        self.assertEqual(store.state.social['owned_family'][farm.LEDGER], {})
        send(farm.REMOVE_REQ, removal)
        self.assertEqual(count(farm.SHOVEL), 1)

    def test_crop_care_updates_health_quality_and_original_harvest_rewards(self):
        import family_farm as farm

        base, actor, store, now, _, _ = self.setup_home()
        c = base.session
        plot, seed = 415, 40101301
        guild = store.state.social['family_id']
        base.terrain.pos = tuple(round(coord) for coord in farm.plots()[plot][4:7]) + (0,)
        state = copy.deepcopy(store.state)
        store._deliver(state, Offer('test.care.seed', seed, 2, 'points', 0), 1)
        store._commit(state)
        c.active[2]._restore()
        position = next(item.position for item in store.state.items if item.template_id == seed)

        def send(mid, body, sequence=87):
            data = bytearray(request(mid, actor, body))
            struct.pack_into('>I', data, 12, sequence)
            return c.handle_request(mid, bytes(data))

        def decode(packets, mid, codec):
            packet, = [p for p in packets if opcode(p) == mid]
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(codec), (0, len(packet)-12))
            return cpu

        planted_at = now[0]
        plant = struct.pack('>Q5i', farm.farm_rid(guild, plot), farm.FAMILY, plot, 0, 2, position)
        rid = decode(send(farm.PLANT_REQ, plant), farm.PLANT_RSP, 0x3c98230).read(OUTPUT+12, 8)
        key = f'{rid:016x}'
        legacy = store.path.with_name('old-crops.mall.json')
        doc = json.loads(store.path.read_bytes())
        doc['version'] = farm.SAVE_VERSION
        doc.pop('achievements', None)
        legacy.write_text(json.dumps(doc), encoding='utf-8')
        old = PurchaseStore(legacy, actor, store.policies, wall_clock=store.wall_clock)
        self.assertNotIn('care', old.state.social['owned_family'][farm.LEDGER][key])

        body = struct.pack('>BQiB', 0, rid, seed, farm.FAMILY)
        events = farm.care_events(key, planted_at)
        by_event = {event: mid for mid, event in farm.CARE_REQUESTS.items()}
        balance = store.state.wallets['bound_silver']
        first_at, _, first_event = events[0]
        correct = by_event[first_event]
        self.assertEqual(decode(send(correct, body), correct+1, 0x38f6bb0).read(OUTPUT+8, 4), 0xffffffff)
        now[0] = first_at
        event = decode(c.instances.poll_family_farm(), farm.CROP_BC, 0x39bd1a0)
        self.assertEqual(event.read(OUTPUT+0x18, 4), first_event)
        wrong = by_event[first_event % 3 + 1]
        self.assertEqual(decode(send(wrong, body), wrong+1, 0x38f6bb0).read(OUTPUT+8, 4), 0xffffffff)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('test care rollback')):
            self.assertEqual(decode(send(correct, body), correct+1, 0x38f6bb0).read(OUTPUT+8, 4), 0xffffffff)
        self.assertEqual(store.state.wallets['bound_silver'], balance)
        self.assertNotIn('care', store.state.social['owned_family'][farm.LEDGER][key])
        counters = store.state.achievements.get('counters', {})
        self.assertFalse(any(counters.get(str(rid), 0) for rid in (1645, 1671, 1691)))

        expected_health = 0
        ranks = set()
        cared = []
        for seq, (start, _, event) in enumerate(events[:4], 87):
            now[0] = start
            mid = by_event[event]
            packets = send(mid, body, seq)
            reply = decode(packets, mid+1, 0x38f6bb0)
            self.assertEqual((reply.read(OUTPUT, 8), reply.read(OUTPUT+8, 4)), (actor, 0))
            expected_health = min(100, expected_health + farm.HEALTH_BY_EVENT[event])
            growth = decode(packets, farm.CROP_BC, 0x39bd1a0)
            rank = farm.quality(expected_health)
            ranks.add(rank)
            self.assertEqual((growth.read(OUTPUT+0x18, 4), growth.read(OUTPUT+0x1c, 4),
                              growth.read(OUTPUT+0x20, 4)), (0, expected_health, rank))
            cared.append(start)
        self.assertTrue({1, 2} <= ranks)
        send(correct, body)
        self.assertEqual(store.state.wallets['bound_silver'], balance + 4*farm.CARE_REWARD)
        counters = store.state.achievements['counters']
        self.assertEqual([counters[str(rid)] for rid in (1645, 1671, 1691)], [4, 4, 4])
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
        self.assertEqual(cold.state.social['owned_family'][farm.LEDGER][key]['care'], cared)
        self.assertEqual(cold.state.wallets['bound_silver'], balance + 4*farm.CARE_REWARD)
        self.assertEqual([cold.state.achievements['counters'][str(rid)] for rid in (1645, 1671, 1691)], [4, 4, 4])

        _, timeout, event = events[4]
        now[0] = timeout - 1
        send(mail_wire.LIST_REQ, bytes(20))
        self.assertEqual(store.state.social[farm.MAIL], {})
        now[0] = timeout
        before = store.path.read_bytes()
        with patch.object(store, '_commit', side_effect=OSError('test timeout mail rollback')):
            send(mail_wire.LIST_REQ, bytes(20))
        self.assertEqual(store.path.read_bytes(), before)
        listing, = [p for p in send(mail_wire.LIST_REQ, bytes(20)) if opcode(p) == mail_wire.LIST_RSP]
        mail_key, = store.state.social[farm.MAIL]
        self.assertIn(struct.pack('>Q', int(mail_key, 16)), listing)
        row = store.state.social[farm.MAIL][mail_key]
        self.assertEqual((row['timeout'], row['sent'], row['pending']), (event, timeout, 0))
        address = struct.pack('>iQQ', mail_wire.MAIL_SOURCE, 0, int(mail_key, 16))
        read, = [p for p in send(mail_wire.READ_REQ, address) if opcode(p) == mail_wire.READ_RSP]
        self.assertIn('您的作物因无人照料健康度未获得提升。'.encode(), read)
        self.assertEqual(store.state.social[farm.MAIL][mail_key]['read_at'], timeout)
        before = store.path.read_bytes()
        send(mail_wire.LIST_REQ, bytes(20))
        self.assertEqual(store.path.read_bytes(), before)

        now[0] = planted_at + farm.TODDLER_SECONDS + farm.GROW_SECONDS
        ripe = decode(c.instances.poll_family_farm(), farm.CROP_BC, 0x39bd1a0)
        self.assertEqual((ripe.read(OUTPUT+0x24, 4), ripe.read(OUTPUT+0x40, 4)), (2, 8))
        for seq in range(87, 95):
            self.assertIn(farm.HARVEST_RSP, [opcode(p) for p in send(farm.HARVEST_REQ, body, seq)])
        self.assertNotIn(farm.HARVEST_RSP, [opcode(p) for p in send(farm.HARVEST_REQ, body, 95)])
        self.assertEqual({item.template_id: item.count for item in store.state.items
                          if item.template_id in (40102052, 40102054, 40102080)}, {40102054: 8, 40102080: 8})
        self.assertEqual(store.state.achievements['counters']['1646'], 8)
        now[0] = planted_at + farm.LIFETIME
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('test clearing rollback')):
            failed = decode(send(farm.PLANT_REQ, plant, 101), farm.PLANT_RSP, 0x3c98230)
        self.assertEqual(failed.read(OUTPUT, 4), 0xffffffff)
        self.assertIn(key, store.state.social['owned_family'][farm.LEDGER])
        self.assertEqual(len(store.state.social[farm.MAIL]), 1)
        replanted = decode(send(farm.PLANT_REQ, plant, 101), farm.PLANT_RSP, 0x3c98230)
        self.assertEqual(replanted.read(OUTPUT, 4), 0)
        self.assertNotIn(key, store.state.social['owned_family'][farm.LEDGER])
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
        self.assertEqual(sorted((row['sent'], row['timeout']) for row in cold.state.social[farm.MAIL].values()),
                         [(end, event) for _, end, event in events[4:]])
        self.assertEqual(cold.state.social[farm.MAIL][mail_key]['read_at'], timeout)
        self.assertEqual(cold.state.achievements['counters']['1646'], 8)

    def test_member_crop_updates_the_leaders_live_scene_and_save(self):
        import family_farm as farm
        from native_role_store import save_roles

        base, leader_id, owner, now, mono, _ = self.setup_home()
        leader = base.session
        leader_terrain = base.terrain
        member = dict(leader.role, actor_id=leader_id+1, name='驻地帮众')
        save_roles(base.root/'offline_roles.json', [leader.role, member])
        base.terrain = type(base.terrain)()
        deactivate = patch.object(base.terrain, 'deactivate', create=True)
        deactivate.start()
        self.addCleanup(deactivate.stop)
        peer = base.fresh()
        base.login(peer)
        base.select(peer, member)
        actor = member['actor_id']
        store = peer.active[2].store
        store.wall_clock, store.mono_clock = lambda: now[0], lambda: mono[0]
        guild = owner.state.social['family_id']
        peer.social.join_alliance(actor, 5)
        peer.social.join_family(actor, guild, '')
        leader.social.join_list(leader_id, applicant_ids=[actor], agree=True, request_key='b'*64)
        peer.social.receive_reviews()
        peer.handle_request(0xd47, request(0xd47, actor, struct.pack('>III', member['map_id'], 0, 0)))
        peer.handle_request(ENTER_HOME_REQ, request(ENTER_HOME_REQ, actor, b'\0'))
        peer.handle_request(0xd47, request(0xd47, actor, struct.pack('>III', farm.MAP, 0, 0)))

        plot, seed = 415, 40101301
        point = tuple(round(coord) for coord in farm.plots()[plot][4:7]) + (0,)
        base.terrain.pos = leader_terrain.pos = point
        state = copy.deepcopy(store.state)
        store._deliver(state, Offer('test.member.seed', seed, 1, 'points', 0), 1)
        store._commit(state)
        peer.active[2]._restore()
        position = next(item.position for item in store.state.items if item.template_id == seed)
        packet, = [p for p in peer.handle_request(farm.PLANT_REQ, request(farm.PLANT_REQ, actor,
            struct.pack('>Q5i', farm.farm_rid(guild, plot), farm.FAMILY, plot, 0, 2, position))) if opcode(p) == farm.PLANT_RSP]
        self.assertEqual(struct.unpack_from('>i', packet, 12)[0], 0)
        rid = struct.unpack_from('>Q', packet, 24)[0]
        self.assertNotIn((2, position), peer.active[2].items.bag.items)
        self.assertEqual(owner.state.social['owned_family'][farm.LEDGER][f'{rid:016x}']['owner'], actor)
        self.assertNotIn(farm.LEDGER, store.state.social)
        now[0] += 1
        packet, = leader.instances.poll_family_farm()
        cpu = CPU(packet[12:])
        self.assertEqual(opcode(packet), farm.CROP_BC)
        self.assertEqual(cpu.run(0x39bd1a0), (0, len(packet)-12))
        self.assertEqual(cpu.read(OUTPUT+8, 8), rid)
        self.assertEqual(cpu.read(OUTPUT+16, 8), actor)
        from actor_activity_state import DAY, day_start

        key = f'{rid:016x}'
        crop = owner.state.social['owned_family'][farm.LEDGER][key]
        care_at, _, event = farm.care_events(key, crop['planted'])[0]
        now[0] = care_at
        mid = next(mid for mid, kind in farm.CARE_REQUESTS.items() if kind == event)
        body = struct.pack('>BQiB', 1, rid, seed, farm.FAMILY)
        care = request(mid, leader_id, body)
        balance = owner.state.wallets['bound_silver']
        member_balance = store.state.wallets['bound_silver']
        state = copy.deepcopy(owner.state)
        day = day_start(now[0])
        for i in range(farm.HELP_CARE_LIMIT):
            state.social['operations'][f'{i:064x}'] = dict(action=farm.HELP_CARE_ACTION, family_id=guild, at=day)
        owner._commit(state)
        query = request(farm.QUOTA_REQ, leader_id, struct.pack('>Q', leader_id))
        wire, = [p for p in leader.handle_request(farm.QUOTA_REQ, query) if opcode(p) == farm.QUOTA_RSP]
        quota = CPU(wire[12:])
        self.assertEqual(quota.run(0x3ad3e30), (0, len(wire)-12))
        self.assertEqual(quota.read(OUTPUT+18+8, 2), 8)
        replies = leader.handle_request(mid, care)
        denied, = [p for p in replies if opcode(p) == mid+2]
        self.assertEqual(struct.unpack_from('>Qi', denied, 12), (leader_id, -1))
        self.assertEqual(owner.state.wallets['bound_silver'], balance)
        self.assertNotIn('care', owner.state.social['owned_family'][farm.LEDGER][key])

        state = copy.deepcopy(owner.state)
        state.social['operations']['0'*64]['at'] -= DAY
        owner._commit(state)
        replies = leader.handle_request(mid, care)
        allowed, = [p for p in replies if opcode(p) == mid+2]
        self.assertEqual(struct.unpack_from('>Qi', allowed, 12), (leader_id, 0))
        wire, = [p for p in replies if opcode(p) == farm.QUOTA_RSP]
        self.assertEqual(struct.unpack_from('>H', wire, 12+18+8)[0], farm.HELP_CARE_LIMIT)
        leader.handle_request(mid, care)
        self.assertEqual(owner.state.wallets['bound_silver'], balance + farm.CARE_REWARD)
        self.assertEqual(store.state.wallets['bound_silver'], member_balance)
        notice, = store.state.social[farm.MAIL].values()
        self.assertEqual((notice['helper'], notice['harvest'], notice['pending']), (leader.role['name'], None, 0))
        self.assertIn(mail_wire.NEW_MAIL, list(map(opcode, peer.family_drunk.mailbox.poll_gift_mail())))
        now[0] += 1
        update, = [p for p in peer.instances.poll_family_farm() if opcode(p) == farm.CROP_BC]
        cpu = CPU(update[12:])
        self.assertEqual(cpu.run(0x39bd1a0), (0, len(update)-12))
        self.assertEqual(cpu.read(OUTPUT+0x1c, 4), farm.HEALTH_BY_EVENT[event])
        now[0] = day + DAY
        wire, = [p for p in leader.handle_request(farm.QUOTA_REQ, query) if opcode(p) == farm.QUOTA_RSP]
        self.assertEqual(struct.unpack_from('>H', wire, 12+18+8)[0], 0)

        now[0] = crop['planted'] + farm.LIFETIME
        state = copy.deepcopy(owner.state)
        owner._deliver(state, Offer('test.leader.seed', seed, 1, 'points', 0), 1)
        owner._commit(state)
        slot = next(item.position for item in owner.state.items if item.template_id == seed)
        plant = request(farm.PLANT_REQ, leader_id,
                        struct.pack('>Q5i', farm.farm_rid(guild, plot), farm.FAMILY, plot, 0, 2, slot))
        original_mail = store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('test timeout journal write')):
            failed, = [p for p in leader.handle_request(farm.PLANT_REQ, plant) if opcode(p) == farm.PLANT_RSP]
        self.assertEqual(struct.unpack_from('>i', failed, 12)[0], -1)
        self.assertIn(key, owner.state.social['owned_family'][farm.LEDGER])
        self.assertEqual(store.path.read_bytes(), original_mail)
        replaced, = [p for p in leader.handle_request(farm.PLANT_REQ, plant) if opcode(p) == farm.PLANT_RSP]
        self.assertEqual(struct.unpack_from('>i', replaced, 12)[0], 0)
        self.assertNotIn(key, owner.state.social['owned_family'][farm.LEDGER])
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
        missed = sorted((row['sent'], row['timeout']) for row in cold.state.social[farm.MAIL].values() if 'timeout' in row)
        self.assertEqual(missed, [(end, kind) for _, end, kind in farm.care_events(key, crop['planted'])[1:]])
        mono[0] += 4
        self.assertIn(mail_wire.NEW_MAIL, list(map(opcode, peer.family_drunk.mailbox.poll_gift_mail())))

    def test_help_harvest_commits_helper_items_owner_mail_and_crop_together(self):
        from actor_activity_state import DAY, day_start
        import family_farm as farm
        from native_role_store import save_roles

        base, leader_id, leader_store, now, mono, _ = self.setup_home()
        leader = base.session
        guild = leader_store.state.social['family_id']
        members = [dict(leader.role, actor_id=leader_id + i, name=name)
                   for i, name in enumerate(('种植帮众', '采集帮众'), 1)]
        save_roles(base.root/'offline_roles.json', [leader.role, *members])
        plot, seed = 415, 40101301
        point = tuple(round(coord) for coord in farm.plots()[plot][4:7]) + (0,)

        def connect(role, receipt):
            base.terrain = type(base.terrain)()
            base.terrain.deactivate = lambda: None
            session = base.fresh()
            base.login(session)
            base.select(session, role)
            actor = role['actor_id']
            store = session.active[2].store
            store.wall_clock, store.mono_clock = lambda: now[0], lambda: mono[0]
            session.social.join_alliance(actor, 5)
            session.social.join_family(actor, guild, '')
            leader.social.join_list(leader_id, applicant_ids=[actor], agree=True, request_key=receipt)
            session.social.receive_reviews()
            session.handle_request(0xd47, request(0xd47, actor, struct.pack('>III', role['map_id'], 0, 0)))
            session.handle_request(ENTER_HOME_REQ, request(ENTER_HOME_REQ, actor, b'\0'))
            session.handle_request(0xd47, request(0xd47, actor, struct.pack('>III', farm.MAP, 0, 0)))
            base.terrain.pos = point
            return session, store

        owner, owner_store = connect(members[0], 'b'*64)
        helper, helper_store = connect(members[1], 'c'*64)
        owner_id, helper_id = (member['actor_id'] for member in members)

        def send(session, save, mid, body, sequence=87):
            data = bytearray(request(mid, save.actor, body))
            struct.pack_into('>I', data, 12, sequence)
            return session.handle_request(mid, bytes(data))

        def pick(session, save, relation, sequence=87):
            return send(session, save, farm.HARVEST_REQ, struct.pack('>BQiB', relation, rid, seed, farm.FAMILY), sequence)

        def stock(save):
            return {item.template_id: item.count for item in save.state.items
                    if item.template_id in (40102052, 40102055, 40102080)}

        state = copy.deepcopy(owner_store.state)
        owner_store._deliver(state, Offer('test.assist.seed', seed, 2, 'points', 0), 1)
        owner_store._commit(state)
        owner.active[2]._restore()
        position = next(item.position for item in owner_store.state.items if item.template_id == seed)
        plant = struct.pack('>Q5i', farm.farm_rid(guild, plot), farm.FAMILY, plot, 0, 2, position)
        planted, = [p for p in send(owner, owner_store, farm.PLANT_REQ, plant) if opcode(p) == farm.PLANT_RSP]
        self.assertEqual(struct.unpack_from('>i', planted, 12)[0], 0)
        rid = struct.unpack_from('>Q', planted, 24)[0]
        alternate = struct.pack('>Q5i', farm.farm_rid(guild, plot), farm.FAMILY, plot, 1, 2, position)
        refused, = [p for p in send(owner, owner_store, farm.PLANT_REQ, alternate) if opcode(p) == farm.PLANT_RSP]
        self.assertEqual(struct.unpack_from('>i', refused, 12)[0], -1)
        self.assertEqual(owner.active[2].items.bag.items[2, position].count, 1)
        key = f'{rid:016x}'

        self.assertNotIn(farm.HARVEST_RSP, list(map(opcode, pick(helper, helper_store, 0))))
        now[0] += farm.TODDLER_SECONDS + farm.GROW_SECONDS
        state = copy.deepcopy(helper_store.state)
        day = day_start(now[0])
        for i in range(farm.HELP_HARVEST_LIMIT):
            state.social['operations'][f'{i:064x}'] = dict(action=farm.HELP_HARVEST_ACTION, family_id=guild, at=day)
        helper_store._commit(state)

        def assist_result(packets):
            result, = [p for p in packets if opcode(p) == farm.HELP_HARVEST_RSP]
            cpu = CPU(result[12:])
            self.assertEqual(cpu.run(0x38f6bb0), (0, len(result)-12))
            self.assertEqual(cpu.read(OUTPUT, 8), helper_id)
            return struct.unpack_from('>i', result, 20)[0]

        self.assertEqual(assist_result(pick(helper, helper_store, 1)), -1)
        state = copy.deepcopy(helper_store.state)
        state.social['operations']['0'*64]['at'] -= DAY
        helper_store._commit(state)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('test journal rollback')):
            self.assertEqual(assist_result(pick(helper, helper_store, 1)), -1)
        self.assertEqual(leader_store.state.social['owned_family'][farm.LEDGER][key]['gathered'], 0)
        self.assertEqual(stock(helper_store), {})
        self.assertEqual(owner_store.state.social[farm.MAIL], {})
        self.assertEqual(helper_store.state.achievements.get('counters', {}).get('1646', 0), 0)

        packets = pick(helper, helper_store, 1)
        self.assertEqual(assist_result(packets), 0)
        self.assertEqual(helper_store.state.achievements['counters']['1646'], 1)
        quota, = [p for p in packets if opcode(p) == farm.QUOTA_RSP]
        self.assertEqual(struct.unpack_from('>H', quota, 20)[0], farm.HELP_HARVEST_LIMIT)
        update, = [p for p in packets if opcode(p) == farm.CROP_BC]
        cpu = CPU(update[12:])
        self.assertEqual(cpu.run(0x39bd1a0), (0, len(update)-12))
        self.assertEqual(cpu.read(OUTPUT+0x44, 1), 1)
        self.assertEqual(cpu.read(OUTPUT+0x45, 8), helper_id)
        self.assertEqual(assist_result(pick(helper, helper_store, 1)), 0)
        self.assertEqual(assist_result(pick(helper, helper_store, 1, 88)), -1)
        self.assertEqual(helper_store.state.achievements['counters']['1646'], 1)
        cold_helper = PurchaseStore(helper_store.path, helper_id, helper_store.policies,
                                    wall_clock=helper_store.wall_clock)
        self.assertEqual(cold_helper.state.achievements['counters']['1646'], 1)
        self.assertEqual(stock(helper_store), {40102055: 1, 40102080: 1})
        self.assertEqual(leader_store.state.social['owned_family'][farm.LEDGER][key]['gathered'], 1)
        self.assertEqual(stock(owner_store), {})
        self.assertEqual(leader_store.state.social[farm.MAIL], {})

        mail_key, = owner_store.state.social[farm.MAIL]
        mail_id = int(mail_key, 16)
        cold = PurchaseStore(owner_store.path, owner_id, owner_store.policies, wall_clock=owner_store.wall_clock)
        self.assertEqual(cold.state.social[farm.MAIL][mail_key]['pending'], 3)
        self.assertIn(mail_wire.NEW_MAIL, list(map(opcode, owner.family_drunk.mailbox.poll_gift_mail())))
        listing, = [p for p in send(owner, owner_store, mail_wire.LIST_REQ, bytes(20))
                    if opcode(p) == mail_wire.LIST_RSP]
        self.assertIn(struct.pack('>Q', mail_id), listing)
        address = struct.pack('>iQQ', mail_wire.MAIL_SOURCE, 0, mail_id)
        read, = [p for p in send(owner, owner_store, mail_wire.READ_REQ, address) if opcode(p) == mail_wire.READ_RSP]
        self.assertIn('采集帮众帮助您收获了作物'.encode(), read)
        one = address + struct.pack('>ii', mail_wire.CLAIM_ITEM, 1)
        all_items = address + struct.pack('>i', mail_wire.CLAIM_ITEMS)
        with patch.object(owner_store, '_commit', side_effect=OSError('test mail rollback')):
            failed, = [p for p in send(owner, owner_store, mail_wire.CLAIM_REQ, all_items)
                       if opcode(p) == mail_wire.CLAIM_RSP]
        self.assertEqual(struct.unpack_from('>Qi', failed, 12), (mail_id, -1))
        self.assertEqual(owner_store.state.social[farm.MAIL][mail_key]['pending'], 3)
        self.assertEqual(stock(owner_store), {})
        for body, expected in ((one, {40102080: 1}), (one, {40102080: 1}),
                               (all_items, {40102052: 1, 40102080: 1})):
            claimed, = [p for p in send(owner, owner_store, mail_wire.CLAIM_REQ, body)
                        if opcode(p) == mail_wire.CLAIM_RSP]
            self.assertEqual(struct.unpack_from('>Qi', claimed, 12), (mail_id, 0))
            self.assertEqual(stock(owner_store), expected)
        self.assertEqual(owner_store.state.social[farm.MAIL][mail_key]['pending'], 0)
        self.assertIn(farm.HARVEST_RSP, list(map(opcode, pick(owner, owner_store, 0))))
        self.assertEqual(stock(owner_store), {40102052: 2, 40102080: 2})

    def test_forester_sells_planting_supplies_with_shared_weekly_limit(self):
        import family_farm as farm
        from native_world_npcs import npc_actor_id

        base, actor, store, now, _, _ = self.setup_home()
        c = base.session
        state = copy.deepcopy(store.state)
        state.wallets.update(bound_silver=50000, silver=500)
        store._commit(state)
        now[0] = week_start(now[0]) + 59
        instance, x, y = farm.FORESTER_POINTS[0]
        npc = npc_actor_id(farm.MAP, instance)
        base.terrain.pos = (x, y, 1000, 0)
        c.npcs.poll_replies()
        base.terrain.complete()
        c.npcs.poll_replies()
        self.assertEqual(c.npcs.interaction_point(npc)['template_id'], farm.FORESTER_TEMPLATE)
        talk, = [p for p in c.handle_request(0xcdc, request(0xcdc, actor, struct.pack('>Q', npc)))
                 if opcode(p) == 0xce5]
        self.assertEqual(struct.unpack_from('>QiBi', talk, 12), (npc, 0, 1, farm.FORESTER_MENU))

        def shop_request(target, shelf=None, *, sequence=87):
            mid = 0x37de
            body = struct.pack('>BQI', 1, target, farm.FORESTER_SHOP) if shelf is None else (
                struct.pack('>BQIiI', 2, target, farm.FORESTER_SHOP, shelf, 1))
            data = bytearray(request(mid, actor, body))
            struct.pack_into('>I', data, 12, sequence)
            reply, = [p for p in c.handle_request(mid, bytes(data)) if opcode(p) == 0x37dd and p[12] == body[0]]
            self.assertEqual(struct.unpack_from('>Q', reply, 13)[0], target)
            return struct.unpack_from('>i', reply, 25 if shelf is None else len(reply)-4)[0]

        self.assertEqual(shop_request(npc), 0)
        with patch.dict(c.market.role, level=30):
            self.assertEqual(shop_request(npc, 4712), -1)
        self.assertEqual(shop_request(npc, 4712), 0)
        self.assertEqual(shop_request(npc, 4712), 0)
        self.assertEqual(shop_request(npc, 4712, sequence=88), -1)
        self.assertEqual(shop_request(0), 0)
        self.assertEqual(shop_request(0, 4712), -1)
        self.assertEqual(shop_request(npc, 10620), 0)
        self.assertEqual(store.state.wallets['bound_silver'], 40000)
        self.assertEqual(store.state.wallets['silver'], 400)
        self.assertEqual({item.template_id: item.count for item in store.state.items
                          if item.template_id in (40101301, farm.SHOVEL)}, {40101301: 1, farm.SHOVEL: 1})
        now[0] += 1
        self.assertEqual(shop_request(0, 4712, sequence=88), 0)
        self.assertEqual(store.state.wallets['bound_silver'], 30000)
        base.terrain.pos = (x+500, y, 1000, 0)
        self.assertEqual(shop_request(npc, 10620, sequence=88), -1)
        self.assertEqual(store.state.wallets['silver'], 400)
        seed = next(item for item in store.state.items if item.template_id == 40101301)
        self.assertEqual((seed.count, seed.flags), (2, 1))
        plot = 415
        base.terrain.pos = tuple(round(coord) for coord in farm.plots()[plot][4:7]) + (0,)
        guild = store.state.social['family_id']
        plant = request(farm.PLANT_REQ, actor, struct.pack('>Q5i', farm.farm_rid(guild, plot),
                        farm.FAMILY, plot, 0, 2, seed.position))
        planted, = [p for p in c.handle_request(farm.PLANT_REQ, plant) if opcode(p) == farm.PLANT_RSP]
        self.assertEqual(struct.unpack_from('>i', planted, 12)[0], 0)
        self.assertEqual(c.active[2].items.bag.items[2, seed.position].count, 1)

    def test_collect_resume_rollback_weekly_cap_and_drink(self):
        base, actor, store, now, mono, _ = self.setup_home()
        c = base.session
        calendar = c.calendar
        for component in (calendar.daily, calendar.weekly, calendar.force, calendar.activity,
                          calendar.force_quick, calendar.force_ordinary):
            component.clock = store.wall_clock
        tracking = [p for p in c.poll_replies() if opcode(p) in (0x138b, 0x1391, 0x138d)]
        self.assertEqual(list(map(opcode, tracking)), [0x138b, 0x1391, 0x138d])
        self.assertEqual(struct.unpack_from('>iii', tracking[-1], 12), (0, 70001, 679781))
        grape_wave = c.family_brewing.wave.key
        enrolled = copy.deepcopy(store.state.social['brewing'])
        self.assertEqual(enrolled['rotation']['rounds'][grape_wave], [0, 0, False])
        grape = c.family_brewing.rules['2410003']
        points = grape['points'][:10]

        def point_ready(point):
            key, x, y, layer, _ = point
            base.terrain.pos = (x, y, 1000, layer)
            for _ in range(2):
                mono[0] = max(mono[0], c.family_brewing.next_query)
                c.poll_replies()
                query = c.family_brewing.query
                if query is not None:
                    _, scene, positions = next(row for row in base.terrain.calls if row[0] == query)
                    base.terrain.results[query] = dict(scene=scene, points=[dict(**p, ok=True, physical_z=1000) for p in positions])
                    c.poll_replies()
                if str(key) in c.family_brewing.visible:
                    break
            return c.family_brewing.visible[str(key)]

        def activate(rid):
            return c.handle_request(entity.ACTIVATE_REQ, request(entity.ACTIVATE_REQ, actor, struct.pack('>iQQ', 1, rid, actor)))

        def advance():
            mono[0] += 3
            now[0] += 3
            return c.poll_replies()

        def progress():
            return store.state.social['brewing']

        with self.subTest('stop and duplicate start leave no event progress'):
            rid = point_ready(points[0])
            self.assertIn(0x15f, [opcode(p) for p in activate(rid)])
            self.assertEqual(activate(rid), [])
            self.assertIn(entity.ACTIVATE_NOTIFY, [opcode(p) for p in c.handle_request(0x17c, request(0x17c, actor, b'\0'))])
            advance()
            self.assertEqual(progress(), enrolled)
            self.assertIn(0x15f, [opcode(p) for p in activate(rid)])
            base.terrain.pos = (*base.terrain.pos[:2], 1000, 1)
            advance()
            self.assertEqual(progress(), enrolled)

        for point in points[:9]:
            rid = point_ready(point)
            self.assertIn(0x15f, [opcode(p) for p in activate(rid)])
            self.assertIn(entity.LEAVE, [opcode(p) for p in advance()])
            before = store.path.read_bytes()
            activate(rid)
            self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual(progress()['rotation']['rounds'], {grape_wave: [9, 0, False]})
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        self.assertEqual(cold.state.social['brewing'], progress())

        prior_rid = point_ready(points[9])
        activate(prior_rid)
        origin = c.instances.context['origin']['map_id']
        returned = c.handle_request(0x4e2f, request(0x4e2f, actor, bytes(4)))
        self.assertIn(entity.ACTIVATE_NOTIFY, [opcode(p) for p in returned])
        self.assertIn(0x1392, [opcode(p) for p in returned])
        c.handle_request(0xd47, request(0xd47, actor, struct.pack('>III', origin, 0, 0)))
        advance()
        self.assertEqual(progress()['rotation']['rounds'][grape_wave][0], 9)
        c.handle_request(ENTER_HOME_REQ, request(ENTER_HOME_REQ, actor, b'\1'))
        c.handle_request(0xd47, request(0xd47, actor, struct.pack('>III', 250014, 0, 0)))
        rid = point_ready(points[9])
        self.assertNotEqual(rid, prior_rid)
        activate(prior_rid)
        self.assertIsNone(c.family_brewing.pending)
        activate(rid)
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertNotIn(0x138b, [opcode(p) for p in advance()])
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual(progress()['rotation']['rounds'][grape_wave][0], 9)
        self.assertFalse(any(i.template_id == WINE for i in store.state.items))
        self.assertEqual(store.state.wallets['bound_silver'], 0)
        activate(rid)
        self.assertIn(0x6cd, [opcode(p) for p in advance()])
        self.assertEqual(progress()['rotation']['rounds'][grape_wave], [10, int(now[0] * 1000), True])
        self.assertEqual(progress()['rounds'], 1)
        self.assertEqual(store.state.wallets['bound_silver'], 500000)
        self.assertEqual(store.state.weekly_calendar['statistics']['4294'], 500000)
        wine = next(i for i in store.state.items if i.template_id == WINE)
        self.assertEqual((wine.count, wine.flags, wine.expire_time), (1, 1, week_start(now[0]) + 14 * 86400))

        use = struct.pack('>BBHBIHHHi', 3, 2, wine.position, 0, 0, 1, 0, 0, 77)
        drink_request = request(0x3e80, actor, use)
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            c.handle_request(0x3e80, drink_request)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual(store.state.social['family_dkp'], {})
        result = c.handle_request(0x3e80, drink_request)
        ack = next(p for p in result if opcode(p) == 0x3e81)
        self.assertEqual(struct.unpack_from('>i', ack, 13)[0], 0)
        self.assertEqual(store.state.wallets['xiuwei'], 380000)
        before = store.path.read_bytes()
        c.handle_request(0x3e80, drink_request)
        self.assertEqual(store.path.read_bytes(), before)
        ask = request(family_wire.DKP_CURRENT_REQ, actor, struct.pack('>Q', actor))
        body = c.handle_request(family_wire.DKP_CURRENT_REQ, ask)[0][12:]
        decoded = CPU(body)
        self.assertEqual(decoded.run(0x3942020), (0, len(body)))
        self.assertEqual(struct.unpack('<Qqq', decoded.bytes(OUTPUT, 24)), (actor, 1, 0))
        ask = request(family_wire.DKP_RECORD_REQ, actor, struct.pack('>Q', actor))
        body = c.handle_request(family_wire.DKP_RECORD_REQ, ask)[0][12:]
        decoded = CPU(body)
        self.assertEqual(decoded.run(0x39e6720), (0, len(body)))
        self.assertEqual(struct.unpack('<iiqi', decoded.bytes(OUTPUT + 20, 20)), (int(now[0]), 5, 1, 1))

        starfish = c.family_brewing.rules['10140019']
        self.assertEqual((starfish['area'], len(starfish['points'])), (300403, 37))
        x, y = starfish['center']
        radius = starfish['placement']['area_radius']
        self.assertTrue(all((px - x)**2 + (py - y)**2 < radius**2 for _, px, py, _, _ in starfish['points']))
        now[0] = week_start(now[0]) + 4 * 900 - 2
        late_point = c.family_brewing.rules['2410001']['points'][0]
        late_rid = point_ready(late_point)
        expired_wave = c.family_brewing.wave.key
        self.assertIn(0x15f, list(map(opcode, activate(late_rid))))
        rotated = advance()
        self.assertIn(entity.ACTIVATE_NOTIFY, list(map(opcode, rotated)))
        self.assertEqual(progress()['rotation']['rounds'][expired_wave], [0, 0, False])
        event = next(p for p in rotated if opcode(p) == 0x138d)
        self.assertEqual(struct.unpack_from('>iii', event, 12), (0, 70001, 679789))
        for index, point in enumerate(starfish['points'][:10]):
            packets = activate(point_ready(point))
            cast = next(p for p in packets if opcode(p) == 0x15f)
            self.assertEqual(struct.unpack_from('>I', cast, 12)[0], 900202)
            event = next(p for p in advance() if opcode(p) == 0x138b)
            table_offset = 12 + 12 + 32 * 4 + 32 * 8 + 205 * 40
            self.assertEqual(struct.unpack_from('>IQi', event, table_offset), (1, actor, index + 1))
        self.assertEqual(progress()['rotation']['rounds'][c.family_brewing.wave.key][::2], [10, True])
        self.assertEqual(progress()['rounds'], 2)
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == WINE), 1)
        self.assertEqual(store.state.wallets['bound_silver'], 1000000)

        proposed = copy.deepcopy(store.state)
        proposed.social['brewing']['rounds'] = 10
        store._commit(proposed)
        helper_panel = next(p for p in c.poll_replies() if opcode(p) == 0x138d)
        self.assertEqual(struct.unpack_from('>iii', helper_panel, 12), (0, 70001, 680927))
        self.assertEqual(c.family_brewing.visible, {})

        now[0] = week_start(now[0]) + 7 * 900 + 10
        for point in points:
            self.assertIn(0x15f, list(map(opcode, activate(point_ready(point)))))
            advance()
        self.assertEqual(progress()['rounds'], 10)
        self.assertEqual(store.state.wallets['bound_silver'], 1000000)
        gift = next(i for i in store.state.items if i.template_id == HELP_GIFT)
        self.assertEqual((gift.count, gift.flags, gift.expire_time), (1, 1, week_start(now[0]) + 6 * 86400))
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == WINE), 1)
        saved = store.path.read_bytes()
        c.poll_replies()
        self.assertEqual(store.path.read_bytes(), saved)

        def use_item(item, sequence):
            body = struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, 1, 0, 0, sequence)
            packets = c.handle_request(0x3e80, request(0x3e80, actor, body))
            result = next(p for p in packets if opcode(p) == 0x3e81)
            return struct.unpack_from('>i', result, 13)[0]

        self.assertEqual(use_item(gift, 101), 0)
        cellar = next(i for i in store.state.items if i.template_id == CELLAR_WINE)
        self.assertEqual((cellar.count, cellar.flags, cellar.expire_time), (1, 1, week_start(now[0]) + 86460))
        self.assertNotEqual(use_item(cellar, 102), 0)
        self.assertEqual(store.state.social['wine_scores'], {})
        base.terrain.pos = (66929, 155227, 1000, 1)
        self.assertNotEqual(use_item(cellar, 103), 0)
        base.terrain.pos = (66929, 155227, 1000, 0)
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertNotEqual(use_item(cellar, 104), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(use_item(cellar, 104), 0)
        family = c.instances.context['id']
        self.assertEqual(c.social.wine_scores(family), {actor: 1})
        self.assertEqual(use_item(cellar, 104), 0)
        self.assertEqual(c.social.wine_scores(family), {actor: 1})
        now[0] = wine.expire_time + 2 * 900 + 10
        mono[0] += 1
        new_rid = point_ready(points[0])
        self.assertIn(0x15f, [opcode(p) for p in activate(new_rid)])
        advance()
        self.assertEqual(progress()['rounds'], 0)
        self.assertEqual(progress()['rotation']['rounds'], {c.family_brewing.wave.key: [1, 0, False]})

    def test_pirates_use_owned_combat_and_keep_kills_through_reentry_and_bag_full(self):
        base, actor, store, now, mono, loading = self.setup_home(family_brewing_state.PIRATE)
        c = base.session
        world = c.world_mobs
        opening = c.poll_replies()
        callback = next(p for p in opening if opcode(p) == 0x138d)
        self.assertEqual(struct.unpack_from('>iii', callback, 12), (0, 70001, 679777))
        pirate_wave = c.family_brewing.wave.key
        expiry = c.family_brewing.wave.end / 1000
        from camp_protocol import decode_camp_info_body
        camps = [decode_camp_info_body(p[12:]) for p in loading if opcode(p) == 0x100f]
        self.assertEqual(camps[-1].prestige_values[9], -1200)
        self.assertEqual(len(world.points), 83)
        clock, _, _ = base.combat_clock()
        world.rng = random.Random(21)
        keys = list(world.points)[:10]

        def relocate(key):
            point = world.points[key]
            base.terrain.pos = (point['x'] - 100, point['y'], 1000, point['layer'])
            for _ in range(2):
                clock.now = max(clock.now, world.retry_at)
                c.poll_replies()
                if world.pending:
                    query, scene, points = next(x for x in base.terrain.calls if x[0] == world.pending)
                    base.terrain.results[query] = dict(scene=scene, points=[dict(**p, ok=True, wire_z=500, physical_z=1000) for p in points])
                    c.poll_replies()
            return next((a for a, m in world.state['mobs'].items() if m['point_id'] == key and m['alive']), None)

        def kill(key, flow):
            target = relocate(key)
            self.assertIsNotNone(target)
            maximum = world.state['mobs'][target]['hp'][1]
            self.assertGreater(maximum, 10000)
            world.state['mobs'][target]['hp'] = world.entries[key]['hp'] = (1, maximum)
            skill = 17100001
            cast = cast_request(skill, flow, target, actor=actor)
            opening = c.handle_request(0x172, cast)
            self.assertIn(0x15f, list(map(opcode, opening)), base.events[-6:])
            clock.now += 10
            packets = opening + c.poll_replies() + c.poll_replies()
            self.assertIn(0x533, list(map(opcode, packets)), base.events[-8:])
            self.assertEqual(c.handle_request(0x172, cast), [])
            return target, packets

        first, packets = kill(keys[0], 701)
        self.assertIn(0x138b, list(map(opcode, packets)))
        self.assertEqual(store.state.social['brewing']['rotation']['rounds'][pirate_wave], [1, 0, False])
        self.assertEqual(store.state.world_experience['pending'], [])
        origin = c.instances.context['origin']['map_id']
        c.handle_request(0x4e2f, request(0x4e2f, actor, bytes(4)))
        c.handle_request(0xd47, request(0xd47, actor, struct.pack('>III', origin, 0, 0)))
        self.assertNotIn(first, world.visible)
        c.handle_request(ENTER_HOME_REQ, request(ENTER_HOME_REQ, actor, b'\1'))
        c.handle_request(0xd47, request(0xd47, actor, struct.pack('>III', 250014, 0, 0)))
        self.assertIsNone(relocate(keys[0]))

        for index, key in enumerate(keys[1:9], 702):
            kill(key, index)
        with patch.object(store, '_deliver', side_effect=PurchaseError('Bag is full')):
            kill(keys[9], 710)
            self.assertEqual(store.state.social['brewing']['rotation']['rounds'][pirate_wave][::2], [10, False])
            self.assertEqual(store.state.social['brewing']['rounds'], 0)
        loaded = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        self.assertEqual(loaded.state.social['brewing'], store.state.social['brewing'])
        store._commit(copy.deepcopy(store.state))
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertNotIn(0x6cd, list(map(opcode, c.poll_replies())))
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(store.state.social['brewing']['rotation']['rounds'][pirate_wave][::2], [10, False])
        mono[0] += 1
        paid = c.poll_replies()
        self.assertIn(0x6cd, list(map(opcode, paid)))
        self.assertEqual(store.state.social['brewing']['rounds'], 1)
        self.assertEqual(store.state.wallets['bound_silver'], 500000)
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == WINE), 1)
        self.assertNotIn(0x6cd, list(map(opcode, c.poll_replies())))
        now[0] = expiry
        self.assertIsNone(relocate(keys[0]))
        now[0] += 4 * 900
        fresh = relocate(keys[0])
        self.assertIsNotNone(fresh)
        self.assertNotEqual(fresh, first)

    def test_tenth_distinct_guild_completion_rotates_the_live_target(self):
        from native_role_store import save_roles
        from role_appearance_store import store_path
        base, actor, store, now, mono, _ = self.setup_home()
        c = base.session
        activity = c.family_brewing
        c.poll_replies()
        old = activity.wave
        family, week = activity.scope[1:]
        roles = [c.role]
        for index in range(1, 10):
            peer = dict(c.role, actor_id=actor + index, name=f'完成成员{index}')
            roles.append(peer)
            other = PurchaseStore(store_path(base.root, peer['actor_id']), peer['actor_id'], store.policies,
                                  wall_clock=store.wall_clock, mono_clock=store.mono_clock)
            other.state.social.update(alliance_id=5, family_id=family, joined_at=week)
            progress = family_brewing_state.initial(week)
            progress['rotation']['rounds'][old.key] = [10, old.start + 1000 + index, True]
            other.state.social['brewing'] = progress
            other._commit(other.state)
        save_roles(base.root / 'offline_roles.json', roles)
        proposed = copy.deepcopy(store.state)
        progress = family_brewing_state.initial(week)
        progress['rotation']['rounds'][old.key] = [9, 0, False]
        progress['rotation']['ready_round'] = old.key
        proposed.social['brewing'] = progress
        store._commit(proposed)
        mono[0] += 1
        key, x, y, layer, _ = activity.rules['2410003']['points'][0]
        base.terrain.pos = (x, y, 1000, layer)
        refreshed = c.poll_replies()
        panel = next(p for p in refreshed if opcode(p) == 0x138b)
        self.assertEqual(struct.unpack_from('>i', panel, 24 + 15 * 4)[0], 9)
        query, scene, points = next(row for row in base.terrain.calls if row[0] == activity.query)
        base.terrain.results[query] = dict(scene=scene, points=[dict(**p, ok=True, physical_z=1000) for p in points])
        c.poll_replies()
        rid = activity.visible[str(key)]
        click = request(entity.ACTIVATE_REQ, actor, struct.pack('>iQQ', 1, rid, actor))
        self.assertIn(0x15f, list(map(opcode, c.handle_request(entity.ACTIVATE_REQ, click))))
        mono[0] += 3
        now[0] += 3
        finished = c.poll_replies()
        self.assertEqual(activity.wave.kind, '2410001')
        self.assertEqual(activity.wave.start, int(now[0] * 1000))
        self.assertEqual(activity.wave.end, activity.wave.start + family_brewing_state.WAVE_MS)
        self.assertIn(old.key, activity.early)
        self.assertNotIn(str(key), activity.visible)
        self.assertIn(0x6cd, list(map(opcode, finished)))
        self.assertEqual(store.state.social['brewing']['rounds'], 1)
        self.assertFalse(c.handle_request(entity.ACTIVATE_REQ, click))
        self.assertEqual(c.social.brewing_rotation(family, week, int(now[0] * 1000)), (activity.wave, activity.early))

    def test_early_round_compensates_an_enrolled_actor_once(self):
        base, actor, store, now, _, _ = self.setup_home()
        c = base.session
        activity = c.family_brewing
        c.poll_replies()
        old = activity.wave
        family, week = activity.scope[1:]
        now_ms = int(now[0] * 1000)
        histories = []
        for index in range(10):
            progress = family_brewing_state.initial(week)
            finish = progress['rotation']['rounds']
            finish[old.key] = [10, now_ms + index, True]
            if index == 0:
                finish[f'{family + 1:016x}.{old.start}'] = [10, now_ms, True]
            histories.append(progress)
        proposed = copy.deepcopy(store.state)
        personal = proposed.social['brewing']
        partial = personal['rotation']['rounds']
        timeout_key = f'{family:016x}.{week * 1000 + 1}'
        partial[timeout_key] = [1, 0, False]
        self.assertEqual(partial[old.key], [0, 0, False])
        store._commit(proposed)
        current, early = family_brewing_state.rotation(family, week, now_ms + 8, histories)
        self.assertEqual(current.finishers, 9)
        self.assertEqual(early, set())
        now[0] += 1
        with patch.object(c.social, 'brewing_rotation', side_effect=lambda *a: family_brewing_state.rotation(*a, histories)):
            activity.next_rotation = 0
            paid = c.poll_replies()
            self.assertIn(0x6cd, list(map(opcode, paid)))
            self.assertNotIn(0x6cd, list(map(opcode, c.poll_replies())))
        saved = store.state.social['brewing']
        self.assertEqual(saved['rounds'], 1)
        self.assertEqual(saved['rotation']['rounds'][old.key], [0, 0, True])
        self.assertEqual(saved['rotation']['rounds'][timeout_key], [1, 0, False])
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == WINE), 1)

    def test_schema55_social_state_loads_without_rewriting(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'save.json'
            policies = {WINE: ItemPolicy('normal', 9999)}
            store = PurchaseStore(path, 123, policies, initial_items=[NormalItem(WINE, 1, 1, 0)])
            store._commit(store.state)
            doc = json.loads(path.read_bytes())
            doc['version'] = 55
            doc.pop('wardrobe_achievements', None)
            doc['social'].pop('brewing')
            doc['social'].pop('wine_scores')
            original = json.dumps(doc).encode()
            path.write_bytes(original)
            cold = PurchaseStore(path, 123, policies)
            self.assertEqual(cold.state.social['brewing'], family_brewing_state.initial())
            self.assertEqual(cold.state.social['wine_scores'], {})
            self.assertEqual(path.read_bytes(), original)
            doc['version'] = 56
            previous = dict(week=week_start(store.wall_clock()), rounds=2,
                            counts={'2410003': 4, family_brewing_state.PIRATE: 10}, ready_at={})
            doc['social']['brewing'] = previous
            original = json.dumps(doc).encode()
            path.write_bytes(original)
            cold = PurchaseStore(path, 123, policies)
            self.assertEqual(cold.state.social['brewing'], dict(previous, rotation={'ready_round': '', 'rounds': {}}))
            self.assertEqual(path.read_bytes(), original)

    def test_native_drunk_summon_and_shared_damage_survive_a_brewing_rotation(self):
        self._check_drunk_battle_and_award(quick=False)

    def test_drunk_quick_clear_panel_and_bound_boxes_with_retries(self):
        self._check_drunk_battle_and_award(quick=True)

    def setup_cross_home(self):
        from native_mall import INITIAL_WALLETS
        from native_role_store import save_roles
        from role_appearance_store import store_path
        base, actor, store, now, _, _ = self.setup_home()
        c = base.session
        own = store.state.social['owned_family']
        peer = dict(c.role, actor_id=actor + 1, name='松风帮主')
        target = dict(own, id=own['id'] + 1, leader=peer['actor_id'], name='松风', level=2)
        other = PurchaseStore(store_path(base.root, peer['actor_id']), peer['actor_id'], store.policies,
                              initial_powers=store.state.powers, initial_wallets=INITIAL_WALLETS,
                              wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        save_roles(base.root / 'offline_roles.json', [c.role, peer])
        proposed = copy.deepcopy(other.state)
        proposed.social.update(alliance_id=target['alliance'], family_id=target['id'],
                               joined_at=target['created_at'], owned_family=target)
        other._commit(proposed)
        return base, actor, store, now, other, target, peer

    def test_drunk_cross_family_list_native_packet_and_active_targets(self):
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        base, actor, store, now, other, target, peer = self.setup_cross_home()
        c = base.session
        own = store.state.social['owned_family']

        started = int(now[0])
        own_state = copy.deepcopy(store.state)
        own_state.social['drunk_challenge']['summon'] = dict(family=own['id'], started=started,
                                                           tier=1, level=c.role['level'], request='a' * 64)
        store._commit(own_state)

        mid = drunk_wire.CHALLENGE_LIST_REQ

        def list_targets(*, status=0, cost=1_000_000):
            saved = store.path.read_bytes(), other.path.read_bytes()
            raw = request(mid, actor, b'\xfe')
            packet, = c.handle_request(mid, raw)
            self.assertEqual(opcode(packet), drunk_wire.CHALLENGE_LIST_RSP)
            proc = CPU(packet[12:])
            self.assertEqual(proc.run(0x39f7040), (0, len(packet) - 12))
            self.assertEqual(struct.unpack('<iiQ32sI', proc.bytes(OUTPUT, 0x34)),
                             (status, cost, 0, bytes(32), 0))
            self.assertEqual((store.path.read_bytes(), other.path.read_bytes()), saved)
            rows = []
            for i in range(proc.read(OUTPUT + 0x34, 4)):
                row = OUTPUT + 0x38 + i * 48
                fid, level, name = struct.unpack('<Qi32s', proc.bytes(row, 44))
                rows.append((fid, level, name.split(b'\0', 1)[0].decode()))
            return rows

        self.assertEqual(list_targets(), [])
        for caller, body in ((actor + 1, b'\0'), (actor, b''), (actor, b'\0\0')):
            self.assertEqual(c.handle_request(mid, request(mid, caller, body)), [])

        proposed = copy.deepcopy(other.state)
        encounter = proposed.social['drunk_challenge']
        encounter['summon'] = summon = dict(family=target['id'], started=started + 1,
                                            tier=1, level=peer['level'], request='b' * 64)
        other._commit(proposed)
        self.assertEqual(list_targets(), [])
        now[0] = summon['started']
        self.assertEqual(list_targets(), [(target['id'], target['level'], target['name'])])
        now[0] = summon['started'] + drunk_state.STAY_SECONDS
        self.assertEqual(list_targets(), [])
        now[0] = summon['started'] + 10
        _, definition = drunk_state.materialize(summon['tier'], summon['level'])
        encounter['damage'][drunk_state.token(summon)] = [definition['hp'], 0]
        other._commit(proposed)
        self.assertEqual(list_targets(), [])
        c.scene_ready = False
        self.assertEqual(list_targets(status=-52371, cost=0), [])

    def test_cross_family_crop_visit_private_pick_protection_and_mail(self):
        from actor_activity_state import day_start
        import family_farm as farm
        from native_role_store import save_roles
        from role_appearance_store import store_path

        base, actor, store, now, other, target, host_role = self.setup_cross_home()
        visitor = base.session
        host = target['id']
        home = store.state.social['family_id']
        now[0] = day_start(now[0]) + 12*farm.HOUR
        ripe_planting = now[0] - farm.TODDLER_SECONDS - farm.GROW_SECONDS
        host_peer = dict(host_role, actor_id=host_role['actor_id']+1, name='松风帮众')
        save_roles(base.root/'offline_roles.json', [visitor.role, host_role, host_peer])
        peer_store = PurchaseStore(store_path(base.root, host_peer['actor_id']), host_peer['actor_id'],
                                   store.policies, wall_clock=store.wall_clock)
        draft = copy.deepcopy(peer_store.state)
        draft.social.update(alliance_id=target['alliance'], family_id=host, joined_at=target['created_at'])
        peer_store._commit(draft)

        cedar, cherry = 40101301, 40101101
        blue, green, protected, child = (0x6700000000000000+i for i in range(1, 5))
        ids = {rid: f'{rid:016x}' for rid in (blue, green, protected, child)}
        draft = copy.deepcopy(other.state)
        hosted = draft.social['owned_family']
        hosted['tech'] = {'55': [1, 0, 0]}
        view, young_view = [plot for plot in farm.open_plots(hosted) if farm.plots()[plot][0] == 1][:2]

        def crop(rid, seed, owner, plot, slot, *, gathered=0, blue_quality=False, planting=ripe_planting):
            row = dict(seed=seed, owner=owner, plot=plot, slot=slot, planted=planting, gathered=gathered)
            if blue_quality:
                health = 0
                row['care'] = []
                for start, _, event in farm.care_events(ids[rid], planting):
                    row['care'].append(start)
                    health += farm.HEALTH_BY_EVENT[event]
                    if farm.quality(health) == 1:
                        break
                self.assertEqual(farm.quality(health), 1)
            return row

        hosted[farm.LEDGER] = {
            ids[blue]: crop(blue, cedar, host_role['actor_id'], 415, 0, blue_quality=True),
            ids[green]: crop(green, cherry, host_role['actor_id'], view, 0),
            ids[protected]: crop(protected, cedar, host_peer['actor_id'], 415, 1, blue_quality=True, gathered=2),
            ids[child]: crop(child, cherry, host_peer['actor_id'], young_view, 0, planting=now[0]-2*farm.HOUR),
        }
        summon = dict(family=host, started=now[0], tier=1, level=host_role['level'], request='b'*64)
        draft.social['drunk_challenge']['summon'] = summon
        other._commit(draft)
        draft = copy.deepcopy(store.state)
        draft.wallets['bound_silver'] = 16_000_000
        store._commit(draft)

        def send(mid, body, sequence=87, owner=actor):
            data = bytearray(request(mid, owner, body))
            struct.pack_into('>I', data, 12, sequence)
            return visitor.handle_request(mid, bytes(data))

        def near(plot):
            base.terrain.pos = tuple(round(num) for num in farm.plots()[plot][4:7]) + (0,)

        def pick(rid, seed, sequence=87):
            body = struct.pack('>QiB', rid, seed, farm.FAMILY)
            native = CPU(body)
            self.assertEqual(native.run(0x39910e0), (0, len(body)))
            return send(farm.STEAL_REQ, body, sequence)

        def result(packets):
            wire, = [p for p in packets if opcode(p) == farm.STEAL_RSP]
            cpu = CPU(wire[12:])
            self.assertEqual(cpu.run(0x38f6bb0), (0, len(wire)-12))
            self.assertEqual(cpu.read(OUTPUT, 8), actor)
            return struct.unpack_from('>i', wire, 20)[0]

        near(415)
        self.assertEqual(result(pick(blue, cedar)), -1)
        detail = struct.pack('>iiQB', 11, 1, blue, farm.FAMILY)
        empty, = send(farm.DETAIL_REQ, detail)
        self.assertEqual(struct.unpack_from('>ii', empty, 12), (11, 0))
        admitted = send(drunk_wire.CHALLENGE_REQ, struct.pack('>Q', host))
        response, = [p for p in admitted if opcode(p) == drunk_wire.CHALLENGE_RSP]
        self.assertEqual(struct.unpack_from('>iQ', response, 12), (0, host))
        self.assertEqual(result(pick(blue, cedar)), -1)

        loaded = send(0xd47, struct.pack('>III', farm.MAP, 0, 0))
        opened, = [p for p in loaded if opcode(p) == farm.OPEN_BC]
        cpu = CPU(opened[12:])
        self.assertEqual(cpu.run(0x39c09d0), (0, len(opened)-12))
        self.assertEqual(cpu.read(OUTPUT, 4), len(farm.open_plots(hosted)))
        visible, = send(farm.DETAIL_REQ, detail)
        self.assertEqual(struct.unpack_from('>ii', visible, 12), (11, 1))
        self.assertEqual(visible[28:36], struct.pack('>Q', blue))
        bag = struct.pack('>Q5i', farm.farm_rid(host, 415), farm.FAMILY, 415, 0, 2, 0)
        planted, = [p for p in send(farm.PLANT_REQ, bag) if opcode(p) == farm.PLANT_RSP]
        self.assertEqual(struct.unpack_from('>i', planted, 12)[0], -1)
        self.assertEqual(send(farm.STEAL_REQ, struct.pack('>QiB', blue, cedar, farm.FAMILY), owner=host_role['actor_id']), [])

        near(view)
        self.assertEqual(result(pick(green, cherry)), -1)
        near(415)
        self.assertEqual(result(pick(protected, cedar)), -1)
        spoofed = send(farm.HARVEST_REQ, struct.pack('>BQiB', 1, blue, cedar, farm.FAMILY))
        refused, = [p for p in spoofed if opcode(p) == farm.HELP_HARVEST_RSP]
        self.assertEqual(struct.unpack_from('>i', refused, 20)[0], -1)
        packets = pick(blue, cedar)
        self.assertEqual(result(packets), 0)
        update, = [p for p in packets if opcode(p) == farm.CROP_BC]
        cpu = CPU(update[12:])
        self.assertEqual(cpu.run(0x39bd1a0), (0, len(update)-12))
        self.assertEqual(cpu.read(OUTPUT+0x95, 1), 1)
        self.assertEqual(cpu.read(OUTPUT+0x96, 8), actor)
        self.assertEqual(result(pick(blue, cedar)), 0)
        self.assertEqual(result(pick(blue, cedar, 88)), -1)
        row = other.state.social['owned_family'][farm.LEDGER][ids[blue]]
        self.assertEqual((row['gathered'], row['thieves']), (1, [actor]))
        self.assertEqual(store.state.achievements.get('counters', {}).get('1646', 0), 0)
        self.assertEqual({i.template_id: i.count for i in store.state.items if i.template_id in (40102062, 40102080)},
                         {40102062: 1, 40102080: 1})
        mail_key, = other.state.social[farm.MAIL]
        self.assertTrue(other.state.social[farm.MAIL][mail_key]['stolen'])
        self.assertEqual(other.state.social[farm.MAIL][mail_key]['harvest'], [cedar, 1])

        near(young_view)
        planting = hosted[farm.LEDGER][ids[child]]['planted']
        _, active = farm.care_state(ids[child], hosted[farm.LEDGER][ids[child]], now[0])
        self.assertIsNotNone(active, planting)
        care = next(mid for mid, event in farm.CARE_REQUESTS.items() if event == active[1])
        cared, = [p for p in send(care, struct.pack('>BQiB', 1, child, cherry, farm.FAMILY)) if opcode(p) == care+2]
        self.assertEqual(struct.unpack_from('>i', cared, 20)[0], 0)
        notice, = peer_store.state.social[farm.MAIL].values()
        self.assertIsNone(notice['harvest'])

        quitting = send(drunk_wire.CHALLENGE_QUIT_REQ, b'\0', 88)
        self.assertIn(drunk_wire.CHALLENGE_QUIT_RSP, list(map(opcode, quitting)))
        send(0xd47, struct.pack('>III', farm.MAP, 0, 0), 88)
        self.assertEqual(visitor.instances.context['id'], home)
        near(415)
        self.assertEqual(result(pick(blue, cedar, 89)), -1)

        base.terrain = type(base.terrain)()
        host_session = base.fresh()
        base.login(host_session)
        base.select(host_session, host_role)
        host_store = host_session.active[2].store
        host_store.wall_clock = store.wall_clock
        mail_id = int(mail_key, 16)
        claim = struct.pack('>iQQi', mail_wire.MAIL_SOURCE, 0, mail_id, mail_wire.CLAIM_ITEMS)
        claimed, = [p for p in host_session.handle_request(mail_wire.CLAIM_REQ,
            request(mail_wire.CLAIM_REQ, host_role['actor_id'], claim)) if opcode(p) == mail_wire.CLAIM_RSP]
        self.assertEqual(struct.unpack_from('>Qi', claimed, 12), (mail_id, 0))
        self.assertEqual({i.template_id: i.count for i in host_store.state.items if i.template_id in (40102059, 40102080)},
                         {40102059: 1, 40102080: 1})

    def test_drunk_cross_family_visit_payment_combat_and_return(self):
        from types import SimpleNamespace
        from native_family import active_home
        from native_travel import Travel
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        base, actor, store, now, other, target, peer = self.setup_cross_home()
        c = base.session
        own = c.instances.context['id']
        host = target['id']
        summon = dict(family=host, started=int(now[0]), tier=1, level=peer['level'], request='b' * 64)
        proposed = copy.deepcopy(other.state)
        proposed.social['drunk_challenge']['summon'] = summon
        other._commit(proposed)
        host_save = other.path.read_bytes()

        def silver(amount):
            proposed = copy.deepcopy(store.state)
            proposed.wallets['bound_silver'] = amount
            store._commit(proposed)

        def native(mid, body, tick):
            raw = bytearray(request(mid, actor, body))
            struct.pack_into('>I', raw, 12, tick)
            return c.handle_request(mid, bytes(raw))

        def join(tick, family=host):
            return native(drunk_wire.CHALLENGE_REQ, struct.pack('>Q', family), tick)

        def quit(tick):
            return native(drunk_wire.CHALLENGE_QUIT_REQ, b'\0', tick)

        def result(packets, mid=drunk_wire.CHALLENGE_RSP):
            return next(p for p in packets if opcode(p) == mid)[12:]

        def loaded():
            return c.handle_request(0xd47, request(0xd47, actor, struct.pack('>III', 250014, 0, 0)))

        def visits():
            return store.state.social['drunk_challenge']['visits']

        silver(900_000)
        self.assertEqual(struct.unpack('>iQ', result(join(90))), (-120008, 0))
        self.assertEqual(struct.unpack('>iQ', result(join(91, own))), (-52369, 0))
        self.assertEqual((len(visits()), store.state.wallets['bound_silver']), (0, 900_000))
        silver(16_000_000)
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(struct.unpack('>iQ', result(join(92))), (-120008, 0))
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(active_home(c), own)

        self.assertEqual(struct.unpack('>iQ', result(join(93))), (0, host))
        self.assertEqual(join(93), [])
        self.assertEqual((len(visits()), store.state.wallets['bound_silver']), (1, 15_000_000))
        self.assertEqual(store.state.travel['pending']['costs'], {'bound_silver': 1_000_000})
        self.assertIsNone(c.family_drunk.active_visit())

        clone_path = base.root / 'drunk_pending_reload.mall.json'
        clone_path.write_bytes(store.path.read_bytes())
        clone = PurchaseStore(clone_path, actor, store.policies, wall_clock=store.wall_clock)
        disconnected = SimpleNamespace(actor=actor, store=clone, _restore=lambda: None)
        Travel(disconnected, c.role, 'reconnect', lambda *_args, **_facts: None,
               c.transfer_scene, c.travel.location)
        self.assertEqual(clone.state.wallets['bound_silver'], 16_000_000)
        self.assertEqual(clone.state.social['drunk_challenge']['visits'], {})
        self.assertIsNone(clone.state.travel['pending'])

        c.travel.deadline = c.travel.clock()
        self.assertIn(0x3fd, list(map(opcode, c.poll_replies())))
        self.assertEqual((len(visits()), store.state.wallets['bound_silver']), (0, 16_000_000))
        loaded()
        self.assertEqual(active_home(c), own)

        self.assertEqual(struct.unpack('>iQ', result(join(94))), (0, host))
        admission_time = int(now[0])
        now[0] += 7
        loaded()
        context = c.family_drunk.active_visit()
        self.assertEqual(context['id'], host)
        self.assertEqual(context['created'], admission_time + 7)
        self.assertEqual(visits()[context['admission']]['at'], admission_time)
        self.assertIsNone(active_home(c))
        world = c.world_mobs
        self.assertIsNone(world.family_scope)
        self.assertEqual(world.drunk_scope, (world.scene, host))
        point, definition = drunk_state.materialize(summon['tier'], summon['level'])
        point_key = str(point['point_id'])
        self.assertEqual(list(world.points), [point_key])
        base.terrain.pos = (point['x'] - 100, point['y'], 1000, point['layer'])
        packets = c.poll_replies()
        self.assertIn((actor, 70001), [struct.unpack('>Qi', p[12:]) for p in packets if opcode(p) == 0x1391])
        query, scene, points = next(row for row in base.terrain.calls if row[0] == world.pending)
        base.terrain.results[query] = dict(scene=scene, points=[dict(**p, ok=True, physical_z=1000, wire_z=500)
                                                              for p in points])
        self.assertIn(0x58d, list(map(opcode, c.poll_replies())))
        mob = world.entries[point_key]['actor']
        clock, _, _ = base.combat_clock()
        world.rng = random.Random(21)
        swing = cast_request(17100001, 801, mob, actor=actor)
        accepted = c.handle_request(0x172, swing)
        self.assertIn(0x15f, list(map(opcode, accepted)), base.events[-10:])
        clock.now += 10
        c.poll_replies()
        c.poll_replies()
        hit = visits()[context['admission']]['damage'][0]
        self.assertGreater(hit, 0)
        self.assertEqual(visits()[context['admission']]['early'], hit)
        self.assertEqual(c.social.drunk_encounter(host)[1][actor][0], hit)
        self.assertEqual(world.entries[point_key]['hp'][0], definition['hp'] - hit)
        self.assertEqual(store.state.social['drunk_challenge']['damage'], {})

        packet, = native(drunk_wire.DAMAGE_REQ, struct.pack('>Q', host), 95)
        proc = CPU(packet[12:])
        self.assertEqual(proc.run(0x39f69b0), (0, len(packet) - 12))
        self.assertEqual(proc.read(OUTPUT + 0x4e1c, 1), 1)
        self.assertEqual(proc.read(OUTPUT + 0x4e1d, 8), actor)
        self.assertEqual(proc.read(OUTPUT + 0x4e1d + 0x54, 8), hit)
        clock.now += 10
        self.assertEqual(result(quit(96), drunk_wire.CHALLENGE_QUIT_RSP), bytes(4))
        loaded()
        self.assertEqual(active_home(c), own)
        self.assertEqual(struct.unpack('>iQ', result(join(97))), (-52367, 0))

        now[0] += 11
        self.assertEqual(struct.unpack('>iQ', result(join(98, host + 1))), (-52368, 0))
        packet, = native(drunk_wire.CHALLENGE_LIST_REQ, b'\0', 99)
        self.assertEqual(struct.unpack_from('>iiQ', packet, 12), (0, 5_000_000, host))
        self.assertEqual(struct.unpack('>iQ', result(join(100))), (0, host))
        loaded()
        self.assertEqual(result(quit(101), drunk_wire.CHALLENGE_QUIT_RSP), bytes(4))
        loaded()
        now[0] += 11
        self.assertEqual(struct.unpack('>iQ', result(join(102))), (0, host))
        now[0] += 8
        loaded()
        self.assertEqual((len(visits()), store.state.wallets['bound_silver']), (3, 0))
        now[0] += drunk_state.STAY_SECONDS - 8
        self.assertNotIn(drunk_wire.CHALLENGE_QUIT_RSP, list(map(opcode, c.poll_replies())))
        now[0] += 8
        self.assertIn(drunk_wire.CHALLENGE_QUIT_RSP, list(map(opcode, c.poll_replies())))
        loaded()
        self.assertEqual(active_home(c), own)
        self.assertEqual(struct.unpack('>iQ', result(join(103))), (-52372, 0))
        self.assertEqual(other.path.read_bytes(), host_save)

        reopened = base.fresh()
        base.login(reopened)
        base.select(reopened, c.role)
        saved = reopened.active[2].store.state
        self.assertEqual(saved.social['drunk_challenge']['visits'], visits())
        self.assertEqual(saved.wallets['bound_silver'], 0)
        self.assertIsNone(saved.travel['instance'])

    def test_drunk_cross_family_capacity_counts_live_and_loading_connections(self):
        import socket
        from native_family import HOME_MAP
        from native_raid_team import RaidTeam, Registry

        base, actor, store, now, other, target, peer = self.setup_cross_home()
        c = base.session
        host = target['id']
        proposed = copy.deepcopy(other.state)
        proposed.social['drunk_challenge']['summon'] = dict(family=host, started=int(now[0]), tier=1,
                                                           level=peer['level'], request='b' * 64)
        other._commit(proposed)
        proposed = copy.deepcopy(store.state)
        proposed.wallets['bound_silver'] = 1_000_000
        store._commit(proposed)

        def connected():
            owner, client = socket.socketpair()
            self.addCleanup(owner.close)
            self.addCleanup(client.close)
            return owner

        registry = Registry()
        c.connection = connected()
        c.team = RaidTeam(registry, c, lambda *_args, **_facts: None)
        self.addCleanup(c.team.detach)
        for rid, family, ready in ((peer['actor_id'], host, True), (actor + 2, host, False),
                                   (actor + 3, host + 1, True)):
            connection = connected()
            member = dict(c.team_member(), actor=rid, instance=family)
            registry.register(rid, f'session-{rid}', connection, member, scene='test-scene', ready=ready)
            if not ready:
                loading = connection

        mid = drunk_wire.CHALLENGE_REQ
        def result(tick=87):
            raw = bytearray(request(mid, actor, struct.pack('>Q', host)))
            struct.pack_into('>I', raw, 12, tick)
            packets = c.handle_request(mid, bytes(raw))
            return struct.unpack('>iQ', next(p for p in packets if opcode(p) == drunk_wire.CHALLENGE_RSP)[12:])

        self.assertEqual(drunk_state.CROSS_CAPACITY, 150)
        with patch.object(drunk_state, 'CROSS_CAPACITY', 2):
            saved = store.path.read_bytes()
            self.assertEqual(registry.scene_population(HOME_MAP, host), 2)
            self.assertEqual(result(), (-52373, 0))
            self.assertEqual(store.path.read_bytes(), saved)
            loading.close()
            self.assertEqual(registry.scene_population(HOME_MAP, host), 1)
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
                self.assertEqual(result(), (-120008, 0))
            self.assertEqual(registry.scene_population(HOME_MAP, host), 1)
            self.assertEqual(result(), (0, host))
            self.assertEqual(registry.scene_population(HOME_MAP, host), 2)
            self.assertEqual(registry.scene_population(HOME_MAP, c.instances.context['drunk_visit']['home']), 0)
            c.travel.deadline = c.travel.clock()
            self.assertIn(0x3fd, list(map(opcode, c.poll_replies())))
            self.assertEqual(registry.scene_population(HOME_MAP, host), 1)
            self.assertEqual(store.state.wallets['bound_silver'], 1_000_000)
            self.assertEqual(store.state.social['drunk_challenge']['visits'], {})
            load = request(0xd47, actor, struct.pack('>III', HOME_MAP, 0, 0))
            c.handle_request(0xd47, load)

            now[0] += drunk_state.STAY_SECONDS - 1
            self.assertEqual(result(88), (0, host))
            now[0] += 1
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
                self.assertEqual(c.handle_request(0xd47, load), [])
            self.assertEqual(registry.scene_population(HOME_MAP, host), 2)
            self.assertEqual(store.state.wallets['bound_silver'], 0)
            self.assertIn(0x3fd, list(map(opcode, c.handle_request(0xd47, load))))
            self.assertEqual(registry.scene_population(HOME_MAP, host), 1)
            self.assertEqual(store.state.wallets['bound_silver'], 1_000_000)
            self.assertEqual(store.state.social['drunk_challenge']['visits'], {})

    def test_drunk_cross_family_team_uses_each_members_scene_and_weekly_limits(self):
        import socket
        from native_family import HOME_MAP
        from native_mall import INITIAL_WALLETS
        from native_raid_team import RaidTeam, Registry
        from native_role_store import save_roles
        from role_appearance_store import store_path

        base, actor, store, now, other, target, peer = self.setup_cross_home()
        c = base.session
        own, host = c.instances.context['id'], target['id']
        now[0] += 50
        started = int(now[0])
        proposed = copy.deepcopy(other.state)
        proposed.social['drunk_challenge']['summon'] = dict(family=host, started=started, tier=1,
                                                           level=peer['level'], request='b' * 64)
        other._commit(proposed)
        friend = dict(c.role, actor_id=actor + 2, name='组队验证')
        save_roles(base.root / 'offline_roles.json', [c.role, peer, friend])
        friend_store = PurchaseStore(store_path(base.root, friend['actor_id']), friend['actor_id'], store.policies,
                                     initial_powers=store.state.powers, initial_wallets=INITIAL_WALLETS,
                                     wall_clock=store.wall_clock)
        friend_state = copy.deepcopy(friend_store.state)
        friend_state.social.update(alliance_id=target['alliance'], family_id=host, joined_at=started)
        friend_store._commit(friend_state)
        registry = Registry()
        c.connection, local_client = socket.socketpair()
        friend_socket, friend_client = socket.socketpair()
        for connection in (c.connection, local_client, friend_socket, friend_client):
            self.addCleanup(connection.close)
        c.team = RaidTeam(registry, c, lambda *_args, **_facts: None)
        self.addCleanup(c.team.detach)
        leader = c.team.lease
        member = dict(c.team_member(), actor=friend['actor_id'], name=friend['name'], instance=host)
        lease = registry.register(friend['actor_id'], 'friend', friend_socket, member, scene='friend-scene', ready=True)
        registry.create(leader)
        registry.invite(leader, lease.actor)
        registry.answer(lease, registry.pending(lease)[0]['token'], True)

        mid = drunk_wire.CHALLENGE_REQ
        raw = request(mid, actor, struct.pack('>Q', host))
        saved = store.path.read_bytes()

        def error():
            packets = c.handle_request(mid, raw)
            result = next(p for p in packets if opcode(p) == drunk_wire.CHALLENGE_RSP)
            self.assertEqual(store.path.read_bytes(), saved)
            return struct.unpack_from('>i', result, 12)[0]

        self.assertEqual(error(), -52370)
        friend_state.social['family_id'] = own
        friend_store._commit(friend_state)
        self.assertEqual(error(), -52374)
        registry.publish(lease, dict(member, instance=own), scene='friend-scene', ready=False)
        self.assertEqual(error(), -52371)
        registry.publish(lease, dict(member, instance=own), scene='friend-scene', ready=True)
        registry.change_type(leader, 2)
        self.assertEqual(error(), -52365)
        registry.change_type(leader, 1)

        visits = friend_state.social['drunk_challenge']['visits']
        earlier = started - 11
        visits['c' * 64] = dict(encounter=f'{host + 1:016x}.{earlier}', home=own, at=earlier, damage=[0, 0], early=0)
        friend_store._commit(friend_state)
        self.assertEqual(error(), -52368)
        visits.clear()
        for index, elapsed in enumerate((11, 22, 33)):
            earlier = started - elapsed
            visits[str(index) * 64] = dict(encounter=f'{host:016x}.{earlier}', home=own, at=earlier,
                                          damage=[0, 0], early=0)
        friend_store._commit(friend_state)
        self.assertEqual(error(), -52372)
        visits.clear()
        friend_store._commit(friend_state)
        with patch.object(drunk_state, 'CROSS_CAPACITY', 1):
            self.assertEqual(error(), -52373)
        self.assertEqual(error(), -120008)
        self.assertEqual(registry.scene_population(HOME_MAP, own), 2)

    def test_drunk_party_reserves_on_each_owner_and_commits_after_all_loads(self):
        from concurrent.futures import ThreadPoolExecutor
        from types import SimpleNamespace
        import socket
        from career_session import create_career_handlers
        from native_family import HOME_MAP, active_home
        from native_mall import INITIAL_WALLETS
        from native_raid_team import RaidTeam, Registry
        from native_role_store import save_roles
        from native_travel import Travel
        from role_appearance_store import store_path

        base, actor, store, now, host_store, target, host_role = self.setup_cross_home()
        leader = base.session
        own, host = leader.instances.context['id'], target['id']
        started = int(now[0])
        draft = copy.deepcopy(host_store.state)
        draft.social['drunk_challenge']['summon'] = dict(family=host, started=started, tier=1,
                                                        level=host_role['level'], request='b' * 64)
        host_store._commit(draft)
        draft = copy.deepcopy(store.state)
        draft.wallets['bound_silver'] = 2_000_000
        store._commit(draft)
        friend_role = dict(leader.role, actor_id=actor + 2, name='跨帮队友')
        friend_id = friend_role['actor_id']
        save_roles(base.root / 'offline_roles.json', [leader.role, host_role, friend_role])
        seed = PurchaseStore(store_path(base.root, friend_id), friend_id, store.policies,
                             initial_powers=store.state.powers, initial_wallets=INITIAL_WALLETS,
                             wall_clock=store.wall_clock)
        draft = copy.deepcopy(seed.state)
        draft.social.update(alliance_id=target['alliance'], family_id=own, joined_at=started)
        draft.wallets['bound_silver'] = 20
        seed._commit(draft)
        deadline = [100.0]
        registry = Registry(clock=lambda: deadline[0])
        leader.connection, leader_client = socket.socketpair()
        friend_connection, friend_client = socket.socketpair()
        for connection in (leader.connection, leader_client, friend_connection, friend_client):
            self.addCleanup(connection.close)
        leader.team = RaidTeam(registry, leader, lambda *args, **facts: None)
        self.addCleanup(leader.team.detach)
        owner = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(owner.shutdown)

        def on_friend(fn, *args):
            return owner.submit(fn, *args).result(timeout=30)

        load = 0xd47

        def loaded(session, rid, map_id=HOME_MAP):
            return session.handle_request(load, request(load, rid, struct.pack('>III', map_id, 0, 0)))

        def attach_friend():
            terrain = fixtures.Terrain()
            terrain.deactivate = lambda: None
            session, = create_career_handlers(fixtures.CANDIDATE, lambda *args, **facts: None, terrain=terrain)
            base.login(session)
            base.select(session, friend_role)
            session.active[2].store.wall_clock = store.wall_clock
            loaded(session, friend_id, friend_role['map_id'])
            session.handle_request(ENTER_HOME_REQ, request(ENTER_HOME_REQ, friend_id, b'\0'))
            loaded(session, friend_id)
            session.connection = friend_connection
            session.team = RaidTeam(registry, session, lambda *args, **facts: None)
            return session

        friend = on_friend(attach_friend)
        self.addCleanup(on_friend, friend.team.detach)
        friend_store = friend.active[2].store
        self.assertNotEqual(leader.team.lease.owner_thread, friend.team.lease.owner_thread)
        registry.create(leader.team.lease)
        registry.invite(leader.team.lease, friend_id)
        invitation = on_friend(friend.team.pending)[0]
        on_friend(friend.team.answer, invitation['token'], True)

        def visits(mall_store):
            return mall_store.state.social['drunk_challenge']['visits']

        def submit(tick):
            mid = drunk_wire.CHALLENGE_REQ
            raw = bytearray(request(mid, actor, struct.pack('>Q', host)))
            struct.pack_into('>I', raw, 12, tick)
            self.assertEqual(leader.handle_request(mid, bytes(raw)), [])
            self.assertEqual(leader.handle_request(mid, bytes(raw)), [])
            self.assertEqual(registry.drunk_visits.reserved_slots(host), 2)
            self.assertNotIn(drunk_wire.CHALLENGE_RSP, list(map(opcode, leader.poll_replies())))
            self.assertEqual(registry.drunk_visits.reserved_slots(host), 1)

        def confirm_starts():
            for batch in (on_friend(friend.poll_replies), leader.poll_replies()):
                ack = next(p for p in batch if opcode(p) == drunk_wire.CHALLENGE_RSP)
                self.assertEqual(struct.unpack('>iQ', ack[12:]), (0, host))
                self.assertIn(0x3fd, list(map(opcode, batch)))
            self.assertEqual(registry.scene_population(HOME_MAP, host), 2)
            self.assertEqual(registry.drunk_visits.reserved_slots(host), 0)
            self.assertEqual((store.state.wallets['bound_silver'], friend_store.state.wallets['bound_silver']),
                             (1_000_000, 20))

        def recover_copy(label, session, rid):
            root = base.root / label
            root.mkdir()
            for source in (store, friend_store):
                (root / source.path.name).write_bytes(source.path.read_bytes())
            reopened = PurchaseStore(store_path(root, rid), rid, store.policies, wall_clock=store.wall_clock)
            recovered = SimpleNamespace(actor=rid, store=reopened, _restore=lambda: None)
            Travel(recovered, session.role, 'reconnect', lambda *args, **facts: None,
                   session.transfer_scene, session.travel.location)
            self.assertIsNone(reopened.state.travel['pending'])
            self.assertIsNone(reopened.state.travel['instance'])
            return reopened

        submit(101)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('team member disk full')):
            on_friend(friend.poll_replies)
        rejected = leader.poll_replies()
        self.assertIn(drunk_wire.CHALLENGE_RSP, list(map(opcode, rejected)))
        loaded(leader, actor)
        self.assertEqual((visits(store), visits(friend_store)), ({}, {}))
        self.assertEqual(store.state.wallets['bound_silver'], 2_000_000)

        submit(102)
        confirm_starts()
        self.assertEqual(loaded(leader, actor), [])
        self.assertIsNone(leader.family_drunk.active_visit())
        restarted = recover_copy('party_uncommitted', leader, actor)
        self.assertEqual(visits(restarted), {})
        self.assertEqual(restarted.state.wallets['bound_silver'], 2_000_000)
        deadline[0] += 60
        self.assertIn(0x3fd, list(map(opcode, leader.poll_replies())))
        self.assertIn(0x3fd, list(map(opcode, on_friend(friend.poll_replies))))
        loaded(leader, actor)
        on_friend(loaded, friend, friend_id)
        self.assertEqual((visits(store), visits(friend_store)), ({}, {}))
        self.assertEqual(registry.scene_population(HOME_MAP, own), 2)
        self.assertEqual(store.state.wallets['bound_silver'], 2_000_000)

        submit(103)
        confirm_starts()
        self.assertEqual(loaded(leader, actor), [])
        self.assertEqual(on_friend(loaded, friend, friend_id), [])
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('leader load save failed')):
            leader.poll_replies()
        self.assertIsNone(leader.family_drunk.active_visit())
        self.assertIsNone(friend.family_drunk.active_visit())
        self.assertIn(0x3fd, list(map(opcode, on_friend(friend.poll_replies))))
        self.assertIn(0x3fd, list(map(opcode, leader.poll_replies())))
        loaded(leader, actor)
        on_friend(loaded, friend, friend_id)
        self.assertEqual((visits(store), visits(friend_store)), ({}, {}))
        self.assertEqual(store.state.wallets['bound_silver'], 2_000_000)

        submit(106)
        confirm_starts()
        kick = request(family_wire.KICK_REQ, actor, struct.pack('>Q', friend_id))
        self.assertEqual(leader.handle_request(family_wire.KICK_REQ, kick)[0],
                         family_wire.build_kick_result(family_wire.KICK_REQ))
        self.assertIn(0x3fd, list(map(opcode, on_friend(friend.poll_replies))))
        self.assertIn(0x3fd, list(map(opcode, leader.poll_replies())))
        self.assertIsNone(friend.instances.context)
        self.assertEqual(friend.travel.location['map_id'], friend_role['map_id'])
        self.assertEqual((visits(store), visits(friend_store)), ({}, {}))
        self.assertEqual((store.state.wallets['bound_silver'], friend_store.state.wallets['bound_silver']),
                         (2_000_000, 20))
        loaded(leader, actor)
        on_friend(loaded, friend, friend_id, friend_role['map_id'])
        on_friend(friend.social.join_family, friend_id, own, '')
        leader.social.join_list(actor, applicant_ids=[friend_id], agree=True, request_key='c'*64)
        on_friend(friend.social.receive_reviews)
        enter = bytearray(request(ENTER_HOME_REQ, friend_id, b'\0'))
        struct.pack_into('>I', enter, 12, 106)
        on_friend(friend.handle_request, ENTER_HOME_REQ, bytes(enter))
        on_friend(loaded, friend, friend_id)
        self.assertEqual(active_home(friend), own)

        submit(104)
        confirm_starts()
        self.assertEqual(loaded(leader, actor), [])
        self.assertEqual(on_friend(loaded, friend, friend_id), [])
        self.assertIsNone(leader.family_drunk.active_visit())
        self.assertIsNone(friend.family_drunk.active_visit())
        self.assertFalse(leader.scene_ready)
        self.assertFalse(friend.scene_ready)
        leader.poll_replies()
        self.assertEqual(leader.family_drunk.active_visit()['id'], host)
        key = leader.instances.context['admission']
        self.assertEqual(visits(store)[key]['party_members'], [actor, friend_id])
        self.assertIsNotNone(friend_store.state.travel['pending'])

        reopened = recover_copy('party_committed', friend, friend_id)
        self.assertEqual(visits(reopened), visits(friend_store))
        self.assertEqual(reopened.state.wallets['bound_silver'], 20)

        with patch('native_inventory_store.atomic_replace', side_effect=OSError('member load save failed')):
            on_friend(friend.poll_replies)
        self.assertIsNotNone(friend_store.state.travel['pending'])
        self.assertEqual(store.state.wallets['bound_silver'], 1_000_000)
        on_friend(friend.poll_replies)
        self.assertEqual(friend.family_drunk.active_visit()['id'], host)
        self.assertEqual(leader.world_mobs.drunk_scope[1], friend.world_mobs.drunk_scope[1])
        self.assertEqual((len(visits(store)), len(visits(friend_store))), (1, 1))
        self.assertEqual((store.state.wallets['bound_silver'], friend_store.state.wallets['bound_silver']),
                         (1_000_000, 20))
        for session, rid, call in ((leader, actor, lambda fn, *args: fn(*args)), (friend, friend_id, on_friend)):
            mid = drunk_wire.CHALLENGE_QUIT_REQ
            packets = call(session.handle_request, mid, request(mid, rid, b'\0'))
            self.assertIn(drunk_wire.CHALLENGE_QUIT_RSP, list(map(opcode, packets)))
            call(loaded, session, rid)
            self.assertEqual(active_home(session), own)

    def test_drunk_weekly_mail_uses_best_window_better_rank_and_top_three_visitors(self):
        from types import SimpleNamespace
        from native_mall import INITIAL_WALLETS
        from native_role_store import save_roles
        from native_social import NativeSocial
        from role_appearance_store import store_path
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        base, actor, store, now, other, target, peer = self.setup_cross_home()
        c = base.session
        own, host = c.instances.context['id'], target['id']
        week = week_start(now[0])
        cutoff = drunk_state.rank_cutoff(week)
        started = cutoff - 600

        def summon(family):
            return dict(family=family, started=started, tier=1, level=c.role['level'], request='a' * 64)

        home_key, host_key = drunk_state.token(summon(own)), drunk_state.token(summon(host))

        def scores(progress, encounter, hits, *, visiting=None):
            total = sum(amount for _, amount in hits)
            if visiting:
                key, home = visiting
                progress['visits'][key] = dict(encounter=encounter, home=home, at=hits[0][0],
                                               damage=[total, 0], early=0)
            else:
                key = encounter
                progress['damage'][key] = [total, 0]
            for at, amount in hits:
                drunk_state.add_rank_damage(progress, key, amount, at)

        draft = copy.deepcopy(store.state)
        progress = draft.social['drunk_challenge']
        progress['summon'] = summon(own)
        first = started + 30
        scores(progress, home_key, [(first, 80), (first + 179, 20), (first + 180, 70)])
        guest_key = 'f' * 64
        scores(progress, host_key, [(cutoff - 10, 150)], visiting=(guest_key, own))
        store._commit(draft)

        draft = copy.deepcopy(other.state)
        progress = draft.social['drunk_challenge']
        progress['summon'] = summon(host)
        scores(progress, host_key, [(first, 80)])
        scores(progress, home_key, [(first, 160)], visiting=('a' * 64, host))
        other._commit(draft)
        guests = []
        for index, amounts in enumerate(((160,), (130,), (100, 100)), 2):
            role = dict(c.role, actor_id=actor + index, name=f'计分队员{index}')
            target_store = PurchaseStore(store_path(base.root, role['actor_id']), role['actor_id'], store.policies,
                                         initial_powers=store.state.powers, initial_wallets=INITIAL_WALLETS,
                                         wall_clock=store.wall_clock)
            draft = copy.deepcopy(target_store.state)
            draft.social.update(alliance_id=target['alliance'], family_id=own, joined_at=started)
            progress = draft.social['drunk_challenge']
            scores(progress, host_key, [(first + 180 * i, amount) for i, amount in enumerate(amounts)],
                   visiting=(str(index) * 64, own))
            if index == 2:
                scores(progress, home_key, [(first, 150)])
            target_store._commit(draft)
            guests.append((role, target_store))
        save_roles(base.root / 'offline_roles.json', [c.role, peer, *[role for role, _ in guests]])

        now[0] = first + 180
        mid = drunk_wire.DAMAGE_REQ
        packet, = c.handle_request(mid, request(mid, actor, struct.pack('>Q', own)))
        proc = CPU(packet[12:])
        self.assertEqual(proc.run(0x39f69b0), (0, len(packet) - 12))
        third = OUTPUT + 0x10 + 2 * 0x6c
        self.assertEqual(proc.read(third, 8), actor)
        self.assertEqual(struct.unpack('<qqii', proc.bytes(third + 0x54, 24)),
                         (70, 100, first + 180, first + 180))

        now[0] = cutoff - 1
        mailbox = c.family_drunk.mailbox
        tick = max(store.mono_clock(), mailbox.next_gift_poll) + 10
        store.mono_clock = lambda: tick
        self.assertNotIn(mail_wire.NEW_MAIL, list(map(opcode, mailbox.poll_gift_mail())))
        self.assertEqual(store.state.social['drunk_challenge']['rank_mail'], {})

        now[0] = cutoff + 1
        draft = copy.deepcopy(store.state)
        progress = draft.social['drunk_challenge']
        progress['visits'][guest_key]['damage'][0] += 500
        drunk_state.add_rank_damage(progress, guest_key, 500, now[0])
        self.assertEqual(progress['rank_windows'][guest_key], [[cutoff - 10, cutoff + 1, 650, 150]])
        store._commit(draft)
        self.assertEqual(c.social.drunk_weekly_ranks({week}), {week: 2})
        tick += 4
        packets = mailbox.poll_gift_mail()
        self.assertIn(mail_wire.NEW_MAIL, list(map(opcode, packets)), base.events[-5:])
        notice = next(p for p in packets if opcode(p) == mail_wire.NEW_MAIL)
        self.assertEqual(CPU(notice[12:]).run(0x3973610), (0, 20))
        weekly = store.state.social['drunk_challenge']['rank_mail']
        self.assertEqual(weekly, {f'w.{week}': dict(rank=2, sent=cutoff, read_at=0, claimed=False)})
        self.assertEqual(mailbox._mail(f'w.{week}', weekly[f'w.{week}'])['template'], 1001880)
        before = store.path.read_bytes()
        tick += 4
        self.assertNotIn(mail_wire.NEW_MAIL, list(map(opcode, mailbox.poll_gift_mail())))
        self.assertEqual(store.path.read_bytes(), before)

        last_role, last_store = guests[-1]
        excluded = NativeSocial(SimpleNamespace(store=last_store), last_role, lambda *args, **kwargs: None)
        self.assertEqual(excluded.drunk_weekly_ranks({week}), {})

    def _check_drunk_battle_and_award(self, *, quick):
        from build_create_role_probe import cs
        import family_gift_depot as gift_depot
        from family_health import tier as health_tier
        from native_mall import INITIAL_WALLETS
        from native_role_store import save_roles
        from role_appearance_store import store_path
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        base, actor, store, now, mono, _ = self.setup_home()
        c = base.session
        family = c.instances.context['id']
        world = c.world_mobs
        family_name = store.state.social['owned_family']['name']

        def board(target=family, error=0):
            old = store.path.read_bytes()
            raw = request(drunk_wire.DAMAGE_REQ, actor, struct.pack('>Q', target))
            packet, = c.handle_request(drunk_wire.DAMAGE_REQ, raw)
            self.assertEqual(opcode(packet), drunk_wire.DAMAGE_SYNC)
            proc = CPU(packet[12:])
            self.assertEqual(proc.run(0x39f69b0), (0, len(packet) - 12))
            status, count, result_family = struct.unpack('<iiQ', proc.bytes(OUTPUT, 16))
            self.assertEqual((status, result_family), (error, family if not error else 0))
            self.assertEqual(proc.bytes(OUTPUT + 0x4e1c, 0x6d), bytes(0x6d))
            self.assertEqual(store.path.read_bytes(), old)
            rows = []
            for index in range(count):
                row = OUTPUT + 0x10 + 0x6c * index
                name = proc.bytes(row + 8, 32).split(b'\0', 1)[0].decode('utf-8')
                self.assertEqual(proc.read(row + 0x28, 8), family)
                self.assertEqual(proc.bytes(row + 0x30, 32).split(b'\0', 1)[0].decode('utf-8'), family_name)
                _, current, period, refreshed, at = struct.unpack('<iqqii', proc.bytes(row + 0x50, 28))
                rows.append((proc.read(row, 8), name, current, period, refreshed, at))
            return rows

        self.assertEqual(board(), [])
        self.assertEqual(board(family + 1, -120008), [])
        self.assertEqual(board(2**64 - 1, -120008), [])
        damage_body = struct.pack('>Q', family)
        for caller, payload in ((actor + 1, damage_body), (actor, damage_body[:7]), (actor, damage_body + b'\0')):
            self.assertEqual(c.handle_request(drunk_wire.DAMAGE_REQ, request(drunk_wire.DAMAGE_REQ, caller, payload)), [])

        self.assertEqual(c.handle_request(drunk_wire.SUMMON_REQ, request(drunk_wire.SUMMON_REQ, actor, b'\1')), [])
        raw = request(drunk_wire.SUMMON_REQ, actor, b'\0')

        def result(packet=raw):
            reply = c.handle_request(drunk_wire.SUMMON_REQ, packet)
            return struct.unpack_from('>i', next(p for p in reply if opcode(p) == drunk_wire.SUMMON_RSP), 12)[0]

        self.assertNotEqual(result(), 0)
        now[0] = week_start(now[0]) + 20 * 3600 + (43 if quick else 31) * 60
        self.assertNotEqual(result(), 0)
        c.poll_replies()
        proposed = copy.deepcopy(store.state)
        proposed.social['wine_scores'][f'{family:016x}'] = 10000
        proposed.social['owned_family'].update(exp=90, money=2_000_000)
        store._commit(proposed)
        scores = c.handle_request(drunk_wire.SCORE_REQ, request(drunk_wire.SCORE_REQ, actor, b'\0'))
        self.assertEqual(scores, [drunk_wire.score_packet({actor: 10000})])
        self.assertNotEqual(result(), 0)
        upgraded = c.handle_request(UPGRADE_REQ, request(UPGRADE_REQ, actor, bytes(4)))
        self.assertEqual((opcode(upgraded[0]), upgraded[0][12:]), (UPGRADE_RSP, bytes(4)))
        stamp = now[0]
        now[0] = week_start(stamp) + 20 * 3600
        self.assertNotEqual(result(), 0)
        now[0] = stamp
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertNotEqual(result(), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(result(), 0)
        raid = store.state.social['drunk_challenge']['summon']
        self.assertEqual((raid['family'], raid['started'], raid['tier']), (family, now[0], 2))
        self.assertEqual(result(), 0)
        once = bytearray(raw)
        struct.pack_into('>I', once, 12, 88)
        self.assertNotEqual(result(bytes(once)), 0)
        key = drunk_state.token(raid)

        point, definition = drunk_state.materialize(raid['tier'], raid['level'])
        point_key = str(point['point_id'])
        base.terrain.pos = (point['x'] - 100, point['y'], 1000, point['layer'])
        panel = [p for p in c.poll_replies() if opcode(p) in (0x1392, 0x138b, 0x1391, 0x138d)]
        self.assertEqual(list(map(opcode, panel)), [0x1392, 0x138b, 0x1391, 0x138d])
        self.assertEqual(struct.unpack_from('>Qi', panel[0], 12), (actor, 70001))
        z = CPU(panel[1][12:])
        self.assertEqual(z.run(0x3a2bdb0), (0, len(panel[1]) - 12))
        self.assertEqual((z.read(OUTPUT + 4, 4), z.read(OUTPUT + 16, 4)), (17093, drunk_state.STAY_SECONDS + 1))
        self.assertEqual(struct.unpack_from('>Qi', panel[2], 12), (actor, 17093))
        self.assertEqual(struct.unpack_from('>iii', panel[3], 12), (0, 17093, 100))
        query, scene, points = next(row for row in base.terrain.calls if row[0] == world.pending)
        base.terrain.results[query] = dict(scene=scene, points=[dict(**p, ok=True, physical_z=1000, wire_z=500) for p in points])
        self.assertIn(0x58d, list(map(opcode, c.poll_replies())))
        target = world.entries[point_key]['actor']
        self.assertEqual((world.state['mobs'][target]['template_id'], world.entries[point_key]['hp']),
                         (20105020, (definition['hp'], definition['hp'])))

        clock, _, _ = base.combat_clock()
        world.rng = random.Random(21)

        def strike(flow):
            swing = cast_request(17100001, flow, target, actor=actor)
            self.assertIn(0x15f, list(map(opcode, c.handle_request(0x172, swing))))
            clock.now += 10
            packets = c.poll_replies() + c.poll_replies()
            self.assertEqual(c.handle_request(0x172, swing), [])
            return packets

        strike(801)
        personal = store.state.social['drunk_challenge']['damage'][key]
        self.assertGreater(personal[0], 0)
        self.assertEqual(store.state.social['drunk_challenge']['contributions'][key], [2, definition['hp'], personal[0]])
        self.assertEqual(world.entries[point_key]['hp'][0], definition['hp'] - personal[0])

        peer = dict(c.role, actor_id=actor + 1, name='醉侠挑战队友')
        other = PurchaseStore(store_path(base.root, peer['actor_id']), peer['actor_id'], store.policies,
                              initial_powers=store.state.powers, initial_wallets=INITIAL_WALLETS,
                              wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        other.state.social.update(alliance_id=5, family_id=family, joined_at=int(now[0]) - gift_depot.JOIN_SECONDS)
        peer_hp = definition['hp'] - personal[0] - 1
        other.state.social['drunk_challenge']['damage'][key] = [peer_hp, 0]
        drunk_state.add_rank_damage(other.state.social['drunk_challenge'], key, peer_hp, raid['started'])
        other.state.social['drunk_challenge']['contributions'][key] = [2, definition['hp'], peer_hp]
        other.state.social['drunk_challenge']['damage'][f'{family + 1:016x}.{raid["started"]}'] = [999, 0]
        other.state.social['drunk_challenge']['damage'][f'{family:016x}.{raid["started"] - 7 * 86400}'] = [99, 0]
        other._commit(other.state)
        save_roles(base.root / 'offline_roles.json', [c.role, peer])
        peer_row = (peer['actor_id'], peer['name'], peer_hp, peer_hp, raid['started'], raid['started'])
        self.assertEqual(board(0), [peer_row, (actor, c.role['name'], personal[0], personal[0],
                                             raid['started'], raid['started'])])
        old_wave = world.family_wave
        now[0] = week_start(now[0]) + 20 * 3600 + 45 * 60
        mono[0] += 1
        c.poll_replies()
        self.assertNotEqual(world.family_wave, old_wave)
        self.assertEqual(world.entries[point_key]['actor'], target)
        self.assertEqual(world.entries[point_key]['hp'][0], 1)
        import family_dkp as dkp
        if quick:
            draft = copy.deepcopy(store.state)
            draft.social['owned_family'][dkp.RULE_LOG] = [[int(now[0])-1, actor, '醉侠计分', [[1, 1, 3]]]]
            store._commit(draft)
        won = strike(802)
        self.assertIn(0x533, list(map(opcode, won)))
        event_changes = [struct.unpack_from('>Qi', p, 12)[1] for p in won if opcode(p) in (0x1392, 0x1391)]
        self.assertEqual(event_changes, [17093, 70001])
        self.assertEqual(world.family_drunk.hp[0], 0)
        self.assertFalse(world.entries[point_key]['alive'])
        self.assertEqual(store.state.social['drunk_challenge']['damage'][key][0], personal[0] + 1)
        final_hit = int(now[0])
        self.assertEqual(store.state.social['brewing']['rotation']['rounds'][world.family_wave][0], 0)
        self.assertEqual(store.state.world_experience['pending'], [])
        prize, = c.social.drunk_prizes([key]).values()
        self.assertEqual(prize[:4], (2, quick, [peer['actor_id'], actor], final_hit))
        self.assertEqual(prize[4]['id'], family)
        tier = health_tier(store.state.social['owned_family']['health'])['level']
        shared_count = gift_depot.rules()['drunk_count_by_health_level'][tier - 1]
        if quick:
            now[0] += 2
            draft = copy.deepcopy(store.state)
            draft.social['owned_family'][dkp.RULE_LOG].append([final_hit+1, actor, '后续计分', [[1, 3, 7]]])
            store._commit(draft)
            mono[0] += 1
            old_bag = list(store.state.items)
            deliver = store._deliver

            def full_on_second(proposed, offer, quantity):
                if offer.template_id == 1001404:
                    raise PurchaseError('Bag is full')
                return deliver(proposed, offer, quantity)

            with patch.object(store, '_deliver', side_effect=full_on_second):
                c.poll_replies()
            self.assertEqual(store.state.items, old_bag)
            self.assertEqual(store.state.social['gift_depot'], gift_depot.initial())
            self.assertNotIn(key, store.state.social['drunk_challenge']['claimed'])
            self.assertEqual(dkp.pve_records(store.state.social, family, now[0]), [])
            mono[0] += 1
            before = store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
                c.poll_replies()
            self.assertEqual(store.path.read_bytes(), before)
        mono[0] += 1
        packets = c.poll_replies()
        self.assertNotIn(mail_wire.NEW_MAIL, [opcode(packet) for packet in packets])
        self.assertIn(key, store.state.social['drunk_challenge']['claimed'])
        self.assertEqual(dkp.pve_records(store.state.social, family, now[0]), [(final_hit, dkp.DRUNK, 3 if quick else 1)])
        dkp_reply = next(p for p in c.handle_request(family_wire.DKP_RECORD_REQ,
                         request(family_wire.DKP_RECORD_REQ, actor, struct.pack('>Q', actor)))
                         if opcode(p) == family_wire.DKP_RECORD_RSP)
        decoder = CPU(dkp_reply[12:])
        self.assertEqual(decoder.run(0x39e6720), (0, len(dkp_reply)-12))
        self.assertEqual((decoder.read(OUTPUT+24, 4), decoder.read(OUTPUT+28, 8)), (dkp.DRUNK, 3 if quick else 1))
        gift_packet = next(p for p in c.handle_request(gift_depot.LIST_REQ, request(gift_depot.LIST_REQ, actor, bytes(4)))
                           if opcode(p) == gift_depot.LIST_RSP)
        self.assertEqual(gift_packet[12:], bytes(4))
        previous = now[0]
        now[0] = drunk_state.rank_cutoff(week_start(previous))
        gift_packet = next(p for p in c.handle_request(gift_depot.LIST_REQ, request(gift_depot.LIST_REQ, actor, bytes(4)))
                           if opcode(p) == gift_depot.LIST_RSP)
        now[0] = previous
        self.assertEqual(struct.unpack('>iii', gift_packet[12:]), (1, 2500062, shared_count))
        templates = {1001826, 1001404} if quick else {1001826}
        received = {i.template_id: i for i in store.state.items if i.template_id in (1001826, 1001404)}
        self.assertEqual({tid: (i.count, i.flags) for tid, i in received.items()}, {tid: (1, 1) for tid in templates})
        mono[0] += 10
        c.poll_replies()
        self.assertEqual({i.template_id: i.count for i in store.state.items if i.template_id in templates}, dict.fromkeys(templates, 1))
        self.assertEqual(len(dkp.pve_records(store.state.social, family, now[0])), 1)

        def open_box(tid, seq):
            box = received[tid]
            body = struct.pack('>BBHBIHHHi', 3, 2, box.position, 0, 0, 1, 0, 0, 77)
            packet = bytearray(request(0x3e80, actor, body))
            struct.pack_into('>I', packet, 12, seq)
            reply = c.handle_request(0x3e80, bytes(packet))
            result = next(p for p in reply if opcode(p) == 0x3e81)
            self.assertEqual(struct.unpack_from('>i', result, 13)[0], 0)

        soul = store.state.wallets.get('shenbing_soul', 0)
        open_box(1001826, 701)
        self.assertEqual(store.state.wallets['shenbing_soul'], soul + 24)
        self.assertEqual(next(i.count for i in store.state.items if i.template_id == 1001631), 3)
        if quick:
            silver = store.state.wallets.get('bound_silver', 0)
            open_box(1001404, 702)
            self.assertEqual(store.state.wallets['bound_silver'], silver + 2000000)
            self._check_drunk_rank_mail(c, actor, store, now)
        saved = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        self.assertEqual(saved.state.social['drunk_challenge'], store.state.social['drunk_challenge'])
        now[0] = raid['started'] + drunk_state.STAY_SECONDS
        mono[0] += 1
        c.poll_replies()
        self.assertIsNone(world.family_drunk)
        self.assertNotIn(point_key, world.entries)
        own_hp = personal[0] + 1
        self.assertEqual(board(), [(peer['actor_id'], peer['name'], 0, peer_hp, raid['started'], raid['started']),
                                   (actor, c.role['name'], 0 if quick else 1,
                                    own_hp if quick else personal[0], final_hit,
                                    raid['started'] if quick else final_hit)])
        later = now[0]
        now[0] = week_start(later) + 7 * 86400
        self.assertEqual(board(), [])
        now[0] = later
        if quick:
            self.assertEqual(other.state.social['drunk_challenge']['claimed'], [])
            fresh = base.fresh()
            base.login(fresh)
            base.select(fresh, peer)
            fresh.handle_request(0xd47, request(0xd47, peer['actor_id'], struct.pack('>III', peer['map_id'], 0, 0)))
            recipient_store = fresh.active[2].store
            recipient_store.wall_clock = store.wall_clock
            recipient_store.mono_clock = lambda: mono[0]
            fresh.gifts.clock = recipient_store.mono_clock
            fresh.poll_replies()
            returned = fresh.active[2].store.state
            self.assertIn(key, returned.social['drunk_challenge']['claimed'])
            self.assertEqual({i.template_id: i.count for i in returned.items if i.template_id in templates},
                             dict.fromkeys(templates, 1))
            week = week_start(now[0])
            recipient_store.wall_clock = lambda: drunk_state.rank_cutoff(week)
            fresh.handle_request(mail_wire.LIST_REQ, request(mail_wire.LIST_REQ, peer['actor_id'], bytes(20)))
            first = fresh.active[2].store.state.social['drunk_challenge']['rank_mail'][f'w.{week}']
            recipient_store.wall_clock = store.wall_clock
            self.assertEqual(first['rank'], 1)
            self.assertFalse(first['claimed'])
            body = struct.pack('>IQIi', 1, peer['actor_id'], 2500062, 2) + cs('太白醉侠'.encode())
            distribution = request(gift_depot.DISTRIBUTE_REQ, actor, body)
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
                c.handle_request(gift_depot.DISTRIBUTE_REQ, distribution)
            mono[0] += 3
            self.assertNotIn(mail_wire.NEW_MAIL, [opcode(p) for p in fresh.poll_replies()])

            reply = c.handle_request(gift_depot.DISTRIBUTE_REQ, distribution)
            stock = next(p for p in reply if opcode(p) == gift_depot.LIST_RSP)
            self.assertEqual(struct.unpack_from('>iii', stock, 12), (1, 2500062, shared_count - 2))
            mono[0] += 3
            notifications = [p for p in fresh.poll_replies() if opcode(p) == mail_wire.NEW_MAIL]
            self.assertEqual(notifications, [mail_wire.new_mail()])
            self.assertEqual(CPU(notifications[0][12:]).run(0x3973610), (0, 20))
            c.handle_request(gift_depot.DISTRIBUTE_REQ, distribution)
            mono[0] += 3
            self.assertNotIn(mail_wire.NEW_MAIL, [opcode(p) for p in fresh.poll_replies()])
            gift, = fresh.social.gift_inbox(int(recipient_store.wall_clock()))
            claim = struct.pack('>iQQi', 2, 0, gift['id'], 2)
            reply = fresh.handle_request(mail_wire.CLAIM_REQ, request(mail_wire.CLAIM_REQ, peer['actor_id'], claim))
            receipt = next(p for p in reply if opcode(p) == mail_wire.CLAIM_RSP)
            self.assertEqual(struct.unpack_from('>Qi', receipt, 12), (gift['id'], 0))
            item, = [i for i in recipient_store.state.items if i.template_id == 2500062]
            self.assertEqual((item.count, item.flags), (2, 1))
            fresh.gifts.randbelow = lambda bound: bound - 1
            gold_use = struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, 1, 0, 0, 78)

            def gold_open(seq):
                inner = bytearray(request(0x3e80, peer['actor_id'], gold_use))
                struct.pack_into('>I', inner, 12, seq)
                packets = fresh.handle_request(0x3e80, bytes(inner))
                return struct.unpack_from('>i', next(p for p in packets if opcode(p) == 0x3e81), 13)[0]

            silver = recipient_store.state.wallets.get('bound_silver', 0)
            self.assertEqual(gold_open(730), 0)
            self.assertEqual(recipient_store.state.wallets['bound_silver'], silver + 200000)
            self.assertEqual(sum(i.count for i in recipient_store.state.items if i.template_id == 150020), 2)
            self.assertEqual(sum(i.count for i in recipient_store.state.items if i.template_id == 1082001), 20)
            self.assertEqual(recipient_store.state.social['gift_depot']['gold_open']['count'], 1)
            saved = recipient_store.path.read_bytes()
            self.assertEqual(gold_open(730), 0)
            self.assertEqual(recipient_store.path.read_bytes(), saved)
            capped = copy.deepcopy(recipient_store.state)
            capped.social['gift_depot']['gold_open']['count'] = 40
            recipient_store._commit(capped)
            elapsed = recipient_store.state.gift_ready_at[2500062] + 1
            fresh.gifts.clock = lambda: elapsed
            recipient_store.mono_clock = fresh.gifts.clock
            saved = recipient_store.path.read_bytes()
            self.assertNotEqual(gold_open(731), 0)
            self.assertEqual(recipient_store.path.read_bytes(), saved)
            next_week = week_start(recipient_store.wall_clock()) + gift_depot.JOIN_SECONDS
            recipient_store.wall_clock = lambda: next_week
            self.assertEqual(gold_open(732), 0)
            self.assertEqual(recipient_store.state.social['gift_depot']['gold_open'], {'week': next_week, 'count': 1})

    def _check_drunk_rank_mail(self, c, actor, store, now):
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM

        def ask(mid, payload, reply_mid):
            packets = c.handle_request(mid, request(mid, actor, payload))
            return next(p for p in packets if opcode(p) == reply_mid)[12:]

        def decode(mid, body):
            full = struct.pack('>I', mid) + body
            proc = CPU(full)
            proc.reg.update(rdx=STREAM)
            self.assertEqual(proc.run(0x3be7a00), (0, len(full)))
            return proc

        combat_time = now[0]
        week = week_start(combat_time)
        key = f'w.{week}'
        cutoff = drunk_state.rank_cutoff(week)
        now[0] = cutoff - 1
        before = store.path.read_bytes()
        empty = decode(mail_wire.LIST_RSP, ask(mail_wire.LIST_REQ, bytes(20), mail_wire.LIST_RSP))
        self.assertEqual(empty.read(OUTPUT + 12, 4), 0)
        self.assertEqual(store.path.read_bytes(), before)
        now[0] = cutoff
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertNotEqual(struct.unpack_from('>i', ask(mail_wire.LIST_REQ, bytes(20), mail_wire.LIST_RSP), 12)[0], 0)
        self.assertEqual(store.path.read_bytes(), before)
        body = ask(mail_wire.LIST_REQ, bytes(20), mail_wire.LIST_RSP)
        proc = decode(mail_wire.LIST_RSP, body)
        self.assertEqual(proc.read(OUTPUT + 12, 4), 1)
        mail = proc.read(OUTPUT + 16, 8)
        self.assertGreater(mail, 0)
        rank_mail = store.state.social['drunk_challenge']['rank_mail'][key]
        self.assertEqual((rank_mail['rank'], rank_mail['read_at'], rank_mail['claimed']), (2, 0, False))
        body = ask(mail_wire.READ_REQ, struct.pack('>iQQ', 0, 0, mail), mail_wire.READ_RSP)
        proc = decode(mail_wire.READ_RSP, body)
        self.assertEqual(proc.read(OUTPUT + 8, 8), mail)
        self.assertEqual(proc.read(OUTPUT + 0x503, 1), 1)
        self.assertEqual(proc.read(OUTPUT + 0x5ae, 4), 1001880)
        self.assertGreater(store.state.social['drunk_challenge']['rank_mail'][key]['read_at'], 0)
        claim_all = struct.pack('>iQQi', 2, 0, mail, 2)
        self.assertEqual(c.handle_request(mail_wire.CLAIM_REQ, request(mail_wire.CLAIM_REQ, actor + 1, claim_all)), [])
        self.assertNotEqual(struct.unpack('>Qi', ask(mail_wire.CLAIM_REQ, struct.pack('>iQQi', 2, 0, mail + 1, 2), mail_wire.CLAIM_RSP))[1], 0)

        before = store.path.read_bytes()
        with patch.object(store, '_deliver', side_effect=PurchaseError('Bag is full')):
            self.assertNotEqual(struct.unpack('>Qi', ask(mail_wire.CLAIM_REQ, claim_all, mail_wire.CLAIM_RSP))[1], 0)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertNotEqual(struct.unpack('>Qi', ask(mail_wire.CLAIM_REQ, claim_all, mail_wire.CLAIM_RSP))[1], 0)
        self.assertEqual(store.path.read_bytes(), before)
        proc = decode(mail_wire.CLAIM_RSP, ask(mail_wire.CLAIM_REQ, claim_all, mail_wire.CLAIM_RSP))
        self.assertEqual((proc.read(OUTPUT + 4, 8), proc.read(OUTPUT + 12, 4)), (mail, 0))
        self.assertEqual(struct.unpack('>Qi', ask(mail_wire.CLAIM_REQ, struct.pack('>iQQii', 2, 0, mail, 1, 0), mail_wire.CLAIM_RSP)), (mail, 0))
        items = [item for item in store.state.items if item.template_id == 1001880]
        self.assertEqual([(i.count, i.flags) for i in items], [(1, 1)])
        shown = ask(mail_wire.READ_REQ, struct.pack('>iQQ', 0, 0, mail), mail_wire.READ_RSP)
        self.assertEqual(decode(mail_wire.READ_RSP, shown).read(OUTPUT + 0x503, 1), 0)
        now[0] = combat_time

    def test_drunk_score_and_summon_packets_decode_with_original_client(self):
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        b = drunk_wire.score_packet({123: 100, 455: 500})[12:]
        z = CPU(b)
        self.assertEqual(z.run(0x39e38f0), (0, len(b)))
        self.assertEqual(struct.unpack('<iiiQiiQii', z.bytes(OUTPUT, len(b))), (0, 600, 2, 455, 500, 0, 123, 100, 0))
        b = drunk_wire.summon_packet(-120008)[12:]
        z = CPU(b)
        self.assertEqual(z.run(0x38f24d0), (0, len(b)))
        self.assertEqual(struct.unpack('<i', z.bytes(OUTPUT, len(b))), (-120008,))

    def _ready_zhenwu_drunk_counter(self):
        base, actor, store, now, _, _ = self.setup_home(career=0)
        c = base.session
        world, service = c.world_mobs, c.family_drunk
        skills, effect = c.active[0], c.active[1].bag.effect_handler
        entry = skills.entry_skills
        now[0] = week_start(now[0]) + 20 * 3600 + 31 * 60
        proposed = copy.deepcopy(store.state)
        proposed.social['wine_scores'][f"{c.instances.context['id']:016x}"] = 5000
        proposed.social['owned_family']['level'] = 2
        store._commit(proposed)
        c.active[2]._restore()
        c.handle_request(drunk_wire.SUMMON_REQ, request(drunk_wire.SUMMON_REQ, actor, b'\0'))
        point, _ = drunk_state.materialize(1, c.role['level'])
        x, y, layer = point['x'], point['y'], point['layer']
        base.terrain.pos = (x - 100, y, 1000, layer)
        c.poll_replies()
        query, scene, points = next(row for row in base.terrain.calls if row[0] == world.pending)
        base.terrain.results[query] = dict(scene=scene, points=[dict(p, ok=True, physical_z=1000, wire_z=500)
                                                             for p in points])
        self.assertIn(0x58d, map(opcode, c.poll_replies()))
        point_key = str(point['point_id'])
        boss = world.entries[point_key]['actor']
        clock = Clock()
        clock.now = 100.
        world.clock = skills.clock = entry.clock = c.fashion_summons.clock = clock
        world.rng = random.Random(21)
        service.counter_rng = lambda: .05
        service.counter_ready = clock.now + 20

        def cast(spell, flow, target=0):
            return c.handle_request(0x172, cast_request(spell, flow, target, actor=actor))

        self.assertIn(0x15f, map(opcode, cast(18108001, 9810, boss)))
        clock.now += 10
        c.poll_replies()
        c.poll_replies()
        self.assertTrue(service.counter_active)
        clock.now += 11
        maximum_dp = effect.powers[3][1]
        effect.powers[3] = (1, maximum_dp)
        cast(18110001, 9811)
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        return base, actor, store, clock, point

    def test_zhenwu_drunk_jingangsui_commits_only_the_actual_public_counter_and_retreat(self):
        from native_career_counter_motion import ATTR
        from native_dungeon_packets import _cast_layout

        losses = {}
        for outcome in ('confirmed', 'denied', 'expired'):
            with self.subTest(outcome=outcome):
                base, actor, store, clock, point = self._ready_zhenwu_drunk_counter()
                c = base.session
                world, service = c.world_mobs, c.family_drunk
                entry, effect = c.active[0].entry_skills, c.active[1].bag.effect_handler
                mob = world.state['mobs'][world.entries[str(point['point_id'])]['actor']]
                mob['super_armor_until'] = clock() + (.1 if outcome == 'expired' else 2.)
                # 先结算本时刻普通职业tick，再观察待地形回复的反击事务。
                entry.poll()
                boss, before_boss = mob['actor'], mob['hp'][0]
                token = world.family_drunk.token
                before = (store.state.powers[0], effect.powers[3], store.path.read_bytes(),
                          copy.deepcopy(entry.state), service.counter_flow, world.rng.getstate())
                first = c.poll_replies()
                job = getattr(entry, ATTR)
                self.assertIsNotNone(job)
                self.assertFalse(any(opcode(packet) == 0x15f and 31 in _cast_layout(packet)[-1] for packet in first))
                self.assertEqual(before, (store.state.powers[0], effect.powers[3], store.path.read_bytes(),
                                          entry.state, service.counter_flow, world.rng.getstate()))
                self.assertEqual(world.state['mobs'][boss]['hp'][0], before_boss)
                coords = base.terrain.pos
                query, scene, points = next(row for row in base.terrain.calls if row[0] == job.ticket)
                results = dict(scene=scene, points=[dict(p, ok=True, physical_z=1000, wire_z=500) for p in points])
                before_damage = store.state.social['drunk_challenge']['damage'][token][0]
                if outcome == 'expired':
                    clock.now += .1
                    out = c.poll_replies()
                    # A reply to the retired query must not replay the settled incoming hit.
                    base.terrain.results[query] = results
                else:
                    if outcome == 'denied':
                        results['points'][2]['ok'] = False
                    base.terrain.results[query] = results
                    with patch('native_inventory_store.atomic_replace', side_effect=OSError('counter save')):
                        out = c.poll_replies()
                    self.assertFalse(any(opcode(packet) == 0x15f and 31 in _cast_layout(packet)[-1] for packet in out))
                    self.assertEqual(store.path.read_bytes(), before[2])
                    self.assertEqual((service.counter_flow, world.rng.getstate()), before[4:])
                    self.assertIs(getattr(entry, ATTR), job)
                    self.assertEqual(world.state['mobs'][boss]['hp'][0], before_boss)
                    out = c.poll_replies()

                self.assertIsNone(getattr(entry, ATTR))
                self.assertEqual(store.state.powers[0], before[0])
                self.assertEqual(base.terrain.pos, coords)
                movement = [packet for packet in out if opcode(packet) == 0x15f and 31 in _cast_layout(packet)[-1]]
                if outcome == 'confirmed':
                    move, = movement
                    self.assertEqual(struct.unpack_from('>IQ', move, 12), (18110001, actor))
                    self.assertEqual(points[0]['layer'], points[-1]['layer'])
                    self.assertEqual((points[-1]['x'] - points[0]['x'], points[-1]['y'] - points[0]['y']), (-300, 0))
                    self.assertEqual(entry.state['status']['career_counter_motion_issued']['endpoint'],
                                     (points[-1]['x'], points[-1]['y'], 500, points[-1]['layer']))
                else:
                    self.assertFalse(movement)
                self.assertEqual(service.counter_flow, before[4] + 1)
                loss = before_boss - world.state['mobs'][boss]['hp'][0]
                self.assertGreater(loss, 0)
                losses[outcome] = loss
                self.assertEqual(store.state.social['drunk_challenge']['damage'][token][0], before_damage + loss)
                self.assertEqual(entry._buff(entry.state, boss, 1001, clock()), outcome == 'expired')
                c.poll_replies()
                self.assertEqual(service.counter_flow, before[4] + 1)
                self.assertEqual(store.state.social['drunk_challenge']['damage'][token][0], before_damage + loss)

        if len(losses) == 3:
            self.assertEqual(losses['confirmed'], losses['denied'])
            self.assertLessEqual(abs(losses['confirmed'] - 2 * losses['expired']), 1)

    def test_zhenwu_drunk_incoming_protection_break_and_counter_commit(self):
        from native_career_self_conditions import KEY
        from native_dungeon_packets import _cast_layout

        base, actor, store, clock, point = self._ready_zhenwu_drunk_counter()
        c = base.session
        world, service = c.world_mobs, c.family_drunk
        entry, effect = c.active[0].entry_skills, c.active[1].bag.effect_handler
        maximum_dp = effect.powers[3][1]
        x, y, layer = point['x'], point['y'], point['layer']
        point_key = str(point['point_id'])
        boss = world.entries[point_key]['actor']
        token = world.family_drunk.token

        def cast(spell, flow, target=0):
            return c.handle_request(0x172, cast_request(spell, flow, target, actor=actor))

        def boss_cast(packets):
            return next(p for p in packets if opcode(p) == 0x15f
                        and struct.unpack_from('>IQ', p, 12) == (71139, boss))

        # 先完成本时刻普通Tick，再检查原来袭保存失败是否保持其前态。
        entry.poll()
        before_hp = store.state.powers[0]
        before_boss = world.state['mobs'][boss]['hp']
        before_damage = tuple(store.state.social['drunk_challenge']['damage'][token])
        before_entry = copy.deepcopy(entry.state)
        before_store = store.path.read_bytes()
        before_flow = service.counter_flow
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            c.poll_replies()
        self.assertEqual(store.path.read_bytes(), before_store)
        self.assertEqual(store.state.powers[0], before_hp)
        self.assertEqual(effect.powers[3], (1, maximum_dp))
        self.assertEqual(entry.state, before_entry)
        self.assertEqual(world.state['mobs'][boss]['hp'], before_boss)
        self.assertEqual(service.counter_flow, before_flow)

        # Retry inside the same guard window using the still-uncommitted attack.
        settled = c.poll_replies()
        self.assertNotIn(37, _cast_layout(boss_cast(settled))[-1])
        visual, = (p for p in settled if p[8:16] == struct.pack('>II', 0x15f, 18110501))
        targets, _, _, tags = _cast_layout(visual)
        self.assertEqual((targets, tags), ([boss], [36, 37]))
        from native_buff_protocol import build_buff_add
        armor = entry.state['buffs'][str(entry.actor)]['1023']
        self.assertIn(build_buff_add(entry.actor, 1023, entry.actor, armor['serial'], 2000), settled)
        self.assertEqual((store.state.powers[0], effect.powers[3]), (before_hp, (56, maximum_dp)))
        after_boss = world.state['mobs'][boss]['hp']
        after_damage = store.state.social['drunk_challenge']['damage'][token]
        self.assertLess(after_boss[0], before_boss[0])
        self.assertEqual(after_boss, world.entries[point_key]['hp'])
        self.assertEqual(before_boss[0] - after_boss[0], after_damage[0] - before_damage[0])
        self.assertEqual(service.counter_flow, before_flow + 1)
        c.poll_replies()
        self.assertEqual(tuple(store.state.social['drunk_challenge']['damage'][token]), tuple(after_damage))
        pursuit = entry.state['career_semantics']['0']['statuses']['shangshan_pursuit']
        self.assertEqual(pursuit['target'], boss)
        counter_at = clock.now
        states = entry.state['buffs'][str(boss)]
        for buff, duration in ((1049, 1500), (1006, 2000)):
            self.assertIn(build_buff_add(boss, buff, entry.actor, states[str(buff)]['serial'], duration,
                                         statuses=((12, 1),)), settled)
        for age in (.25, .90, 1.51):
            clock.now = counter_at + age
            service.counter_ready = clock.now
            hp, dp = store.state.powers[0], effect.powers[3]
            flow = service.counter_flow
            response = c.poll_replies()
            targets, _, _, tags = _cast_layout(boss_cast(response))
            self.assertEqual((targets, tags), ([], [36]))
            self.assertEqual((store.state.powers[0], effect.powers[3]), (hp, dp))
            self.assertEqual(service.counter_flow, flow + 1)
            self.assertGreater(service.counter_ready, clock.now)
            self.assertFalse(any(opcode(p) == 0xDA3 for p in response))
        clock.now = counter_at + 1.75
        cast(18110001, 9814)
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        self.assertEqual(effect.powers[3], (maximum_dp, maximum_dp))

        clock.now = service.counter_ready + 5
        self.assertFalse(entry.controlled(boss))
        # 450 cm is outside the array's target control and within the original boss attack.
        base.terrain.pos = (x - 450, y, 1000, layer)
        cast(18106001, 9812)
        self.assertTrue(entry.last_result['accepted'])
        ward = entry.state['career_semantics']['0']['statuses']['liyuan_area']
        effect.powers[3] = (1, maximum_dp)
        before_hp = store.state.powers[0]
        self.assertNotIn(37, _cast_layout(boss_cast(c.poll_replies()))[-1])
        self.assertEqual((store.state.powers[0], effect.powers[3]), (before_hp, (1, maximum_dp)))
        self.assertNotIn(KEY, entry.state['status'])

        clock.now = max(ward['until'], service.counter_ready) + .1
        base.terrain.pos = (x - 100, y, 1000, layer)
        self.assertIn(37, _cast_layout(boss_cast(c.poll_replies()))[-1])
        self.assertLess(store.state.powers[0][0], before_hp[0])
        self.assertEqual(effect.powers[3], (0, maximum_dp))
        broken = entry.state['status'][KEY]
        self.assertEqual((broken['source_actor'], broken['source_skill']), (boss, 71139))
        cast(18109501, 9813)
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        cleared = entry.state['status'][KEY]
        self.assertTrue(cleared['cleared'])
        self.assertEqual(cleared['cap'], broken['cap'])
        self.assertEqual(effect.powers[3], (0, maximum_dp))
    def test_drunk_counterattack_original_range_lethal_and_revive(self):
        from native_dungeon_packets import _cast_layout

        base, actor, store, now, mono, _ = self.setup_home()
        c = base.session
        world, service = c.world_mobs, c.family_drunk
        now[0] = week_start(now[0]) + 20 * 3600 + 31 * 60
        proposed = copy.deepcopy(store.state)
        proposed.social['wine_scores'][f"{c.instances.context['id']:016x}"] = 5000
        proposed.social['owned_family']['level'] = 2
        proposed.powers[0] = (1, proposed.powers[0][1])
        store._commit(proposed)
        c.active[2]._restore()
        c.handle_request(drunk_wire.SUMMON_REQ, request(drunk_wire.SUMMON_REQ, actor, b'\0'))

        point, _ = drunk_state.materialize(1, c.role['level'])
        x, y, layer = point['x'], point['y'], point['layer']
        base.terrain.pos = (x - 100, y, 1000, layer)
        c.poll_replies()
        query, scene, points = next(row for row in base.terrain.calls if row[0] == world.pending)
        base.terrain.results[query] = dict(scene=scene, points=[dict(**p, ok=True, physical_z=1000, wire_z=500) for p in points])
        self.assertIn(0x58d, list(map(opcode, c.poll_replies())))
        boss = world.entries[str(point['point_id'])]['actor']
        self.assertEqual(store.state.powers[0][0], 1)
        clock, _, _ = base.combat_clock()
        world.rng = random.Random(21)
        service.counter_rng = lambda: .05
        service.counter_ready = clock.now + 20
        swing = cast_request(17100001, 801, boss, actor=actor)
        self.assertIn(0x15f, list(map(opcode, c.handle_request(0x172, swing))))
        clock.now += 10
        c.poll_replies()
        c.poll_replies()
        self.assertTrue(service.counter_active)

        base.terrain.pos = (x - 501, y, 1000, layer)
        clock.now += 11
        self.assertNotIn(0x15f, list(map(opcode, c.poll_replies())))
        self.assertEqual(store.state.powers[0][0], 1)
        base.terrain.pos = (x - 500, y, 1000, layer)
        service.counter_rng = lambda: .999
        attack = next(packet for packet in c.poll_replies() if opcode(packet) == 0x15f)
        self.assertEqual(struct.unpack_from('>IQ', attack, 12), (71139, boss))
        self.assertNotIn(37, _cast_layout(attack)[-1])
        self.assertEqual(store.state.powers[0][0], 1)
        service.counter_rng = lambda: .05
        clock.now += 1.5
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertNotIn(0x15f, list(map(opcode, c.poll_replies())))
        self.assertEqual(store.path.read_bytes(), saved)
        clock.now += 1.5
        packets = c.poll_replies()
        self.assertIn(0x533, list(map(opcode, packets)))
        attack = next(packet for packet in packets if opcode(packet) == 0x15f)
        self.assertEqual(struct.unpack_from('>IQ', attack, 12), (71139, boss))
        self.assertIn(37, _cast_layout(attack)[-1])
        self.assertEqual(store.state.powers[0][0], 0)
        at = store.state.social['drunk_challenge']['revive_at']
        self.assertEqual(at, now[0] + 5)
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        self.assertEqual((cold.state.powers[0][0], cold.state.social['drunk_challenge']['revive_at']), (0, at))
        self.assertNotIn(0x53d, list(map(opcode, c.poll_replies())))
        now[0] = at
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertNotIn(0x53d, list(map(opcode, c.poll_replies())))
        self.assertEqual(store.state.social['drunk_challenge']['revive_at'], at)
        self.assertEqual(store.state.powers[0][0], 0)
        mono[0] += 1
        self.assertIn(0x53d, list(map(opcode, c.poll_replies())))
        self.assertEqual(store.state.powers[0][0], store.state.powers[0][1])
        self.assertEqual(store.state.social['drunk_challenge']['revive_at'], 0)
        clock.now += 10
        self.assertNotIn(0x15f, list(map(opcode, c.poll_replies())))

        # Cold login uses the original return location and clears a saved
        # defeat before emitting the initial role powers, even without pose.
        proposed = copy.deepcopy(store.state)
        proposed.powers[0] = (0, proposed.powers[0][1])
        proposed.social['drunk_challenge']['revive_at'] = now[0] + 5
        store._commit(proposed)
        fresh = base.fresh()
        base.login(fresh)
        base.select(fresh, c.role)
        restored = fresh.active[2].store.state
        self.assertEqual(restored.powers[0][0], restored.powers[0][1])
        self.assertEqual(restored.social['drunk_challenge']['revive_at'], 0)
        self.assertIsNone(restored.travel['instance'])
