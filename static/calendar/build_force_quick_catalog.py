"""从当前原任务/Quest奖励构建减负结算目录；专属Quick字段按类别覆盖。"""
import copy
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
MONEY = {'nMoneyReward': 1, 'nMoneyNoBoundReward': 0, 'nTianKui': 9,
         'nSeaMoneyReward': 11, 'nShengfuling': 6}


def normal(quest):
    attrs, arrays = quest['attributes'], quest['arrays']
    rewards = dict(money={}, force_points={}, activity=int(attrs['nRewardActive']), items=[],
                   experience=int(attrs['nExpReward']), xiuwei=int(attrs['nXiuweiReward']),
                   family_money=int(attrs['nFamilyMoneyReward']), jianghu_fame=int(attrs['nJHFameReward']))
    for field, money_id in MONEY.items():
        amount = int(attrs[field])
        if amount:
            rewards['money'][str(money_id)] = amount
    if int(attrs['nForceNumReward']):
        rewards['force_points'][attrs['nForceIdReward']] = int(attrs['nForceNumReward'])
    for item in arrays['regularItemReward']:
        if int(item['dwItemReward']):
            if item['enumItemType'] != 'QUEST_REWARD_ITEM_ITEM' or item['nCareer'] != 'ANY_MARTIALART':
                raise ValueError('原势力奖励出现未恢复的物品类型或门派选择')
            rewards['items'].append(dict(id=int(item['dwItemReward']), count=int(item['nItemRewardCount']),
                                        bound=item['bBinding'] == 'true'))
    if any(int(item['dwItemReward']) for item in arrays['selectItemReward']):
        raise ValueError('原势力奖励含未恢复的选择物品')
    if any(int(buff['m_nBuffID']) for buff in arrays['BuffReward']):
        raise ValueError('原势力奖励含未恢复的Buff')
    return rewards


def build():
    paths = ('resources_force_calendar_catalog.json', 'resources_force_quest_candidates.json',
             'resources_force_thursday_rewards.json', 'tables_force_group1811.xml', 'resources_daily_catalog.json')
    calendar, quests, thursday = [json.loads((HERE / name).read_text(encoding='utf-8')) for name in paths[:3]]
    tasks = {}
    for tid, task in calendar['tasks'].items():
        if not task['quick']:
            continue
        raw = task['raw']
        if task['quest_type'] == 'RES_FORCE_TASK_ALLIANCE':
            tasks[tid] = dict(quest_id=task['quest_id'], rewards=None,
                              unresolved=['盟会任务组1801需要真实盟会玩法和奖励后端'], raw=raw)
            continue
        if task['quest_type'] == 'RES_FORCE_TASK_QUEST':
            versions = quests['all_quests'][str(task['quest_id'])]
            if len(versions) != 1:
                raise ValueError('原势力主Quest定义不唯一')
            rewards = normal(versions[0])
        elif task['quest_type'] == 'RES_FORCE_TASK_COMMERCE':
            # 商会原减负奖励由完整iQuickReward字段独立给出，不叠普通交易利润。
            rewards = dict(money={}, force_points={}, activity=0, items=[], experience=0,
                           xiuwei=0, family_money=0, jianghu_fame=0)
        else:
            raise ValueError('原势力减负出现未知任务类型')
        if 'iQuickRewardForceId' in raw:
            rewards['force_points'] = {raw['iQuickRewardForceId']: int(raw['iQuickRewardForceNum'])}
        if 'iQuickRewardItem' in raw:
            rewards['items'] = [dict(id=int(raw['iQuickRewardItem']), count=int(raw['iQuickRewardItemNum']),
                                     bound=raw['iQuickRewardBound'] == '1')]
        if 'iQuickRewardMoneyType' in raw:
            rewards['money'] = {raw['iQuickRewardMoneyType']: int(raw['iQuickRewardMoneyNum'])}
        if 'iQuickRewardHYD' in raw:
            rewards['activity'] = int(raw['iQuickRewardHYD'])
        unresolved = []
        if rewards['family_money']:
            unresolved.append('个人任务的帮派资金需要真实帮派归属')
        if any(amount < 0 for amount in rewards['money'].values()):
            unresolved.append('动态货币奖励尚未恢复')
        tasks[tid] = dict(quest_id=task['quest_id'], rewards=rewards, unresolved=unresolved, raw=raw)
    if len(tasks) != 80:
        raise ValueError('原势力减负目录应覆盖80项')
    for tid, task in thursday['tasks'].items():
        expected = copy.deepcopy(task['quick_rewards'])
        expected['items'] = [{key: row[key] for key in ('id', 'count', 'bound')} for row in expected['items']]
        actual = copy.deepcopy(tasks[tid]['rewards'])
        for empty in ('family_money', 'jianghu_fame'):
            if actual.pop(empty):
                raise ValueError('周四奖励出现额外未结算类别')
        if actual != expected:
            raise ValueError('原周四奖励的独立提取结果不一致：' + tid)
    daily = {}
    root = ET.fromstring((HERE / paths[3]).read_text(encoding='utf-8').replace('[XlsProp]', 'XlsProp'))
    for node in root.iter('mQuests'):
        if 'dwQuestID' not in node.attrib:
            continue
        quest = dict(attributes=dict(node.attrib), arrays={tag: [dict(r.attrib) for r in node.findall('./' + tag + '/' + tag)]
                     for tag in ('regularItemReward', 'selectItemReward', 'BuffReward')})
        daily[node.attrib['dwQuestID']] = dict(min_level=int(node.attrib['nLevel']), max_level=int(node.attrib['nMaxLevel']),
                                              rewards=normal(quest))
    if set(daily) != {'44013', '44015'}:
        raise ValueError('原势力日常Quest发生变化')
    item = json.loads((HERE / paths[4]).read_text(encoding='utf-8'))['items']['9554049']
    return dict(schema='offline-original-force-quick-rewards-v1', tasks=tasks, daily=daily, item=item,
                sources={name: hashlib.sha256((HERE / name).read_bytes()).hexdigest() for name in paths},
                policy='Use primary Quest rewards; explicit Quick fields replace their respective categories; never add old ForceQuestRewardTable again',
                quick_targets_policy='Remote quick completion bypasses physical goals and ordinary quest carry/take item stages; it does not remove unrelated held quest items or execute local dialogue stages')


if __name__ == '__main__':
    destination = HERE / 'resources_force_quick_catalog.json'
    destination.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(destination)
