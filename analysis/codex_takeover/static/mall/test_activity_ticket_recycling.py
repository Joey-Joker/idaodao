"""Exercise expired activity currency via the actual local system mailbox."""

from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

import activity_ticket_recycling as recycling
import family_drunk_mail_protocol as mail
from mall_period_policy import LOCAL_TIME
import native_inventory_store
from native_purchase_store import MAX_MONEY, Offer, VERSION
from static.test_career_session_integration import op


class ActivityTicketRecyclingTests(unittest.TestCase):
    def test_ended_tianji_replies_through_role_session_without_spending_materials(self):
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from static.test_career_session_integration import CareerSessionTests
        from tianji_activity_protocol import STATUS_REQUEST, STATUS_REPLY, SEEK_REQUEST, SEEK_REPLY

        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        session = case.session
        role = session.roles.roles[0]
        actor = role['actor_id']

        def request(mid, body, *, owner=actor, selector=None):
            return struct.pack('>IIQQI', 28 + len(body), mid, 5, owner,
                               mid if selector is None else selector) + body

        query = request(STATUS_REQUEST, bytes(4))
        seek = request(SEEK_REQUEST, struct.pack('>ii', 1, 10))
        self.assertFalse(session.handle_request(STATUS_REQUEST, query))
        case.select(session, role)
        mall = session.active[2]
        store = mall.store
        end = mall.catalog.tianji_windows[10960]['closes_at']
        draft = deepcopy(store.state)
        # Older local saves can hold these items with no recorded expiration.
        with patch('native_item_lifetime.initial_fields', return_value=(0, 0)):
            for tid in range(2491439, 2491445):
                store._deliver(draft, Offer(f'fixture.tianji.{tid}', tid, 3, 'points', 0, 1), 1)
        store._commit(draft)
        mall._restore()
        saved = store.path.read_bytes()

        store.wall_clock = lambda: end - 1
        self.assertFalse(session.handle_request(STATUS_REQUEST, query))
        self.assertFalse(session.handle_request(SEEK_REQUEST, seek))
        store.wall_clock = lambda: end
        status, = session.handle_request(STATUS_REQUEST, query)
        self.assertEqual(op(status), STATUS_REPLY)
        state = CPU(status[8:])
        self.assertEqual(state.run(0x3b892d0), (0, 48))
        self.assertFalse(any(state.read(OUTPUT + offset, 1) for offset in range(4, 576)))
        self.assertNotEqual(CPU(status[8:-1]).run(0x3b892d0)[0], 0)

        for malformed in (request(STATUS_REQUEST, bytes(4), owner=actor + 1),
                          request(STATUS_REQUEST, bytes(3)), request(STATUS_REQUEST, bytes(5)),
                          request(STATUS_REQUEST, bytes(4), selector=SEEK_REQUEST)):
            self.assertFalse(session.handle_request(STATUS_REQUEST, malformed))
        self.assertFalse(session.handle_request(SEEK_REQUEST, request(SEEK_REQUEST, bytes(4))))
        self.assertFalse(session.handle_request(SEEK_REQUEST, request(SEEK_REQUEST, bytes(8), owner=actor + 1)))

        for _ in range(2):
            result, notice = session.handle_request(SEEK_REQUEST, seek)
            self.assertEqual(op(result), SEEK_REPLY)
            self.assertEqual(CPU(result[8:]).run(0x3b892d0), (0, 24))
            self.assertEqual(struct.unpack_from('>i', result, 12)[0], -120008)
            self.assertIn('本期天机寻宝已结束，寻宝道具已保留。'.encode(), notice)
            self.assertEqual(session.handle_request(STATUS_REQUEST, query), [status])
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(store.state, draft)

    def test_qinglong_closed_status_and_spin_keep_tickets_and_native_decoder_accepts_both(self):
        import native_qinglong_milestones as milestones
        from qinglong_activity_protocol import STATUS_REQUEST, STATUS_REPLY, SPIN_REQUEST, SPIN_REPLY
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from static.test_career_session_integration import CareerSessionTests
        from static.test_native_gifts import error, request as use_request

        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = case.session.roles.roles[0]
        actor = role['actor_id']

        def request(mid, body, owner=actor, selector=None):
            return struct.pack('>IIQQI', 28+len(body), mid, 5, owner,
                               mid if selector is None else selector) + body

        session = case.fresh()
        query = request(STATUS_REQUEST, bytes.fromhex('12a80830'), owner=0)
        self.assertFalse(session.handle_request(STATUS_REQUEST, query))
        case.login(session)
        status, = session.handle_request(STATUS_REQUEST, query)
        self.assertEqual(op(status), STATUS_REPLY)
        self.assertFalse(session.handle_request(SPIN_REQUEST, request(SPIN_REQUEST, bytes(4))))
        decoded = CPU(status[8:])
        self.assertEqual(decoded.run(0x3cc80f0), (0, len(status)-8))
        self.assertEqual([decoded.read(OUTPUT + p, 4) for p in (8, 0x819, 0x81d)], [0, 0, 0])
        self.assertNotEqual(CPU(status[8:-1]).run(0x3cc80f0)[0], 0)

        case.select(session, role)
        mall = session.active[2]
        store = mall.store
        draft = deepcopy(store.state)
        store._deliver(draft, Offer('fixture.qinglong-ticket', 1002385, 4, 'points', 0, 1), 1)
        expired = milestones.local_context(7, 100)
        expired.update(period='expired', ends=101)
        draft.identity['activities'][milestones.KEY] = expired
        store._deliver(draft, Offer('fixture.qinglong-silver', 1001913, 3, 'points', 0, 1), 1)
        store._commit(draft)
        mall._restore()
        saved = store.path.read_bytes()

        self.assertEqual(session.handle_request(STATUS_REQUEST, query), [status])
        for malformed in (request(STATUS_REQUEST, b'\0'*3), request(STATUS_REQUEST, b'\0'*5),
                          request(STATUS_REQUEST, b'\0'*4, selector=SPIN_REQUEST)):
            self.assertFalse(session.handle_request(STATUS_REQUEST, malformed))
        self.assertFalse(session.handle_request(SPIN_REQUEST, request(SPIN_REQUEST, bytes(4), owner=actor+1)))

        spin = request(SPIN_REQUEST, bytes(4))
        for _ in range(2):
            replies = session.handle_request(SPIN_REQUEST, spin)
            self.assertEqual([op(p) for p in replies], [SPIN_REPLY, 0x1343])
            denied = replies[0]
            decoder = CPU(denied[8:])
            self.assertEqual(decoder.run(0x3cc80f0), (0, len(denied)-8))
            self.assertEqual(struct.unpack_from('>iiii', denied, 12), (-120008, 0, 0, 0))
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(store.state, draft)

        silver = store.state.wallets['bound_silver']
        voucher = next(i for i in store.state.items if i.template_id == 1001913)
        use = use_request(6, voucher.position, actor, batch=3)
        self.assertEqual(error(session.handle_request(0x3e80, use)), 0)
        self.assertEqual(store.state.wallets['bound_silver'] - silver, 300000)
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == 1002385), 4)

    def test_six_retired_materials_pay_original_compensation_once_via_system_mail(self):
        import meridian_item_compensation as compensation
        from native_items import NormalItem
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from static.test_career_session_integration import CareerSessionTests

        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = case.session.roles.roles[0]
        actor = role['actor_id']
        now = 1795120000

        def enter():
            session = case.fresh()
            case.login(session)
            case.select(session, role)
            store = session.active[2].store
            store.wall_clock = lambda: now
            return session, store

        def send(session, mid, body, owner=actor):
            packet = struct.pack('>IIQQI', 28 + len(body), mid, 3, owner, mid) + body
            return session.handle_request(mid, packet)

        def reply(packets, mid):
            return next(packet for packet in packets if op(packet) == mid)

        session, store = enter()
        draft = deepcopy(store.state)
        for tid, count, flags in ((1083911, 3, 1), (1083911, 1, 0), (1083912, 3, 1), (1002385, 4, 1),
                                  (180901, 2, 1), (180902, 2, 0), (1083921, 4, 1), (450041001, 2, 0)):
            store._deliver(draft, Offer(f'old.meridian.{tid}', tid, count, 'points', 0, flags), 1)
        store._commit(draft)
        saved = json.loads(store.path.read_bytes())
        self.assertEqual(saved['version'], VERSION)
        self.assertNotIn('meridian_compensation_mail', saved)
        session, store = enter()
        original = store.path.read_bytes()
        initial_wallets = store.state.wallets.copy()
        untouched = [item for item in store.state.items if item.template_id not in compensation.RULES]
        original_replace = native_inventory_store.atomic_replace

        def fail_write(source, target):
            if Path(target) == store.path:
                raise OSError('simulated interrupted compensation commit')
            return original_replace(source, target)

        with patch.object(native_inventory_store, 'atomic_replace', side_effect=fail_write):
            failed = send(session, mail.LIST_REQ, bytes(20))
        self.assertEqual(reply(failed, mail.LIST_RSP), mail.mail_list([], error=-1))
        self.assertEqual(store.path.read_bytes(), original)
        self.assertFalse(store.state.meridian_compensation_mail)

        self.assertIn(mail.new_mail(), session.family_drunk.mailbox.poll_gift_mail())
        self.assertEqual(store.state.wallets, initial_wallets)
        self.assertEqual(store.state.items, untouched)
        session, store = enter()
        rows = list(compensation.incoming(store.state.meridian_compensation_mail, actor))
        money_rows = [row for row in rows if 'money_attachments' in row]
        item_rows = [row for row in rows if row['attachments']]
        self.assertEqual([(row['mail_template'], row['money_attachments']) for row in money_rows],
                         [(10007, ((1, 40000),)), (10008, ((1, 60000),)),
                          (10001, ((1, 2000),)), (10002, ((1, 10000),))])
        self.assertEqual([(row['mail_template'], row['attachments']) for row in item_rows],
                         [(10009, ((1083004, 4),)), (10006, ((18020005, 2),))])
        self.assertEqual(reply(send(session, mail.LIST_REQ, bytes(20)), mail.LIST_RSP),
                         mail.mail_list(sorted(rows, key=lambda row: row['id'])))
        for row in rows:
            address = struct.pack('>iQQ', 0, 0, row['id'])
            read = reply(send(session, mail.READ_REQ, address), mail.READ_RSP)
            decoded = CPU(read[8:])
            self.assertEqual(decoded.run(0x3be7a00), (0, len(read) - 8))
            if 'money_attachments' in row:
                self.assertEqual((decoded.read(OUTPUT + 0x4c6, 1), decoded.read(OUTPUT + 0x4c7, 4),
                                  decoded.read(OUTPUT + 0x4cb, 8)), (1, *row['money_attachments'][0]))
            else:
                self.assertEqual((decoded.read(OUTPUT + 0x4c6, 1), decoded.read(OUTPUT + 0x503, 1)), (0, 1))
        self.assertEqual(store.state.wallets, initial_wallets)

        first = money_rows[0]

        def claim(row):
            mode = mail.CLAIM_MONEY if 'money_attachments' in row else mail.CLAIM_ITEMS
            return struct.pack('>iQQi', 0, 0, row['id'], mode)

        self.assertEqual(send(session, mail.CLAIM_REQ, claim(first), owner=actor + 1), [])
        draft = deepcopy(store.state)
        draft.wallets['bound_silver'] = compensation.MAX_BOUND_SILVER - 39999
        store._commit(draft)
        original = store.path.read_bytes()
        self.assertEqual(reply(send(session, mail.CLAIM_REQ, claim(first)), mail.CLAIM_RSP),
                         mail.claim_result(first['id'], -1))
        self.assertEqual(store.path.read_bytes(), original)

        draft = deepcopy(store.state)
        draft.wallets['bound_silver'] = initial_wallets['bound_silver']
        store._commit(draft)
        original = store.path.read_bytes()
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=fail_write):
            failed = send(session, mail.CLAIM_REQ, claim(first))
        self.assertEqual(reply(failed, mail.CLAIM_RSP), mail.claim_result(first['id'], -1))
        self.assertEqual(store.path.read_bytes(), original)

        for row in money_rows:
            packets = send(session, mail.CLAIM_REQ, claim(row))
            self.assertIn(mail.claim_result(row['id']), packets)
            self.assertIn(session.active[2].money(), packets)

        draft = deepcopy(store.state)
        saved_bag = list(draft.items)
        used = {item.position for item in saved_bag}
        for position in (n for n in range(draft.bag_slots) if n not in used):
            draft.items.append(NormalItem(1002385, draft.next_guid, 1, position, flags=1))
            draft.next_guid += 1
        store._commit(draft)
        original = store.path.read_bytes()
        failed = send(session, mail.CLAIM_REQ, claim(item_rows[0]))
        self.assertEqual(reply(failed, mail.CLAIM_RSP), mail.claim_result(item_rows[0]['id'], -1))
        self.assertEqual(store.path.read_bytes(), original)
        draft = deepcopy(store.state)
        draft.items = saved_bag
        store._commit(draft)
        for row in item_rows:
            self.assertIn(mail.claim_result(row['id']), send(session, mail.CLAIM_REQ, claim(row)))
        self.assertEqual({i.template_id: (i.count, i.flags) for i in store.state.items if i.template_id in (1083004, 18020005)},
                         {1083004: (4, 1), 18020005: (2, 1)})

        pill = next(i for i in store.state.items if i.template_id == 18020005)
        used_pill = send(session, 0x3e80, struct.pack('>BBHBIHHHi', 3, 2, pill.position, 0, 0, 2, 0, 0, 77))
        self.assertEqual(struct.unpack_from('>i', reply(used_pill, 0x3e81), 13)[0], 0)
        session, store = enter()
        original = store.path.read_bytes()
        for row in rows:
            self.assertEqual(send(session, mail.CLAIM_REQ, claim(row)), [mail.claim_result(row['id'])])
        self.assertEqual(store.state.wallets, dict(initial_wallets, bound_silver=initial_wallets['bound_silver'] + 112000,
                                                   xiuwei=initial_wallets.get('xiuwei', 0) + 10000))
        self.assertEqual(store.path.read_bytes(), original)

    def test_expired_tickets_mail_bound_points_and_survive_restarts(self):
        from static.test_career_session_integration import CareerSessionTests

        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = case.session.roles.roles[0]
        actor = role['actor_id']
        date = [recycling.CLOSES_AT - 1]
        elapsed = [1000.]

        def enter():
            session = case.fresh()
            case.login(session)
            case.select(session, role)
            store = session.active[2].store
            store.wall_clock = lambda: date[0]
            store.mono_clock = lambda: elapsed[0]
            return session, store

        def send(session, mid, body, owner=actor):
            packet = struct.pack('>IIQQI', 28 + len(body), mid, 3, owner, mid) + body
            return session.handle_request(mid, packet)

        def reply(packets, mid):
            return next(p for p in packets if op(p) == mid)

        def seed(store, *rows):
            draft = deepcopy(store.state)
            for item, count, flags in rows:
                offer = Offer(f'old.ticket.{item}', item, count, 'points', 0, flags)
                store._deliver(draft, offer, 1)
            store._commit(draft)

        session, store = enter()
        seed(store, (1002722, 1, 1), (1002722, 1, 0), (1002723, 3, 1),
             (1002724, 1, 1), (1002385, 4, 1))
        # Start from the pre-recovery save schema and leave the ordinary role untouched.
        legacy = json.loads(store.path.read_bytes())
        self.assertNotIn('activity_ticket_mail', legacy)
        legacy['version'] = 175
        store.path.write_text(json.dumps(legacy, ensure_ascii=False), encoding='utf-8')
        role_file = case.root/'offline_roles.json'
        role_before = role_file.read_bytes()
        session, store = enter()
        baseline = store.state.wallets.copy()
        initial_bag = list(store.state.items)
        saved = store.path.read_bytes()
        self.assertEqual(send(session, mail.LIST_REQ, bytes(20)), [mail.mail_list([])])
        self.assertEqual(store.path.read_bytes(), saved)

        actual = native_inventory_store.atomic_replace

        def cut(source, destination):
            if Path(destination) == store.path:
                raise OSError('simulated interrupted recovery save')
            return actual(source, destination)

        date[0] = recycling.CLOSES_AT
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=cut):
            packets = send(session, mail.LIST_REQ, bytes(20))
            self.assertEqual(reply(packets, mail.LIST_RSP), mail.mail_list([], error=-1))
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertFalse(store.state.activity_ticket_mail)

        packets = send(session, mail.LIST_REQ, bytes(20))
        self.assertIn(0x3e82, [op(packet) for packet in packets])
        self.assertEqual(store.state.items, [i for i in initial_bag if i.template_id not in recycling.TICKETS])
        self.assertEqual(store.state.wallets, baseline)
        self.assertEqual(store.state.activity_ticket_mail,
                         [dict(counts=[2, 3, 1], sent=date[0], read_at=0, claimed=False)])
        ledger = deepcopy(store.state.activity_ticket_mail)
        session, store = enter()
        self.assertEqual(store.state.activity_ticket_mail, ledger)
        saved = store.path.read_bytes()
        mailbox = session.family_drunk.mailbox
        self.assertIn(mail.new_mail(), mailbox.poll_gift_mail())
        row, = recycling.incoming(store.state.activity_ticket_mail, actor, 365 * 86400, date[0])
        address = struct.pack('>iQQ', 0, 0, row['id'])
        claim = address + struct.pack('>i', mail.CLAIM_MONEY)
        self.assertEqual(send(session, mail.CLAIM_REQ, claim, owner=actor + 1), [])
        packets = send(session, mail.LIST_REQ, bytes(20))
        self.assertEqual(reply(packets, mail.LIST_RSP), mail.mail_list([row]))
        self.assertEqual(store.path.read_bytes(), saved)

        from static.mall.emulate_empty_actor import CPU, OUTPUT

        def decode(packet):
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3be7a00), (0, len(packet) - 8))
            return cpu

        decode(reply(packets, mail.LIST_RSP))
        packet = reply(send(session, mail.READ_REQ, address), mail.READ_RSP)
        message = decode(packet)
        self.assertEqual(message.read(OUTPUT + 8, 8), row['id'])
        self.assertEqual((message.read(OUTPUT + 0x4c6, 1), message.read(OUTPUT + 0x4c7, 4),
                          message.read(OUTPUT + 0x4cb, 8), message.read(OUTPUT + 0x503, 1)), (1, 2, 3600, 0))
        self.assertEqual(store.state.wallets, baseline)

        draft = deepcopy(store.state)
        draft.wallets['bound_points'] = MAX_MONEY - 3599
        store._commit(draft)
        saved = store.path.read_bytes()
        self.assertEqual(reply(send(session, mail.CLAIM_REQ, claim), mail.CLAIM_RSP),
                         mail.claim_result(row['id'], -1))
        self.assertEqual(store.path.read_bytes(), saved)

        draft = deepcopy(store.state)
        draft.wallets['bound_points'] = baseline['bound_points']
        store._commit(draft)
        saved = store.path.read_bytes()
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=cut):
            self.assertEqual(reply(send(session, mail.CLAIM_REQ, claim), mail.CLAIM_RSP),
                             mail.claim_result(row['id'], -1))
        self.assertEqual(store.path.read_bytes(), saved)

        packets = send(session, mail.CLAIM_REQ, claim)
        self.assertEqual(reply(packets, mail.CLAIM_RSP), mail.claim_result(row['id']))
        self.assertIn(session.active[2].money(), packets)
        expected = dict(baseline, bound_points=baseline['bound_points'] + 3600)
        self.assertEqual(store.state.wallets, expected)
        session, store = enter()
        self.assertTrue(store.state.activity_ticket_mail[0]['claimed'])
        saved = store.path.read_bytes()
        legacy_claim = address + struct.pack('>i', mail.CLAIM_ITEMS)
        self.assertEqual(send(session, mail.CLAIM_REQ, legacy_claim), [mail.claim_result(row['id'])])
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(store.state.wallets, expected)
        packet = reply(send(session, mail.READ_REQ, address), mail.READ_RSP)
        self.assertEqual(decode(packet).read(OUTPUT + 0x4c6, 1), 0)

        elapsed[0] += 4
        seed(store, (1002724, 1, 1))
        mailbox = session.family_drunk.mailbox
        self.assertIn(mail.new_mail(), mailbox.poll_gift_mail())
        first, second = recycling.incoming(store.state.activity_ticket_mail, actor, 365 * 86400, date[0])
        self.assertTrue(first['claimed'])
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(second['money_attachments'], ((2, 600),))
        self.assertEqual(send(session, mail.CLAIM_REQ, claim), [mail.claim_result(first['id'])])
        self.assertEqual(store.state.wallets, expected)
        self.assertEqual(role_file.read_bytes(), role_before)

    def test_cutoff_matches_original_tianfeng_checkout(self):
        from native_mall_catalog import MallCatalog

        catalog = MallCatalog()
        for product in (11614, 11615, 11616):
            self.assertEqual(catalog.draw_ticket_windows[product]['closes_at'], recycling.CLOSES_AT)
        self.assertEqual(datetime.fromtimestamp(recycling.CLOSES_AT,LOCAL_TIME).day, 4)
