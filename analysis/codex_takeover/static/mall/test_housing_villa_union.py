"""预共建客户端协议、真实socket队伍、隔离持久化与竞拍限制。"""
from copy import deepcopy
from pathlib import Path
import socket
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_protocol as villa_wire
import housing_villa_union as union
import housing_villa_union_protocol as wire
import housing_villa_union_mail as union_mail
import family_drunk_mail_protocol as mail_wire
from housing_furniture import HousingFurniture
from native_family_drunk_mail import FamilyDrunkMail
from native_purchase_store import PurchaseStore
from native_raid_team import RaidTeam, Registry
from role_appearance_store import store_path
from static.mall.emulate_empty_actor import CPU, STREAM
from static.mall.test_housing_placement_protocol import request


ACTORS = (0x10000034FA031, 0x10000034FA032)


def member(actor):
    return dict(actor=actor, name=f'共建{actor & 0xffff}', map_id=10004, instance=0,
        x=123503, y=101988, hp=48002, max_hp=48002, mp=808, max_mp=808,
        dingli=7, max_dingli=10, career=5, level=130, gender=0, gongli=36277, zhanli=34292)


def decode(mid, packet):
    cpu = CPU(packet[12:])
    cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
    return cpu.run(0x3BAC610)


class VillaUnionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.now = [1_795_840_000]
        self.monotonic = [100.0]
        self.registry = Registry(clock=lambda: self.monotonic[0], wall_clock=lambda: self.now[0])
        self.sockets = []
        self.leases = []
        self.teams = []
        self.malls = {}
        self.housings = {}
        for actor in ACTORS:
            self.add_actor(actor)
        leader, guest = self.teams
        self.registry.create(leader.lease)
        token = self.registry.invite(leader.lease, ACTORS[1])
        self.assertTrue(self.registry.answer(guest.lease, token, True))
        for team in self.teams:
            self.registry.poll(team.lease)

    def add_actor(self, actor):
        server, client = socket.socketpair()
        self.sockets.extend((server, client))
        store = PurchaseStore(store_path(self.root, actor), actor, {},
            initial_wallets={'silver': 10_000_000}, wall_clock=lambda: self.now[0])
        if store.persisted_sha256 is None:
            store._commit(deepcopy(store.state))
        mall = SimpleNamespace(actor=actor, store=store, role={'level': 100, 'name': f'共建{actor & 0xffff}'},
            emit=lambda *args, **kwargs: None, money=lambda: b'wallet')
        coordinator = SimpleNamespace(role={'actor_id': actor}, session_nonce=f'union:{actor}',
            connection=server, npcs=SimpleNamespace(scene=f'scene:{actor}'), scene_ready=True,
            team_member=lambda actor=actor: member(actor))
        team = RaidTeam(self.registry, coordinator, mall.emit)
        coordinator.team = team
        self.teams.append(team)
        self.leases.append(team.lease)
        self.malls[actor] = mall
        self.housings[actor] = SimpleNamespace(store=store, mall=mall, team_provider=lambda team=team: team)
        self.registry.bind_social_store(team.lease, store)
        return team

    def tearDown(self):
        for lease in self.leases:
            if lease.token in self.registry.peers:
                self.registry.unregister(lease)
        for connection in self.sockets:
            connection.close()

    def call(self, actor, mid, body):
        return HousingFurniture.handle_request(self.housings[actor], mid, request(mid, body, actor=actor))

    def assert_packet(self, packet, mid):
        self.assertEqual(int.from_bytes(packet[4:8], 'big'), mid)
        self.assertEqual(decode(mid, packet), (0, len(packet)-12))

    def create_pending(self):
        result, = self.call(ACTORS[0], wire.CREATE, b'\0')
        self.assert_packet(result, wire.CREATED)
        notice, = self.registry.poll(self.teams[1].lease)
        self.assert_packet(notice, wire.INVITED)
        return result

    def confirm(self, actor, agree=1, kind=0):
        return self.call(actor, wire.CONFIRM, struct.pack('>BB', agree, kind))

    def grant_lands(self, actors, indices):
        state = auction.world_state(self.malls[ACTORS[0]].store, open_today=True)
        begin = state['epoch'] + catalog.bid_terms()['iShowTime'] * 60
        end = begin + catalog.bid_terms()['iFreeBidTime'] * 60
        lands = list(catalog.local_lands())
        for actor, index in zip(actors, indices, strict=True):
            state['lots'][str(lands[index])] = [actor, 500_000, begin, end, True]
        from native_purchase_store import _replace_purchase_bytes
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        return state

    def test_invite_confirmation_is_idempotent_and_persists_the_complete_roster(self):
        self.create_pending()
        first, = self.confirm(ACTORS[0])
        self.assert_packet(first, wire.CONFIRMED)
        self.assert_packet(self.registry.poll(self.teams[1].lease)[0], wire.CONFIRMED)
        repeated, = self.confirm(ACTORS[0])
        self.assert_packet(repeated, wire.CONFIRMED)
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['pre_unions'], [])

        complete, notice = self.confirm(ACTORS[1])
        self.assert_packet(complete, wire.CONFIRMED)
        self.assert_packet(notice, wire.CHANGE_EVENT)
        peer_packets = self.registry.poll(self.teams[0].lease)
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in peer_packets],
                         [wire.CONFIRMED, wire.CHANGE_EVENT])
        state = auction.world_state(self.malls[ACTORS[0]].store)
        self.assertEqual(state['pre_unions'], [dict(members=list(ACTORS), created=self.now[0])])
        reopened = PurchaseStore(store_path(self.root, ACTORS[0]), ACTORS[0], {},
            wall_clock=lambda: self.now[0])
        self.assertEqual(auction.world_state(reopened)['pre_unions'], state['pre_unions'])

        query, = self.call(ACTORS[1], wire.QUERY, b'\0')
        self.assert_packet(query, wire.STATUS)
        self.assertEqual(query[17], 2)
        before = (self.root / auction.WORLD_FILE).read_bytes()
        repeated, = self.confirm(ACTORS[1])
        self.assertEqual(repeated[17], 0)
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), before)

    def test_same_district_is_enforced_and_union_filter_selects_eligible_lots(self):
        self.create_pending()
        self.confirm(ACTORS[0])
        self.confirm(ACTORS[1])
        ids = list(catalog.local_lands())
        district = lambda land: catalog.lands()[catalog.local_lands()[land][2]]['iDistrictID']
        land_a = ids[0]
        land_b = next(land for land in ids[1:] if district(land) == district(land_a))
        other = next(land for land in ids if district(land) != district(land_a))
        self.now[0] += catalog.bid_terms()['iShowTime'] * 60
        self.assertEqual(auction.bid(self.malls[ACTORS[0]], land_a, 500_000, level=100), 0)
        self.assertEqual(auction.bid(self.malls[ACTORS[1]], other, 500_000, level=100),
                         union.unions.DIFFERENT_DISTRICT)
        self.assertEqual(auction.bid(self.malls[ACTORS[1]], land_b, 500_000, level=100), 0)
        state = auction.world_state(self.malls[ACTORS[0]].store)
        self.assertEqual(union.unions.bid_districts(state, ACTORS[0]), {union.unions.district(land_a)})

        body = b''.join(struct.pack('>Bi', 0, 0) for _ in range(6)) + struct.pack('>BBi', 1, 0, 1)
        reply, = self.call(ACTORS[0], villa_wire.BROWSE, body)
        self.assertEqual(int.from_bytes(reply[4:8], 'big'), villa_wire.BROWSE_REPLY)
        self.assertEqual(decode(villa_wire.BROWSE_REPLY, reply), (0, len(reply)-12))
        total, page, count = struct.unpack_from('>3i', reply, 12)
        self.assertEqual((page, count), (1, min(total, villa_wire.PAGE_SIZE)))
        self.assertEqual(total, 3)

    def test_bidding_district_stays_fixed_after_the_member_is_outbid(self):
        self.create_pending()
        self.confirm(ACTORS[0])
        self.confirm(ACTORS[1])
        lands = list(catalog.local_lands())
        same = lands[2]
        other = next(land for land in lands if union.unions.district(land)[2] !=
                     union.unions.district(lands[0])[2])
        self.now[0] += catalog.bid_terms()['iShowTime'] * 60
        self.assertEqual(auction.bid(self.malls[ACTORS[0]], lands[0], 500_000, level=100), 0)
        self.assertEqual(auction.bid(self.malls[ACTORS[1]], lands[0], 1_000_000, level=100), 0)
        self.assertEqual(auction.bid(self.malls[ACTORS[0]], other, 500_000, level=100),
                         union.unions.DIFFERENT_DISTRICT)
        self.assertEqual(auction.bid(self.malls[ACTORS[0]], same, 500_000, level=100), 0)

    def test_pre_union_created_during_an_active_bid_inherits_its_district_and_round(self):
        auction.world_state(self.malls[ACTORS[0]].store, open_today=True)
        self.now[0] += catalog.bid_terms()['iShowTime'] * 60
        lands = list(catalog.local_lands())
        self.assertEqual(auction.bid(self.malls[ACTORS[0]], lands[0], 500_000, level=100), 0)
        self.create_pending()
        self.confirm(ACTORS[0])
        self.confirm(ACTORS[1])
        state = auction.world_state(self.malls[ACTORS[0]].store)
        self.assertEqual(state['pre_unions'][0]['district'], list(union.unions.district(lands[0])))
        self.assertEqual(state['pre_unions'][0]['begin'], state['epoch'] + catalog.bid_terms()['iShowTime'] * 60)
        self.assertEqual(auction.bid(self.malls[ACTORS[1]], lands[0], 1_000_000, level=100), 0)
        other = next(land for land in lands if union.unions.district(land) != union.unions.district(lands[0]))
        self.assertEqual(auction.bid(self.malls[ACTORS[0]], other, 500_000, level=100),
                         union.unions.DIFFERENT_DISTRICT)

    def test_wire_counts_and_empty_states_follow_the_original_decoder(self):
        members = tuple(ACTORS[0] + i for i in range(5))
        for people in ((), members):
            for packet in (wire.created(0, people, people), wire.status(0, people, people, phase=2),
                           wire.status(0, people, people, phase=2, notice=True),
                           wire.confirmed(0, ACTORS[0], 0, people, people)):
                self.assert_packet(packet, int.from_bytes(packet[4:8], 'big'))
        for mid, payload in ((wire.CREATE, b'\0'), (wire.QUIT, b'\0'), (wire.QUERY, b'\0'),
                             (wire.CONFIRM, b'\1\0')):
            packet = wire.response(mid, payload)
            self.assertEqual(decode(mid, packet), (0, len(payload)))
        self.assertEqual(self.call(ACTORS[0], wire.CREATE, b''), [])
        self.assertEqual(self.call(ACTORS[0], wire.CONFIRM, b'\2\0'), [])
        self.assertEqual(self.call(ACTORS[0], wire.CREATE, b'\2'), [])
        packet = request(wire.CREATE, b'\0', actor=ACTORS[1])
        self.assertEqual(union.handle(self.housings[ACTORS[0]], wire.CREATE, packet), [])

    def test_quit_persists_and_dissolves_the_last_two_member_group(self):
        self.create_pending()
        self.confirm(ACTORS[0])
        self.confirm(ACTORS[1])
        for team in self.teams:
            self.registry.poll(team.lease)
        packets = self.call(ACTORS[1], wire.QUIT, b'\0')
        for packet, mid in zip(packets, (wire.QUITTED, wire.LEFT, wire.STATUS_NOTICE)):
            self.assert_packet(packet, mid)
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['pre_unions'], [])
        peer_packets = self.registry.poll(self.teams[0].lease)
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in peer_packets], [wire.LEFT, wire.STATUS_NOTICE])
        row, = union_mail.rows(self.malls[ACTORS[0]].store)
        self.assertIn('关系已解除', row['text'])
        self.assertEqual(list(union_mail.rows(self.malls[ACTORS[1]].store)), [])
        before = (self.root / auction.WORLD_FILE).read_bytes()
        self.call(ACTORS[1], wire.QUIT, b'\0')
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), before)

    def test_failed_quit_save_never_emits_a_success_or_removes_the_group(self):
        self.create_pending()
        self.confirm(ACTORS[0])
        self.confirm(ACTORS[1])
        for team in self.teams:
            self.registry.poll(team.lease)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('isolated quit failure')):
            result, = self.call(ACTORS[1], wire.QUIT, b'\0')
        self.assertEqual(struct.unpack_from('>i', result, 13)[0], auction.SAVE_FAILED)
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['pre_unions'][0]['members'], list(ACTORS))
        self.assertEqual(list(union_mail.rows(self.malls[ACTORS[0]].store)), [])
        self.assertEqual(self.registry.poll(self.teams[0].lease), [])

    def test_decline_and_non_leader_never_create_a_group(self):
        result, = self.call(ACTORS[1], wire.CREATE, b'\0')
        self.assertEqual(struct.unpack_from('>i', result, 13)[0], union.NOT_LEADER)
        self.create_pending()
        packets = self.confirm(ACTORS[1], 0)
        self.assertEqual(packets[0][17], 1)
        self.assertFalse(self.registry.villa_unions.pending)
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['pre_unions'], [])

    def test_queue_backpressure_cannot_leave_a_partial_invitation(self):
        self.registry.peers[self.teams[1].lease.token].outbox.extend([b'occupied'] * union.MAX_OUTBOX)
        result, = self.call(ACTORS[0], wire.CREATE, b'\0')
        self.assertEqual(struct.unpack_from('>i', result, 13)[0], auction.SAVE_FAILED)
        self.assertFalse(self.registry.villa_unions.pending)
        self.assertEqual(len(self.registry.peers[self.teams[1].lease.token].outbox), union.MAX_OUTBOX)

    def test_adding_member_requires_fresh_confirmation_from_the_whole_existing_group(self):
        self.create_pending()
        self.confirm(ACTORS[0])
        self.confirm(ACTORS[1])
        third = self.add_actor(ACTORS[1] + 1)
        token = self.registry.invite(self.teams[0].lease, third.actor)
        self.assertTrue(self.registry.answer(third.lease, token, True))
        for team in self.teams:
            self.registry.poll(team.lease)
        self.create_pending()
        self.confirm(ACTORS[0])
        self.confirm(third.actor)
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['pre_unions'][0]['members'], list(ACTORS))
        self.confirm(ACTORS[1])
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['pre_unions'][0]['members'],
                         [*ACTORS, third.actor])
        self.call(third.actor, wire.QUIT, b'\0')
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['pre_unions'][0]['members'], list(ACTORS))
        for actor in ACTORS:
            row, = union_mail.rows(self.malls[actor].store)
            self.assertIn('其余成员的预共建关系保留', row['text'])
            self.assertIn(member(third.actor)['name'], row['text'])

    def test_five_members_need_five_confirmations_and_six_cannot_open_a_session(self):
        for offset in range(2, 5):
            team = self.add_actor(ACTORS[0] + offset)
            token = self.registry.invite(self.teams[0].lease, team.actor)
            self.assertTrue(self.registry.answer(team.lease, token, True))
        for team in self.teams:
            self.registry.poll(team.lease)
        self.create_pending()
        for team in self.teams[:-1]:
            self.confirm(team.actor)
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['pre_unions'], [])
        self.confirm(self.teams[-1].actor)
        self.assertEqual(len(auction.world_state(self.malls[ACTORS[0]].store)['pre_unions'][0]['members']), 5)
        self.registry.change_type(self.teams[0].lease, 2)
        sixth = self.add_actor(ACTORS[0] + 5)
        token = self.registry.invite(self.teams[0].lease, sixth.actor)
        self.assertTrue(self.registry.answer(sixth.lease, token, True))
        result, = self.call(ACTORS[0], wire.CREATE, b'\0')
        self.assertEqual(struct.unpack_from('>i', result, 13)[0], union.unions.DISTRICT_FULL)
        self.assertFalse(self.registry.villa_unions.pending)

    def test_timeout_and_team_departure_cancel_only_the_pending_creation(self):
        self.create_pending()
        self.monotonic[0] += union.CONFIRM_SECONDS
        self.registry.poll(self.teams[1].lease)
        timeout, = self.registry.poll(self.teams[0].lease)
        self.assert_packet(timeout, wire.CONFIRMED)
        self.assertEqual(timeout[17], 2)
        self.assertFalse(self.registry.villa_unions.pending)

        self.create_pending()
        self.registry.leave(self.teams[1].lease)
        self.assertFalse(self.registry.villa_unions.pending)
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['pre_unions'], [])

    def test_failed_final_save_keeps_the_pending_confirmation_retryable(self):
        self.create_pending()
        self.confirm(ACTORS[0])
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('isolated save failure')):
            result, = self.confirm(ACTORS[1])
        self.assert_packet(result, wire.CONFIRMED)
        self.assertEqual(struct.unpack_from('>i', result, 13)[0], auction.SAVE_FAILED)
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['pre_unions'], [])
        self.assertTrue(self.registry.villa_unions.pending)
        self.confirm(ACTORS[1])
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['pre_unions'][0]['members'], list(ACTORS))

    def test_quit_notice_survives_offline_restart_and_normal_mailbox_read(self):
        self.create_pending()
        self.confirm(ACTORS[0])
        self.confirm(ACTORS[1])
        self.registry.unregister(self.teams[0].lease)
        self.call(ACTORS[1], wire.QUIT, b'\0')
        store = PurchaseStore(store_path(self.root, ACTORS[0]), ACTORS[0], {}, wall_clock=lambda: self.now[0])
        row, = union_mail.rows(store)
        self.assertFalse(row['read_at'])
        self.assertEqual(row['attachments'], ())
        mall = SimpleNamespace(store=store, actor=store.actor, snapshot_packets=lambda: [], emit=lambda *a, **kw: None)
        coordinator = SimpleNamespace(social=SimpleNamespace(gift_inbox=lambda now: []))
        mailbox = FamilyDrunkMail(coordinator, mall, {'name': member(store.actor)['name']}, mall.emit)
        self.assertEqual(mailbox.poll_gift_mail(), [mail_wire.new_mail()])
        self.assertEqual(mailbox._rows(self.now[0]), [row])
        listed, = mailbox.handle_request(mail_wire.LIST_REQ, request(mail_wire.LIST_REQ, bytes(20), actor=store.actor))
        entry = struct.pack('>iQQ', 1, 0, row['id'])
        raw = request(mail_wire.READ_REQ, entry, actor=store.actor)
        before = (self.root / auction.WORLD_FILE).read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('isolated mail read failure')):
            rejected = mailbox.handle_request(mail_wire.READ_REQ, raw)
        self.assertEqual(struct.unpack_from('>i', rejected[0], 12)[0], -1)
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), before)
        read, = mailbox.handle_request(mail_wire.READ_REQ, raw)
        for packet in (listed, read):
            cpu = CPU(packet[4:8] + packet[12:])
            cpu.reg.update(rdx=STREAM)
            self.assertEqual(cpu.run(0x3be7a00), (0, len(packet)-8))
        self.assertEqual(list(union_mail.rows(store))[0]['read_at'], self.now[0])
        saved = (self.root / auction.WORLD_FILE).read_bytes()
        mailbox.handle_request(mail_wire.READ_REQ, raw)
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), saved)
        claim = request(mail_wire.CLAIM_REQ, entry + struct.pack('>i', mail_wire.CLAIM_ITEMS), actor=store.actor)
        rejected = mailbox.handle_request(mail_wire.CLAIM_REQ, claim)
        self.assertEqual(struct.unpack_from('>i', rejected[0], 20)[0], -1)
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), saved)
        self.assertEqual(store.state.wallets['silver'], 10_000_000)
        self.assertEqual(list(union_mail.rows(PurchaseStore(store.path, store.actor, {},
            wall_clock=lambda: self.now[0])))[0]['read_at'], self.now[0])

    def test_closed_district_converts_adjacent_winning_pre_union_to_formal(self):
        self.create_pending()
        self.confirm(ACTORS[0])
        self.confirm(ACTORS[1])
        lands = list(catalog.local_lands())
        first_begin = self.now[0] + catalog.bid_terms()['iShowTime'] * 60
        closes = first_begin + catalog.bid_terms()['iFreeBidTime'] * 60
        chosen = (lands[0], lands[2])
        state = auction.world_state(self.malls[ACTORS[0]].store)
        state['pre_unions'][0]['district'] = list(union.unions.district(chosen[0]))
        state['pre_unions'][0]['begin'] = first_begin
        for actor, land in zip(ACTORS, chosen, strict=True):
            state['lots'][str(land)] = [actor, 500_000, first_begin, closes, False]
        from native_purchase_store import _replace_purchase_bytes
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.now[0] = closes
        world = auction.world_state(self.malls[ACTORS[0]].store)
        self.assertEqual(world['pre_unions'], [])
        self.assertEqual(world['formal_unions'][0]['members'], list(ACTORS))
        status, = self.call(ACTORS[0], wire.QUERY, b'\1')
        self.assert_packet(status, wire.STATUS)
        self.assertEqual((status[12], status[17]), (1, 2))
        self.assertEqual(struct.unpack_from('>QQ', status, 42), (chosen[0], ACTORS[0]))

    def test_closed_district_dissolves_a_pre_union_without_adjacent_owned_lands(self):
        self.create_pending()
        self.confirm(ACTORS[0])
        self.confirm(ACTORS[1])
        ids = list(catalog.local_lands())
        lands = [land for land in ids if union.unions.district(land)[0] == 0
                 and union.unions.district(land)[2] == 3]
        first_begin = self.now[0] + catalog.bid_terms()['iShowTime'] * 60
        closes = first_begin + catalog.bid_terms()['iFreeBidTime'] * 60
        chosen = (lands[0], lands[-1])
        self.assertFalse(union.unions.connected(chosen))
        state = auction.world_state(self.malls[ACTORS[0]].store)
        state['pre_unions'][0]['district'] = list(union.unions.district(chosen[0]))
        state['pre_unions'][0]['begin'] = first_begin
        for actor, land in zip(ACTORS, chosen, strict=True):
            state['lots'][str(land)] = [actor, 500_000, first_begin, closes, False]
        from native_purchase_store import _replace_purchase_bytes
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.now[0] = closes
        world = auction.world_state(self.malls[ACTORS[0]].store)
        self.assertEqual(world['pre_unions'], [])
        self.assertEqual(world['formal_unions'], [])

    def test_held_land_kind_creates_and_queries_a_confirmed_formal_union(self):
        ids = list(catalog.local_lands())
        chosen = (ids[0], ids[2])
        state = auction.world_state(self.malls[ACTORS[0]].store, open_today=True)
        first_begin = self.now[0] + catalog.bid_terms()['iShowTime'] * 60
        closes = first_begin + catalog.bid_terms()['iFreeBidTime'] * 60
        for actor, land in zip(ACTORS, chosen, strict=True):
            state['lots'][str(land)] = [actor, 500_000, first_begin, closes, True]
        from native_purchase_store import _replace_purchase_bytes
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        created, = self.call(ACTORS[0], wire.CREATE, b'\1')
        self.assert_packet(created, wire.CREATED)
        self.assertEqual(created[12], 1)
        self.assertEqual(struct.unpack_from('>QQ', created, 41), (chosen[0], ACTORS[0]))
        waiting, = self.call(ACTORS[1], wire.QUERY, b'\1')
        self.assert_packet(waiting, wire.STATUS)
        self.assertEqual((waiting[12], waiting[17]), (1, 1))
        self.assertEqual(struct.unpack_from('>QQ', waiting, 42), (chosen[0], ACTORS[0]))
        self.confirm(ACTORS[0], kind=1)
        self.confirm(ACTORS[1], kind=1)
        world = auction.world_state(self.malls[ACTORS[0]].store)
        self.assertEqual(world['formal_unions'][0]['members'], list(ACTORS))
        self.assertEqual(world['pre_unions'], [])
        self.housings[ACTORS[0]].team_provider = lambda: None
        status, = self.call(ACTORS[0], wire.QUERY, b'\1')
        self.assert_packet(status, wire.STATUS)
        self.assertEqual((status[12], status[17]), (1, 2))

    def test_formal_expansion_requires_fresh_signatures_and_decline_keeps_the_old_group(self):
        self.grant_lands(ACTORS, (0, 2))
        self.call(ACTORS[0], wire.CREATE, b'\1')
        for actor in ACTORS:
            self.confirm(actor, kind=1)
        third = self.add_actor(ACTORS[1] + 1)
        token = self.registry.invite(self.teams[0].lease, third.actor)
        self.registry.answer(third.lease, token, True)
        self.grant_lands((third.actor,), (1,))
        self.call(ACTORS[0], wire.CREATE, b'\1')
        declined = self.confirm(third.actor, agree=0, kind=1)
        self.assertEqual((declined[0][12], declined[0][17]), (1, 1))
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['formal_unions'][0]['members'], list(ACTORS))
        self.call(ACTORS[0], wire.CREATE, b'\1')
        self.confirm(ACTORS[0], kind=1)
        self.confirm(third.actor, kind=1)
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['formal_unions'][0]['members'], list(ACTORS))
        self.confirm(ACTORS[1], kind=1)
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['formal_unions'][0]['members'], [*ACTORS, third.actor])
        self.call(third.actor, wire.QUIT, b'\1')
        for actor in ACTORS:
            row, = union_mail.rows(self.malls[actor].store)
            self.assertIn('其余成员的邻里共建关系保留', row['text'])
            self.assertIn(member(third.actor)['name'], row['text'])

    def test_formal_bridge_exit_dissolves_disconnected_members_and_mails_once(self):
        third = self.add_actor(ACTORS[1] + 1)
        actors = (*ACTORS, third.actor)
        state = self.grant_lands(actors, (0, 2, 1))
        state['formal_unions'] = [dict(members=list(actors), created=self.now[0])]
        from native_purchase_store import _replace_purchase_bytes
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        before = (self.root / auction.WORLD_FILE).read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('isolated formal exit failure')):
            rejected, = self.call(ACTORS[1], wire.QUIT, b'\1')
        self.assertEqual(struct.unpack_from('>Bi', rejected, 12), (1, auction.SAVE_FAILED))
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), before)
        packets = self.call(ACTORS[1], wire.QUIT, b'\1')
        for packet, mid in zip(packets, (wire.QUITTED, wire.LEFT, wire.STATUS_NOTICE), strict=True):
            self.assert_packet(packet, mid)
            self.assertEqual(packet[12], 1)
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['formal_unions'], [])
        for actor in (ACTORS[0], third.actor):
            reopened = PurchaseStore(store_path(self.root, actor), actor, {}, wall_clock=lambda: self.now[0])
            row, = union_mail.rows(reopened)
            self.assertIn('邻里共建关系已解除', row['text'])
        saved = (self.root / auction.WORLD_FILE).read_bytes()
        self.call(ACTORS[1], wire.QUIT, b'\1')
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), saved)

    def test_formal_signing_cancels_when_a_member_loses_the_land(self):
        state = self.grant_lands(ACTORS, (0, 2))
        self.call(ACTORS[0], wire.CREATE, b'\1')
        del state['lots'][str(list(catalog.local_lands())[2])]
        from native_purchase_store import _replace_purchase_bytes
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        packet, = self.call(ACTORS[1], wire.QUERY, b'\1')
        self.assert_packet(packet, wire.STATUS)
        self.assertEqual((packet[12], packet[17]), (1, 0))
        self.assertFalse(self.registry.villa_unions.pending)
        self.assertEqual(auction.world_state(self.malls[ACTORS[0]].store)['formal_unions'], [])

    def test_formal_ledger_rejects_missing_nonadjacent_or_other_instance_land(self):
        from native_purchase_store import PurchaseError
        state = self.grant_lands(ACTORS, (0, 2))
        state['formal_unions'] = [dict(members=list(ACTORS), created=self.now[0])]
        lands = list(catalog.local_lands())
        for target in (None, lands[1], lands[34]):
            with self.subTest(target=target):
                proposed = deepcopy(state)
                lot = proposed['lots'].pop(str(lands[2]))
                if target is not None:
                    proposed['lots'][str(target)] = lot
                with self.assertRaisesRegex(PurchaseError, '同里弄相邻土地'):
                    auction.encode_world(proposed)

    def test_pre_union_created_for_a_later_round_survives_first_round_close(self):
        self.create_pending()
        self.confirm(ACTORS[0])
        self.confirm(ACTORS[1])
        state = auction.world_state(self.malls[ACTORS[0]].store)
        land = next(iter(catalog.local_lands()))
        show = catalog.bid_terms()['iShowTime'] * 60
        duration = catalog.bid_terms()['iFreeBidTime'] * 60
        cycle = show + duration
        state['pre_unions'][0]['district'] = list(union.unions.district(land))
        state['pre_unions'][0]['begin'] = state['epoch'] + show + cycle
        from native_purchase_store import _replace_purchase_bytes
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.now[0] = state['epoch'] + show + duration
        world = auction.world_state(self.malls[ACTORS[0]].store)
        self.assertEqual(world['pre_unions'][0]['members'], list(ACTORS))
        self.assertEqual(world['formal_unions'], [])

    def test_legacy_union_world_migrates_notifications_once(self):
        state = auction.world_state(self.malls[ACTORS[0]].store, open_today=True)
        state.pop('pre_unions')
        state.pop('union_mail')
        from native_purchase_store import _replace_purchase_bytes
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        before = (self.root / auction.WORLD_FILE).read_bytes()
        world = auction.world_state(self.malls[ACTORS[0]].store)
        self.assertEqual(world['pre_unions'], [])
        self.assertEqual(world['union_mail'], {})
        after = (self.root / auction.WORLD_FILE).read_bytes()
        self.assertNotEqual(before, after)
        auction.world_state(self.malls[ACTORS[0]].store)
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), after)


if __name__ == '__main__':
    unittest.main()
