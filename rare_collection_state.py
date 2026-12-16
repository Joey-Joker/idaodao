"""奇珍和书画收藏的原阶段、获得记录与心力。"""
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

SAVE_VERSION = 286
THEME_SAVE_VERSION = 293
BACKGROUND_SAVE_VERSION = 296
RESOURCE = Path(__file__).parent/'static/gifts/offline_rare_collection18_20261207.json'
RESOURCE_SHA256 = '66f6cd89e24559d6c3dbeea1abbed852b6a4514e901129e963657d1af0f2f2cc'
ATLAS = RESOURCE.with_name('offline_rare_atlas_20261212.json')
ATLAS_SHA256 = '01f23832107f39fc203b890ee47523493bfbb9a040aad5e665c18d2ababf06a2'
THEME_GIFTS = {'18071': (2, '酒酽花浓'), '18072': (3, '阳和启蛰')}
# SumeruCollectSkinTable lists the default theme and the unlock score for each alternative.
DEFAULT_THEME = 0
THEME_SCORES = {1: 72000, 2: 126000, 3: 199000}
# 本机 SumeruCollectRoomBackgroundTable 的两款免费背景和六款道具背景。
FREE_BACKGROUNDS = (1, 2)
BACKGROUND_GIFTS = {'18062': 3, '18063': 4, '18064': 5, '18065': 6, '18066': 7, '18067': 8}
# 本机 CollectorEditBackgroundConfig 注释掉了「落雨炽星」，解锁表仍保留该项。
HIDDEN_BACKGROUND = 8


@cache
def catalog():
    raw = RESOURCE.read_bytes()
    if sha256(raw).hexdigest() != RESOURCE_SHA256:
        raise ValueError('奇珍收藏原记录已变更')
    data = json.loads(raw)
    stages = {int(row['iStageId']): row for row in data['stages']}
    cards, items = {}, {}
    for row in data['cards']:
        cid = int(row['iCardId'])
        goods = list(map(int, row['iGoodsId'].split(';')))
        ids = list(map(int, row['iCardStage'].split(';')))
        rewards = []
        for index, (tid, sid) in enumerate(zip(goods, ids, strict=True)):
            stage = stages[sid]
            if stage['etype'] != 'E_SCST_Goods_Ware_Item' or int(stage['iWareItemId']) != tid:
                raise ValueError('奇珍卡片与原阶段物品不一致')
            items[tid] = cid, index
            rewards.append(int(stage['iXinliReward']))
        cards[cid] = dict(goods=goods, rewards=rewards)
    return cards, items


def validate(data):
    cards = catalog()[0]
    if type(data) is not dict or len(data) > len(cards):
        raise ValueError('奇珍收藏存档字段错误')
    for key, times in data.items():
        if (key not in {str(cid) for cid in cards} or type(times) is not list or len(times) != 3
                or any(type(t) is not int or not 0 <= t <= 2**31-1 for t in times)
                or not any(times)):
            raise ValueError('奇珍收藏卡片或原获得时间错误')


@cache
def atlas_catalog():
    raw = ATLAS.read_bytes()
    if sha256(raw).hexdigest() != ATLAS_SHA256:
        raise ValueError('书画收藏卡片或套系原记录已变更')
    return json.loads(raw)


def collected(state):
    # 仅在核算图鉴与奖励时合并，画卷不计入奇珍心愿位，也不复制进奇珍存档。
    atlas = state.identity['activities'].get('atlas')
    if atlas is None:
        return state.rare_collection
    data = state.rare_collection.copy()
    created = set(atlas['recipes'])
    times = atlas.get('first_created', {})
    for key, row in atlas_catalog()['cards'].items():
        stamp = atlas['collections'].get(str(row['atlas_id']), 0)
        if stamp:
            data[key] = [stamp]
            if row['recipe_id'] in created:
                data[key].append(times.get(str(row['recipe_id']), 0))
    return data


def xinli(data, cond_claimed=()):
    from rare_cond_rewards import catalog as condition_rewards
    cards = catalog()[0]
    paintings = atlas_catalog()['cards']
    total = 0
    for key, times in data.items():
        if key in paintings:
            # 书画按已点亮的阶段数计分，旧档缺创作时间时仍保留已完成阶段。
            total += sum(paintings[key]['rewards'][:len(times)])
        else:
            total += sum(reward for stamp, reward in zip(times, cards[int(key)]['rewards'], strict=True) if stamp)
    return total + sum(int(condition_rewards()[cid]['condition']['iRewardXinliPoint']) for cid in cond_claimed)


def apply_theme_gifts(doc):
    from gift_catalog import ROOT, compile_row

    rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())

    def register(key,mode,notice,**details):
        row = rows[key]
        rule = compile_row(dict(row, condition='', other_effect=f'AddGoods({key},1,true)'),
                           items, {int(key): policies[key]['binding']})
        rule.update(grants=[],script=row['other_effect'] if notice else '',mode=mode,
                    presentation=[dict(kind='notice',text=notice)] if notice else [],**details)
        doc['items'][key] = rule
        doc['unsupported'].pop(key,None)

    for key, (theme, name) in THEME_GIFTS.items():
        row = rows[key]
        duplicate = f'少侠已经解锁了琉璃宝盒界面主题【{name}】，无法再次解锁。'
        notice = f'少侠已解锁琉璃宝盒界面主题【{name}】，可在琉璃宝盒界面中切换。'
        if (row['condition'] != f'if LuaSumeruIsSkinUnlock({theme}) then LuaSendNotice("{duplicate}") return false end'
                or row['other_effect'] != f'LuaSumeruUnlockSkin({theme}) LuaSendNotice("{notice}")'):
            raise ValueError('琉璃宝盒主题的原道具脚本已变更 '+key)
        register(key,'native_rare_collection_theme',notice,rare_collection_theme=theme,theme_duplicate_notice=duplicate)
    for key, background in BACKGROUND_GIFTS.items():
        row = rows[key]
        name = row['name'].removeprefix('天气背景·')
        label = '天气背景' if background == 3 else '背景天气'
        duplicate = f'少侠已经解锁了须弥山室{label}·{name}，无法再次解锁。'
        notice = f'少侠已解锁须弥山室背景天气：{name}。'
        if (row['condition'] != f'if LuaSumeruIsBackgroundUnlock({background}) then LuaSendNotice("{duplicate}") return false else return true end'
                or row['other_effect'] != f'LuaSumeruUnlockBackground({background}) LuaSendNotice("{notice}")'):
            raise ValueError('须弥山室天气的原道具脚本已变更 '+key)
        policy = f'解锁须弥山室的「{name}」天气背景。已经解锁时保留道具。'
        if background == HIDDEN_BACKGROUND:
            notice = f'「{name}」已记入须弥山室解锁记录。本机背景菜单暂未列出这款天气。'
            policy = f'使用后记录「{name}」的解锁状态。本机背景菜单暂未列出这款天气，重复使用保留道具。'
        register(key,'native_rare_background',notice,rare_background=background,background_duplicate_notice=duplicate,
                 gift_label='须弥天气可解锁' if background!=HIDDEN_BACKGROUND else '须弥天气仅记入解锁记录',policy=policy)
    if ('LuaSumeruUnlockSkin(4)' not in rows['18073']['other_effect']
            or 'LuaSumeruUnlockBackground(9)' not in rows['18068']['other_effect']):
        raise ValueError('山海沧溟或极光如昼的原解锁目标已变化')
    register('18073','native_rare_collection_theme',None,rare_unlock_options=('18071','18072'),
             gift_label='琉璃宝盒·山海沧溟',policy='离线依次检查酒酽花浓、阳和启蛰，解锁首款未拥有的主题。两款都有时保留道具。',
             unlock_exhausted_notice='酒酽花浓和阳和启蛰均已解锁，「琉璃宝盒·山海沧溟」已保留。')
    weather_policy = '离线依次检查赤月血炼、星明长河、天鼓惊雷、琼芳坠梦、余霞绮色，解锁首款未拥有的天气。全部都有时保留道具。'
    register('18068','native_rare_background',None,rare_unlock_options=('18062','18063','18064','18065','18066'),
             gift_label='天气背景·极光如昼',policy=weather_policy,
             unlock_exhausted_notice='五款可选天气均已解锁，「天气背景·极光如昼」已保留。')
    doc['items']['18080'].update(gift_label='须弥天气录·叁',
        policy='自选一种天气道具。「落雨炽星」可记录解锁，本机菜单暂未列出。「极光如昼」'+weather_policy)

    key = '1801705'
    target = 8103751
    fashion = json.loads((ROOT/'static/mall/fashion_resources/fashion_catalog.json').read_bytes())
    fid, = fashion['by_item'][str(target)]
    if (rows[key]['other_effect'] or rows[key]['batch_max']!=1 or items[str(target)]['name']!='灵韵·身似琉璃'
            or fashion['fashions'][str(fid)]['type_string']!='sachet'):
        raise ValueError('随身特效礼盒或灵韵·身似琉璃配置已变化')
    rule = compile_row(dict(rows[key],other_effect=f'AddGoods({target},1,true)'),items,
                       {i:policies[str(i)]['binding'] for i in (int(key),target)})
    rule.update(script='',gift_label='随身特效礼盒',unique_fashion=fid,
                policy='离线开盒获得一件绑定的「灵韵·身似琉璃」，可在衣柜收藏。已收藏或背包已有时保留礼盒。原领奖门槛为二十一万二千心力。',
                grant_notice='获得绑定的「灵韵·身似琉璃」，可在衣柜收藏。',
                fashion_duplicate_notice='已拥有「灵韵·身似琉璃」，随身特效礼盒已保留。')
    doc['items'][key] = rule
    doc['unsupported'].pop(key,None)
    from housing_sumeru_gifts import DUPLICATE, gifts
    for tid in gifts():
        key = str(tid)
        row = rows[key]
        if row['condition']:
            raise ValueError('须弥山室物件使用条件已变更 '+key)
        register(key,'native_sumeru_furniture',f"已使用「{row['name']}」，可在须弥山室中摆放解锁的物件。",
                 sumeru_gift=tid,room_duplicate_notice=DUPLICATE,gift_label='须弥物件可解锁',
                 policy='解锁后仅可在须弥山室摆放，遵守每种物件和房间的上限。跳过别业专用物件，不扣别业库存。全部解锁后保留道具。')


def resolve_unlock(row, state, gifts):
    from native_purchase_store import PurchaseError

    theme = row['mode']=='native_rare_collection_theme'
    field = 'rare_collection_theme' if theme else 'rare_background'
    duplicate = 'theme_duplicate_notice' if theme else 'background_duplicate_notice'
    owned = unlocked_themes(state) if theme else state.rare_backgrounds
    for key in row['rare_unlock_options']:
        target = gifts[key]
        if target[field] not in owned:
            return {**row,field:target[field],duplicate:target[duplicate],'presentation':target['presentation']}
    raise PurchaseError(row['unlock_exhausted_notice'])


def validate_backgrounds(values):
    if (type(values) is not list or any(type(i) is not int or i not in BACKGROUND_GIFTS.values() for i in values)
            or values != sorted(set(values))):
        raise ValueError('须弥山室天气背景解锁记录错误')


def unlocked_themes(state):
    points = xinli(collected(state), state.rare_cond_rewards)
    return sorted(set(state.rare_collection_themes.get('from_gift', ())) |
                  {theme for theme, minimum in THEME_SCORES.items() if points >= minimum})


def unlock_theme(state, theme, duplicate_notice):
    from native_purchase_store import PurchaseError

    if theme in unlocked_themes(state):
        raise PurchaseError(duplicate_notice)
    data = state.rare_collection_themes
    state.rare_collection_themes = dict(selected=data.get('selected', DEFAULT_THEME),
                                       from_gift=sorted([*data.get('from_gift', ()), theme]))


def validate_themes(state):
    data = state.rare_collection_themes
    if data == {}:
        return
    gift_themes = {theme for theme, _ in THEME_GIFTS.values()}
    if (type(data) is not dict or data.keys() != {'selected', 'from_gift'}
            or type(data['from_gift']) is not list
            or any(type(theme) is not int or theme not in gift_themes for theme in data['from_gift'])
            or data['from_gift'] != sorted(set(data['from_gift']))
            or type(data['selected']) is not int
            or (data['selected'] != DEFAULT_THEME and data['selected'] not in unlocked_themes(state))):
        raise ValueError('琉璃宝盒主题的解锁或选用记录无效')
