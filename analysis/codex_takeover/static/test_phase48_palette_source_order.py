"""原道具脚本和绘板颜色顺序不同仍应指向同一块绘板。"""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gift_catalog import load_catalog
import native_hair_palette as palette


class PaletteSourceOrderTests(unittest.TestCase):
    def test_reversed_source_pair_preserves_original_script_and_canonical_board(self):
        original = json.loads(palette.ITEM_TABLE.read_bytes())['items']
        self.assertEqual(original['3000778']['other_effect'], 'LuaFashionAddPalette(2942,2943)')
        self.assertEqual(palette.item_palettes()[3000778], (1195, (2943, 2942, 5)))
        catalog = {'items': {}, 'unsupported': {}}
        palette.apply_gift_rules(catalog)
        rule = catalog['items']['3000778']
        self.assertEqual(rule['hair_palette'], 1195)
        self.assertEqual(rule['script'], original['3000778']['other_effect'])
        self.assertEqual(rule['mode'], 'native_hair_palette')

    def test_entire_gift_catalog_loads_with_every_verified_palette(self):
        catalog = load_catalog()
        self.assertFalse(set(catalog['items']) & set(catalog['unsupported']))
        originals = json.loads(palette.ITEM_TABLE.read_bytes())['items']
        for item, (board, _) in palette.item_palettes().items():
            with self.subTest(item=item):
                rule = catalog['items'][str(item)]
                self.assertEqual(rule['mode'], 'native_hair_palette')
                self.assertEqual(rule['hair_palette'], board)
                self.assertEqual(rule['script'], originals[str(item)]['other_effect'])

    def test_wrong_color_pairs_and_extra_statements_still_reject(self):
        row = json.loads(palette.ITEM_TABLE.read_bytes())['items']['3000778']
        for script in ('LuaFashionAddPalette(2942,2944)', 'LuaFashionAddPalette(2943,2943)',
                       'LuaFashionAddPalette(2942,2943);AddGoods(1,1)'):
            with self.subTest(script=script), TemporaryDirectory() as temporary:
                source = Path(temporary) / 'items.json'
                source.write_text(json.dumps({'items': {'3000778': dict(row, other_effect=script)}}), encoding='utf8')
                with patch.object(palette, 'ITEM_TABLE', source), patch.object(
                        palette, 'item_palettes', return_value={3000778: (1195, (2943, 2942, 5))}):
                    with self.assertRaisesRegex(ValueError, 'Unexpected original hair palette item 3000778'):
                        palette.apply_gift_rules({'items': {}, 'unsupported': {}})

    def test_original_item_restrictions_remain_required_for_either_color_order(self):
        original = json.loads(palette.ITEM_TABLE.read_bytes())['items']['3000778']
        changes = dict(condition='', other_batch_effect='AddGoods(1,1)', extra_type=1,
                       sex=[1], careers=[5], batch_max=2, use_num=2)
        for field, value in changes.items():
            with self.subTest(field=field), TemporaryDirectory() as temporary:
                row = deepcopy(original)
                row[field] = value
                source = Path(temporary) / 'items.json'
                source.write_text(json.dumps({'items': {'3000778': row}}), encoding='utf8')
                with patch.object(palette, 'ITEM_TABLE', source), patch.object(
                        palette, 'item_palettes', return_value={3000778: (1195, (2943, 2942, 5))}):
                    with self.assertRaisesRegex(ValueError, 'Unexpected original hair palette item 3000778'):
                        palette.apply_gift_rules({'items': {}, 'unsupported': {}})


if __name__ == '__main__':
    unittest.main()
