"""7007/好运原资源与当前纯函数边界；不代表原服随机生成规则已恢复。"""
import copy
import json
import os
import random
from pathlib import Path
import re
import struct
import sys
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]
import identity_craft_catalog as craft_catalog
import identity_craft_affixes as craft_affixes
import identity_craft_protocol as wire
import identity_crafting as crafting
import identity_hunting_pet_catalog as pets
from pet_passive import max_effect


def native_decode(start, body):
    from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
    cpu = CPU(body)
    cpu.run(start)
    if cpu.get('eax') != 0 or cpu.read(STREAM + 8, 8) != len(body):
        raise AssertionError('保留的原解码指令未完整接受该载荷')
    return cpu, OUTPUT


class Craft7007Luck500EvidenceTests(unittest.TestCase):
    def test_two_tiger_products_match_both_original_captures(self):
        data = json.loads((ROOT / 'static/mall/catalog.json').read_bytes())
        current = {row['id']: row for row in data['products']}
        for source in data['source']:
            rows = {}
            with Path(source).open(encoding='utf-8-sig') as stream:
                for line in stream:
                    payload = json.loads(line)['payload']
                    if payload.get('kind') == 'mall_commodity_batch':
                        rows.update((r['id'], r) for r in payload['rows'] if r['id'] in (99, 213))
            self.assertEqual(set(rows), {99, 213})
            for pid, currency, bound in ((99, 0, 0), (213, 1, 1)):
                with self.subTest(source=source, product=pid):
                    original, product = rows[pid], current[pid]
                    self.assertEqual(original['item_ids'], [30101241])
                    self.assertEqual(original['item_counts'], [1])
                    self.assertEqual(original['price'], 18800)
                    self.assertEqual(original['raw_words'][25], currency)
                    self.assertEqual(original['raw_words'][30], bound)
                    self.assertEqual(product['items'], [{'template_id': 30101241, 'count': 1}])
                    self.assertEqual((product['price'], product['currency_id'], product['bound']),
                                     (18800, currency, bound))
                    if 'item_tips' in original:
                        self.assertIn('好运：增加制造时出现多属性的概率', original['item_tips'])
                        self.assertNotIn('500', original['item_tips'])

    def test_recipe_7007_matches_original_xml_and_base_equipment(self):
        catalog = craft_catalog.catalog()
        recipe = catalog.recipe(7007)
        source = ROOT / 'static/identity' / recipe['source']
        blob = re.sub(rb'\s+\[[^\]]+\]="[^"]*"', b'', source.read_bytes())
        original = next(dict(n.attrib) for n in ET.fromstring(blob).iter()
                        if n.get('nRecipeID') == '7007')
        self.assertEqual(recipe['raw'], original)
        self.assertEqual((recipe['skill_type'], recipe['required_skill_level']), (7, 3))
        self.assertEqual(original['bAffix'], 'TRUE')
        self.assertEqual([original[k] for k in ('nLuckLevel', 'nLuckAdd', 'nLuckCost')], ['0'] * 3)
        self.assertEqual(catalog.material_requirements(7007), [{'template_id': 530231, 'amount': 1}])
        self.assertEqual(catalog.products(7007), [{'template_id': 6106003, 'amount': 1, 'weight': 1}])
        item = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']['6106003']
        self.assertEqual((item['name'], item['kind'], item['level_min'], item['durability']),
                         ('剑啸寒川带', 'equipment', 65, 2000))

    def test_quote_generates_weighted_affixes_and_preserves_cost_binding(self):
        state = crafting.initial_state()
        state['skills']['7'].update(level=3, recipes=[7007])
        for bound in (0, 1):
            with self.subTest(bound=bound):
                command = dict(action='manufacture', mid=0x45CF, recipe_id=7007,
                               materials=[dict(bag_type=1, bag_slot=0, item_num=1)],
                               catalyst_type=0, use_bound=bound)
                inventory = [dict(container=2, slot=0, template_id=530231, amount=1,
                                  uid=101, flags=bound)]
                before = copy.deepcopy((state, command, inventory))
                tickets = craft_affixes.random_tickets(7, 3, 6106003, random.Random(11))
                tickets.update(first_probability=0, second_probability=0)
                quote = crafting.quote_craft(state, command, inventory, ticket=0,
                    currencies={0: 100000}, affix_tickets=tickets, luck_bonus_percentage_points=10)
                self.assertEqual(quote['grants'][0]['template_id'], 6106003)
                self.assertEqual(quote['grants'][0]['bound_required'], bool(bound))
                self.assertEqual(len(quote['grants'][0]['affixes']), 2)
                self.assertEqual(quote['affix_generation']['effective_second_probability'], 101)
                self.assertEqual(quote['money_costs'], [dict(money_type=0, amount=100000)])
                self.assertEqual(quote['weight_total'], 1)
                self.assertEqual(quote['crafting_after']['completed']['7007'], 1)
                self.assertTrue(any('original consumer/filtering formula is not verified' in s
                                    for s in quote['limitations']))
                self.assertEqual((state, command, inventory), before)
                for catalyst in (1, 2):
                    unknown = dict(command, catalyst_type=catalyst)
                    with self.assertRaisesRegex(crafting.CraftRuleError, 'catalyst_luck_rule_not_restored'):
                        crafting.quote_craft(state, unknown, inventory, ticket=0)
                    self.assertEqual((state, command, inventory), before)

    def test_original_good_luck_levels_are_maximum_projection_without_unit_inference(self):
        original = [pets.skills()[sid] for sid in range(10091, 10096)]
        self.assertEqual([int(row['iEffectParam1']) for row in original], [500, 1000, 2000, 3000, 4000])
        self.assertTrue(all(row['eSkillType'] == 'PST_DOUBLE_AFFIX_PRODUCE' and
                            row['eEffectRule'] == 'PSER_MAX' for row in original))
        def state(*entries):
            return SimpleNamespace(identity={'activities': {'pets': {'owned': {
                str(i): dict(status_mask=mask, common_skills=[dict(skill_id=sid)])
                for i, (mask, sid) in enumerate(entries)}}}})
        kind = 'PST_DOUBLE_AFFIX_PRODUCE'
        self.assertEqual(max_effect(state((0, 10091)), kind), 0)
        self.assertEqual(max_effect(state((1, 10091)), kind), 500)
        self.assertEqual(max_effect(state((1, 10091), (1, 10091)), kind), 500)
        self.assertEqual(max_effect(state((1, 10091), (1, 10095)), kind), 4000)
        path = ROOT / 'static/identity/resource_tables/Anonymous.IdentityAttrTable_1671528709.xml'
        blob = re.sub(rb'\s+\[[^\]]+\]="[^"]*"', b'', path.read_bytes())
        attr = next(n.attrib for n in ET.fromstring(blob).iter() if n.get('iID') == '57')
        self.assertEqual((attr['enAttrType'], attr['iLowerBound'], attr['iUpperBound']),
                         ('ITAE_DOUBLE_AFFIX_PRODUCE', '0', '1000000'))

    def test_actual_7007_request_matches_original_decoder_without_client_luck_input(self):
        actor = 123456789
        body = struct.pack('>7i', 7007, 1, 1, 0, 1, 0, 1)
        packet = struct.pack('>IIQQI', 28 + len(body), 0x45CF, 73, actor, 0x45CF) + body
        command = wire.decode_request(0x45CF, packet, actor)
        self.assertEqual(command, dict(action='manufacture', mid=0x45CF, recipe_id=7007, npc=0,
                                      materials=[dict(bag_type=1, bag_slot=0, item_num=1)],
                                      catalyst_type=0, use_bound=1))
        cpu, output = native_decode(0x397cfa0, body)
        self.assertEqual([cpu.read(output + o, 4) for o in (0, 4, 8, 12, 16, 0x188, 0x18c)],
                         [7007, 1, 1, 0, 1, 0, 1])
        extra = packet + struct.pack('>i', 500)
        extra = struct.pack('>I', len(extra)) + extra[4:]
        with self.assertRaisesRegex(ValueError, 'Craft material bounds/trailing bytes'):
            wire.decode_request(0x45CF, extra, actor)

    def test_luck_snapshot_has_original_level_value_scalars_not_a_roll_algorithm(self):
        packet = wire.luck([dict(level=3, value=12345)])
        self.assertEqual(int.from_bytes(packet[4:8], 'big'), 0x45D2)
        cpu, output = native_decode(0x397d830, packet[12:])
        self.assertEqual([cpu.read(output + o, 4) for o in (0, 4, 8)], [1, 3, 12345])
        text = (ROOT / 'static/identity/craft_codec_native.txt').read_text(encoding='utf-8-sig')
        self.assertRegex(text, r'0397d73f[^\n]*\[iLevel\]')
        self.assertRegex(text, r'0397d75d[^\n]*\[iValue\]')
        self.assertRegex(text, r'0397d9aa[^\n]*\[astLuck_array\]')


if __name__ == '__main__':
    def read_only(event, args):
        if event == 'open':
            mode, flags = args[1], args[2]
            write_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
            if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or flags & write_flags:
                raise AssertionError('本专项禁止文件写入')
        elif event in {'os.remove', 'os.rename', 'os.mkdir', 'os.rmdir', 'os.truncate'}:
            raise AssertionError('本专项禁止文件变更')
    sys.addaudithook(read_only)
    unittest.main()
