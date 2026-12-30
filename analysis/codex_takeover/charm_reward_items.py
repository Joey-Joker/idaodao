"""魅力奖励原物品脚本：永久外观、套装、称号和分类头顶图案。"""
import hashlib,json
from pathlib import Path
import re

from charm_catalog import reward_uses

GENDER_TITLES=Path(__file__).with_name('static')/'gifts/original_gender_title_rows_20261130.json'
GENDER_TITLES_SHA256='c31300611a7a60e188def9d4e04375861268858253c2a9e4dc3ca603b93d6a41'
DYE_TITLES=Path(__file__).with_name('static')/'gifts/original_dye_bundle_title_rows_20261202.json'
DYE_TITLES_SHA256='946b9bf530b9825b52ebdf27d72a5d05b734e24b6a6310a4029e105db305e7d1'
FASHION_TITLES=Path(__file__).with_name('static')/'gifts/original_fashion_bundle_title_rows_v6_20261203.json'
FASHION_TITLES_SHA256='e7b5d2a2c1f6bd1759a5da1c05744f5cac820239f4cc84d6e72fa6cd7db6bb4d'
FASHION_TITLE_ITEMS=((1801103,693),(2490576,613),(2490577,614),(2490647,754),
    (20170711,779),(3000144,785),(3000146,787),(3000238,806),(3000239,807),
    (2490904,843),(2490906,845),(3000305,831),(3000307,833),
    (2490901,840),(2490902,841),(2490903,842),(2490377,593),
    (150100,224),(3000296,823),(3000297,824),(1001567,699))
TITLE_NOTICES={3000296: '恭喜您获得称号“咕呱咕呱”', 3000297: '恭喜您获得称号“布谷布谷”'}
DYE_TITLE_ITEMS=((1801102,692),(1801104,694),(2490575,612),(2490578,615),
    (2490646,753),(2490648,755),(2490905,844),(3000145,786),
    (3000237,805),(3000306,832),(20170709,777),(20170710,778))


def apply_rules(catalog):
    from gift_catalog import compile_row
    from gift_simple_rules import bound_silver_capacity
    root = Path(__file__).with_name('static') / 'mall'
    items = json.loads((root / 'item_catalog.json').read_bytes())['items']
    source = reward_uses()
    bindings = {int(k): row['binding'] for k, row in source['policies'].items()}
    title_data=GENDER_TITLES.read_bytes()
    if hashlib.sha256(title_data).hexdigest()!=GENDER_TITLES_SHA256:
        raise ValueError('Original gender gift title definitions changed')
    dye_title_data=DYE_TITLES.read_bytes()
    if hashlib.sha256(dye_title_data).hexdigest()!=DYE_TITLES_SHA256:
        raise ValueError('Original dye bundle title definitions changed')
    fashion_title_data=FASHION_TITLES.read_bytes()
    if hashlib.sha256(fashion_title_data).hexdigest()!=FASHION_TITLES_SHA256:
        raise ValueError('Original fashion bundle title definitions changed')
    titles=json.loads(title_data)['items']|json.loads(dye_title_data)['items']|json.loads(fashion_title_data)['items']
    original=json.loads((root.parent/'gifts/item_gift_rows.json').read_bytes())['items']
    policies=json.loads((root/'general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    extra={}
    for item,title_id in ((2490391,594),(2490392,595),(2490393,596),*DYE_TITLE_ITEMS,*FASHION_TITLE_ITEMS):
        key=str(item);title=titles[str(title_id)];row=original[key]
        expected=f'LuaActorGetTitle({title_id})'
        if item in TITLE_NOTICES:expected+=f" LuaSendNotice('{TITLE_NOTICES[item]}')"
        if (row['other_effect']!=expected or title['nTitle_id']!=title_id
                or any(title[f] for f in ('nExpireTime','nExpireDateArray','nSpell_id','nWear_buff_id','nBehaviorId','bVariable','bResetTimingOnReobtain'))
                or any(policies[key][f] for f in ('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id'))):
            raise ValueError('Unsupported original gender gift title effect: '+key)
        extra[key]=row;bindings[item]=policies[key]['binding']
    fashions = json.loads((root / 'fashion_resources/fashion_catalog.json').read_bytes())['fashions']
    limits = json.loads((root / 'original_resource_audit_20261111.json').read_bytes())['money_limits']
    for key, row in (source['items']|extra).items():
        script = row['other_effect']
        if int(key) == 45100106:
            if (script != "LuaActorAddPersonaliseData(7,0) LuaSendNotice('恭喜你获得蝶化庄生名片背景')"
                    or row['condition'] != 'if LuaActorIsPersonaliseCanAdd(7,0) then return true  else LuaSendNotice("已解锁背景：蝶化庄生，无法重复使用。") return false end'):
                raise ValueError('魅力名片背景原始脚本不匹配')
            rule = compile_row(dict(row, condition='', other_effect=f'AddGoods({key},1,true)'), items, bindings)
            rule.update(grants=[], script=script, mode='native_charm_reward', charm_unlock=dict(background=7))
            catalog['items'][key] = rule
            catalog['unsupported'].pop(key, None)
            continue
        match = re.fullmatch(r'if IsCollectFashionForever[(]([0-9]+)[)] then LuaAddActorMoney[(]1,([0-9]+),false[)] else CollectFashionForever[(]([0-9]+)[)] end', script)
        suit = re.fullmatch(r'CollectFashionSetOrRetrunMoney[(]([0-9]+),1,([0-9]+)[)]', script)
        title_script=script.removesuffix(f" LuaSendNotice('{TITLE_NOTICES[int(key)]}')")if int(key)in TITLE_NOTICES else script
        title = re.fullmatch(r'LuaActorGetTitle[(]([0-9]+)[)]', title_script)
        head = re.fullmatch(r"LuaActorAddHeadPrint[(]([0-9]+),0[)] LuaSendNotice[(]'([^']+)'[)]", script)
        if not any((match, suit, title, head)):
            continue
        if row['sex'] not in ([1, 2, 3], [1], [2, 3]):
            raise ValueError('魅力奖励物品性别限制未识别')
        rule = compile_row(dict(row, condition='', sex=[1, 2, 3], other_effect=f'AddGoods({key},1,true)'), items, bindings)
        rule.update(grants=[], script=script, mode='native_charm_reward')
        rule['charm_genders'] = [sex - 1 for sex in row['sex']]
        if match or suit:
            if row['condition'] != 'if LuaCanAddActorMoney(1,3000000,false) then return true else LuaSendNotice("无法获得更多碎银。") return false end':
                raise ValueError('魅力外观物品原始货币条件不匹配')
            if match:
                if match[1] != match[3]:
                    raise ValueError('魅力外观物品查询与收藏不匹配')
                ids = [int(match[1])]
            else:
                ids = source['fashion_sets'][suit[1]]
            if not ids or any(str(fid) not in fashions for fid in ids):
                raise ValueError('魅力奖励外观定义缺失')
            rule['charm_unlock'] = dict(fashions=ids, duplicate_silver=int((match or suit)[2]))
            rule['wallet_capacity_checks'] = [bound_silver_capacity(limits, 3000000)]
        else:
            if row['condition']:
                raise ValueError('魅力称号或头顶图案存在额外条件')
            if title:
                rule['charm_unlock'] = dict(title=int(title[1]))
                if int(key)in TITLE_NOTICES:rule['charm_unlock']['notice']=TITLE_NOTICES[int(key)]
            else:
                if head[1] not in source['head_prints']:
                    raise ValueError('魅力头顶图案定义缺失')
                rule.update(mode='native_head_print', head_print=int(head[1]), head_print_notice=head[2])
        catalog['items'][key] = rule
        catalog['unsupported'].pop(key, None)


def unlock(state, rule, now):
    from achievement_state import ensure
    from native_purchase_store import PurchaseError
    if 'background' in rule:
        from native_avatar_frame import unlock_background
        progress = state.card_background
        if rule['background'] in progress.get('owned', []):
            raise PurchaseError('已解锁背景：蝶化庄生，无法重复使用。')
        shown = progress.get('shown', 1)
        unlock_background(state, now, rule['background'], 0, '已解锁背景：蝶化庄生，无法重复使用。')
        state.card_background = dict(state.card_background, shown=shown)
    elif 'title' in rule:
        import wardrobe_title
        if 'inactive_titles' in rule:
            owned=wardrobe_title.owned(state,now=now)
            if any(title in owned for title in rule['inactive_titles']):
                raise PurchaseError(rule['inactive_title_notice'])
        titles = ensure(state)['titles']
        key = str(rule['title'])
        from title_item_catalog import resources
        reset=key in resources()['titles']and resources()['titles'][key]['definition']['bResetTimingOnReobtain']
        elapsed=key in titles and (rule['title'],titles[key])in wardrobe_title.expired(state,now)
        if key in titles and not elapsed and not reset:
            if rule.get('allow_owned'):
                return []
            raise PurchaseError('已获得该称号，道具已保留。')
        if elapsed:
            state.achievements['selected_titles']=[0 if tid==rule['title']else tid for tid in state.achievements['selected_titles']]
        titles[key] = int(now)
    elif all(state.fashion_owned.get(fid) == 0 for fid in rule['fashions']):
        return [dict(currency='bound_silver', count=rule['duplicate_silver'])]
    else:
        state.fashion_owned.update(dict.fromkeys(rule['fashions'], 0))
    return []


def packets(state, rule, *, acquired=False, now=0):
    if 'background' in rule:
        from native_avatar_frame import initial
        return initial(state, now)
    if 'title' in rule:
        import wardrobe_title
        result=[*([wardrobe_title.acquired(rule['title'],state=state)] if acquired else []), *wardrobe_title.initial(state,now=now)]
        if acquired and 'notice'in rule:
            from native_system_chat import build_system_chat
            result.append(build_system_chat(rule['notice'],server_time=int(now)))
        return result
    from fashion_protocol import build_collect_result
    return [build_collect_result(fid, 0, notify=int(acquired)) for fid in rule['fashions']]
