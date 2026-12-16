"""奇珍心愿采用原卡片/阶段与栏位表，保留上周设置供原UI复用。"""
from rare_collection_state import catalog
from rare_merchant_rules import resources, week_start

SAVE_VERSION = 290


def slot_count(collected):
    common = resources()['common']
    return max(int(number) for threshold,number in zip(common['iDesireCard'].split(';'),
               common['iDesireNum'].split(';'),strict=True) if collected >= int(threshold))


def slots(collection):
    return slot_count(sum(any(times) for times in collection.values()))


def validate_pairs(rows):
    if type(rows) is not list or len(rows)>5:
        raise ValueError('奇珍心愿数量错误')
    items = catalog()[1]
    seen = set()
    for row in rows:
        if (type(row) is not list or len(row)!=2 or any(type(v) is not int for v in row)
                or row[1] not in items or items[row[1]][0] != row[0] or tuple(row) in seen):
            raise ValueError('奇珍心愿卡片、阶段物品或重复条目错误')
        seen.add(tuple(row))


def validate(state):
    data = state.rare_wishes
    if data == {}:
        return
    if (type(data) is not dict or data.keys() != {'updated','rows'}
            or type(data['updated']) is not int or not 1<=data['updated']<=2**31-1):
        raise ValueError('奇珍心愿存档时间或字段错误')
    validate_pairs(data['rows'])
    if len(data['rows']) > slots(state.rare_collection):
        raise ValueError('奇珍心愿超过原收藏栏位门槛')


def week(data):
    return week_start(data['updated']) if data else 0
