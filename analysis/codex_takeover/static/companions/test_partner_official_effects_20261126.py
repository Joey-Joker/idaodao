"""端游原Buff数值与穿戴期离线效果；仅使用临时存档。"""
import copy
from decimal import Decimal
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import native_partner_catalog as catalog
import native_partner_growth as growth
from native_partners import NativePartners
from native_purchase_store import PurchaseStore
import partner_equipment_effects as effects
import partner_protocol as protocol
import partner_state


ITEM = dict(id=1, template_id=20101, partner_id=11, slot=3, quality=3)
ACTOR = 0x100000010001


def damage_level(record):
    return next(value for kind, value, _ in record['second_attrs'] if kind == 101)


class PartnerOfficialEffectsTests(unittest.TestCase):
    def test_original_buff_operation_and_accessory_link(self):
        source = json.loads((catalog.RESOURCE_DIR /
            'partner_effect_source_recovery_20261126.json').read_text(encoding='utf-8'))
        row = source['definitions']['buff']['row']['fields']
        self.assertEqual((row['dwBuffID'], row['Group'], row['MaxStack']),
                         (26623186, 26623186, 1))
        frame, = row['PersistFunc']['frames']
        self.assertEqual(frame['conditions'], [])
        operation, = frame['operations']
        self.assertEqual(operation['operation_name'], 'ModifyProperty')
        self.assertEqual([arg['value'] for arg in operation['arguments']],
                         ['DmgEnhanceLvl', 'Add', '680'])
        self.assertEqual(effects.equipment_accessories()[486]['nBuffIdAdd'], '26623186')
        self.assertEqual(growth.secondary_ids()['dmg_enhance_lvl'], 101)

    def test_only_selected_live_known_buff_is_enabled_across_208_templates(self):
        enabled = []
        for tid in catalog.equipment():
            with self.subTest(template=tid):
                selected = effects.special_accessory_ids(tid)
                expected = {'dmg_enhance_lvl': Decimal(680)} if 486 in selected else {}
                self.assertEqual(effects.worn_effect_attributes(11, [dict(ITEM, template_id=tid)]), expected)
                if expected:
                    enabled.append(tid)
        self.assertEqual(enabled, list(range(20098, 20111)))

    def test_partner_projection_adds_680_once_and_preserves_other_attributes(self):
        progression = partner_state.new_partner()
        with patch('native_partner_growth.worn_effect_attributes', return_value={}):
            expected = growth.project_record(11, progression, [ITEM])
        expected['second_attrs'] = [(kind, value + 680, maximum + 680) if kind == 101
                                   else (kind, value, maximum)
                                   for kind, value, maximum in expected['second_attrs']]
        self.assertEqual(growth.project_record(11, progression, [ITEM]), expected)

    def test_projected_damage_stat_reaches_original_decoder_once(self):
        from test_partner_protocol import decode, OUTPUT
        record = growth.project_record(11, partner_state.new_partner(), [ITEM])
        body = protocol.partner_record(record)
        cpu, status, used = decode(0x3ab5e70, body)
        self.assertEqual((status, used), (0, len(body)))
        count = cpu.read(OUTPUT + 126, 4)
        decoded = [struct.unpack('<iff', cpu.bytes(OUTPUT + 130 + index * 12, 12))
                   for index in range(count)]
        self.assertEqual([row for row in decoded if row[0] == 101], [(101, 1120.0, 1120.0)])

    def test_bag_and_other_partner_receive_no_worn_effect(self):
        for owner in (0, 1):
            with self.subTest(owner=owner):
                items = [dict(ITEM, partner_id=owner)]
                self.assertEqual(effects.worn_effect_attributes(11, items), {})
                self.assertEqual(growth.project_record(11, partner_state.new_partner(), items),
                                 growth.project_record(11, partner_state.new_partner()))
        self.assertEqual(effects.worn_effect_attributes(1, [dict(ITEM, partner_id=1)]),
                         {'dmg_enhance_lvl': Decimal(680)})

    def test_same_buff_maxstack_one_across_four_slots(self):
        items = [dict(ITEM, id=slot + 1, slot=slot, template_id=20098 + slot)
                 for slot in range(4)]
        self.assertEqual(effects.worn_effect_attributes(11, items), {'dmg_enhance_lvl': Decimal(680)})
        projected = growth.project_record(11, partner_state.new_partner(), items)
        baseline = growth.project_record(11, partner_state.new_partner())
        self.assertEqual(damage_level(projected) - damage_level(baseline), 680)

    def test_unwear_swap_and_repeated_queries_do_not_cache_effect_state(self):
        items = [dict(ITEM)]
        saved = copy.deepcopy(items)
        for _ in range(3):
            self.assertEqual(effects.worn_effect_attributes(11, items), {'dmg_enhance_lvl': Decimal(680)})
        self.assertEqual(items, saved)
        items[0]['partner_id'] = 0
        self.assertEqual(effects.worn_effect_attributes(11, items), {})
        items[0].update(partner_id=11, template_id=20085)
        self.assertEqual(effects.worn_effect_attributes(11, items), {})
        items[0]['template_id'] = 20101
        self.assertEqual(effects.worn_effect_attributes(11, items), {'dmg_enhance_lvl': Decimal(680)})

    def test_equipment_payload_and_all_template_base_attributes_stay_unchanged(self):
        baseline = json.loads((catalog.RESOURCE_DIR /
            'partner_equipment_effects_20261125_evidence.json').read_text(encoding='utf-8'))
        for tid in catalog.equipment():
            with self.subTest(template=tid):
                self.assertEqual({key: str(value) for key, value in growth.equipment_attributes(tid).items()},
                                 baseline['before_templates'][str(tid)]['attributes'])
                record = growth.equipment_record(dict(ITEM, template_id=tid))
                for accessory in record.get('accessories', []):
                    if accessory['tid'] in effects.special_accessory_ids(tid):
                        self.assertEqual(accessory['prime_values'], [0.0] * 8)
                        self.assertEqual(accessory['common_attrs'], [])

    def test_master_sources_keep_only_existing_master_equipment_addition(self):
        from additional_attributes import normalize
        state = partner_state.initial()
        state['owned']['11'] = partner_state.new_partner()
        state['equipment'] = [dict(ITEM)]
        sources = growth.attribute_sources(state)
        self.assertEqual(len(sources), 2)
        master = int(catalog.equipment()[20101]['nMasterEquipAddId'])
        self.assertEqual(sources[-1], normalize(master, source_kind='partner_equipment_1'))
        with patch('native_partner_growth.worn_effect_attributes', side_effect=AssertionError('owner effect leak')):
            self.assertEqual(growth.attribute_sources(state), sources)

    def test_damage_api_consumes_total_stat_without_adding_buff_twice(self):
        stats = {'dmg_enhance_lvl': 1120.0}
        original = dict(stats)
        self.assertAlmostEqual(effects.apply_damage_enhance(100.5, stats, 110),
                               100.5 * (1 + 1120 / 4600))
        self.assertEqual(stats, original)
        self.assertEqual(effects.apply_damage_enhance(100.5, {}, 110), 100.5)
        self.assertEqual(effects.apply_damage_enhance(0, stats, 110), 0)
        self.assertEqual(effects.apply_damage_enhance(100.5, {'dmg_enhance_lvl': 0}, 110), 100.5)

    def test_damage_api_preserves_fraction_and_uses_target_level(self):
        base = 15.25
        stats = {'dmg_enhance_lvl': 680.0}
        self.assertAlmostEqual(effects.apply_damage_enhance(base, stats, 1), base * (1 + 680 / 240))
        self.assertGreater(effects.apply_damage_enhance(base, stats, 1),
                           effects.apply_damage_enhance(base, stats, 110))
        self.assertNotEqual(effects.apply_damage_enhance(base, stats, 110),
                            int(effects.apply_damage_enhance(base, stats, 110)))

    def test_temporary_save_wear_replay_cold_reload_and_unwear(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'partner-official-effects.json'
            store, service = self.load(path)
            draft = copy.deepcopy(store.state)
            draft.partners['owned']['11'] = partner_state.new_partner()
            draft.partners['equipment'] = [dict(ITEM, partner_id=0)]
            store._commit(draft)
            baseline = damage_level(service._record(11, partner_state.new_partner()))
            wear = self.wear(service, 1, 100)
            self.assertEqual(wear, 0)
            saved = path.read_bytes()
            for _ in range(2):
                self.assertEqual(damage_level(service._record(11, partner_state.new_partner())), baseline + 680)
                self.assertEqual(self.wear(service, 1, 100), 0)
            self.assertEqual(path.read_bytes(), saved)
            cold, service = self.load(path)
            self.assertEqual(cold.state.partners, store.state.partners)
            self.assertEqual(damage_level(service._record(11, partner_state.new_partner())), baseline + 680)
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(self.wear(service, 0, 101), 0)
            self.assertEqual(damage_level(service._record(11, partner_state.new_partner())), baseline)
            cold, service = self.load(path)
            self.assertEqual(effects.worn_effect_attributes(11, cold.state.partners['equipment']), {})

    def test_failed_wear_does_not_enable_effect_or_change_save(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'partner-official-effects.json'
            store, service = self.load(path)
            draft = copy.deepcopy(store.state)
            draft.partners['owned']['11'] = partner_state.new_partner()
            draft.partners['equipment'] = [dict(ITEM, partner_id=0)]
            store._commit(draft)
            saved = path.read_bytes()
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
                self.assertEqual(self.wear(service, 1, 102), -120008)
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(effects.worn_effect_attributes(11, store.state.partners['equipment']), {})

    def load(self, path):
        store = PurchaseStore(path, ACTOR, {}, wall_clock=lambda: 1795130000, mono_clock=lambda: 100)
        mall = SimpleNamespace(store=store, nonce='partner-effects', _restore=lambda: None, snapshot_packets=lambda: [])
        service = NativePartners(mall, dict(actor_id=ACTOR, level=120), lambda *args, **kwargs: None)
        return store, service

    def wear(self, service, equipment_id, sequence):
        body = struct.pack('>3i', 11, 3, equipment_id)
        raw = struct.pack('>IIQQI', 28 + len(body), protocol.WEAR_REQ, sequence, ACTOR, protocol.WEAR_REQ) + body
        packets = service.handle_request(protocol.WEAR_REQ, raw)
        packet = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == protocol.WEAR_RSP)
        return struct.unpack_from('>i', packet, 12)[0]


class PartnerOfficialAttackDamageTests(unittest.TestCase):
    def setUp(self):
        from native_partner_summons import PartnerSummons
        self.attack = PartnerSummons.attack_damage
        self.entity = dict(revision=(110, 0, 10000, 0))
        self.stats = dict(waigong_atk_min=800.0, waigong_atk_max=1200.0,
                          neigong_atk_min=400.0, neigong_atk_max=600.0, dmg_enhance_lvl=680.0)
        self.mob = dict(hp=(1000000, 1000000), original_definition=dict(
            attributes=dict(nLevel='20', nWAIGONG_DEF='200', nNEIGONG_DEF='400')))

    def test_attack_damage_uses_total_stat_and_calls_api_once(self):
        before = copy.deepcopy((self.entity, self.mob, self.stats))
        raw = 0.15 * (1000 / (1 + 200 / 4600) + 500 / (1 + 400 / 4600))
        with patch('partner_equipment_effects.apply_damage_enhance', wraps=effects.apply_damage_enhance) as applied:
            damage = self.attack(self.entity, self.mob, self.stats)
        self.assertEqual(damage, int(raw * (1 + 680 / 1000)))
        applied.assert_called_once_with(raw, self.stats, 20)
        self.assertEqual((self.entity, self.mob, self.stats), before)

    def test_target_level_is_independent_of_partner_level(self):
        values = []
        for level in (1, 20, 130):
            self.mob['original_definition']['attributes']['nLevel'] = str(level)
            values.append(self.attack(self.entity, self.mob, self.stats))
        self.assertGreater(values[0], values[1])
        self.assertGreater(values[1], values[2])

    def test_multiplier_runs_before_final_integer_rounding(self):
        self.mob['original_definition']['attributes'] = dict(nLevel='1')
        self.stats.update(waigong_atk_min=5.0, waigong_atk_max=5.0,
                          neigong_atk_min=2.0, neigong_atk_max=2.0)
        self.assertEqual(self.attack(self.entity, self.mob, self.stats), 4)
        self.stats['dmg_enhance_lvl'] = 0
        self.assertEqual(self.attack(self.entity, self.mob, self.stats), 1)

    def test_buff_cannot_cross_hp_floor_or_remaining_hp(self):
        for hp, floor, expected in ((150, 140, 10), (150, 150, 0),
                                    (150, 180, 0), (3, 0, 3), (0, 0, 0)):
            with self.subTest(hp=hp, floor=floor):
                self.mob.update(hp=(hp, 1000000), hp_floor=floor)
                self.assertEqual(self.attack(self.entity, self.mob, self.stats), expected)

    def test_multiplier_matches_executed_existing_dungeon_calculator(self):
        from dataclasses import replace
        from native_dungeon_damage import Combatant, CombatStats, POLICY, quote_player_attack
        caster = Combatant(0x1000000000001, 'player', 10000, 10000, level=110,
                           stats=CombatStats(external_attack=(1000, 1000), internal_attack=(500, 500)))
        for level in (1, 20, 130):
            target = Combatant(0x2000000000049, 'npc', 1000000, 1000000, level=level, position=(100, 0, 0, 0))
            plain = quote_player_attack(17105001, caster, target, policy=POLICY, rng=lambda: .5)
            buffed = quote_player_attack(17105001,
                replace(caster, stats=replace(caster.stats, damage_enhance_level=680)),
                target, policy=POLICY, rng=lambda: .5)
            hit, = plain['hits']
            self.assertEqual(buffed['damage'], int(effects.apply_damage_enhance(hit['raw_damage'], self.stats, level)))
            self.assertFalse(buffed['original_server_formula'])


class PartnerOfficialWorldDamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import test_partner_world_assist as fixture
        cls.fixture = fixture
        fixture.PartnerWorldAssistTests.setUpClass()

    def setUp(self):
        self.host = self.fixture.PartnerWorldAssistTests()
        self.addCleanup(self.host.doCleanups)
        self.host.setUp()
        self.f, self.rt, self.store = self.host.f, self.host.rt, self.host.store
        self.f.mall.snapshot_packets = lambda: []
        self.summons = self.host.summons
        draft = copy.deepcopy(self.store.state)
        draft.partners['owned']['1']['level'] = 110
        draft.partners['equipment'] = [dict(ITEM, partner_id=1),
            dict(ITEM, id=2, template_id=20084, partner_id=0)]
        self.store._commit(draft)
        self.entity = self.host.spawn_partner()
        self.targets = sorted(self.rt.visible)

    def prepare_target(self, target, *, level=30, hp=1000000, floor=0):
        mob = self.rt.state['mobs'][target]
        mob['original_definition'] = copy.deepcopy(mob['original_definition'])
        mob['original_definition']['attributes'].update(nLevel=str(level), nMAX_HP=str(hp))
        mob.update(hp=(hp, hp), hp_floor=floor)
        self.rt.entries[mob['point_id']]['hp'] = mob['hp']
        return mob

    def expected(self, mob, stats):
        attrs = mob['original_definition']['attributes']
        scale = 200 + 40 * self.entity['revision'][0]
        raw = 0.15 * ((stats['waigong_atk_min'] + stats['waigong_atk_max']) / 2
                     / (1 + max(0, float(attrs.get('nWAIGONG_DEF', 0))) / scale)
                     + (stats['neigong_atk_min'] + stats['neigong_atk_max']) / 2
                     / (1 + max(0, float(attrs.get('nNEIGONG_DEF', 0))) / scale))
        return min(max(0, mob['hp'][0] - mob['hp_floor']),
                   int(effects.apply_damage_enhance(raw, stats, int(attrs['nLevel']))))

    def active_hit(self, target, *, level=30, hp=1000000, floor=0):
        mob = self.prepare_target(target, level=level, hp=hp, floor=floor)
        stats = self.summons.combat_stats(self.entity, mob)
        self.assertIsNotNone(stats)
        expected = self.expected(mob, stats)
        now = self.f.clock.now
        self.rt.partner_engagement = (self.entity, target, mob['generation'], now, now + 16)
        with patch('partner_equipment_effects.apply_damage_enhance', wraps=effects.apply_damage_enhance) as applied:
            packets = self.rt._poll_partner_engagement(self.rt._sample(), now)
        actual = hp - self.rt.state['mobs'][target]['hp'][0]
        self.assertEqual(actual, expected)
        self.assertEqual(self.rt.entries[mob['point_id']]['hp'], self.rt.state['mobs'][target]['hp'])
        event = [data for name, data in self.f.events if name == 'partner_active_hit'][-1]
        self.assertEqual((event['target'], event['damage'], event['hp']),
                         (target, actual, self.rt.state['mobs'][target]['hp']))
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0xda3
            and struct.unpack_from('>ii', p, 28) == self.rt.state['mobs'][target]['hp'] for p in packets))
        applied.assert_called_once()
        self.assertEqual(applied.call_args.args[2], level)
        self.assertGreaterEqual(self.rt.state['mobs'][target]['hp'][0], floor)
        print('WORLD_AUTO', json.dumps(dict(level=level, stat=stats['dmg_enhance_lvl'], damage=actual, hp=hp, floor=floor)))
        return actual, packets

    def refresh_partner(self):
        for _ in range(3):
            packets = self.summons.poll()
            for packet in packets:
                self.host.deliver(packet)
            if not packets:
                break
        self.entity = self.summons.entity
        self.assertIsNotNone(self.entity)
        self.assertTrue(self.entity['sent'])

    def wear(self, equipment_id, sequence):
        body = struct.pack('>3i', 1, 3, equipment_id)
        actor = self.f.mall.actor
        raw = struct.pack('>IIQQI', 28 + len(body), protocol.WEAR_REQ, sequence, actor, protocol.WEAR_REQ) + body
        packets = self.f.c.partners.handle_request(protocol.WEAR_REQ, raw)
        packet = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == protocol.WEAR_RSP)
        self.assertEqual(struct.unpack_from('>i', packet, 12)[0], 0)
        self.refresh_partner()

    def cold_relogin(self):
        saved = self.store.path.read_bytes()
        cold = PurchaseStore(self.store.path, self.f.mall.actor, self.store.policies,
            wall_clock=self.store.wall_clock, mono_clock=self.store.mono_clock)
        self.store = self.host.store = self.f.store = self.f.mall.store = cold
        self.f.c.session_nonce = 'official-effects-cold-login'
        self.f.c.partners = NativePartners(self.f.mall, self.f.c.role, self.rt.emit)
        self.refresh_partner()
        self.assertEqual(cold.path.read_bytes(), saved)

    def assist_hit(self, target, flow, *, level=30):
        mob = self.prepare_target(target, level=level)
        stats = self.summons.combat_stats(self.entity, mob)
        expected = self.expected(mob, stats)
        previous_count = len(self.host.assists())
        accepted = self.host.open_cast(flow, target)
        with patch('partner_equipment_effects.apply_damage_enhance', wraps=effects.apply_damage_enhance) as applied:
            packets = self.rt.accepted([accepted])
        applied.assert_called_once()
        self.assertEqual(applied.call_args.args[2], level)
        self.assertEqual(len(self.host.assists()), previous_count + 1)
        event = self.host.assists()[-1]
        player = [data for name, data in self.f.events if name == 'world_mob_hit'][-1]
        self.assertEqual(event['damage'], expected)
        self.assertEqual(1000000 - self.rt.state['mobs'][target]['hp'][0], expected + player['damage'])
        self.assertEqual(self.rt.entries[mob['point_id']]['hp'], self.rt.state['mobs'][target]['hp'])
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0xda3
            and struct.unpack_from('>ii', p, 28) == self.rt.state['mobs'][target]['hp'] for p in packets))
        print('WORLD_ASSIST', json.dumps(dict(level=level, stat=stats['dmg_enhance_lvl'], damage=event['damage'])))
        return event['damage'], player['damage']

    def test_world_cast_assist_deducts_exact_680_increment_once(self):
        with patch('native_partner_growth.worn_effect_attributes', return_value={}):
            before, first_player = self.assist_hit(self.targets[0], 200)
        self.f.clock.now += 61
        after, second_player = self.assist_hit(self.targets[1], 201)
        self.assertEqual(first_player, second_player)
        self.assertGreater(after, before)
        print('WORLD_ASSIST_INCREMENT', json.dumps(dict(without=before, worn=after, delta=after-before)))

    def test_world_auto_attack_deducts_exact_680_increment_once(self):
        with patch('native_partner_growth.worn_effect_attributes', return_value={}):
            before, _ = self.active_hit(self.targets[0])
        self.f.clock.now += 61
        after, packets = self.active_hit(self.targets[1])
        self.assertGreater(after, before)
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), 0x15f)
        self.assertEqual(int.from_bytes(packets[0][16:24], 'big'), self.entity['actor'])
        print('WORLD_AUTO_INCREMENT', json.dumps(dict(without=before, worn=after, delta=after-before)))

    def test_world_auto_uses_target_level_and_keeps_hp_floor(self):
        first, _ = self.active_hit(self.targets[0], level=1)
        self.f.clock.now += 61
        second, _ = self.active_hit(self.targets[1], level=130)
        self.assertGreater(first, second)
        self.f.clock.now += 61
        capped, _ = self.active_hit(self.targets[0], hp=150, floor=100)
        self.assertEqual(capped, 50)

    def test_world_cast_assist_keeps_hp_floor_after_player_hit(self):
        target = self.targets[0]
        mob = self.prepare_target(target, hp=1000000, floor=995000)
        packets = self.rt.accepted([self.host.open_cast(210, target)])
        player = [data for name, data in self.f.events if name == 'world_mob_hit'][-1]
        assist = self.host.assists()[-1]
        self.assertEqual(self.rt.state['mobs'][target]['hp'], (995000, 1000000))
        self.assertEqual(assist['damage'], 5000 - player['damage'])
        self.assertEqual(self.rt.entries[mob['point_id']]['hp'], (995000, 1000000))
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x533 for p in packets))

    def test_world_damage_unwear_swap_rewear_and_cold_relogin(self):
        target = self.targets[0]
        worn, _ = self.active_hit(target)
        self.f.clock.now += 61
        self.wear(0, 220)
        unwear, _ = self.active_hit(target)
        self.assertEqual(effects.worn_effect_attributes(1, self.store.state.partners['equipment']), {})
        self.f.clock.now += 61
        self.wear(2, 221)
        replacement, _ = self.active_hit(target)
        self.assertEqual(effects.worn_effect_attributes(1, self.store.state.partners['equipment']), {})
        self.f.clock.now += 61
        self.wear(1, 222)
        rewear, _ = self.active_hit(target)
        self.assertEqual(rewear, worn)
        self.cold_relogin()
        self.f.clock.now += 61
        relogin, _ = self.active_hit(target)
        self.assertEqual(relogin, worn)
        print('WORLD_EQUIPMENT_LIFECYCLE', json.dumps(dict(worn=worn, unwear=unwear, replacement=replacement,
                                                         rewear=rewear, relogin=relogin)))

    def test_world_assist_unwear_swap_rewear_cold_relogin_and_target_level(self):
        target = self.targets[0]
        worn, _ = self.assist_hit(target, 230)
        self.f.clock.now += 61
        self.wear(0, 240)
        unwear, _ = self.assist_hit(target, 231)
        self.f.clock.now += 61
        self.wear(2, 241)
        replacement, _ = self.assist_hit(target, 232)
        self.f.clock.now += 61
        self.wear(1, 242)
        rewear, _ = self.assist_hit(target, 233)
        self.cold_relogin()
        self.f.clock.now += 61
        relogin, _ = self.assist_hit(target, 234)
        self.assertEqual((rewear, relogin), (worn, worn))
        self.assertLess(unwear, worn)
        self.assertLess(replacement, worn)
        self.f.clock.now += 61
        low, _ = self.assist_hit(target, 235, level=1)
        self.f.clock.now += 61
        high, _ = self.assist_hit(target, 236, level=130)
        self.assertGreater(low, high)
        print('WORLD_ASSIST_LIFECYCLE', json.dumps(dict(worn=worn, unwear=unwear, replacement=replacement,
                                                      rewear=rewear, relogin=relogin)))


if __name__ == '__main__':
    unittest.main()
