"""Regression for native E_RES_ATTR versus3FD/515 index domain separation."""
import hashlib,json,re,sys,unittest,xml.etree.ElementTree as ET
from pathlib import Path

HERE=Path(__file__).resolve().parent/'shenbing'

class FightPropertyDomainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.map=json.loads((HERE/'fight_property_map.json').read_text(encoding='utf-8'))
        cls.native=json.loads((HERE/'original_fight_enum.json').read_text())['enums']
        source=cls.map['sources']['wire_definitions'];raw=(HERE/source['file']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise AssertionError('definition source hash mismatch')
        xml=ET.fromstring(re.sub(r'\s+\[[^\]]+\]="[^"]*"','',raw.decode('utf-8-sig')))
        cls.defs={e.attrib['m_eAttrName']:dict(e.attrib)for e in xml.iter('m_vecUnitAttrDef')if 'Id'in e.attrib}

    def test_all_169_domains_join_exact_names_and_keep_both_permutations(self):
        domains=self.map['attribute_domains'];self.assertEqual(set(domains),set(self.defs))
        self.assertEqual({v['wire_index']for v in domains.values()},set(range(169)))
        self.assertEqual({v['native_enum_index']for v in domains.values()},set(range(169)))
        for name,row in domains.items():
            self.assertEqual(row['definition_row_id'],int(self.defs[name]['Id']))
            self.assertEqual(row['wire_index'],int(self.defs[name]['Id'])-1)
            self.assertEqual(row['native_enum_index'],self.native[name]['index'])
            self.assertEqual(row['index'],row['native_enum_index'])
            self.assertEqual(row['precision'],self.defs[name]['m_fPrecision'])

    def test_all_40_effect_properties_use_original_id_and_precision(self):
        effects=json.loads((HERE/'catalog_effects.json').read_text(encoding='utf-8'))
        props={op['property']for row in effects['skills'].values()for op in row['ops']if op.get('family')=='fight'}
        self.assertEqual(len(props),40);self.assertEqual(set(self.map['properties']),props)
        for prop,row in self.map['properties'].items():
            self.assertEqual(row,self.map['attribute_domains'][row['enum_name']])
            self.assertEqual(row['wire_index'],int(self.defs[row['enum_name']]['Id'])-1)
            self.assertEqual(row['precision'],self.defs[row['enum_name']]['m_fPrecision'])

    def test_native_rating_anchor_is_wire91_not_native93(self):
        row=self.map['attribute_domains']['E_RES_ATTR_ZHANLI']
        self.assertEqual((row['definition_row_id'],row['wire_index'],row['native_enum_index'],row['precision']),(92,91,93,'1'))

    def test_hit_crit_and_nonmonotonic_extra_def_prevent_offset_shortcuts(self):
        expected={'HitRate':(37,39,'0.0001'),'CritRate':(39,41,'0.0001'),
                  'CritMultiple':(41,43,'0.0001'),'ExtraDef':(159,111,'1'),
                  'WaigongAtkWeakVal':(125,100,'1'),'MaxHP':(0,0,'1')}
        for prop,values in expected.items():
            row=self.map['properties'][prop]
            self.assertEqual((row['wire_index'],row['native_enum_index'],row['precision']),values)
        # No single +/-offset can repair this domain permutation.
        self.assertNotEqual(self.map['properties']['ExtraDef']['wire_index']-self.map['properties']['ExtraDef']['native_enum_index'],
                            self.map['properties']['CritRate']['wire_index']-self.map['properties']['CritRate']['native_enum_index'])

if __name__=='__main__':unittest.main()
