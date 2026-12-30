"""小师妹养成使用的原始 Child 配置。"""
import json
import re
from functools import lru_cache
from pathlib import Path


RESOURCE_DIR = Path(__file__).resolve().parent / 'static' / 'companions'
TABLES = {
    'attributes': ('ChildAttrTable', 'iCareer'),
    'trends': ('ChildAttrTrendTable', 'iTrendId'),
    'chat_options': ('ChildChatOptionTable', 'm_iChatOptionId'),
    'chats': ('ChildChatTable', 'm_iChatId'),
    'common': ('ChildCommonCfgTable', 'iId'),
    'fashion_icons': ('ChildFashionIconTable', 'fashionId'),
    'flavor_rewards': ('ChildFlavorRewardTable', ('FoodLevel', 'PowerType')),
    'lessons': ('ChildLessonCfgTable', 'Id'),
    'levels': ('ChildLevelTable', 'Level'),
    'limits': ('ChildLimitTable', 'm_iGroupId'),
    'postcard_collections': ('ChildPostCardCollectTable', ('m_iId', 'm_iCardCount')),
    'postcards': ('ChildPostCardTable', 'm_iCardId'),
    'power_status': ('ChildPowerStatusTable', 'iId'),
    'powers': ('ChildPowerTypeTable', 'iId'),
    'quests': ('ChildQuestTable', 'nQuestID'),
    'skill_collections': ('ChildSkillCollectTable', 'id'),
    'skill_unlocks': ('ChildSkillUnlockTable', 'id'),
}

# Original ChildAddAttr/ChildAddPower argument order differs from item ID order.
TRAINING_BOOKS = {
    1090101: (1, 0, '力道'),
    1090102: (1, 2, '气劲'),
    1090103: (1, 1, '根骨'),
    1090104: (1, 3, '身法'),
    1090105: (1, 4, '洞察'),
    1090106: (2, 0, '韬略'),
    1090107: (2, 1, '风雅'),
    1090108: (2, 2, '灵性'),
    1090109: (2, 3, '乐理'),
    1090110: (2, 4, '专注'),
}
TRAINING_ATTRIBUTES = (
    ('iLidaoMax', 'iLidaoOrder', 'LiDaoLimit'),
    ('iGenguMax', 'iGenguOrder', 'GenGuLImit'),
    ('iYuanqiMax', 'iYuanqiOrder', 'YuanQiLimit'),
    ('iShenfaMax', 'iShenfaOrder', 'ShenfaLimit'),
    ('iDongchaMax', 'iDongchaOrder', 'DongChaLimit'),
)


@lru_cache(maxsize=None)
def rows(name):
    table, _ = TABLES[name]
    data = json.loads((RESOURCE_DIR / (table + '_0_rows.json')).read_text(encoding='utf-8'))
    return tuple(row for row in data if row['tag'] not in ('NewObj', 'GameObj'))


@lru_cache(maxsize=None)
def index(name):
    _, key = TABLES[name]
    result = {}
    for row in rows(name):
        value = tuple(row[k] for k in key) if isinstance(key, tuple) else int(row[key])
        if value in result:
            raise ValueError('师妹原表重复键：' + name + '.' + str(key) + '=' + str(value))
        result[value] = row
    return result


def common():
    row, = rows('common')
    return row


@lru_cache(maxsize=1)
def food_trust():
    source = RESOURCE_DIR.parent / 'identity/cooking_catalog.json'
    recipes = json.loads(source.read_text(encoding='utf-8'))['recipes']
    result = {}
    for row in recipes.values():
        description = re.sub(r'<[^>]*>', '', row['szRecipeDescInf'])
        match = re.search(r'赠送小师妹增加信任度(\d+)点', description)
        if match:
            result[int(row['iProductId'])] = int(match[1])
    return result


def training_cap(career, child, group, slot):
    if group == 2:
        return int(index('powers')[slot + 1]['iUpperBound'])
    base, trend_field, level_field = TRAINING_ATTRIBUTES[slot]
    cap = int(index('attributes')[career][base])
    if trend := index('trends').get(child['trend']):
        cap += int(trend[trend_field])
    if level := index('levels').get(child['level']):
        cap += int(level[level_field])
    return cap
