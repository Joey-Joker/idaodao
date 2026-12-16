"""19种伙伴道具：当前商城/临时背包、原生消费协议及冷重载。"""
from copy import deepcopy
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static'))
sys.path.insert(0, str(ROOT / 'static/companions'))
sys.path.insert(0, str(ROOT / 'static/mall'))

from gift_catalog import load_catalog
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_partners import NativePartners
import native_partner_catalog as catalog
import native_purchase_store
import partner_gameplay
import partner_protocol as protocol
from static.test_native_gifts import request as gift_request
from static.test_native_mall import request as buy_request
from test_partner_protocol import decode

ACTOR = 0x10000034FA033
STAMP = 1795579200  # 2026-11-25 12:00:00 UTC+8
TEMPLATES = (3330203, 3330210, 3330226, 3330229, 3330230, 3330300, *range(3330914, 3330927))
EVIDENCE = {}


def request(mid, body, sequence):
    return struct.pack('>IIQQI', 28 + len(body), mid, sequence, ACTOR, mid) + body


def code(packets, mid):
    packet = next(p for p in packets if int.from_bytes(p[4:8], 'big') == mid)
    return struct.unpack_from('>i', packet, 13 if mid == 0x3E81 else 12)[0]


class MallPartnerItemsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mall_catalog = MallCatalog()
        cls.gift_catalog = load_catalog()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='mall_partner_item_')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.now = STAMP
        self.sequence = 0
        self.events = []
        self.role = dict(actor_id=ACTOR, name='伙伴道具隔离验证', career=5, level=200)

    def attach(self, initial=()):
        effect = SimpleNamespace(powers={0: (280, 280), 1: (500, 500)}, ready_at={}, clock=lambda: self.now)
        bag = SimpleNamespace(items={(item.container, item.position): item for item in initial}, effect_handler=effect)
        items = SimpleNamespace(actor=ACTOR, save_path=self.root / 'role.json', bag=bag,
                                transfers=SimpleNamespace(stack_limits={}))
        emit = lambda event, **fields: self.events.append(dict(event=event, **fields))
        self.mall = Mall(items, 'partner-item-checkout', emit, catalog=self.mall_catalog,
                         wallets={'points': 1000000, 'bound_points': 1000000, 'score': 0}, role=self.role)
        self.store = self.mall.store
        self.store.wall_clock = lambda: self.now
        self.partners = NativePartners(self.mall, self.role, emit)
        self.gifts = Gifts(self.mall, self.role, 'partner-item-gifts', emit, catalog=self.gift_catalog,
                           clock=lambda: self.now)

    def count(self, template):
        return sum(item.count for item in self.store.state.items if item.template_id == template)

    def next_sequence(self):
        self.sequence += 1
        self.now += 1
        return self.sequence

    def call(self, mid, body):
        raw = request(mid, body, self.next_sequence())
        packets = self.partners.handle_request(mid, raw)
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == mid + 1)
        _, status, consumed = decode(0x3B9D970, reply[8:])
        self.assertEqual((status, consumed), (0, len(reply) - 8))
        outcome = code(packets, mid + 1)
        self.row['requests'].append(dict(mid=hex(mid), request_hex=raw.hex(), result=outcome,
                                          original_decoder=dict(status=status, consumed=consumed)))
        self.assertEqual(outcome, 0, self.events[-3:])
        return raw

    def buy(self, product, quantity=1, rejected=None):
        row = self.mall_catalog.products[product]
        unit = 0 if row['is_free'] else row['discount'] if row['use_discount'] else row['price']
        raw = buy_request([(product, quantity, unit * quantity, row['currency_id'])],
                          tick=self.next_sequence(), actor=ACTOR)
        before = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        packets = self.mall.handle_request(0x3A6B, raw)
        outcome = code(packets, 0x3A6C)
        observed = dict(product_id=product, quantity=quantity, unit_price=unit, currency_id=row['currency_id'],
                        result=outcome, request_hex=raw.hex())
        self.row['checkout'].append(observed)
        if rejected is not None:
            self.assertLess(outcome, 0)
            self.assertEqual(self.store.state, before)
            self.assertEqual(self.store.path.read_bytes(), saved)
            event = next(e for e in reversed(self.events) if e['event'] == 'mall_purchase')
            self.assertEqual(event['reason'], rejected)
            observed.update(reason=event['reason'], save_unchanged=True)
            return
        self.assertEqual(outcome, 0, self.events[-3:])
        currency = ('points', 'bound_points', 'score')[row['currency_id']]
        self.assertEqual(self.store.state.wallets[currency], before.wallets[currency] - unit * quantity)
        committed = self.store.path.read_bytes()
        self.assertEqual(code(self.mall.handle_request(0x3A6B, raw), 0x3A6C), 0)
        self.assertEqual(self.store.path.read_bytes(), committed)
        observed.update(wallet_before=before.wallets[currency], wallet_after=self.store.state.wallets[currency],
                        replay_unchanged=True)

    def open(self, template, *, choice=None, quantity=1, ticket=None, rejected=None):
        source = next(item for item in self.store.state.items if item.template_id == template)
        sequence = self.next_sequence()
        if choice is None:
            raw = gift_request(sequence, source.position, ACTOR, batch=quantity)
        else:
            body = struct.pack('>BBHBIHHH', 3, 2, source.position, 0, 0, quantity, 0, 1)
            body += struct.pack('>HHi', choice, quantity, 0)
            raw = request(0x3E80, body, sequence)
        if ticket is not None:
            pool, = self.gift_catalog['items'][str(template)]['weighted_draws']
            self.gifts.randbelow = lambda total: self.assertEqual(total, pool['total_weight']) or ticket
        before = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        packets = self.gifts.handle_request(0x3E80, raw)
        outcome = code(packets, 0x3E81)
        observed = dict(template_id=template, choice=choice, quantity=quantity, ticket=ticket,
                        result=outcome, request_hex=raw.hex())
        self.row['opened'].append(observed)
        if rejected is not None:
            self.assertLess(outcome, 0)
            self.assertEqual(self.store.state, before)
            self.assertEqual(self.store.path.read_bytes(), saved)
            event = next(e for e in reversed(self.events) if e['event'] == 'gift_use_rejected')
            self.assertEqual(event['reason'], rejected)
            observed.update(reason=event['reason'], save_unchanged=True)
            return
        self.assertEqual(outcome, 0, self.events[-3:])
        committed = self.store.path.read_bytes()
        self.assertEqual(code(self.gifts.handle_request(0x3E80, raw), 0x3E81), 0)
        self.assertEqual(self.store.path.read_bytes(), committed)

    def reload_and_replay(self, raw):
        state = deepcopy(self.store.state)
        expired = {tid: deadline for tid, deadline in state.gift_ready_at.items() if deadline <= self.now}
        self.assertEqual(expired, state.gift_ready_at)
        state.gift_ready_at.clear()
        state.items.sort(key=lambda item: (item.container, item.position))
        self.row['expired_gift_cooldowns_omitted_on_reload'] = sorted(expired)
        saved = self.store.path.read_bytes()
        self.row['save_sha256'] = hashlib.sha256(saved).hexdigest()
        self.attach()
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.path.read_bytes(), saved)
        packet = self.partners.initial()
        _, status, consumed = decode(0x3B9D970, packet[8:])
        self.assertEqual((status, consumed), (0, len(packet) - 8))
        mid = int.from_bytes(raw[4:8], 'big')
        self.assertEqual(code(self.partners.handle_request(mid, raw), mid + 1), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.row.update(cold_reload_state_equal=True, consumer_replay_after_reload_unchanged=True,
                        original_list_decoder=dict(status=status, consumed=consumed), status='passed')

    def verify(self, template):
        self.row = dict(template_id=template, status='incomplete', checkout=[], opened=[], requests=[],
                        fixture_prerequisites=[], acquisition_blockers=[])
        EVIDENCE[template] = self.row
        if template in (3330226, 3330229, 3330230):
            self.verify_fragment(template)
        elif 3330914 <= template <= 3330926:
            self.verify_gift(template)
        elif template == 3330203:
            self.verify_training()
        elif template == 3330210:
            self.verify_common_break()
        else:
            self.verify_dispatch()

    def start(self, initial=()):
        self.attach(initial)
        self.mall.persist()

    def unlock_fixture(self, partner_id, *, level=None):
        self.call(protocol.UNLOCK_REQ, struct.pack('>i', partner_id))
        if level is not None:
            draft = deepcopy(self.store.state)
            draft.partners['owned'][str(partner_id)]['level'] = level
            self.store._commit(draft)
            self.mall._restore()
        self.row['fixture_prerequisites'].append(dict(partner_id=partner_id, level=level,
                                                      source='initial temporary bag fragments, native unlock'))

    def verify_training(self):
        self.start([NormalItem(3330221, 1, 30, 0, flags=1)])
        self.unlock_fixture(1)
        self.buy(10784)
        self.assertEqual(self.count(3330203), 1)
        raw = self.call(protocol.TRAINING_REQ, struct.pack('>5i', 1, 5, 1, 3330203, 1))
        self.assertEqual(self.count(3330203), 0)
        progression = self.store.state.partners['owned']['1']
        self.assertEqual((progression['level'], progression['exp']), (6, 0))
        self.assertEqual(self.count(3330200), 70)
        self.row.update(route='mall_to_training', item_count_before=1, item_count_after=0,
                        partner_id=1, progression=deepcopy(progression), excess_training_books=70)
        self.reload_and_replay(raw)

    def verify_fragment(self, template):
        partner_id = {3330226: 6, 3330229: 9, 3330230: 10}[template]
        self.start()
        self.buy(10651, 2)
        for _ in range(2):
            self.open(2491279)
        self.assertEqual(self.count(1001994), 40)
        self.open(1001994, choice={3330226: 0, 3330229: 1, 3330230: 2}[template], quantity=36)
        self.assertEqual(self.count(template), 36)
        self.call(protocol.UNLOCK_REQ, struct.pack('>i', partner_id))
        self.assertEqual(self.count(template), 6)
        raw = self.call(protocol.BREAK_REQ, struct.pack('>iB', partner_id, 0))
        self.assertEqual(self.count(template), 0)
        progression = self.store.state.partners['owned'][str(partner_id)]
        self.assertEqual((progression['adv_level'], progression['adv_progress']), (1, 1))
        self.row.update(route='mall_to_fixed_box_to_native_selection_to_unlock_to_breakthrough',
                        partner_id=partner_id, fragment_count=36, unlock_consumed=30, breakthrough_consumed=6,
                        remaining_select_boxes=4, progression=deepcopy(progression))
        self.assertEqual(self.count(1001994), 4)
        self.reload_and_replay(raw)

    def verify_gift(self, template):
        rule = catalog.favor_items()[template]
        partner_id = int(rule['nPartnerId'].split(';')[0])
        base = catalog.partners()[partner_id]
        self.start([NormalItem(int(base['frag_id']), 1, int(base['frag_count']), 0, flags=1)])
        self.unlock_fixture(partner_id)
        self.buy(9580 if template % 2 == 0 else 9581)
        pool, = self.gift_catalog['items']['2490962']['weighted_draws']
        ticket = 0
        for choice in pool['choices']:
            if any(g['template_id'] == template for g in choice['grants']):
                break
            ticket += choice['weight']
        self.open(2490962, ticket=ticket)
        self.assertEqual(self.count(template), 1)
        raw = self.call(protocol.GIFT_REQ, struct.pack('>4i', partner_id, 1, template, 1))
        self.assertEqual(self.count(template), 0)
        gain = int(Decimal(rule['nFriendly']) *
                   (Decimal(rule['nWeightDown'].split(';')[0]) + Decimal(rule['nWeightUp'].split(';')[0])) / 200)
        self.assertEqual(self.store.state.partners['owned'][str(partner_id)]['friendly'], gain)
        self.row.update(route='mall_to_red_dust_box_to_native_gift', partner_id=partner_id,
                        item_count_before=1, item_count_after=0, friendly_before=0, friendly_after=gain,
                        deterministic_draw=dict(control_id=pool['control_id'], drop_id=choice['drop_id'],
                                                ticket=ticket, total_weight=pool['total_weight']),
                        rule_boundary='逐个固定随机票覆盖现有原表分支；好感偏好倍率按当前离线中点规则，不代表原服随机算法已验证。')
        self.reload_and_replay(raw)

    def verify_common_break(self):
        self.start([NormalItem(3330221, 1, 30, 0, flags=1), NormalItem(2491014, 2, 1, 1, flags=1)])
        self.unlock_fixture(1)
        for product in (20525, 9577, 9610):
            self.buy(product, rejected='off_sell')
        self.open(2491014)
        self.assertEqual(self.count(3330210), 15)
        raw = self.call(protocol.BREAK_REQ, struct.pack('>iB', 1, 1))
        self.assertEqual(self.count(3330210), 9)
        progression = self.store.state.partners['owned']['1']
        self.assertEqual((progression['adv_level'], progression['adv_progress']), (1, 1))
        self.row.update(route='preexisting_bag_box_to_common_breakthrough', partner_id=1,
                        item_count_before=15, item_count_after=9, progression=deepcopy(progression))
        self.row['fixture_prerequisites'].append(dict(template_id=2491014, count=1, source='temporary bag fixture'))
        self.row['acquisition_blockers'].append('已知三个商城源20525/9577/9610均off_sell；未伪造重新上架。')
        self.reload_and_replay(raw)

    def verify_dispatch(self):
        self.start([NormalItem(3330221, 1, 30, 0, flags=1), NormalItem(3000375, 2, 1, 1, flags=1)])
        self.unlock_fixture(1, level=60)
        self.buy(9671, rejected='off_sell')
        self.open(3000375)
        self.assertEqual(self.count(3330300), 1)
        issued, = [item for item in self.store.state.items if item.template_id == 3330300]
        self.assertGreater(issued.expire_time, self.now)
        self.call(protocol.DISPATCH_REQ, struct.pack('>iiB', 1, 1001, 0))
        self.assertEqual(self.count(3330300), 0)
        dispatch = deepcopy(self.store.state.partners['dispatches']['1001'])
        self.now = dispatch['ready_at']
        raw = self.call(protocol.DISPATCH_REWARD_REQ, struct.pack('>ii', 1, 1001))
        self.assertEqual(self.store.state.partners['dispatches']['1001']['claimed'], 1)
        grants, wallets = partner_gameplay.dispatch_rewards(catalog.dispatches()[1001])
        for template, count in grants:
            self.assertEqual(self.count(template), count)
        self.row.update(route='owned_gift_to_timed_ticket_dispatch_and_claim', partner_id=1, item_count_before=1,
                        item_count_after=0, dispatch_before_claim=dispatch, reward_items=grants, reward_wallets=wallets)
        self.row['fixture_prerequisites'].append(dict(template_id=3000375, count=1, source='temporary bag fixture'))
        self.row['acquisition_blockers'].append('商城的上班族减负礼·行侠当前下架。')
        self.reload_and_replay(raw)


def template_test(template):
    def test(self):
        self.verify(template)
    return test


for template in TEMPLATES:
    setattr(MallPartnerItemsTests, f'test_template_{template}', template_test(template))


def snapshot():
    paths = ['native_mall.py', 'native_mall_catalog.py', 'native_purchase_store.py', 'native_partners.py',
             'native_partner_catalog.py', 'native_partner_growth.py', 'partner_gameplay.py', 'partner_protocol.py',
             'native_gifts.py', 'gift_catalog.py', 'gift_weighted_rules.py', 'gift_simple_rules.py',
             'static/test_native_gifts.py', 'static/test_native_mall.py', 'static/companions/test_partner_protocol.py',
             'static/test_mall_partner_items_20261125.py']
    paths.extend('static/companions/' + name for name in catalog.TABLE_FILES.values())
    return {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in paths}


def main():
    run_dir = Path(tempfile.mkdtemp(prefix='mall_partner_items_current_'))
    allowed_root = Path(tempfile.gettempdir()).resolve()
    writes = set()

    def allowed(path):
        if isinstance(path, (str, bytes, os.PathLike)):
            resolved = Path(os.fsdecode(path)).resolve()
            if not resolved.is_relative_to(allowed_root):
                raise PermissionError('伙伴专项测试禁止写入系统临时目录之外：' + str(resolved))
            writes.add(str(resolved))

    def guard(event, args):
        if event == 'open':
            path, mode, flags = args
            if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                allowed(path)
        elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
            allowed(args[0])
        elif event in ('os.rename', 'os.replace'):
            allowed(args[0])
            allowed(args[1])

    sys.addaudithook(guard)
    before = snapshot()
    started = time.monotonic()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(MallPartnerItemsTests))
    after = snapshot()
    report = dict(schema='mall-partner-items-current-test-run-20261125-v1', store_version=native_purchase_store.VERSION,
                  fixture_time=STAMP, fixture_local_time='2026-11-25 12:00:00+08:00', tests_run=result.testsRun,
                  elapsed_seconds=round(time.monotonic() - started, 3), success=result.wasSuccessful(),
                  failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
                  errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
                  source_hashes_before=before, source_hashes_after=after, sources_stable=before == after,
                  system_temp_only_enforced=True, write_destination_count=len(writes),
                  items=[EVIDENCE[tid] for tid in sorted(EVIDENCE)], run_directory=str(run_dir))
    target = run_dir / 'results.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RESULT_JSON=' + str(target), flush=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
