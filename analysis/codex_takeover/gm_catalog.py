"""从当前游戏消费者的资源表生成 GM 功能说明。"""
from functools import lru_cache
import json

EFFECT_FILTERS={
    'supported':'已接通的功能', 'consumable':'已修复的消耗品', 'skill_book':'动作与技能书',
    'xinfa_fragment':'洞见心法残篇', 'affix':'词缀与洗练',
    'langwen':'琅纹与钥匙', 'dye':'外观染色材料',
    'fitting':'神池抽取与兑换', 'encore':'外装返场材料',
    'growth':'装备与神兵成长', 'fashion':'衣柜收藏',
    'social':'盟会与帮派',
}


@lru_cache(maxsize=1)
def effects():
    result={}
    def add(ids,category,label,note):
        for tid in ids:
            if not tid:continue
            entry=result.setdefault(int(tid),dict(effect_categories=[],effect_label=label,effect_note=note))
            if category not in entry['effect_categories']:entry['effect_categories'].append(category)

    from native_item_effects import RESTORES
    add(RESTORES,'usable','恢复已实现','在背包使用，按原药品规则恢复气血或内息。')
    add(RESTORES,'consumable','恢复已实现','在背包使用，按原药品规则恢复气血或内息。')
    from xinfa_items import book_rules
    add(book_rules(),'xinfa','心法可收藏','在背包使用后收藏心法，仍需满足原等级和收藏条件。')
    from jingmai_gems import catalog as gems
    add((int(r['m_nBackItemId']) for r in gems().values()),'jingmai','经脉养成可用','砭石在背包导入后镶嵌，石母在经脉页面培养；保留原绑定、等级与材料条件。')
    from jingwei_items import item_rules
    add(item_rules(),'jingwei','经纬棋子可导入','角色达到原等级条件后，在背包使用并导入经纬棋子库存。')
    from native_bag_expansion import catalog as bags
    add((tid for tid,row in bags().items() if row['supported']),'bag','扩展包可安装','在背包使用或拖放至扩展背包槽，按原容量扩大普通区。')
    from native_longzhu import catalog as longzhu
    data=longzhu()
    add((*data.materials,data.comm['iTejiMaterialItemId']),'longzhu','珑铸材料可用','在珑铸页面激活或培养心意，保留原职业、等级及银两条件。')
    from native_skill_books import rules
    from literal_skill_books import material
    add((*rules(),*material()['books']),'skill_book','技能书可学习','在背包使用后学习原动作或技能，保留原等级、职业与性别条件。')
    from xinfa_fragment_item import _catalog as fragments
    add(fragments()['first'],'xinfa_fragment','洞见残篇可养成','发放为一级、零经验残篇；在洞见页面安装和培养。')

    from affix_catalog import resources as affix
    from affix_refine_catalog import resources as refine
    data=affix()
    add(data['items'],'affix','词缀卡可装配','在打磨页面装配、升级或洗练，按原部位、等级及材料条件执行。')
    add((*data['material_ids'],*(r['material_id'] for r in refine()['stages'].values())),
        'affix','词缀养成材料','在打磨页面用于已接通的词缀升级或洗练。')
    from native_langwen import catalog as langwen
    add((int(r['nItemId']) for r in langwen()['items'].values()),'langwen','琅纹可镶嵌','在琅纹页面镶嵌、培养、分解、熔炼和切换方案。')
    from key_box_catalog import BREAKTHROUGH_KEY, load_catalog as key_boxes
    add((BREAKTHROUGH_KEY,),'gift','四十级突破活动钥匙','来自「江湖万象」。三十一级起，开启一次四十级突破活动宝箱消耗一把。')
    add((k['template_id'] for r in key_boxes()['items'].values() for k in r['keys']),
        'langwen','琅纹宝箱钥匙','通用琅纹宝箱每次需要两把同类钥匙。九种专属宝箱每次一把，每角色每周共四十次。')

    from fashion_dye_catalog import catalog as dyes
    data=dyes();dye_ids=set()
    for row in data['basic'].values():
        for channel in ('hue','sat','lum','spec'):dye_ids.update(row[channel+'_items'])
    dye_ids.update(row['item'] for row in data['colors'].values())
    dye_ids.update(row['item'] for row in data['areas'].values())
    add(dye_ids,'dye','染色材料可用','在衣柜染色页面消耗，按外观、部位、方案和实际染色数量结算。')

    from native_fitting_lottery import CATALOG,SEASONS
    from fitting_lottery_shop import PATH as fitting_shop
    data=json.loads(CATALOG.read_bytes());activities=[data['lucky_draw'][str(i)] for season in SEASONS for i in season]
    configs={i for row in activities for i in (row['nOneSSRId'],row['nTenSSRId'],row['nAnySSRId'])}
    ids={data['configs'][str(i)]['nItemId'] for i in configs}
    shop=json.loads(fitting_shop.read_bytes())
    ids.update(tid for row in shop['shelves'].values() for cost in row['costs'] if cost['money_type']==7 for tid in cost['cost_param2'])
    add(ids,'fitting','神池抽取 / 兑换','在神池问影原页面抽取或兑换；抽取沿用已确认的离线等概率和原保底规则。')
    from native_fashion_encore import CATALOG as encore_catalog
    data=json.loads(encore_catalog.read_bytes())
    add((row['nItemType1'] for row in data['main'].values()),'encore','返场探索材料','在外装返场原页面探索，沿用已确认的离线拼图与原保底规则。')

    from native_equipment_growth import resources as growth
    add((r['nItemID'] for r in growth()['EquipMaterialTable']),'growth','精工 / 琢磨材料','在装备成长页面使用，按原部位、经验和费用规则结算。')
    from native_shenbing_catalog import ShenbingCatalog
    data=ShenbingCatalog()
    add((tid for row in (*data.levels.values(),*data.child_levels.values()) for tid,count in zip(row['dwCostItemIdArray'],row['m_nCostItemNumArray']) if count),
        'growth','神兵养成材料','在神兵页面激活或培养，保留原神魄、银两、材料与章节条件。')
    from native_fashion import CATALOG as fashion_catalog
    from timed_fashion_catalog import aliases
    data=json.loads(fashion_catalog.read_bytes())
    add((*(tid for tid,choices in data['by_item'].items() if len(choices)==1 and 0<choices[0]<10000),*aliases()),
        'fashion','衣柜可收藏','在衣柜收藏与搭配，保留原等级、职业、性别和外观时效条件。')
    add((2002063,),'social','创建帮派材料','在帮派页面创建时消耗1个聚义令牌；需要30级、已加入盟会及150000建帮资金，优先扣碎银。')
    return result


def effect_presentation(template_id,gift=None):
    entry=effects().get(template_id)
    if gift is not None and gift.get('mode') in ('native_simple_rewards','native_reusable_wallet_rewards'):
        return dict(effect_supported=True,effect_categories=['gift','consumable'],
                    effect_label='消耗品可使用',effect_note='在背包使用，按原数量发放物品或货币，保留批量上限及余额额度。')
    if entry is None:
        return dict(effect_supported=gift is not None,effect_categories=['gift'] if gift else [],
                    effect_label='',effect_note='')
    return dict(effect_supported=True,**entry)
