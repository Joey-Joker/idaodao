"""纯模块定向测试：真实物品对象/共享 ensure_local，无 Store/Coordinator/客户端。"""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from native_items import EquipmentItem, NormalItem, item_wire
from additional_attributes import definitions, normalize
import yulingong_gear as gear


BIG = 9007199254740993


def state(items=(), capacity=32, coins=10000):
    return SimpleNamespace(items=list(items), equipped=[], wallets={gear.CURRENCY: coins},
                           travel={}, next_guid=BIG + 100, bag_slots=capacity)


def target(item):
    return {'item_guid': str(item.guid), 'bag_pos': item.position}


def card(tid=4030111, guid=BIG, pos=0, **kw):
    return EquipmentItem(tid, guid, pos, 0, **kw)


def yufu_set(quality=1, kind='active'):
    tid = next(int(k) for k, r in gear.catalog()['yufu'].items()
               if r['quality'] == quality and r['kind'] == kind and r['weight'] > 0)
    return [card(tid, BIG + i, i, flags=i % 2) for i in range(4)]


def run(s, op, req, **kw):
    occupied = {i.guid for i in (*s.items, *s.equipped)}
    occupied.update(kw.pop('occupied_guids', ()))
    return gear.apply(s, op, req, occupied_guids=occupied, **kw)


def material(s, tid):
    return sum(i.count for i in s.items if type(i) is NormalItem and i.template_id == tid)


def record(s, guid=BIG):
    return s.travel['yulingong']['local']['gear']['items'][str(guid)]


def max_card(tid=4030111):
    item = card(tid)
    quality = gear.catalog()['cards'][str(tid)]['quality']
    required = sum(gear.catalog()['upgrade_exp'][f'{quality}:{i}'] for i in range(1, 6))
    count = (required + 99) // 100
    s = state([item, NormalItem(19000, BIG + 1, count, 1),
               NormalItem(19699, BIG + 2, 9000, 2)])
    run(s, 'polish', dict(target(item), material_count=count))
    return s, item


class ContractTests(unittest.TestCase):
    def reject(self, s, op, req, **kw):
        before = deepcopy(vars(s))
        with self.assertRaises(ValueError):
            run(s, op, req, **kw)
        self.assertEqual(vars(s), before, '拒绝后整个传入草稿必须不变')

    def test_catalog_has_actual_templates_and_all_reward_vouchers(self):
        cat = gear.catalog()
        self.assertEqual((len(cat['cards']), len(cat['yufu']), len(cat['vouchers'])), (258, 304, 73))
        rewards = json.loads((Path(__file__).parent / 'runtime.json').read_text(encoding='utf-8'))['common_rewards']
        for tid, v in cat['vouchers'].items():
            self.assertIn(int(tid), rewards[str(v['reward_evidence'])]['m_nItemIdArray'])
            for output in v['pool']:
                row = (cat['cards'] if v['kind'] == 'card' else cat['yufu'])[str(output)]
                self.assertEqual(row['quality'], v['quality'])

    def test_initial_returns_independent_values(self):
        a = gear.initial()
        a['items']['x'] = 1
        self.assertEqual(gear.initial(), {'items': {}, 'roll': 0})
        gear.validate_gear(gear.initial())

    def test_initializes_all_258_cards_with_real_shared_local(self):
        for tid in gear.catalog()['cards']:
            with self.subTest(template=tid):
                item = card(int(tid))
                s = state([item])
                run(s, 'initialize', target(item))
                local = s.travel['yulingong']['local']
                self.assertEqual(local.keys(), {'nodes', 'camps', 'forge', 'receipts', 'gear'})
                self.assertEqual(record(s)['level'], 1)
                gear.validate_gear(local['gear'])

    def test_validator_rejects_bad_fields_and_noncanonical_guid(self):
        for value in ({}, {'items': {}, 'roll': True}, {'items': {}, 'roll': -1},
                      {'items': {'01': {}}, 'roll': 0}, {'items': {}, 'roll': 0, 'extra': 1}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                gear.validate_gear(value)

    def test_validator_rejects_forged_growth_and_refunds(self):
        item = card()
        s = state([item])
        run(s, 'initialize', target(item))
        for field, value in (('level', True), ('level', 6), ('exp', 200),
                             ('prime_attr', 1), ('base_attributes', {'21011': 7}),
                             ('quench', 1), ('spent_materials', {'19000': 100})):
            bad = deepcopy(s.travel['yulingong']['local']['gear'])
            bad['items'][str(BIG)][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                gear.validate_gear(bad)

    def test_snapshot_and_sources_do_not_migrate_or_mutate(self):
        s = state([card()])
        before = deepcopy(vars(s))
        panel = gear.snapshot(s)
        a = gear.sources(s, [str(BIG)])
        b = gear.sources(s, [str(BIG)])
        self.assertEqual(vars(s), before)
        self.assertEqual(a, b)
        self.assertEqual(panel['items'][0]['item_guid'], str(BIG))
        self.assertTrue(any(any(r['primary'] + r['fight']) for r in a['sources']))

    def test_invalid_requests_are_atomic(self):
        s = state([card()])
        for op, req in (('unknown', {}), ('open', {}),
                        ('initialize', {'item_guid': BIG, 'bag_pos': 0}),
                        ('initialize', {'item_guid': '0' + str(BIG), 'bag_pos': 0}),
                        ('initialize', {'item_guid': str(BIG), 'bag_pos': True}),
                        ('initialize', {'item_guid': str(BIG), 'bag_pos': 1}),
                        ('initialize', {'item_guid': str(BIG), 'bag_pos': 0, 'bag_type': 2})):
            with self.subTest(op=op, req=req):
                self.reject(s, op, req)

    def test_oserror_is_not_swallowed_and_does_not_mutate(self):
        s = state([card()])
        before = deepcopy(vars(s))
        with patch.object(gear, 'catalog', side_effect=OSError('catalog read failed')):
            with self.assertRaisesRegex(OSError, 'catalog read failed'):
                run(s, 'initialize', target(s.items[0]))
        self.assertEqual(vars(s), before)

    def test_open_consumes_voucher_and_creates_real_equipment(self):
        voucher = NormalItem(19551, BIG, 1, 0, flags=1)
        s = state([voucher], capacity=1)
        response = run(s, 'open', target(voucher))
        item = s.items[0]
        self.assertIs(type(item), EquipmentItem)
        self.assertEqual((item.flags, item.position), (1, 0))
        self.assertEqual(gear.catalog()['cards'][str(item.template_id)]['set_id'], 501)
        self.assertEqual(response['item_guid'], str(item.guid))
        self.assertGreater(item.guid, 2**53)
        self.assertTrue(item_wire(item))
        self.assertEqual(s.wallets[gear.CURRENCY], 10000)
        self.assertEqual(s.travel['yulingong']['local']['gear']['roll'], 1)

    def test_every_voucher_opens_into_its_recorded_real_pool(self):
        for tid, v in gear.catalog()['vouchers'].items():
            with self.subTest(voucher=tid):
                item = NormalItem(int(tid), BIG, 1, 0)
                s = state([item], capacity=1)
                r = run(s, 'open', target(item))
                self.assertIn(r['template_id'], v['pool'])

    def test_open_retained_stack_needs_space_and_does_not_reroll(self):
        voucher = NormalItem(19500, BIG, 2, 0)
        s = state([voucher], capacity=1)
        self.reject(s, 'open', target(voucher))
        s.bag_slots = 2
        r = run(s, 'open', target(voucher))
        self.assertEqual(s.items[0].count, 1)
        self.assertEqual(r['bag_pos'], 1)
        self.assertEqual(s.travel['yulingong']['local']['gear']['roll'], 1)

    def test_open_rejects_timed_special_or_unknown_voucher(self):
        for v in (NormalItem(19500, BIG, 1, 0, expire_time=999999999),
                  NormalItem(19500, BIG, 1, 0, expire_duration=60),
                  NormalItem(19500, BIG, 1, 32), NormalItem(19221, BIG, 1, 0)):
            with self.subTest(voucher=v):
                self.reject(state([v]), 'open', target(v))

    def test_guid_allocation_reserves_host_collections_and_forge_orphans(self):
        v = NormalItem(19500, BIG, 1, 0)
        s = state([v])
        from yulingong_state import ensure_local
        local = ensure_local(s.travel)
        local['forge']['items'][str(s.next_guid + 1)] = {'21011': 2}
        frozen = deepcopy(local['forge'])
        r = run(s, 'open', target(v), occupied_guids={s.next_guid, s.next_guid + 2})
        self.assertEqual(int(r['item_guid']), BIG + 103)
        self.assertEqual(s.travel['yulingong']['local']['forge'], frozen)

    def test_guid_exhaustion_is_atomic(self):
        v = NormalItem(19500, BIG, 1, 0)
        s = state([v]); s.next_guid = gear.MAX_GUID
        self.reject(s, 'open', target(v))

    def test_exchange_prices_and_real_materials(self):
        s = state(coins=1000)
        r = run(s, 'exchange', {'kind': '19000', 'count': 10})
        self.assertEqual(r['cost'], 200)
        run(s, 'exchange', {'kind': '19699', 'count': 20})
        run(s, 'exchange', {'kind': 'card', 'count': 1})
        self.assertEqual(s.wallets[gear.CURRENCY], 100)
        self.assertEqual((material(s, 19000), material(s, 19699)), (10, 20))
        self.assertEqual(sum(type(i) is EquipmentItem for i in s.items), 1)

    def test_exchange_failure_preserves_wallet_guid_roll_and_inventory(self):
        self.reject(state(capacity=1, items=[card()]), 'exchange', {'kind': 'card', 'count': 1})
        self.reject(state(coins=499), 'exchange', {'kind': 'active', 'count': 1})
        self.reject(state(), 'exchange', {'kind': 'card', 'count': 2})
        self.reject(state(), 'exchange', {'kind': '19000', 'count': 10000})

    def test_polish_consumes_only_permanent_ordinary_bag_materials(self):
        item = card()
        s = state([item, NormalItem(19000, BIG+1, 100, 32),
                   NormalItem(19000, BIG+2, 100, 1, expire_time=100),
                   NormalItem(19000, BIG+3, 1, 2), NormalItem(19000, BIG+4, 1, 3)])
        run(s, 'polish', dict(target(item), material_count=2))
        self.assertEqual(record(s)['level'], 2)
        self.assertEqual(record(s)['spent_materials'], {'19000': 2})
        self.assertEqual(material(s, 19000), 200)

    def test_insufficient_or_decorated_materials_leave_state_unchanged(self):
        item = card()
        for m in (NormalItem(19000, BIG+1, 9, 1, expire_duration=60),
                  NormalItem(19000, BIG+1, 9, 1, use_count=1),
                  NormalItem(19000, BIG+1, 1, 1)):
            self.reject(state([item, m]), 'polish', dict(target(item), material_count=2))

    def test_polish_main_tier_advances_and_forge_is_unchanged(self):
        item = card()
        s = state([item, NormalItem(19000, BIG+1, 2, 1)])
        from yulingong_state import ensure_local
        ensure_local(s.travel)['forge']['items'][str(BIG)] = {'21011': 7}
        before = gear.sources(s, [str(BIG)])['sources'][0]
        forge = deepcopy(s.travel['yulingong']['local']['forge'])
        run(s, 'polish', dict(target(item), material_count=2))
        after = gear.sources(s, [str(BIG)])['sources'][0]
        self.assertNotEqual(before['row_id'], after['row_id'])
        self.assertEqual(s.travel['yulingong']['local']['forge'], forge)
        self.assertEqual(record(s)['exp'], 0)

    def test_all_qualities_can_reach_six_without_fake_refund_experience(self):
        for quality in range(1, 7):
            tid = next(int(k) for k, v in gear.catalog()['cards'].items() if v['quality'] == quality)
            with self.subTest(quality=quality):
                s, item = max_card(tid)
                self.assertEqual((record(s)['level'], record(s)['exp']), (6, 0))
                gear.validate_gear(s.travel['yulingong']['local']['gear'])
                self.reject(s, 'polish', dict(target(item), material_count=1))

    def test_polish_rejects_overconsumption_without_partial_consumption(self):
        item = card()
        s = state([item, NormalItem(19000, BIG+1, 9999, 1)])
        self.reject(s, 'polish', dict(target(item), material_count=9999))

    def test_quench_requires_max_level_and_materials(self):
        item = card()
        self.reject(state([item, NormalItem(19699, BIG+1, 100, 1)]), 'quench', target(item))
        s, item = max_card()
        s.items = [i for i in s.items if type(i) is EquipmentItem]
        self.reject(s, 'quench', target(item))

    def test_quench_scales_base_only_and_uses_real_cost_and_roll(self):
        s, item = max_card()
        original = gear.sources(s, [str(BIG)])['sources']
        r = run(s, 'quench', target(item))
        self.assertTrue(r['success'])
        self.assertEqual(r['consumed'], {'19699': 10})
        self.assertEqual(record(s)['quench'], 1)
        self.assertEqual(s.travel['yulingong']['local']['gear']['roll'], 1)
        after = gear.sources(s, [str(BIG)])['sources']
        self.assertEqual(len(after), len(original))
        for a, b in zip(original, after):
            expected = normalize(a['row_id'], scale=1.01)
            self.assertEqual((b['primary'], b['fight']), (expected['primary'], expected['fight']))

    def test_failed_quench_consumes_materials_without_downgrade(self):
        s, item = max_card()
        # 已有一次其他装备操作：固定轮次使第5级90%概率落入失败分支。
        s.travel['yulingong']['local']['gear']['roll'] = 1
        found = False
        for _ in range(20):
            old_level = record(s)['quench']
            old = material(s, 19699)
            row = gear.catalog()['quench'][f'1:{old_level+1}']
            r = run(s, 'quench', target(item))
            self.assertEqual(material(s, 19699), old-row['cost'])
            if not r['success']:
                self.assertEqual(record(s)['quench'], old_level)
                found = True
                break
            if record(s)['quench'] == 10:
                break
        self.assertTrue(found, '固定轮次应覆盖当前资源的真实概率失败分支')

    def test_quench_quality_cap_is_enforced_atomically(self):
        s, item = max_card()
        for _ in range(80):
            if record(s)['quench'] == 10:
                break
            run(s, 'quench', target(item))
        self.assertEqual(record(s)['quench'], 10)
        self.reject(s, 'quench', target(item))

    def test_decompose_refunds_recorded_materials_not_levels_or_forge_coins(self):
        s, item = max_card()
        run(s, 'quench', target(item))
        spent = deepcopy(record(s)['spent_materials'])
        from yulingong_state import ensure_local
        ensure_local(s.travel)['forge']['items'][str(BIG)] = {'21011': 7}
        forge = deepcopy(s.travel['yulingong']['local']['forge'])
        old_quench = material(s, 19699)
        r = run(s, 'decompose', target(item))
        self.assertEqual(r['refunded'], {'19000': 1+spent['19000'], '19699': spent['19699']})
        self.assertEqual(material(s, 19699), old_quench+spent['19699'])
        self.assertEqual(s.wallets[gear.CURRENCY], 10000)
        self.assertNotIn(str(BIG), s.travel['yulingong']['local']['gear']['items'])
        self.assertEqual(s.travel['yulingong']['local']['forge'], forge)
        with self.assertRaises(ValueError):
            gear.sources(s, [str(BIG)])

    def test_decompose_refund_percent_for_each_quality(self):
        cat = gear.catalog()
        for quality in range(1, 7):
            tid = next(int(k) for k, v in cat['cards'].items() if v['quality'] == quality)
            s, item = max_card(tid)
            spent = record(s)['spent_materials']['19000']
            r = run(s, 'decompose', target(item))
            self.assertEqual(r['refunded']['19000'], cat['local_rules']['decompose_base'][quality-1]
                             + spent*cat['local_rules']['refund_percent'][quality-1]//100)

    def test_decompose_capacity_failure_restores_all_inputs(self):
        s, item = max_card()
        run(s, 'quench', target(item))
        s.items = [i for i in s.items if type(i) is EquipmentItem]
        s.bag_slots = 1  # 删除牌空一格，但两类退款各需一格。
        self.reject(s, 'decompose', target(item))

    def test_pending_and_protected_reject_destructive_operations(self):
        item = card()
        self.reject(state([item]), 'decompose', target(item), protected_guids=[str(BIG)])
        s = state([item])
        from yulingong_state import ensure_local
        ensure_local(s.travel)['forge']['pending'] = {'guid': BIG}
        self.reject(s, 'decompose', target(item))
        self.reject(s, 'initialize', target(item))

    def test_fuse_removes_four_adds_one_and_preserves_binding(self):
        items = yufu_set()
        s = state(items, capacity=4)
        r = run(s, 'fuse', {'items': [target(i) for i in items]})
        self.assertEqual(len(s.items), 1)
        self.assertEqual(s.items[0].flags, 1)
        self.assertEqual(set(r['removed_guids']), {str(i.guid) for i in items})
        self.assertEqual(s.wallets[gear.CURRENCY], 10000)
        self.assertIn(r['quality'], (1, 2))
        self.assertEqual(s.travel['yulingong']['local']['gear']['roll'], 1)

    def test_fusion_is_input_order_independent_and_deterministic(self):
        items = yufu_set()
        a, b = state(items), state(items)
        ra = run(a, 'fuse', {'items': [target(i) for i in items]})
        rb = run(b, 'fuse', {'items': [target(i) for i in reversed(items)]})
        self.assertEqual(ra['outputs'], rb['outputs'])
        self.assertEqual(vars(a), vars(b))

    def test_fusion_validation_is_atomic(self):
        items = yufu_set()
        req = {'items': [target(i) for i in items]}
        self.reject(state(items), 'fuse', {'items': req['items'][:3]})
        self.reject(state(items), 'fuse', {'items': [target(items[0])]*4})
        self.reject(state(items), 'fuse', req, protected_guids=[str(BIG)])
        invalid = [card(), *items[1:]]
        self.reject(state(invalid), 'fuse', {'items': [target(i) for i in invalid]})

    def test_fusion_extra_output_is_real_and_capacity_checked_before_publish(self):
        items = yufu_set()
        s = state(items, capacity=4)
        r = run(s, 'fuse', {'items': [target(i) for i in items]}, extra_output_pct=100)
        self.assertEqual(len(r['outputs']), 2)
        self.assertEqual(len(s.items), 2)
        s = state(items); s.next_guid = gear.MAX_GUID - 1
        self.reject(s, 'fuse', {'items': [target(i) for i in items]}, extra_output_pct=100)

    def test_golden_upgrade_requires_host_talent_and_orange_pool(self):
        items = yufu_set(5, 'exclusive')
        no_talent = state(items)
        r = run(no_talent, 'fuse', {'items': [target(i) for i in items]})
        self.assertEqual(r['quality'], 5)
        seen = set()
        for roll in range(40):
            s = state(items)
            from yulingong_state import ensure_local
            ensure_local(s.travel)['gear'] = {'items': {}, 'roll': roll}
            r = run(s, 'fuse', {'items': [target(i) for i in items]}, golden_upgrade=True)
            seen.add(r['quality'])
        self.assertEqual(seen, {5, 6})

    def test_missing_orange_active_is_explicit_and_top_quality_stays(self):
        items = yufu_set(5, 'active')
        clamped = False
        for roll in range(40):
            s = state(items)
            from yulingong_state import ensure_local
            ensure_local(s.travel)['gear'] = {'items': {}, 'roll': roll}
            r = run(s, 'fuse', {'items': [target(i) for i in items]}, golden_upgrade=True)
            self.assertEqual(r['quality'], 5)
            clamped |= r['quality_clamped']
        self.assertTrue(clamped)
        items = yufu_set(6, 'common')
        r = run(state(items), 'fuse', {'items': [target(i) for i in items]}, golden_upgrade=True)
        self.assertEqual(r['quality'], 6)

    def test_yufu_passives_execute_real_hp_and_attack_not_rating(self):
        cat = gear.catalog()['yufu']
        active_tid = next(t for t, r in cat.items() if r['kind'] == 'active' and r['quality'] == 1)
        group = cat[active_tid]['active_group']
        tids = [active_tid]
        for kind in ('exclusive', 'common'):
            tids.append(next(t for t, r in cat.items() if r['kind'] == kind and r['quality'] == 1
                             and (not r['compatible_groups'] or group in r['compatible_groups'])))
        items = [card(int(tid), BIG+i, i) for i, tid in enumerate(tids)]
        s = state(items)
        result = gear.sources(s, yufu_guids=[str(i.guid) for i in items])
        fight = [sum(r['fight'][i] for r in result['sources']) for i in range(169)]
        for name, expected in (('MAX_HP', 500), ('WAIGONG_ATK_MIN', 100),
                               ('WAIGONG_ATK_MAX', 100), ('NEIGONG_ATK_MIN', 50),
                               ('NEIGONG_ATK_MAX', 50)):
            index = int(definitions()['E_RES_ATTR_'+name]['Id'])-1
            self.assertEqual(fight[index], expected)
        self.assertEqual(sum(r['explicit_rating'] for r in result['sources']), 0)
        self.assertTrue(all('【本地被动】' in d['label'] for d in result['details']))
        self.assertEqual(gear.sources(s)['sources'], [])

    def test_yufu_compatibility_and_duplicate_loadouts_are_rejected(self):
        items = yufu_set()
        s = state(items)
        for keys in ([str(BIG), str(BIG)], [str(BIG), str(BIG+1)], [str(BIG+99)]):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                gear.sources(s, yufu_guids=keys)
        aux = yufu_set(kind='exclusive')[0]
        with self.assertRaises(ValueError):
            gear.sources(state([aux]), yufu_guids=[str(aux.guid)])
        # 原表：4031117 的活动组117不在4031181的通用符兼容组内。
        active = card(4031117)
        aux = card(4031181, BIG+1, 1)
        with self.assertRaises(ValueError):
            gear.sources(state([active, aux]), yufu_guids=[str(active.guid), str(aux.guid)])

    def test_sets_activate_thresholds_once_and_multipliers_execute(self):
        tids = sorted(int(t) for t, r in gear.catalog()['cards'].items()
                      if r['set_id'] == 502 and r['quality'] == 1)
        items = [card(tid, BIG+i, i) for i, tid in enumerate(tids)]
        s = state(items)
        r = gear.sources(s, card_guids=[str(i.guid) for i in items])
        self.assertEqual(r['multipliers'], {'max_hp_bp': 500, 'attack_bp': 500})
        self.assertEqual(len([d for d in r['details'] if d['kind'] == 'set']), 2)
        profile = {'fight': [1000]*169, 'powers': [1000]*15}
        final = gear.apply_multipliers(profile, r['multipliers'])
        self.assertEqual(profile['fight'], [1000]*169)
        for suffix in ('MAX_HP', 'WAIGONG_ATK_MIN', 'WAIGONG_ATK_MAX', 'NEIGONG_ATK_MIN', 'NEIGONG_ATK_MAX'):
            self.assertEqual(final['fight'][int(definitions()['E_RES_ATTR_'+suffix]['Id'])-1], 1050)
        self.assertEqual(final['powers'][0], 1050)

    def test_duplicate_card_slots_and_removed_guids_cannot_contribute(self):
        a, b = card(), card(guid=BIG+1, pos=1)
        with self.assertRaises(ValueError):
            gear.sources(state([a, b]), [str(a.guid), str(b.guid)])
        s = state([a]); run(s, 'decompose', target(a))
        with self.assertRaises(ValueError):
            gear.sources(s, [str(a.guid)])

    def test_roll_overflow_preserves_voucher_and_draft(self):
        v = NormalItem(19500, BIG, 1, 0)
        s = state([v])
        from yulingong_state import ensure_local
        ensure_local(s.travel)['gear'] = {'items': {}, 'roll': gear.MAX_ROLL}
        self.reject(s, 'open', target(v))

    def test_whole_loop_open_polish_quench_source_decompose(self):
        voucher = NormalItem(19551, BIG, 1, 0, flags=1)
        s = state([voucher])
        run(s, 'exchange', {'kind': '19000', 'count': 50})
        run(s, 'exchange', {'kind': '19699', 'count': 10})
        r = run(s, 'open', target(voucher))
        req = {'item_guid': r['item_guid'], 'bag_pos': r['bag_pos']}
        run(s, 'polish', dict(req, material_count=50))
        run(s, 'quench', req)
        panel = gear.snapshot(s)
        c = next(row for row in panel['items'] if row['kind'] == 'cards')
        self.assertEqual((c['record']['level'], c['record']['quench']), (6, 1))
        source = gear.sources(s, card_guids=[r['item_guid']])
        self.assertTrue(any(any(x['primary']+x['fight']) for x in source['sources']))
        run(s, 'decompose', req)
        self.assertEqual((material(s, 19000), material(s, 19699)), (51, 10))
        self.assertEqual(s.wallets[gear.CURRENCY], 8900)
        gear.validate_gear(s.travel['yulingong']['local']['gear'])

    def test_panel_snapshot_public_contract_is_read_only_and_json_safe(self):
        s = state([card(), NormalItem(19500, BIG+1, 1, 1),
                   NormalItem(19000, BIG+2, 7, 2)])
        before = deepcopy(vars(s))
        panel = gear.panel_snapshot(s)
        self.assertEqual(vars(s), before)
        self.assertEqual(panel['currency_key'], gear.CURRENCY)
        self.assertEqual(panel['materials']['19000']['count'], 7)
        self.assertEqual(panel['bag'], {'bag_type': 2, 'capacity': 32, 'used': 3, 'free': 29})
        self.assertEqual(set(panel['features']), {'open', 'polish', 'quench', 'decompose',
                                                  'fuse', 'passive', 'exchange'})
        self.assertTrue(all('【本地' in text for text in panel['features'].values()))
        decoded = json.loads(json.dumps(panel, ensure_ascii=False))
        self.assertEqual(decoded['items'][0]['item_guid'], str(BIG))
        self.assertEqual(decoded['items'][0]['record']['level'], 1)
        # 调用方编辑返回值也不能改 State 或共享目录。
        panel['items'][0]['record']['base_attributes'].clear()
        panel['exchange']['card']['pool'].clear()
        self.assertEqual(vars(s), before)
        self.assertTrue(gear.panel_snapshot(s)['exchange']['card']['pool'])

    def test_panel_lists_only_actual_ordinary_bag_and_counts_spendable_materials(self):
        s = state([card(), card(guid=BIG+1, pos=32), card(guid=BIG+2, pos=1, container=7),
                   NormalItem(19000, BIG+3, 100, 33),
                   NormalItem(19000, BIG+4, 30, 1, expire_time=100),
                   NormalItem(19000, BIG+5, 20, 2, use_count=1),
                   NormalItem(19000, BIG+6, 4, 3), NormalItem(19000, BIG+7, 6, 4)])
        s.equipped = [card(guid=BIG+8)]
        p = gear.panel_snapshot(s)
        self.assertNotIn(str(BIG+1), [r['item_guid'] for r in p['items']])
        self.assertNotIn(str(BIG+2), [r['item_guid'] for r in p['items']])
        self.assertNotIn(str(BIG+8), [r['item_guid'] for r in p['items']])
        self.assertEqual(p['materials']['19000']['count'], 10)
        self.assertEqual(p['materials']['19000']['total_count'], 60)
        self.assertTrue(all(type(r['item_guid']) is str for r in p['materials']['19000']['items']))
        a = next(r for r in p['items'] if r['item_guid'] == str(BIG))['actions']
        self.assertTrue(a['polish']['enabled'])
        self.assertEqual(a['polish']['material_count_max'], 10)
        self.assertEqual(a['polish']['suggested_count'], 2)
        self.assertFalse(a['quench']['enabled'])

    def test_panel_open_availability_respects_full_bag_and_protection(self):
        v = NormalItem(19500, BIG, 2, 0)
        s = state([v], capacity=1)
        a = gear.panel_snapshot(s)['items'][0]['actions']['open']
        self.assertFalse(a['enabled'])
        self.assertIn('空闲普通格', a['reason'])
        s.items[0] = replace(v, count=1)
        a = gear.panel_snapshot(s)['items'][0]['actions']['open']
        self.assertTrue(a['enabled'])
        self.assertEqual(a['cost'], 0)
        p = gear.panel_snapshot(s, protected_guids=[str(BIG)])
        self.assertTrue(p['items'][0]['protected'])
        self.assertFalse(p['items'][0]['actions']['open']['enabled'])
        r = run(s, 'open', target(v))
        self.assertIs(type(s.items[0]), EquipmentItem)
        self.assertEqual(r['bag_pos'], 0)

    def test_panel_pending_and_nonpermanent_entries_are_disabled(self):
        item = card()
        s = state([item, card(guid=BIG+1, pos=1, expire_duration=60),
                   NormalItem(19500, BIG+2, 1, 2, expire_time=100)])
        from yulingong_state import ensure_local
        ensure_local(s.travel)['forge']['pending'] = {'guid': BIG}
        before = deepcopy(vars(s))
        p = gear.panel_snapshot(s)
        self.assertEqual(p['pending_guid'], str(BIG))
        for row in p['items']:
            self.assertTrue(row['actions'])
            self.assertTrue(all(not a['enabled'] and a['reason'] for a in row['actions'].values()))
        self.assertEqual(vars(s), before)

    def test_panel_polish_quench_and_records_follow_actual_operations(self):
        s, item = max_card()
        before = deepcopy(vars(s))
        p = gear.panel_snapshot(s)
        entry = next(r for r in p['items'] if r['item_guid'] == str(BIG))
        self.assertFalse(entry['actions']['polish']['enabled'])
        a = entry['actions']['quench']
        self.assertTrue(a['enabled'])
        self.assertEqual((a['material_id'], a['material_count'], a['probability'], a['limit']),
                         (19699, 10, 100, 10))
        self.assertEqual(vars(s), before)
        reply = run(s, 'quench', target(item))
        p = gear.panel_snapshot(s)
        entry = next(r for r in p['items'] if r['item_guid'] == str(BIG))
        self.assertEqual(entry['record'], reply['record'])
        self.assertEqual(p['materials']['19699']['count'], material(s, 19699))
        sources = gear.sources(s, card_guids=[str(BIG)])
        self.assertEqual(sources['details'][0]['record'], entry['record'])

    def test_panel_decompose_previews_exact_refunds_and_bound_stack_capacity(self):
        s, item = max_card()
        run(s, 'quench', target(item))
        s.items = [item]
        s.bag_slots = 1
        a = gear.panel_snapshot(s)['items'][0]['actions']['decompose']
        self.assertFalse(a['enabled'])
        self.assertEqual(a['required_new_slots'], 2)
        self.assertEqual(a['refunded'], {'19000': 51, '19699': 10})
        self.reject(s, 'decompose', target(item))
        s.bag_slots = 2
        s.items.append(NormalItem(19699, BIG+50, 10, 1, flags=1))
        a = gear.panel_snapshot(s)['items'][0]['actions']['decompose']
        self.assertTrue(a['enabled'])
        self.assertEqual(a['required_new_slots'], 1)
        reply = run(s, 'decompose', target(item))
        self.assertEqual(reply['refunded'], a['refunded'])

    def test_panel_exchange_includes_prices_and_actual_capacity_and_balance(self):
        s = state([NormalItem(19000, BIG, 9998, 0, flags=1)], capacity=1, coins=100000)
        p = gear.panel_snapshot(s)
        self.assertEqual(set(p['exchange']), {'card', 'active', 'exclusive', 'common', '19000', '19699'})
        for kind, e in p['exchange'].items():
            self.assertEqual(e['price'], 20 if kind == '19000' else 10 if kind == '19699' else 500)
            self.assertEqual(e['currency'], gear.CURRENCY)
            self.assertTrue(e['name'].startswith('【本地兑换】'))
        self.assertEqual(p['exchange']['19000']['available_count'], 1)
        self.assertTrue(p['exchange']['19000']['enabled'])
        self.assertFalse(p['exchange']['card']['enabled'])
        self.assertFalse(p['exchange']['19699']['enabled'])
        s.items[0] = replace(s.items[0], flags=0)
        self.assertFalse(gear.panel_snapshot(s)['exchange']['19000']['enabled'])
        s = state(coins=40)
        self.assertEqual(gear.panel_snapshot(s)['exchange']['19000']['available_count'], 2)
        self.assertFalse(gear.panel_snapshot(s)['exchange']['active']['enabled'])

    def test_panel_yufu_shows_real_guids_passives_and_fusion_eligibility(self):
        items = yufu_set()
        s = state(items, capacity=4)
        before = deepcopy(vars(s))
        p = gear.panel_snapshot(s)
        self.assertEqual({r['item_guid'] for r in p['items']}, {str(i.guid) for i in items})
        self.assertTrue(all(r['local_passive'] for r in p['items']))
        self.assertTrue(all(r['actions']['fuse']['enabled'] for r in p['items']))
        self.assertEqual(vars(s), before)
        p = gear.panel_snapshot(s, protected_guids=[str(items[0].guid)])
        self.assertFalse(any(r['actions']['fuse']['enabled'] for r in p['items']))

    def test_panel_protection_and_roll_limit_do_not_disable_valid_material_exchange(self):
        item = card()
        s = state([item, NormalItem(19000, BIG+1, 2, 1)])
        from yulingong_state import ensure_local
        ensure_local(s.travel)['gear'] = {'items': {}, 'roll': gear.MAX_ROLL}
        before = deepcopy(vars(s))
        p = gear.panel_snapshot(s, protected_guids={BIG})
        a = p['items'][0]['actions']
        self.assertTrue(a['polish']['enabled'])
        self.assertFalse(a['decompose']['enabled'])
        self.assertFalse(p['exchange']['card']['enabled'])
        self.assertTrue(p['exchange']['19000']['enabled'])
        self.assertEqual(vars(s), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
