"""移花35016/35019原奖励回归；隔离检查点，不宣称fresh链越过10200。

原字节：analysis/server_build/out/tablebin_decomp.bin，区间均左闭右开。
35016技能：[2334110802,2334110970)，35019技能：[2334152750,2334152918)，
35019装备：[2334152927,2334153095)。整行范围及SHA-256见SOURCE_ROWS。
直接检查正式表；补丁行号变化不影响原字节核对。
"""
from pathlib import Path
import copy
import difflib
import hashlib
import json
import re
import struct
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import actor_experience_state
from native_items import EquipmentItem
from native_purchase_store import Offer, PurchaseStore
from skill_protocol import decode_learn_all
from static import test_story_opening as opening
from static.test_career_session_integration import op
import story_opening as story

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
REWARD_FILE = ROOT / 'static/story_quest_rewards.json'
DRAFT_FILE = ROOT / 'tmp/story_yihua_reward_goods_fix.patch'
SOURCE_ROWS = {
    35016: (2334107011, 2334119431,
            '317856b0acaf2120a96750e8fa94eafa368e5610107a18923200a41e2ae8b355'),
    35019: (2334148669, 2334162499,
            '2d48e965d063a250cccdd5c3274359678dcb15b990403f3779c6c5003b468c26'),
}
EXPECTED_GOODS = {
    35016: [dict(career=None, kind='skill', id=1103200, count=0, bound=True)],
    35019: [dict(career=None, kind='skill', id=2101001, count=0, bound=True),
            dict(career=None, kind='equip', id=6009023, count=1, bound=True)],
}


def original_rows():
    rows = {}
    with SOURCE.open('rb') as stream:
        for qid, (start, end, sha) in SOURCE_ROWS.items():
            stream.seek(start)
            raw = stream.read(end - start)
            if hashlib.sha256(raw).hexdigest() != sha:
                raise AssertionError(f'原任务{qid}字节SHA-256改变')
            rows[qid] = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
    return rows


def goods_text(text, goods):
    for qid, items in goods.items():
        match = re.search(rf'^  "{qid}": \{{.*?^  \}}', text, re.M | re.S)
        row = json.loads('{' + match[0] + '}')[str(qid)]
        row['goods'] = items
        replacement = '\n'.join(json.dumps({str(qid): row}, ensure_ascii=False, indent=2).splitlines()[1:-1])
        text = text[:match.start()] + replacement + text[match.end():]
    return text


def draft_rows():
    current = REWARD_FILE.read_text('utf8')
    before = goods_text(current, {qid: [] for qid in SOURCE_ROWS})
    after = goods_text(before, EXPECTED_GOODS)
    expected = ''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
        fromfile='a/static/story_quest_rewards.json', tofile='b/static/story_quest_rewards.json'))
    if DRAFT_FILE.read_text('utf8') != expected:
        raise AssertionError('草稿必须精确对应两行goods差异')
    old, new = json.loads(before), json.loads(after)
    if {qid for qid in old if old[qid] != new[qid]} != {'35016', '35019'}:
        raise AssertionError('草稿改变了两行以外的奖励')
    return {qid: new[str(qid)] for qid in SOURCE_ROWS}


class YihuaRewardGoodsTests(unittest.TestCase):
    def test_original_bytes_and_formal_rewards_preserve_source_values(self):
        rows = original_rows()
        current = json.loads(REWARD_FILE.read_text('utf8'))
        for qid, node in rows.items():
            with self.subTest(quest=qid):
                self.assertEqual(int(node.get('dwQuestID')), qid)
                goods = []
                for item in node.findall('./regularItemReward/regularItemReward'):
                    kind = item.get('enumItemType')
                    if kind == 'QUEST_REWARD_ITEM_NONE':
                        continue
                    self.assertEqual(item.get('nCareer'), 'ANY_MARTIALART')
                    goods.append(dict(career=None, kind={'QUEST_REWARD_ITEM_SKILL': 'skill',
                        'QUEST_REWARD_ITEM_EQUIP': 'equip'}[kind], id=int(item.get('dwItemReward')),
                        count=int(item.get('nItemRewardCount')), bound=item.get('bBinding') == 'true'))
                self.assertEqual(goods, EXPECTED_GOODS[qid])
                self.assertEqual(current[str(qid)]['goods'], goods)
                self.assertEqual((current[str(qid)]['silver'], current[str(qid)]['experience'],
                                  current[str(qid)]['exp_max_level']),
                                 tuple(int(node.get(k)) for k in ('nMoneyReward', 'nExpReward', 'nExpMaxLevel')))

    def test_current_reward_rows_include_source_goods(self):
        for qid, expected in EXPECTED_GOODS.items():
            with self.subTest(quest=qid):
                self.assertEqual(story.REWARDS[qid]['goods'], expected)

    def test_35019_bound_equipment_skill_count_zero_and_duplicate_reload(self):
        flow = opening.OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        self.addCleanup(lambda: flow.session.close())
        flow.start(9)
        self.assertIn(flow.fixture.root.resolve(), flow.store.path.resolve().parents)
        self.assertEqual(flow.session.active[0].skillbar.root.resolve(), flow.fixture.root.resolve())
        self.assertEqual(flow.role['level'], 1)

        # 奖励单元检查点；不补等级/装备，不伪造18355等事件完成。
        state = copy.deepcopy(flow.store.state)
        path = story.story_path(35074)
        state.story_opening.update(quest=35074, bits=0, receipt=[
            f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(35074)] if qid in story.PAID])
        flow.store._commit(state)
        school = story.SCHOOLS[9]
        flow.session.travel.story_transfer(school['transfer'], school['destination'])
        flow.send(0xd47, struct.pack('>III', 10031, 0, 0))
        unopened = flow.store.path.read_bytes()
        flow.submit(35019, -1)
        self.assertEqual(flow.store.path.read_bytes(), unopened)
        for qid, index, npc in ((35074, 0, 42), (35075, 1, 43)):
            flow.submit(qid, -1)
            flow.talk(qid, index, npc)
            flow.submit(qid)
        self.assertEqual(flow.store.state.story_opening['quest'], 35019)
        before = copy.deepcopy(flow.store.state)
        self.assertFalse([i for i in before.items if i.template_id == 6009023])
        skills = flow.session.active[0]
        self.assertIn(2101001, flow.session.profile['skills'])
        self.assertIn(2101001, skills.groups)
        self.assertIn(2101001, skills.spells)
        learn_packet = skills.learn_packet
        self.assertEqual([(e.skill_id, e.group_id, e.level) for e in decode_learn_all(learn_packet)[1]
                          if e.skill_id == 2101001], [(2101001, 2101001, 1)])
        unopened = flow.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('移花奖励隔离写入失败')) as failed:
            rejected = flow.submit(35019, -1)
        failed.assert_called_once()
        self.assertEqual(failed.call_args.args[0], flow.store.path)
        self.assertNotIn(0x187, map(op, rejected))
        self.assertEqual(flow.store.state, before)
        self.assertEqual(flow.store.path.read_bytes(), unopened)
        flow.session.close()
        flow.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        flow.send(0xd47, struct.pack('>III', 10031, 0, 0))
        self.assertEqual(flow.store.state, before)
        skills = flow.session.active[0]
        learn_packet = skills.learn_packet
        expected = copy.deepcopy(before)
        expected.wallets['bound_silver'] = expected.wallets.get('bound_silver', 0) + 40
        actor_experience_state.credit(expected, flow.session.role, 75)
        offer = Offer('story.35019', 6009023, 1, 'points', 0, 1)
        with patch.object(flow.store, '_offer', wraps=flow.store._offer) as offered, \
                patch.object(flow.store, '_deliver', wraps=flow.store._deliver) as delivered:
            packets = flow.submit(35019)
        completed = copy.deepcopy(flow.store.state)
        equipment = [i for i in completed.items if i.template_id == 6009023]
        self.assertEqual(len(equipment), 1, '35019交付后应发6009023装备恰好一件')
        reward = equipment[0]
        self.assertIsInstance(reward, EquipmentItem)
        self.assertEqual(reward.flags, 1)
        self.assertEqual(completed.wallets, expected.wallets)
        self.assertEqual(completed.actor_experience, expected.actor_experience)
        self.assertEqual([i for i in completed.items if i.template_id != 6009023], before.items)
        self.assertEqual(completed.equipped, before.equipped)
        self.assertEqual([c.args[0] for c in offered.call_args_list], [offer])
        delivered.assert_called_once()
        self.assertEqual(delivered.call_args.args[1:], (offer, 1))
        self.assertIn(learn_packet, packets)
        self.assertIn(0x187, map(op, packets))
        self.assertEqual(len(story.reward_tokens(completed.story_opening)),
                         len(story.reward_tokens(before.story_opening)) + 1)
        committed = flow.store.path.read_bytes()
        flow.submit(35019, -1)
        self.assertEqual(flow.store.state, completed)
        self.assertEqual(flow.store.path.read_bytes(), committed)
        self.assertEqual(PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state, completed)

        flow.session.close()
        flow.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        self.assertIn(flow.fixture.root.resolve(), flow.store.path.resolve().parents)
        flow.send(0xd47, struct.pack('>III', 10031, 0, 0))
        cold = copy.deepcopy(flow.store.state)
        self.assertEqual(cold.story_opening, completed.story_opening)
        self.assertEqual(cold.wallets, completed.wallets)
        self.assertEqual(cold.actor_experience, completed.actor_experience)
        self.assertEqual(cold.items, completed.items)
        self.assertEqual([(e.skill_id, e.group_id, e.level)
                          for e in decode_learn_all(flow.session.active[0].learn_packet)[1]
                          if e.skill_id == 2101001], [(2101001, 2101001, 1)])
        cold_bytes = flow.store.path.read_bytes()
        flow.submit(35019, -1)
        self.assertEqual(flow.store.state, cold)
        self.assertEqual(flow.store.path.read_bytes(), cold_bytes)


if __name__ == '__main__':
    unittest.main()
