"""Native gift depot requests and mailbox transactions on temporary character saves."""
import copy
from concurrent.futures import ThreadPoolExecutor
import json
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from actor_activity_state import DAY
from build_create_role_probe import cs
import family_auction as auction
import family_drunk_mail_protocol as mail
import family_drunk_state as drunk
import family_gift_depot as gifts
import family_protocol as protocol
import family_wish as wish
import family_xiaoye as xiaoye
from native_family import FamilyService
from native_family_drunk_mail import FamilyDrunkMail
from native_purchase_store import ItemPolicy, PurchaseStore
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.social import test_social_state as fixtures
from weekly_calendar_state import week_start


class FamilyGiftDepotTests(unittest.TestCase):
    def setUp(self):
        base = fixtures.SocialStateTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        self.base = base
        self.wall = [1800000000]
        self.leader, self.recipient = base.stores
        for store in base.stores:
            store.policies[2500062] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            store.wall_clock = lambda: self.wall[0]
        for social in base.services:
            social.join_alliance(social.actor, 5)
            social.mall.snapshot_packets = lambda draft: []
            social.mall._restore = lambda: None
        family = base.service.create_family(base.actor, base.request, request_key='a' * 64)['family']
        self.family = family['id']
        proposal = copy.deepcopy(self.recipient.state)
        proposal.social.update(family_id=self.family, joined_at=self.wall[0] - gifts.JOIN_SECONDS + 1)
        self.recipient._commit(proposal)
        self.services = [FamilyService(social.actor, social.emit, social) for social in base.services]

    def packets(self, service, mid, payload, actor, seq=1):
        raw = struct.pack('>IIIIQI', 28 + len(payload), mid, 0, seq, actor, mid) + payload
        return {struct.unpack_from('>I', p, 4)[0]: p[12:] for p in service.handle_request(mid, raw)}

    def send(self, index, mid, payload, seq=1):
        return self.packets(self.services[index], mid, payload, self.base.roles[index]['actor_id'], seq)

    def deposit_awards(self, second=0):
        encounter = f'{self.family:016x}.{self.wall[0] + second}'
        draft = copy.deepcopy(self.leader.state)
        draft.social['gift_depot']['earned'][encounter] = 14
        self.leader._commit(draft)

    def native(self, packet, decoder):
        proc = CPU(packet)
        self.assertEqual(proc.run(decoder), (0, len(packet)))
        return proc

    def test_officer_exchanges_seed_and_distributes_shared_stock(self):
        self.deposit_awards()
        self.wall[0] = week_start(self.wall[0]) + gifts.JOIN_SECONDS
        for store in (self.leader, self.recipient):
            store.policies[wish.SEED] = ItemPolicy('normal', 99, allowed_flags=(0, 1))
        for social in self.base.services:
            social.mall.snapshot_packets = lambda: []
        state = copy.deepcopy(self.leader.state)
        state.social['commission']['projects']['5'] = [1, 0, 0]
        state.social['owned_family']['jade'] = 2*wish.SAPLING_JADE
        self.leader._commit(state)
        shop = struct.pack('>BQI', 1, 0, wish.SAPLING_SHOP)
        order = struct.pack('>BQIiI', 2, 0, wish.SAPLING_SHOP, wish.SAPLING_SHELF, 1)
        distribute = struct.pack('>IQIi', 1, self.recipient.actor, 2500062, 1) + cs(b'')

        def buy(index=1, seq=1):
            return struct.unpack('>iii', self.send(index, 0x37de, order, seq)[0x37dd][-12:])

        def give(seq=1):
            return struct.unpack('>i', self.send(1, gifts.DISTRIBUTE_REQ, distribute, seq)[gifts.DISTRIBUTE_RSP][-4:])[0]

        self.send(1, 0x37de, shop)
        self.assertEqual(buy()[-1], gifts.LOCAL_REJECT)
        self.assertEqual(give(), gifts.LOCAL_REJECT)
        self.base.service.set_family_duty([self.recipient.actor], 2, 'b'*64)
        self.send(1, 0x37de, shop)
        self.assertEqual(self.leader.state.social['family_economy']['day'], self.wall[0])

        paths = (self.leader.path, self.recipient.path)
        before = tuple(path.read_bytes() for path in paths)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('journal write failed')):
            self.assertEqual(buy()[-1], gifts.LOCAL_REJECT)
        self.assertEqual(tuple(path.read_bytes() for path in paths), before)
        with patch('native_purchase_store._finish_family_save', side_effect=OSError('save installation interrupted')):
            self.assertEqual(buy(), (0, 0, 0))
        self.assertEqual(buy(), (0, 0, 0))
        self.send(0, 0x37de, shop)
        self.assertEqual(buy(0)[-1], gifts.LOCAL_REJECT)

        cold_leader = PurchaseStore(self.leader.path, self.leader.actor, self.leader.policies)
        cold_buyer = PurchaseStore(self.recipient.path, self.recipient.actor, self.recipient.policies)
        self.assertEqual(cold_leader.state.social['family_economy']['jade_spent'], wish.SAPLING_JADE)
        self.assertEqual(cold_leader.state.social['owned_family'][wish.SAPLING_WEEK], self.wall[0])
        self.assertFalse(any(item.template_id == wish.SEED for item in cold_leader.state.items))
        seed, = [item for item in cold_buyer.state.items if item.template_id == wish.SEED]
        self.assertEqual((seed.count, seed.flags), (1, 1))
        self.assertEqual(self.recipient.state.next_guid, cold_buyer.state.next_guid)
        self.wall[0] += gifts.JOIN_SECONDS
        self.base.service.set_family_duty([self.recipient.actor], 12, 'c'*64)
        self.assertEqual(give(), 0)
        self.assertEqual(give(), 0)
        self.base.service.set_family_duty([self.recipient.actor], 3, 'd'*64)
        self.assertEqual(give(seq=2), gifts.LOCAL_REJECT)
        self.assertEqual(buy(seq=2)[-1], gifts.LOCAL_REJECT)
        row, = self.base.services[1].gift_inbox(self.wall[0])
        self.assertEqual(row['attachments'], ((2500062, 1),))

        self.base.service.set_family_duty([self.recipient.actor], 12, 'e'*64)
        for index in (0, 1):
            self.send(index, 0x37de, shop)
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(lambda index: buy(index, seq=3)[-1], (0, 1)))
        self.assertCountEqual(results, [0, gifts.LOCAL_REJECT])
        self.assertEqual(self.leader.state.social['family_economy']['jade_spent'], 2*wish.SAPLING_JADE)
        seeds = [item.count for holder in (self.leader, self.recipient)
                 for item in holder.state.items if item.template_id == wish.SEED]
        self.assertEqual(sum(seeds), 2)

    def test_native_dkp_adjustment_is_authorized_atomic_and_visible_in_history(self):
        leader, member = self.leader.actor, self.recipient.actor
        self.wall[0] += 1
        guild = f'{self.family:016x}'
        reason = '活动补记'.encode()

        def adjust(index, points, targets, seq, play=0):
            body = struct.pack('>Bq', play, points) + cs(reason) + struct.pack(f'>i{len(targets)}Q', len(targets), *targets)
            packet = self.send(index, protocol.DKP_ADJUST_REQ, body, seq)[protocol.DKP_ADJUST_RSP]
            self.assertEqual(struct.unpack_from('>Q', packet)[0], (leader, member)[index])
            return struct.unpack_from('>i', packet, 8)[0]

        def balance(actor):
            raw = self.send(0, protocol.DKP_CURRENT_REQ, struct.pack('>Q', actor))[protocol.DKP_CURRENT_RSP]
            return struct.unpack('>Qqq', raw)[1:]

        body = struct.pack('>Bq', 1, -3) + cs(reason) + struct.pack('>i2Q', 2, leader, member)
        native = self.native(body, 0x39e6ba0)
        self.assertEqual(native.read(OUTPUT, 1), 1)
        self.assertEqual(struct.unpack('<q', native.bytes(OUTPUT+1, 8))[0], -3)
        self.assertEqual(native.bytes(OUTPUT+9, len(reason)+1), reason+b'\0')
        self.assertEqual(native.read(OUTPUT+0x28, 4), 2)
        self.assertEqual(native.read(OUTPUT+0x34, 8), member)
        for delta in (-1001, 0, 1001):
            invalid = struct.pack('>Bq', 0, delta) + cs(reason) + struct.pack('>iQ', 1, member)
            self.assertEqual(self.send(0, protocol.DKP_ADJUST_REQ, invalid), {})

        self.assertLess(adjust(1, 2, (leader,), 1), 0)
        self.assertLess(adjust(0, 2, (member, member+1), 2), 0)
        paths = (self.leader.path, self.recipient.path)
        before = [path.read_bytes() for path in paths]
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('journal unavailable')):
            self.assertLess(adjust(0, 5, (leader, member), 3), 0)
        self.assertEqual([path.read_bytes() for path in paths], before)
        with patch('native_purchase_store._finish_family_save', side_effect=OSError('journal install interrupted')):
            self.assertEqual(adjust(0, 5, (leader, member), 3), 0)
        self.assertEqual(adjust(0, 5, (leader, member), 3), 0)
        self.assertEqual((balance(leader), balance(member)), ((5, 0), (5, 0)))
        self.assertLess(adjust(0, -6, (leader, member), 4), 0)
        self.base.service.set_family_duty([member], 12, 'b'*64)
        self.assertEqual(adjust(1, -2, (leader,), 5), 0)
        self.assertEqual(adjust(1, 4, (member,), 6, play=1), 0)
        self.assertLess(adjust(1, -4, (member, leader), 8), 0)
        self.assertEqual((balance(leader), balance(member)), ((3, 0), (5, 4)))
        raw = self.send(0, protocol.DKP_MEMBERS_REQ, struct.pack('>BQ', 0, self.family))[protocol.DKP_MEMBERS_RSP]
        self.native(raw, 0x39e47d0)
        self.assertEqual(struct.unpack_from('>QQ7q', raw, 5), (leader, self.family, 3, 5, 5, 5, 2, 2, 2))
        raw = self.send(0, gifts.CANDIDATES_REQ, bytes(4))[gifts.CANDIDATES_RSP]
        native = self.native(raw, 0x39e82c0)
        self.assertEqual(native.read(OUTPUT+4, 4), 1)
        self.assertEqual((native.read(OUTPUT+0x15, 8), native.read(OUTPUT+0x1d, 8)), (5, 4))

        for actor, kind, amount in ((leader, 8, -2), (member, 9, 4)):
            raw = self.send(0, protocol.DKP_RECORD_REQ, struct.pack('>Q', actor))[protocol.DKP_RECORD_RSP]
            native = self.native(raw, 0x39e6720)
            row = OUTPUT+20
            for i in range(native.read(OUTPUT+16, 4)):
                current = row+0x37*i
                if native.read(current+4, 4) == kind and native.read(current+16, 8) == member:
                    break
            else:
                self.fail('Manual DKP entry missing from the original history packet')
            self.assertEqual(struct.unpack('<q', native.bytes(current+8, 8))[0], amount)
            self.assertEqual(native.bytes(current+24, len(reason)+1), reason+b'\0')
        cold = PurchaseStore(self.leader.path, leader, self.leader.policies)
        self.assertEqual(cold.state.social['family_dkp'][guild]['adjustments'][-1],
                         [self.wall[0], 0, -2, member, reason.decode()])
        self.base.service.set_family_duty([member], 2, 'c'*64)
        self.assertLess(adjust(1, 1, (leader,), 7), 0)
        self.assertEqual(balance(leader), (3, 0))

    def test_team_dkp_uses_the_live_roster_and_only_adjusts_guild_members(self):
        from socket import socketpair
        from native_raid_team import RaidTeam, Registry
        from static.dungeons.test_raid_team import member as team_member

        registry = Registry(wall_clock=lambda: self.wall[0])
        guild = f'{self.family:016x}'
        leader, member = self.leader.actor, self.recipient.actor
        foreign = member+1

        def attach(actor):
            server, client = socketpair()
            self.addCleanup(server.close)
            self.addCleanup(client.close)
            coordinator = SimpleNamespace(role={'actor_id': actor}, session_nonce=f'team-{actor}',
                                          connection=server, npcs=SimpleNamespace(scene='dkp'),
                                          scene_ready=True, team_member=lambda: team_member(actor))
            team = RaidTeam(registry, coordinator, lambda *args, **kwargs: None)
            coordinator.team = team
            self.addCleanup(team.detach)
            return team

        admin, other, guest = (attach(actor) for actor in (leader, member, foreign))
        team_id = registry.create(admin.lease)
        registry.change_type(admin.lease, 2)
        for team in (other, guest):
            registry.answer(team.lease, registry.invite(admin.lease, team.actor), True)
        self.services[0].team_provider = lambda: admin
        self.services[1].team_provider = lambda: other
        body = struct.pack('>Bq', 1, 7) + cs('团队补记'.encode()) + struct.pack('>Q', team_id)
        native = self.native(body, 0x39e6fd0)
        self.assertEqual(native.read(OUTPUT+40, 8), team_id)

        def adjust(index, seq):
            raw = self.send(index, protocol.DKP_TEAM_REQ, body, seq)[protocol.DKP_TEAM_RSP]
            actor, error = struct.unpack('>Qi', raw)
            self.assertEqual(actor, (leader, member)[index])
            return error

        self.assertLess(adjust(1, 1), 0)
        self.assertEqual(adjust(0, 2), 0)
        registry.dismiss(admin.lease)
        self.assertEqual(adjust(0, 2), 0)
        self.assertLess(adjust(0, 3), 0)
        self.assertNotIn(guild, self.leader.state.social['family_dkp'])
        self.assertEqual(self.recipient.state.social['family_dkp'][guild]['adjustments'],
                         [[self.wall[0], 1, 7, leader, '团队补记']])

    def test_dkp_rule_changes_use_original_packets_and_affect_resource_scoring(self):
        import family_dkp as dkp
        import family_resource_donation as resources
        from native_items import NormalItem

        leader, member = self.leader.actor, self.recipient.actor
        guild = self.family
        reason = '活动计分调整'.encode()
        draft = copy.deepcopy(self.leader.state)
        draft.social['owned_family']['money'] = 5*dkp.RULE_COST
        self.leader._commit(draft)
        self.recipient.policies[2002054] = ItemPolicy('normal', 99, allowed_flags=(0, 1))
        draft = copy.deepcopy(self.recipient.state)
        draft.items.append(NormalItem(2002054, 4567890, 10, 1))
        dkp.record(draft.social, guild, dkp.MONEY, 100_000, self.wall[0]-1)
        self.recipient._commit(draft)
        self.base.services[1].mall.snapshot_packets = lambda draft=None: []

        def counts(index):
            result = self.send(index, protocol.DKP_RULE_COUNT_REQ, b'\0')[protocol.DKP_RULE_COUNT_RSP]
            return struct.unpack('>i', result)[0]

        def set_body(actor, score, note=reason):
            return struct.pack('>QQ', actor, guild) + cs(note) + struct.pack('>iiqq', 1, dkp.MONEY, score, 100_000)

        def change(index, score, seq, note=reason):
            body = set_body((leader, member)[index], score, note)
            raw = self.send(index, protocol.DKP_RULE_SET_REQ, body, seq)[protocol.DKP_RULE_SET_RSP]
            return struct.unpack('>Qi', raw)[1]

        def score_list():
            raw = self.send(1, protocol.DKP_RULES_REQ, struct.pack('>Q', guild))[protocol.DKP_RULES_RSP]
            proc = self.native(raw, 0x39e5110)
            self.assertEqual((proc.read(OUTPUT, 8), proc.read(OUTPUT+8, 4)), (guild, 10))
            return proc

        score_list()
        native = self.native(set_body(member, 3), 0x39e74d0)
        self.assertEqual((native.read(OUTPUT, 8), native.read(OUTPUT+8, 8)), (member, guild))
        self.assertLess(change(1, 3, 1), 0)
        self.assertLess(change(0, 3, 2, b''), 0)
        self.base.service.set_family_duty([member], 12, 'e'*64)
        before = (self.leader.path.read_bytes(), self.recipient.path.read_bytes())
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('no journal')):
            self.assertLess(change(1, 3, 3), 0)
        self.assertEqual((self.leader.path.read_bytes(), self.recipient.path.read_bytes()), before)
        self.assertEqual(change(1, 3, 3), 0)
        self.assertEqual(change(1, 3, 3), 0)
        self.assertEqual((counts(0), counts(1)), (0, 1))
        self.assertEqual(self.base.service.family_for(leader)['money'], 4*dkp.RULE_COST)
        self.assertEqual(self.leader.state.social['owned_family'][dkp.RULE_LOG],
                         [[self.wall[0], member, reason.decode(), [[8, 1, 3]]]])
        score_list()
        raw = self.send(0, protocol.DKP_RULE_LOG_REQ, struct.pack('>Q', guild))[protocol.DKP_RULE_LOG_RSP]
        native = self.native(raw, 0x39e5910)
        row = OUTPUT+12
        self.assertEqual((native.read(row+4, 8), native.read(row+0xc, 4),
                          native.read(row+0x20, 8), native.read(row+0x28, 8)), (member, dkp.MONEY, 1, 3))

        self.wall[0] += 1
        self.base.services[1].submit_resources(resources.BAG, 1, 'f'*64)
        current = self.send(0, protocol.DKP_CURRENT_REQ, struct.pack('>Q', member))[protocol.DKP_CURRENT_RSP]
        self.assertEqual(struct.unpack('>Qqq', current), (member, 4, 0))
        history = self.send(0, protocol.DKP_RECORD_REQ, struct.pack('>Q', member))[protocol.DKP_RECORD_RSP]
        native = self.native(history, 0x39e6720)
        self.assertEqual((native.read(OUTPUT+28, 8), native.read(OUTPUT+36, 8)), (3, 100_000))
        cold = PurchaseStore(self.recipient.path, member, self.recipient.policies)
        self.assertEqual(dkp.pve_records(cold.state.social, guild, self.wall[0])[-1][2:], (3, 100_000))
        draft = copy.deepcopy(self.recipient.state)
        for i in range(dkp.RULE_WEEK_LIMIT - 1):
            draft.social['operations'][f'{i:064x}'] = dict(action=dkp.RULE_ACTION, family_id=guild, at=self.wall[0])
        self.recipient._commit(draft)
        self.assertEqual(counts(1), dkp.RULE_WEEK_LIMIT)
        self.assertLess(change(1, 4, 4), 0)
        self.wall[0] = week_start(self.wall[0]) + 7*DAY
        self.assertEqual(counts(1), 0)
        self.assertEqual(change(1, 4, 5), 0)

    def test_candidate_snapshot_contains_dkp_and_this_weeks_original_activity_ids(self):
        import family_dkp as dkp
        import family_haihe as haihe
        import family_manor_battle as battle

        self.deposit_awards()
        week = week_start(self.wall[0])
        self.wall[0] = week + 7*DAY - 1
        actor, guild = self.recipient.actor, self.family
        state = copy.deepcopy(self.recipient.state)
        social = state.social
        dkp.record(social, guild, dkp.MONEY, 200_000, week-1)
        dkp.record(social, guild, dkp.WINE, 1, week+DAY)
        dkp.record(social, guild+1, dkp.MONEY, 5_000_000, week+DAY)
        dkp.record(social, guild, dkp.JADE, 100, self.wall[0]+DAY)
        dkp.record_pvp_activity(social, guild, dkp.PLUNDER, week-1)
        dkp.record_pvp_activity(social, guild, dkp.PLUNDER, week+3*DAY)
        social['drunk_challenge']['damage'][f'{guild:016x}.{week+2*DAY}'] = [12, 0]
        social['drunk_challenge']['damage'][f'{guild+1:016x}.{week+7*DAY}'] = [40, 0]
        overnight = f'{guild:016x}.{week+7*DAY-10}'
        social['drunk_challenge']['damage'][overnight] = [5, 0]
        drunk.add_rank_damage(social['drunk_challenge'], overnight, 5, week+7*DAY+3)
        opened = week + haihe.open_window()[0]
        gift = [haihe.rules()['schedule_rewards'][0]['grants'][2][1], 9]
        social['haihe_rewards'][f'{haihe.instance_id(guild, opened):016x}'] = dict(
            family=guild, opened=opened, level=150, gift=gift, settled=0, read=0, claimed=False)
        battle.record_entry(social, battle.CombatSide(week+DAY, 10, (guild, guild+1), 1))
        battle.record_entry(social, battle.CombatSide(week+6*DAY, 10, (guild, guild+1), 1))
        battle.record_entry(social, battle.CombatSide(week+3*DAY, 10, (guild+1, guild), 2, raid=True))
        self.recipient._commit(state)

        ask = struct.pack('>II', 1, 2500062)

        def snapshot():
            body = self.send(0, gifts.CANDIDATES_REQ, ask)[gifts.CANDIDATES_RSP]
            proc = self.native(body, 0x39e82c0)
            self.assertEqual(proc.read(OUTPUT+4, 4), 1)
            row = OUTPUT+8
            self.assertEqual(proc.read(row, 8), actor)
            self.assertEqual(proc.read(row+0x21, 4), 2500062)
            scores = (proc.read(row+0xd, 8), proc.read(row+0x15, 8))
            events = [proc.read(row+0x115+4*i, 4) for i in range(proc.read(row+0x111, 4))]
            periods = [proc.read(row+0x13d+8*i, 8) for i in range(4)]
            return scores, events, periods

        self.assertEqual(snapshot(), ((3, 100), [17092, 17093, 20025, 20026, 25001], [1, 3, 50, 100]))
        points = self.send(0, protocol.DKP_CURRENT_REQ, struct.pack('>Q', actor))[protocol.DKP_CURRENT_RSP]
        self.assertEqual(struct.unpack('>Qqq', points), (actor, 3, 100))
        self.wall[0] += 1
        self.assertEqual(snapshot(), ((3, 100), [], [0, 3, 0, 100]))
        self.wall[0] += battle.FIGHT_START
        self.assertEqual(snapshot(), ((3, 100), [17093, 20026], [0, 3, 0, 100]))

    def test_xiaoye_auction_lists_native_prices_and_pays_a_departed_winner_once(self):
        from native_mall_catalog import MallCatalog
        from family_xiaoye_mail import sent_at
        from mall_protocol import build_account_info
        from money_protocol import build_money_sync

        week = week_start(self.wall[0]) + 7 * DAY
        cutoff = sent_at(xiaoye.PRIOR, week)
        area = str(xiaoye.routes()[0][402001]['areas'][0])
        guild = f'{self.family:016x}'
        template = 1001802
        policy = MallCatalog().policies[template]
        for service in self.base.services:
            mall = service.mall
            mall.account = lambda mall=mall: build_account_info(mall.store.state.wallets['points'])
            mall.money = lambda mall=mall: build_money_sync(
                mall.actor, [0] * 20 + [mall.store.state.wallets['family_points']] + [0] * 17)
        for store, points in ((self.leader, 0), (self.recipient, 701)):
            store.policies[template] = policy
            draft = copy.deepcopy(store.state)
            draft.wallets.update(family_points=points, points=30000, bound_points=0)
            draft.social['xiaoye_damage'][str(week)] = {guild: {area: [50, 0]}}
            store._commit(draft)

        def listing(member=0, family=self.family):
            name = auction.ITEM_NAMES[template].encode()
            filters = struct.pack('>QQiiBIB', 1 << 29, 0, 1, 200, 7, 0x80000000, 0)
            page = struct.pack('>BQQQBBiiiBQ', 1, 0, family, 0, 0, 0, 0, 50, 1, 0, 0)
            result = self.send(member, auction.QUERY_REQ, bytes(1) + cs(name) + filters + page)[auction.QUERY_RSP]
            return struct.unpack_from('>iiii', result), self.native(result, 0x3ca5fb0)

        self.wall[0] = cutoff - 1
        self.assertEqual(listing()[0], (0, 0, 0, 0))
        self.assertFalse(self.leader.state.social['xiaoye_sales'])
        self.wall[0] = cutoff
        before = self.leader.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('xiaoye sale write failed')):
            self.assertLess(listing()[0][0], 0)
        self.assertEqual(self.leader.path.read_bytes(), before)
        rows, view = listing()
        self.assertEqual(rows, (0, 8, 0, 8))
        self.assertEqual(view.read(OUTPUT + 0x10 + 0x39f, 4), 1500)
        self.assertEqual(view.read(OUTPUT + 0x10 + 0x3ab, 4), cutoff + DAY)
        self.assertEqual(self.leader.state.social['xiaoye_sales'],
                         {f'p.{guild}.{week}': [[int(area), 1901226, [self.leader.actor, self.recipient.actor]]]})
        record = view.read(OUTPUT + 0x10, 8)
        self.assertEqual(listing(1)[1].read(OUTPUT + 0x10, 8), record)
        self.assertFalse(self.recipient.state.social['xiaoye_sales'])
        self.assertLess(listing(1, self.family + 1)[0][0], 0)

        def bid(member, price, seq):
            body = struct.pack('>QiBQB', record, price, 0, 0, 1)
            return struct.unpack_from('>i', self.send(member, auction.BID_REQ, body, seq)[auction.BID_RSP])[0]

        self.assertLess(bid(0, 1499, 7), 0)
        self.assertEqual(bid(0, 1500, 8), 0)
        self.assertEqual(self.leader.state.wallets['points'], 28500)
        self.assertLess(bid(1, 1574, 9), 0)
        self.assertEqual(bid(1, 1575, 10), 0)
        self.assertEqual(self.recipient.state.wallets['points'], 29126)
        self.assertEqual(self.recipient.state.wallets['family_points'], 0)

        lead, member = self.base.services
        self.services[0].auction.poll_replies()
        self.assertEqual(self.leader.state.wallets['points'], 30000)
        member.leave_family(member.actor, request_key='d' * 64)
        self.wall[0] = cutoff + DAY - 1
        self.assertEqual(member.gift_inbox(self.wall[0]), [])
        self.wall[0] += 1
        buyer = PurchaseStore(self.recipient.path, member.actor, self.recipient.policies, wall_clock=self.recipient.wall_clock)
        member.mall.store = buyer
        service = FamilyService(member.actor, member.emit, member)
        before = buyer.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('xiaoye dividend write failed')):
            self.assertEqual(service.auction.poll_replies(), [])
        self.assertEqual(buyer.path.read_bytes(), before)
        self.assertEqual(len(service.auction.poll_replies()), 2)
        self.assertEqual((buyer.state.wallets['family_points'], buyer.state.wallets['points']), (14, 29143))
        self.assertEqual(buyer.state.social['gift_depot']['auction']['payouts'][f'{record:016x}'],
                         [self.wall[0], 0, 14, 17, 0])
        lead_auction = FamilyService(lead.actor, lead.emit, lead).auction
        self.assertEqual(len(lead_auction.poll_replies()), 2)
        self.assertEqual((self.leader.state.wallets['family_points'], self.leader.state.wallets['bound_points']), (14, 17))
        prize = next(row for row in member.gift_inbox(self.wall[0]) if row.get('auction'))
        payout = next(row for row in member.gift_inbox(self.wall[0]) if 'auction_payout' in row)
        self.assertEqual(payout['title'], '枭野之战拍卖分红')
        self.assertEqual(prize['attachments'], ((template, 1),))
        mailbox = FamilyDrunkMail(SimpleNamespace(social=member), member.mall, member.role, member.emit)
        body = struct.pack('>iQQi', 2, 0, prize['id'], 2)
        self.assertEqual(self.packets(mailbox, mail.CLAIM_REQ, body, buyer.actor)[mail.CLAIM_RSP],
                         struct.pack('>Qi', prize['id'], 0))
        saved = buyer.path.read_bytes()
        self.packets(mailbox, mail.CLAIM_REQ, body, buyer.actor)
        self.assertEqual(buyer.path.read_bytes(), saved)
        stored, = [item for item in PurchaseStore(buyer.path, buyer.actor, buyer.policies).state.items
                   if item.template_id == template]
        self.assertEqual((stored.count, stored.flags), (1, 0))

    def test_existing_gift_depot_saves_keep_earned_stock_when_loaded(self):
        self.deposit_awards()
        doc = json.loads(self.leader.path.read_bytes())
        depot = doc['social']['gift_depot']
        expected = dict(depot)
        del depot['auction']
        for version in (90, 88, 72, 71):
            with self.subTest(version=version):
                if version == 88:
                    del depot['drunk_weeks']
                if version == 72:
                    del depot['warehouse_mail']
                doc['version'] = version
                before = json.dumps(doc).encode()
                self.leader.path.write_bytes(before)
                cold = PurchaseStore(self.leader.path, self.leader.actor, self.leader.policies)
                self.assertEqual(cold.state.social['gift_depot'], expected)
                self.assertEqual(self.leader.path.read_bytes(), before)

    def test_xiaoye_guild_award_caps_shared_stock_on_login(self):
        week = week_start(self.wall[0]) + gifts.JOIN_SECONDS
        self.wall[0] = week + 2 * DAY + xiaoye.WINDOWS[xiaoye.PRIOR][2]
        guild = f'{self.family:016x}'
        area = str(xiaoye.routes()[0][402001]['areas'][0])
        draft = copy.deepcopy(self.leader.state)
        draft.social['xiaoye_gifts'][f'{guild}.{week - gifts.JOIN_SECONDS}'] = {
            '2002046': 9996, '2500062': 9998}
        draft.social['xiaoye_damage'][str(week)] = {guild: {area: [1, 0]}}
        self.leader._commit(draft)

        self.services[1].initial()
        self.assertEqual(self.recipient.state.social['xiaoye_gifts'], {
            f'{guild}.{week}': {'2002046': 3, '2500062': 1}})
        stock = self.send(0, gifts.LIST_REQ, bytes(4))[gifts.LIST_RSP]
        self.assertEqual(struct.unpack('>iiiii', stock), (2, 2002046, 9999, 2500062, 9999))

    def test_drunk_week_award_retries_and_projects_shared_stock_and_jade(self):
        week = week_start(self.wall[0]) + gifts.JOIN_SECONDS
        cutoff = drunk.rank_cutoff(week)
        self.wall[0] = cutoff - 10
        self.deposit_awards()
        family_key = f'{self.family:016x}'
        encounter = f'{family_key}.{self.wall[0]}'
        draft = copy.deepcopy(self.leader.state)
        draft.social['owned_family']['health'] = 20500
        progress = draft.social['drunk_challenge']
        progress['damage'][encounter] = [20, 0]
        drunk.add_rank_damage(progress, encounter, 20, self.wall[0])
        self.leader._commit(draft)
        self.assertEqual(self.send(1, gifts.LIST_REQ, bytes(4))[gifts.LIST_RSP], struct.pack('>iii', 1, 2500062, 14))
        self.assertEqual(self.recipient.state.social['gift_depot']['drunk_weeks'], {})
        self.wall[0] = cutoff
        before_owner, before_member = self.leader.path.read_bytes(), self.recipient.path.read_bytes()
        jade = self.base.services[1].family_for(self.recipient.actor)['jade']
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            reply = self.send(1, gifts.LIST_REQ, bytes(4))
            self.assertEqual(reply[gifts.LIST_RSP], bytes(4))
        self.assertEqual(self.leader.path.read_bytes(), before_owner)
        self.assertEqual(self.recipient.path.read_bytes(), before_member)
        reply = self.send(1, gifts.LIST_REQ, bytes(4))[gifts.LIST_RSP]
        self.assertEqual(struct.unpack('<iii', self.native(reply, 0x39c58e0).bytes(OUTPUT, 12)), (1, 2500062, 20))
        key = f'{family_key}.{week}'
        expected = {key: dict(tier=6, boxes=6, jade=70000, sale=[51, 3])}
        self.assertEqual(self.recipient.state.social['gift_depot']['drunk_weeks'], expected)
        saved = self.recipient.path.read_bytes()
        self.assertEqual(self.send(0, gifts.LIST_REQ, bytes(4))[gifts.LIST_RSP], reply)
        self.assertEqual(self.send(1, gifts.LIST_REQ, bytes(4))[gifts.LIST_RSP], reply)
        self.assertEqual(self.leader.path.read_bytes(), before_owner)
        self.assertEqual(self.recipient.path.read_bytes(), saved)
        cold = PurchaseStore(self.recipient.path, self.recipient.actor, self.recipient.policies)
        self.assertEqual(cold.state.social['gift_depot']['drunk_weeks'], expected)
        simple = self.send(0, protocol.SIMPLE_REQ, bytes(4))[protocol.SIMPLE_RSP][8:]
        self.assertEqual(self.native(simple, 0x39ce880).read(OUTPUT + 0x2b5, 4), jade + 70000)

    def test_drunk_week_award_uses_health_before_overdue_maintenance(self):
        week = week_start(self.wall[0]) + gifts.JOIN_SECONDS
        cutoff = drunk.rank_cutoff(week)
        draft = copy.deepcopy(self.leader.state)
        draft.social['owned_family']['health'] = 20001
        progress = draft.social['drunk_challenge']
        encounter = f'{self.family:016x}.{cutoff - 1}'
        progress['damage'][encounter] = [20, 0]
        drunk.add_rank_damage(progress, encounter, 20, cutoff - 1)
        self.leader._commit(draft)
        self.wall[0] = week + gifts.JOIN_SECONDS
        self.services[0].initial()
        self.assertLess(self.leader.state.social['owned_family']['health'], 20001)
        key = f'{self.family:016x}.{week}'
        expected = {key: dict(tier=6, boxes=20, jade=70000, sale=[51, 3])}
        self.assertEqual(self.leader.state.social['gift_depot']['drunk_weeks'], expected)
        cutoff += gifts.JOIN_SECONDS
        late = f'{self.family:016x}.{cutoff}'
        draft = copy.deepcopy(self.leader.state)
        progress = draft.social['drunk_challenge']
        progress['damage'][late] = [30, 0]
        drunk.add_rank_damage(progress, late, 30, cutoff)
        self.leader._commit(draft)
        self.wall[0] += gifts.JOIN_SECONDS
        self.services[0].initial()
        self.assertEqual(self.leader.state.social['gift_depot']['drunk_weeks'], expected)

    def test_drunk_week_auction_query_lists_native_lots_until_expiry(self):
        week = week_start(self.wall[0]) + gifts.JOIN_SECONDS
        cutoff = drunk.rank_cutoff(week)
        self.wall[0] = cutoff - 1
        draft = copy.deepcopy(self.leader.state)
        draft.social['owned_family']['health'] = 20500
        progress = draft.social['drunk_challenge']
        encounter = f'{self.family:016x}.{self.wall[0]}'
        progress['damage'][encounter] = [20, 0]
        drunk.add_rank_damage(progress, encounter, 20, self.wall[0])
        self.leader._commit(draft)

        def request(guild, start=0, count=50, name='', *, mask=0x3f3fff3fffff8fff,
                    extended=0x3ff84, minimum=1, maximum=200, gender=7,
                    identity=0x80000000, affixes=()):
            filters = struct.pack('>QQiiBIB', mask, extended, minimum, maximum,
                                  gender, identity, len(affixes))
            tags = struct.pack(f'>{len(affixes)}I', *affixes)
            page = struct.pack('>BQQQBBiiiBQ', 1, 0, guild, 0, 0, 0, start, count, 1, 0, 0)
            return bytes(1) + cs(name.encode()) + filters + tags + page

        def listing(member, guild=self.family, **options):
            body = request(guild, **options)
            query = self.native(struct.pack('>I', auction.QUERY_REQ) + body, 0x3ca8ef0)
            self.assertEqual(query.read(OUTPUT + 4 + 0x64, 8), guild)
            result = self.send(member, auction.QUERY_REQ, body)[auction.QUERY_RSP]
            return result, self.native(result, 0x3ca5fb0)

        self.assertEqual(listing(0)[0], struct.pack('>iiiii', 0, 0, 0, 0, 1))
        self.wall[0] = cutoff
        before = self.recipient.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertLess(struct.unpack_from('>i', listing(1)[0])[0], 0)
        self.assertEqual(self.recipient.path.read_bytes(), before)
        result, view = listing(1)
        self.assertEqual(struct.unpack_from('>iiii', result), (0, 3, 0, 3))
        self.assertEqual(view.read(OUTPUT + 0xb83e, 4), 1)
        identifiers = set()
        for i in range(3):
            row = OUTPUT + 0x10 + i * 0x3af
            identifiers.add(view.read(row, 8))
            self.assertEqual(view.read(row + 0x8, 8), self.family)
            self.assertEqual(view.read(row + 0x12, 4), 1083009)
            self.assertEqual(view.read(row + 0x39b, 4), 1)
            self.assertEqual(view.read(row + 0x39f, 4), 8000)
            self.assertEqual(view.read(row + 0x3ab, 4), cutoff + 86400)
        self.assertEqual(len(identifiers), 3)
        self.assertEqual(listing(0)[0], result)
        page, view = listing(0, start=1, count=1, name='威如天狱')
        self.assertEqual(struct.unpack_from('>iiii', page), (0, 3, 1, 1))
        self.assertIn(view.read(OUTPUT + 0x10, 8), identifiers)
        growth_mask = sum(1 << category for category in (24, 31, 33, 35))
        growth_extended = sum(1 << (category - 40) for category in (53, 51, 56, 54, 52, 42, 48, 57))
        quality = 1 << (56 + 4)
        self.assertEqual(listing(1, mask=growth_mask | quality, extended=growth_extended)[0], result)
        self.assertEqual(listing(1, mask=quality, extended=1 << (54 - 40), gender=2, identity=1)[0], result)
        empty = struct.pack('>iiiii', 0, 0, 0, 0, 1)
        for filters in ({'name': '镇如五岳'}, {'mask': quality | (1 << 23), 'extended': 0},
                        {'mask': quality, 'extended': 1 << (56 - 40)},
                        {'mask': 1 << (56 + 3)}, {'minimum': 2}, {'affixes': (1,)}):
            with self.subTest(filters=filters):
                self.assertEqual(listing(1, **filters)[0], empty)
        self.assertLess(struct.unpack_from('>i', listing(1, guild=self.family ^ 1)[0])[0], 0)
        self.assertEqual(self.packets(self.services[1], auction.QUERY_REQ, request(self.family), self.leader.actor), {})
        self.wall[0] = cutoff + 86400
        self.assertEqual(listing(1)[0], struct.pack('>iiiii', 0, 0, 0, 0, 1))

    def test_auction_escrow_buyout_and_timed_sale_survive_retries(self):
        from mall_protocol import build_account_info
        from money_protocol import build_money_sync

        week = week_start(self.wall[0]) + gifts.JOIN_SECONDS
        cutoff = drunk.rank_cutoff(week)
        self.wall[0] = cutoff - 1
        for funding, service in zip((3000, 2000), self.base.services):
            mall = service.mall
            store = mall.store
            mall.account = lambda mall=mall: build_account_info(mall.store.state.wallets['points'])
            mall.money = lambda mall=mall: build_money_sync(
                mall.actor, [0] * 20 + [mall.store.state.wallets['family_points']] + [0] * 17)
            store.policies[1083009] = ItemPolicy('normal', 9999, allowed_flags=(0,))
            draft = copy.deepcopy(store.state)
            draft.wallets.update(points=30000, family_points=funding)
            store._commit(draft)
        draft = copy.deepcopy(self.leader.state)
        draft.social['owned_family']['health'] = 16500
        progress = draft.social['drunk_challenge']
        encounter = f'{self.family:016x}.{self.wall[0]}'
        progress['damage'][encounter] = [20, 0]
        drunk.add_rank_damage(progress, encounter, 20, self.wall[0])
        self.leader._commit(draft)
        self.wall[0] = cutoff

        def listing(order=0, ascending=0, start=0, count=50):
            request = bytes(1) + cs(b'') + struct.pack('>QQiiBIBBQQQBBiiiBQ',
                0x3f3fff3fffff8fff, 0x3ff84, 1, 200, 7, 0x80000000, 0,
                1, 0, self.family, 0, order, ascending, start, count, 1, 0, 0)
            return self.native(self.send(0, auction.QUERY_REQ, request)[auction.QUERY_RSP], 0x3ca5fb0)

        view = listing()
        record = view.read(OUTPUT + 0x10, 8)
        fixed = view.read(OUTPUT + 0x10 + 0x3af, 8)

        def bid(member, amount, seq=1, lot=record):
            payload = struct.pack('>QiB', lot, amount, 0) + bytes(8) + b'\x01'
            request = self.native(payload, 0x3ca6830)
            self.assertEqual((request.read(OUTPUT, 8), request.read(OUTPUT + 8, 4)), (lot, amount))
            packet = self.send(member, auction.BID_REQ, payload, seq)[auction.BID_RSP]
            reply = self.native(packet, 0x3ca6a10)
            return struct.unpack_from('>i', packet)[0], reply

        def balances(store):
            return store.state.wallets['family_points'], store.state.wallets['points']

        recent = copy.deepcopy(self.recipient.state)
        recent.social['joined_at'] = cutoff - 86400
        self.recipient._commit(recent)
        self.assertLess(bid(1, 8000)[0], 0)
        recent = copy.deepcopy(self.recipient.state)
        recent.social['joined_at'] -= 1
        self.recipient._commit(recent)
        self.assertLess(bid(0, 7999)[0], 0)
        self.assertLess(bid(0, 8000, lot=record ^ 1)[0], 0)
        self.assertEqual(balances(self.leader), (3000, 30000))
        status, reply = bid(0, 8000)
        self.assertEqual(status, 0)
        self.assertEqual((reply.read(OUTPUT + 4, 8), reply.read(OUTPUT + 0x24, 8)), (record, self.leader.actor))
        self.assertEqual(balances(self.leader), (0, 25000))
        saved = self.leader.path.read_bytes()
        self.assertEqual(bid(0, 8000)[0], 0)
        self.assertEqual(self.leader.path.read_bytes(), saved)
        self.assertLess(bid(1, 8399)[0], 0)
        self.wall[0] = cutoff + 86398
        before = self.recipient.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertLess(bid(1, 8400)[0], 0)
        self.assertEqual(self.recipient.path.read_bytes(), before)
        self.assertEqual(bid(1, 8400)[0], 0)
        self.assertEqual(balances(self.recipient), (0, 23600))
        self.assertEqual(listing().read(OUTPUT + 0x10 + 0x3a3, 8), self.recipient.actor)
        for order in (1, 2):
            with self.subTest(order=order):
                first = listing(order, ascending=1, count=1)
                second = listing(order, ascending=1, start=1, count=1)
                self.assertEqual(first.read(OUTPUT + 0x10, 8), fixed)
                self.assertEqual(second.read(OUTPUT + 0x10, 8), record)
                self.assertEqual(listing(order, count=1).read(OUTPUT + 0x10, 8), record)
        my_bids = bytes(13)
        self.native(my_bids, 0x3ca6fc0)
        listed = self.send(0, auction.MY_BIDS_REQ, my_bids)[auction.MY_BIDS_RSP]
        my_view = CPU(listed + b'\0')
        self.assertEqual(my_view.run(0x3ca7ab0), (0, len(listed)))
        self.assertEqual(my_view.read(OUTPUT + 4, 4), 1)
        self.assertEqual(my_view.read(OUTPUT + 8, 8), record)
        self.assertEqual(my_view.read(OUTPUT + 40, 8), self.recipient.actor)
        self.assertEqual(my_view.read(OUTPUT + 52, 4), 8000)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(self.services[0].auction.poll_replies(), [])
        self.assertEqual(self.leader.path.read_bytes(), saved)
        self.leader = PurchaseStore(self.leader.path, self.leader.actor, self.leader.policies,
                                    wall_clock=self.leader.wall_clock)
        social = self.base.services[0]
        social.mall.store = self.leader
        self.services[0] = FamilyService(social.actor, social.emit, social)
        money, account, exceeded = self.services[0].auction.poll_replies()
        self.assertEqual(struct.unpack_from('>Q', money, 20 + 20 * 8)[0], 3000)
        self.assertEqual(struct.unpack_from('>I', account, 4)[0], 0x3a68)
        self.assertEqual(struct.unpack_from('>I', exceeded, 4)[0], auction.PRICE_EXCEEDED)
        notice = self.native(exceeded[12:], 0x3ca6b20)
        self.assertEqual((notice.read(OUTPUT, 8), notice.read(OUTPUT + 12, 4), notice.read(OUTPUT + 16, 4)),
                         (record, 8000, 8400))
        self.assertEqual(balances(self.leader), (3000, 30000))
        self.assertEqual(self.services[0].auction.poll_replies(), [])

        before = self.recipient.path.read_bytes()
        self.assertLess(bid(1, 24000, seq=2, lot=fixed)[0], 0)
        self.assertEqual(self.recipient.path.read_bytes(), before)
        self.assertEqual(bid(0, 24000, seq=2, lot=fixed)[0], 0)
        self.assertEqual(balances(self.leader), (0, 9000))
        self.assertEqual(listing().read(OUTPUT + 0xc, 4), 1)
        for index, expected in ((0, [auction.mail_id(fixed)]), (1, [])):
            social = self.base.services[index]
            self.assertEqual([m['id'] for m in social.gift_inbox(self.wall[0])], expected)

        self.wall[0] = cutoff + 86399
        self.assertEqual(bid(1, 8820, seq=2)[0], 0)
        self.assertEqual(balances(self.recipient), (0, 23180))
        ends = self.wall[0] + 300
        self.assertEqual(listing().read(OUTPUT + 0x10 + 0x3ab, 4), ends)
        self.wall[0] = ends - 1
        self.assertEqual(self.base.services[1].gift_inbox(self.wall[0]), [])
        self.wall[0] = ends
        self.assertLess(bid(0, 9261, seq=3)[0], 0)
        self.assertEqual(listing().read(OUTPUT + 0xc, 4), 0)
        self.assertEqual(self.services[1].auction.poll_replies(), [])
        self.assertEqual(self.recipient.state.social['gift_depot']['auction']['payouts'], {})
        social = self.base.services[1]
        row, = social.gift_inbox(self.wall[0])
        self.assertEqual((row['id'], row['attachments']), (auction.mail_id(record), ((1083009, 1),)))
        mailbox = FamilyDrunkMail(SimpleNamespace(social=social), social.mall, social.role, social.emit)
        claim = struct.pack('>iQQi', 2, 0, row['id'], 2)
        before = self.recipient.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            attempt = self.packets(mailbox, mail.CLAIM_REQ, claim, self.recipient.actor)[mail.CLAIM_RSP]
            self.assertLess(struct.unpack('>Qi', attempt)[1], 0)
        self.assertEqual(self.recipient.path.read_bytes(), before)
        self.assertEqual(self.packets(mailbox, mail.CLAIM_REQ, claim, self.recipient.actor)[mail.CLAIM_RSP],
                         struct.pack('>Qi', row['id'], 0))
        saved = self.recipient.path.read_bytes()
        self.packets(mailbox, mail.CLAIM_REQ, claim, self.recipient.actor)
        self.assertEqual(self.recipient.path.read_bytes(), saved)
        cold = PurchaseStore(self.recipient.path, self.recipient.actor, self.recipient.policies)
        item, = [item for item in cold.state.items if item.template_id == 1083009]
        self.assertEqual((item.count, item.flags, balances(cold)), (1, 0, (0, 23180)))

    def test_feitian_dividend_recovers_for_former_member_without_a_bid(self):
        import family_feitian as feitian
        from mall_protocol import build_account_info
        from money_protocol import build_money_sync

        self.wall[0] += 8 * 86400
        killed_at = self.wall[0]
        key = f'{feitian.instance_id(self.family, week_start(killed_at)):016x}'
        leader, member = self.base.services
        participants = sorted((leader.actor, member.actor))
        for social in self.base.services:
            mall = social.mall
            mall.account = lambda mall=mall: build_account_info(mall.store.state.wallets['points'])
            mall.money = lambda mall=mall: build_money_sync(mall.actor, [0] * 38)
        draft = copy.deepcopy(self.leader.state)
        draft.wallets.update(points=12000, family_points=2000)
        draft.social['feitian_damage'][key] = {'5365': [feitian.BOSS_HP, 0, killed_at]}
        draft.social['feitian_sales'][key] = dict(guild=self.family, bosses={'5365': [13000, participants, []]})
        self.leader._commit(draft)
        actors = {leader.actor: self.leader.state.social, member.actor: self.recipient.state.social}
        record, = auction.lot_view(actors)

        legacy = json.loads(self.leader.path.read_bytes())
        legacy['version'] = 104
        legacy['social']['feitian_sales'][key]['bosses']['5365'] = 13000
        legacy_path = self.base.root / 'before-feitian-dividends.mall.json'
        legacy_bytes = json.dumps(legacy).encode()
        legacy_path.write_bytes(legacy_bytes)
        old = PurchaseStore(legacy_path, leader.actor, self.leader.policies)
        old_lots = auction.lot_view(actors | {leader.actor: old.state.social})
        self.assertEqual(list(old_lots), [record])
        self.assertEqual(old_lots[record].participants, ())
        self.assertEqual(legacy_path.read_bytes(), legacy_bytes)

        bid = struct.pack('>QiBQB', record, 5000, 0, 0, 1)
        response = self.send(0, auction.BID_REQ, bid)[auction.BID_RSP]
        self.assertEqual(struct.unpack_from('>iQ', response), (0, record))
        member.leave_family(member.actor, request_key='d' * 64)
        self.wall[0] = killed_at + 86400 - 1
        cold = PurchaseStore(self.recipient.path, member.actor, self.recipient.policies, wall_clock=self.recipient.wall_clock)
        ticks = [100]
        cold.mono_clock = lambda: ticks[0]
        member.mall.store = cold
        service = FamilyService(member.actor, member.emit, member)
        self.assertEqual(service.auction.poll_replies(), [])
        self.assertEqual(cold.state.social['family_id'], 0)
        self.assertFalse(member.gift_inbox(self.wall[0]))
        self.wall[0] += 1
        ticks[0] += 3
        before = cold.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(service.auction.poll_replies(), [])
        self.assertEqual(cold.path.read_bytes(), before)
        self.assertEqual(len(service.auction.poll_replies()), 2)
        self.assertEqual((cold.state.wallets['bound_points'], cold.state.wallets['family_points']), (60, 40))
        payout, = member.gift_inbox(self.wall[0])
        self.assertEqual(payout['title'], '非天之境拍卖分红')
        self.assertEqual(cold.state.social['gift_depot']['auction']['payouts'][f'{record:016x}'],
                         [self.wall[0], 60, 40, 0, 0])
        before = cold.path.read_bytes()
        member.mall.store = PurchaseStore(cold.path, member.actor, cold.policies, wall_clock=cold.wall_clock)
        self.assertEqual(FamilyService(member.actor, member.emit, member).auction.poll_replies(), [])
        self.assertEqual(cold.path.read_bytes(), before)
        self.assertEqual(len(self.services[0].auction.poll_replies()), 2)
        self.assertEqual((self.leader.state.wallets['points'], self.leader.state.wallets['family_points']), (9060, 40))

    def test_auction_dividends_credit_eligible_members_once_after_relogin(self):
        from mall_protocol import build_account_info
        from money_protocol import build_money_sync

        week = week_start(self.wall[0]) + gifts.JOIN_SECONDS
        cutoff = drunk.rank_cutoff(week)
        self.wall[0] = cutoff - 1
        encounter = f'{self.family:016x}.{self.wall[0]}'
        for social in self.base.services:
            mall = social.mall
            store = mall.store
            mall.account = lambda mall=mall: build_account_info(mall.store.state.wallets['points'])
            mall.money = lambda mall=mall: build_money_sync(mall.actor, [0] * 38)
            draft = copy.deepcopy(store.state)
            draft.wallets.update(points=12000, family_points=3000, bound_points=0)
            if store is self.leader:
                draft.social['owned_family']['health'] = 13000
            progress = draft.social['drunk_challenge']
            progress['damage'][encounter] = [20, 0]
            drunk.add_rank_damage(progress, encounter, 20, self.wall[0])
            store._commit(draft)

        self.wall[0] = cutoff
        query = bytes(1) + cs(b'') + struct.pack('>QQiiBiBBQQQBBiiiBQ',
            0, 0, 0, 0, 0, 0, 0, 1, 0, self.family, 0, 0, 0, 0, 50, 1, 0, 0)
        page = self.send(1, auction.QUERY_REQ, query)[auction.QUERY_RSP]
        record, = struct.unpack_from('>Q', page, 16)
        key = f'{record:016x}'
        bid = struct.pack('>QiBQB', record, 8000, 0, 0, 1)
        self.assertEqual(struct.unpack_from('>i', self.send(1, auction.BID_REQ, bid)[auction.BID_RSP])[0], 0)
        self.assertEqual(self.recipient.state.wallets['points'], 7000)
        clear = struct.pack('>iQ', 1, record)
        self.native(clear, 0x395d0b0)
        rejected = self.send(1, auction.CLEAR_BIDS_REQ, clear)[auction.CLEAR_BIDS_RSP]
        self.assertLess(struct.unpack_from('>i', rejected)[0], 0)
        doc = json.loads(self.recipient.path.read_bytes())
        doc['version'] = 91
        del doc['social']['gift_depot']['auction']['payouts']
        del doc['social']['gift_depot']['auction']['cleared']
        old_bytes = json.dumps(doc).encode()
        self.recipient.path.write_bytes(old_bytes)
        self.recipient = PurchaseStore(self.recipient.path, self.recipient.actor, self.recipient.policies,
                                       wall_clock=self.recipient.wall_clock)
        self.assertEqual(self.recipient.path.read_bytes(), old_bytes)
        social = self.base.services[1]
        social.mall.store = self.recipient
        self.services[1] = FamilyService(social.actor, social.emit, social)

        self.wall[0] = cutoff + 86400
        before = self.leader.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(self.services[0].auction.poll_replies(), [])
        self.assertEqual(self.leader.path.read_bytes(), before)
        self.assertEqual(len(self.services[0].auction.poll_replies()), 2)
        self.assertEqual(len(self.services[1].auction.poll_replies()), 2)
        self.assertEqual((self.leader.state.wallets['family_points'], self.leader.state.wallets['bound_points']), (3045, 75))
        self.assertEqual((self.recipient.state.wallets['family_points'], self.recipient.state.wallets['points']), (45, 7075))
        self.assertEqual(self.leader.state.social['gift_depot']['auction']['payouts'][key], [self.wall[0], 75, 45, 0, 0])
        self.assertEqual(self.recipient.state.social['gift_depot']['auction']['payouts'][key], [self.wall[0], 0, 45, 75, 0])

        social = self.base.services[0]
        mailbox = FamilyDrunkMail(SimpleNamespace(social=social), social.mall, social.role, social.emit)
        # Existing personal ranking mail is independent of the payout notice.
        mailbox.checked_rank_weeks.add(week)
        self.assertEqual(mailbox.poll_gift_mail(), [mail.new_mail()])
        row, = social.gift_inbox(self.wall[0])
        self.assertTrue(row['claimed'])
        self.assertEqual(row['attachments'], ())
        read = struct.pack('>iQQ', 0, 0, row['id'])
        response = self.packets(mailbox, mail.READ_REQ, read, self.leader.actor)[mail.READ_RSP]
        self.assertIn('75 绑定点券'.encode(), response)
        self.assertEqual(social.gift_inbox(self.wall[0])[0]['read_at'], self.wall[0])

        before = [store.path.read_bytes() for store in (self.leader, self.recipient)]
        for index, store in enumerate((self.leader, self.recipient)):
            cold = PurchaseStore(store.path, store.actor, store.policies, wall_clock=store.wall_clock)
            social = self.base.services[index]
            social.mall.store = cold
            service = FamilyService(social.actor, social.emit, social)
            self.assertEqual(service.auction.poll_replies(), [])
            self.assertEqual(store.path.read_bytes(), before[index])
        rejected = self.send(0, auction.CLEAR_BIDS_REQ, clear)[auction.CLEAR_BIDS_RSP]
        self.assertLess(struct.unpack_from('>i', rejected)[0], 0)
        cleared = self.send(1, auction.CLEAR_BIDS_REQ, clear)[auction.CLEAR_BIDS_RSP]
        self.assertEqual(self.native(cleared, 0x3ca7770).read(OUTPUT + 8, 8), record)
        saved = self.recipient.path.read_bytes()
        self.assertEqual(self.send(1, auction.CLEAR_BIDS_REQ, clear)[auction.CLEAR_BIDS_RSP], cleared)
        self.assertEqual(self.recipient.path.read_bytes(), saved)
        result = self.send(1, auction.MY_BIDS_REQ, bytes(13))[auction.MY_BIDS_RSP]
        self.assertEqual(result, bytes(12))
        titles = {row['title'] for row in self.base.services[1].gift_inbox(self.wall[0])}
        self.assertEqual(titles, {'醉侠挑战拍卖分红', '帮派拍卖成交'})
        self.wall[0] -= 1
        late = struct.pack('>QiBQB', record, 8400, 0, 0, 1)
        rejected = self.send(0, auction.BID_REQ, late, seq=3)[auction.BID_RSP]
        self.assertLess(struct.unpack_from('>i', rejected)[0], 0)

    def test_shared_stock_eligibility_weekly_limit_and_mail_retry(self):
        self.deposit_awards()
        self.deposit_awards(-604800)
        self.assertEqual(self.recipient.state.social['gift_depot']['earned'], {})
        stock = self.send(0, gifts.LIST_REQ, bytes(4))[gifts.LIST_RSP]
        proc = self.native(stock, 0x39c58e0)
        self.assertEqual(struct.unpack('<iii', proc.bytes(OUTPUT, 12)), (1, 2500062, 28))
        ask = struct.pack('>II', 1, 2500062)
        body = self.send(0, gifts.CANDIDATES_REQ, ask)[gifts.CANDIDATES_RSP]
        self.assertEqual(body, bytes(8))
        self.wall[0] += 1
        body = self.send(0, gifts.CANDIDATES_REQ, ask)[gifts.CANDIDATES_RSP]
        proc = self.native(body, 0x39e82c0)
        self.assertEqual(proc.read(OUTPUT + 4, 4), 1)
        self.assertEqual(proc.read(OUTPUT + 8, 8), self.recipient.actor)
        self.assertEqual(struct.unpack('<iii', proc.bytes(OUTPUT + 8 + 33, 12)), (2500062, 0, 20))

        def prepare(count):
            return struct.pack('>IQIi', 1, self.recipient.actor, 2500062, count) + cs('醉侠奖励'.encode())

        def result(index, count, seq):
            packets = self.send(index, gifts.DISTRIBUTE_REQ, prepare(count), seq)
            proc = self.native(packets[gifts.DISTRIBUTE_RSP], 0x39c63b0)
            return struct.unpack('<i', proc.bytes(OUTPUT + 4 + 0x4c, 4))[0], packets

        self.assertLess(result(1, 20, 2)[0], 0)
        self.assertLess(result(0, 21, 3)[0], 0)
        before = self.leader.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertLess(result(0, 20, 4)[0], 0)
        self.assertEqual(self.leader.path.read_bytes(), before)
        self.assertEqual(self.base.services[1].gift_inbox(self.wall[0]), [])
        success, packets = result(0, 20, 4)
        self.assertEqual(success, 0)
        self.assertEqual(struct.unpack('>iii', packets[gifts.LIST_RSP]), (1, 2500062, 8))
        self.assertEqual(result(0, 20, 4), (success, packets))
        self.assertLess(result(0, 1, 5)[0], 0)
        body = self.send(1, gifts.CANDIDATES_REQ, ask)[gifts.CANDIDATES_RSP]
        proc = self.native(body, 0x39e82c0)
        self.assertEqual(proc.read(OUTPUT + 8 + 33 + 4, 4), 20)

        social = self.base.services[1]
        row, = social.gift_inbox(self.wall[0])
        self.assertEqual(row['attachments'], ((2500062, 20),))
        mailbox = FamilyDrunkMail(SimpleNamespace(social=social), social.mall, social.role, social.emit)
        listed = self.packets(mailbox, mail.LIST_REQ, bytes(20), self.recipient.actor)
        self.assertIn(mail.LIST_RSP, listed)
        read = struct.pack('>iQQ', 0, 0, row['id'])
        claim = struct.pack('>iQQi', 2, 0, row['id'], 2)
        self.assertIn(mail.READ_RSP, self.packets(mailbox, mail.READ_REQ, read, self.recipient.actor))
        before = self.recipient.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            failed = self.packets(mailbox, mail.CLAIM_REQ, claim, self.recipient.actor)[mail.CLAIM_RSP]
            self.assertLess(struct.unpack_from('>i', failed, 8)[0], 0)
        self.assertEqual(self.recipient.path.read_bytes(), before)
        self.assertEqual(self.packets(mailbox, mail.CLAIM_REQ, claim, self.recipient.actor)[mail.CLAIM_RSP], struct.pack('>Qi', row['id'], 0))
        saved = self.recipient.path.read_bytes()
        self.packets(mailbox, mail.CLAIM_REQ, claim, self.recipient.actor)
        self.assertEqual(self.recipient.path.read_bytes(), saved)
        cold = PurchaseStore(self.recipient.path, self.recipient.actor, self.recipient.policies)
        item, = [i for i in cold.state.items if i.template_id == 2500062]
        self.assertEqual((item.count, item.flags), (20, 1))
        self.assertTrue(cold.state.social['gift_depot']['mailbox'][f"{row['id']:016x}"][1])

        self.wall[0] += gifts.JOIN_SECONDS
        self.assertEqual(result(0, 1, 6)[0], 0)
