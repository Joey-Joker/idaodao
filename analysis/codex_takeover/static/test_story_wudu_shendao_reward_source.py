"""五毒/神刀原父奖励的有界源证据与共享差异；无角色、Store或战斗。"""
import difflib
import hashlib
import json
import unittest
import xml.etree.ElementTree as ET

from static.audit_story_wudu_shendao_rewards import (
    CHAPTERS, DRAFT, REWARDS, build_audit, draft_text,
)


class WuduShendaoRewardSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = build_audit()
        cls.catalog_text = REWARDS.read_text('utf8')
        cls.catalog = json.loads(cls.catalog_text)
        cls.nodes = {}
        cls.raw = {}
        with open(cls.audit['source']['table'], 'rb') as stream:
            for qid, row in cls.audit['parents'].items():
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset']-row['offset'])
                cls.raw[qid] = raw
                cls.nodes[qid] = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))

    def expected(self, qid):
        node = self.nodes[qid]
        goods = []
        for item in node.findall('./regularItemReward/regularItemReward'):
            fields = item.attrib
            if fields['enumItemType'] == 'QUEST_REWARD_ITEM_NONE':
                continue
            goods.append(dict(career={'ANY_MARTIALART': None, 'WUDU': 5, 'SHENDAO': 8}[fields['nCareer']],
                kind=fields['enumItemType'].removeprefix('QUEST_REWARD_ITEM_').lower(),
                id=int(fields['dwItemReward']), count=int(fields['nItemRewardCount']),
                bound=fields['bBinding']=='true'))
        return dict(silver=int(node.attrib['nMoneyReward']), experience=int(node.attrib['nExpReward']),
                    exp_max_level=int(node.attrib['nExpMaxLevel']), goods=goods)

    def test_exact_six_chapters_cover_all_fifty_original_parents(self):
        self.assertEqual(set(self.audit['source']['groups']),
                         {str(chapter) for chapters in CHAPTERS.values() for chapter in chapters})
        self.assertEqual(set(self.nodes),
            {str(qid) for qid in (*range(36001,36018),*range(36019,36026),*range(39601,39626),39627)})
        self.assertEqual(self.audit['source']['read_regions'], 6)
        self.assertEqual(self.audit['source']['read_bytes'], 674817)
        self.assertEqual((self.audit['careers']['5']['parent_count'],
                          self.audit['careers']['8']['parent_count']), (24,26))
        for qid, row in self.audit['parents'].items():
            with self.subTest(quest=qid):
                self.assertEqual(int(self.nodes[qid].attrib['dwQuestID']), int(qid))
                self.assertEqual(hashlib.sha256(self.raw[qid]).hexdigest(), row['sha256'])
                group = self.audit['source']['groups'][str(row['chapter'])]
                self.assertLessEqual(group['offset'], row['offset'])
                self.assertLessEqual(row['end_offset'], group['end_offset'])

    def test_current_silver_experience_and_caps_match_original(self):
        for qid in self.nodes:
            with self.subTest(quest=qid):
                expected = self.expected(qid)
                self.assertEqual({key:self.catalog[qid][key] for key in ('silver','experience','exp_max_level')},
                                 {key:expected[key] for key in ('silver','experience','exp_max_level')})
        self.assertEqual((self.audit['careers']['5']['silver'],self.audit['careers']['5']['experience']),
                         (1400,2020))
        self.assertEqual((self.audit['careers']['8']['silver'],self.audit['careers']['8']['experience']),
                         (20500,2050))

    def test_current_regular_goods_match_original(self):
        for qid in self.nodes:
            with self.subTest(quest=qid):
                self.assertEqual(self.catalog[qid]['goods'],self.expected(qid)['goods'])

    def test_regular_slots_keep_career_binding_and_zero_count_skills(self):
        slots = active = zero_skills = 0
        for qid, row in self.audit['parents'].items():
            original = self.nodes[qid].findall('./regularItemReward/regularItemReward')
            self.assertEqual(len(original),24,qid)
            slots += len(original)
            expected = self.expected(qid)
            self.assertEqual(row['source_reward'],expected,qid)
            self.assertEqual(row['regularItemReward']['empty_slots'],24-len(expected['goods']),qid)
            self.assertEqual(len(row['regularItemReward']['active']),len(expected['goods']),qid)
            for item in row['regularItemReward']['active']:
                relative = item['offset']-row['offset']
                raw = self.raw[qid][relative:item['end_offset']-row['offset']]
                self.assertEqual(hashlib.sha256(raw).hexdigest(),item['sha256'])
                self.assertEqual(ET.fromstring(raw).attrib,original[item['slot']].attrib)
            active += len(expected['goods'])
            for good in expected['goods']:
                self.assertTrue(good['bound'])
                if good['kind']=='skill':
                    self.assertEqual(good['count'],0)
                    zero_skills += 1
        self.assertEqual((slots,active,zero_skills),(1200,38,10))

    def test_child_segments_have_no_invented_reward_rows(self):
        children = {}
        for qid,node in self.nodes.items():
            for child in node.findall('./vecQiaoduan/vecQiaoduan'):
                identity = child.attrib['nID']
                children[identity] = int(qid)
                self.assertFalse([key for key in child.attrib
                    if any(word in key.lower() for word in ('reward','exp','money'))],identity)
                self.assertFalse(child.findall('.//regularItemReward'),identity)
                self.assertNotIn(identity,self.catalog)
        self.assertEqual(len(children),54)
        self.assertEqual(children,{qid:row['parent'] for qid,row in self.audit['children'].items()})

    def test_minimal_draft_matches_all_source_rewards_and_preserves_other_rows(self):
        proposed_text = draft_text(self.audit,self.catalog_text)
        proposed = json.loads(proposed_text)
        changed = {qid for qid in self.catalog if self.catalog[qid] != proposed[qid]}
        self.assertEqual(changed,{str(row['quest']) for row in self.audit['findings']})
        self.assertLessEqual(changed,{'39604','39605','39614'})
        self.assertEqual(set(proposed),set(self.catalog))
        for qid in self.nodes:
            self.assertEqual(proposed[qid],self.expected(qid),qid)
        for qid in self.catalog.keys()-changed:
            self.assertEqual(proposed[qid],self.catalog[qid],qid)
        if changed:
            expected_patch = ''.join(difflib.unified_diff(self.catalog_text.splitlines(True),
                proposed_text.splitlines(True),fromfile='a/static/story_quest_rewards.json',
                tofile='b/static/story_quest_rewards.json'))
            self.assertEqual(DRAFT.read_text('utf8'),expected_patch)
        self.assertEqual(proposed['39604']['goods'][0]['career'],8)
        self.assertEqual(proposed['39605']['goods'][0]['career'],8)
        self.assertEqual(proposed['39614']['goods'],[
            dict(career=8,kind='equip',id=6802003,count=1,bound=True)])


if __name__ == '__main__':
    unittest.main()

