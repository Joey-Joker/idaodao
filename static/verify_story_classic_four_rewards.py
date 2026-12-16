"""定点回读122个原任务及奖励；不创建角色或执行游戏。"""
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
CAREERS = {'ANY_MARTIALART': None, 'WUDANG': 0, 'HUASHAN': 1, 'GAIBANG': 3, 'BAIHUA': 7}
KINDS = {'QUEST_REWARD_ITEM_EQUIP': 'equip', 'QUEST_REWARD_ITEM_SKILL': 'skill',
         'QUEST_REWARD_ITEM_ITEM': 'item'}


if __name__ == '__main__':
    audit = json.loads((ROOT / 'static/story_classic_four_reward_source_audit.json').read_text('utf8'))
    rewards = json.loads((ROOT / 'static/story_quest_rewards.json').read_text('utf8'))
    differences = []
    with (ROOT.parent / 'server_build/out/tablebin_decomp.bin').open('rb') as stream:
        for row in audit['quests']:
            stream.seek(row['offset'])
            raw = stream.read(row['end_offset'] - row['offset'])
            assert hashlib.sha256(raw).hexdigest() == row['sha256'], row['quest']
            node = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
            expected = {key: int(node.attrib[field]) for key, field in
                        (('silver', 'nMoneyReward'), ('experience', 'nExpReward'),
                         ('exp_max_level', 'nExpMaxLevel'))}
            expected['goods'] = [dict(career=CAREERS[item.attrib['nCareer']],
                kind=KINDS[item.attrib['enumItemType']], id=int(item.attrib['dwItemReward']),
                count=int(item.attrib['nItemRewardCount']), bound=item.attrib['bBinding'] == 'true')
                for item in node.findall('./regularItemReward/regularItemReward')
                if item.attrib['enumItemType'] != 'QUEST_REWARD_ITEM_NONE']
            actual = rewards[str(row['quest'])]
            if actual != expected:
                differences.append(dict(quest=row['quest'], expected=expected, actual=actual))
    print(json.dumps(dict(quests=len(audit['quests']), differences=differences), ensure_ascii=False))
    raise SystemExit(bool(differences))
