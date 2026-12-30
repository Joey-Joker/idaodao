"""全部38条原洞见特技：匹配、非匹配心法及空额外字段的实际属性入口。"""
import sys,unittest
from pathlib import Path
from dataclasses import asdict
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_items import NormalItem
import native_canpian as adapter
import xinfa_catalog


class AllTejiAttributesTests(unittest.TestCase):
    def fixture(self,row,*,slot=0,matching=True):
        c=adapter._catalog();sid=int(row['nEffectXinfaID']);definition=xinfa_catalog.definition(sid)
        tid=next(int(v['v'])for v in row['arrays']['nItemIDArray']if c['groups'][int(v['v'])]==int(definition['m_nCanpianGroupID1']))
        if not matching:
            sid=next(int(r['m_nID'])for r in xinfa_catalog.rows('XinFaTable')if int(r['m_nID'])!=sid and int(r.get('m_nCanpianGroupID1','0'))==c['groups'][tid])
        prime=next(r for r in c['prime'].values()if int(r['nItemID'])==tid and r['nLevel']=='15')
        value=dict(exp=0,prime_attr_id=int(prime['nAttrID']),sub_attr_ids=[],teji_attr_ids=[int(row['nAttrID'])])
        item=asdict(NormalItem(tid,700,1,0,container=9,flags=1,subtype=13,xinfa_fragment=value))
        positions=[-1]*10;positions[slot*2]=0
        progress=dict(page=0,page_names=['心法一'],pages={'0':{str(slot):0}},bag={'0':dict(id=sid,level=1,cycle=9)},
            canpian=dict(pages=[positions],teji_unlock_fail_times=0))
        return progress,[item]

    def test_all38_matching_hearts_and_original_missing_extra_fields(self):
        rows=adapter._catalog()['tables']['XinfaCanpianTejiAttrTable']['rows']
        self.assertEqual(len(rows),38);self.assertEqual(sum('nEffectEquipAdditAttrID'in r for r in rows),18)
        for row in rows:
            for slot in (0,1):
                with self.subTest(teji=row['nAttrID'],slot=slot):
                    progress,items=self.fixture(row,slot=slot)
                    result=adapter.attribute_sources(progress,items,{})
                    base=[r for r in result['sources']if r['source']=='canpian_teji']
                    self.assertEqual([(r['attr_id'],r['weight'])for r in base],[(int(row['nEquipAdditAttrID']),'1')])
                    extra=int(row.get('nEffectEquipAdditAttrID','0'))
                    self.assertEqual([r['attr_id']for r in result['pending_effects']],[extra]if extra else[])
                    if extra:self.assertNotIn(extra,[r['attr_id']for r in result['sources']])

    def test_all38_nonmatching_hearts_retain_base_and_never_apply_specific_extra(self):
        for row in adapter._catalog()['tables']['XinfaCanpianTejiAttrTable']['rows']:
            with self.subTest(teji=row['nAttrID']):
                progress,items=self.fixture(row,matching=False)
                result=adapter.attribute_sources(progress,items,{})
                self.assertEqual(result['pending_effects'],[])
                self.assertEqual([r['attr_id']for r in result['sources']if r['source']=='canpian_teji'],[int(row['nEquipAdditAttrID'])])


if __name__=='__main__':unittest.main()
