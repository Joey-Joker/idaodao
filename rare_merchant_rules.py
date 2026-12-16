"""三商人原参数及已批准的本地周赠礼、回礼和18卡进阶规则。"""
from bisect import bisect_right
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

SAVE_VERSION = 289
MODE = 'offline_rare_merchant_box'
RESOURCE = Path(__file__).parent/'static/gifts/offline_rare_merchants_20261207.json'
RESOURCE_SHA256 = '5e61291070b7d4959d2c3751d1922443568bfd4be7dbd0b1d530f6539d34d754'


@cache
def resources():
    raw = RESOURCE.read_bytes()
    if sha256(raw).hexdigest() != RESOURCE_SHA256:
        raise ValueError('奇珍商人冻结记录已变更')
    return json.loads(raw)


def merchants():
    return {int(row['iNpcId']): row for row in resources()['merchants']}


def week_start(stamp):
    return ((stamp+28800)//86400-4)//7*604800+4*86400-28800


def favor_cap():
    return sum(int(row['iFavorValue']) for row in resources()['favor'])


def probability(favor):
    thresholds = []
    total = 0
    for row in resources()['favor'][:-1]:
        total += int(row['iFavorValue'])
        thresholds.append(total)
    level = bisect_right(thresholds, favor)
    return int(resources()['common']['iFavorBoxBaseProb']) + int(resources()['favor'][level]['iBoxProbInc'])


def validate(data,*,legacy_week=False):
    if type(data) is not dict or not data.keys() <= {str(key) for key in merchants()}:
        raise ValueError('奇珍商人存档范围错误')
    for row in data.values():
        if (type(row) is not dict or row.keys() != {'favor','gifts','week','last_time'}
                or any(type(value) is not int for value in row.values())
                or not 0 <= row['favor'] <= favor_cap()
                or not 1 <= row['gifts'] <= int(resources()['common']['iWeekGiftMaxCnt'])
                or not 1 <= row['last_time'] <= 2**31-1
                or row['week'] != (((row['last_time']+28800)//86400-3)//7*604800+3*86400-28800
                                  if legacy_week else week_start(row['last_time']))):
            raise ValueError('奇珍商人好感、周次数或时间错误')


def decode(data,version):
    if version >= 290:
        return data
    # 旧版按周日保存；先验原字段，再仅归一周戳，次数和好感原样保留。
    validate(data,legacy_week=True)
    return {key:dict(row,week=week_start(row['last_time'])) for key,row in data.items()}


def view(data, npc, now):
    row = data.get(str(npc))
    if row is None:
        return dict(favor=0, gifts=0, week=week_start(now), last_time=0)
    if now < row['last_time']:
        from native_purchase_store import PurchaseError
        raise PurchaseError('奇珍商人时钟早于上次赠礼')
    return dict(row, gifts=row['gifts'] if row['week'] == week_start(now) else 0,
                week=week_start(now))


@cache
def box_rules():
    from gift_catalog import compile_row
    root = Path(__file__).parent
    sources = json.loads((root/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((root/'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((root/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    bindings = {int(key): value['binding'] for key,value in policies.items()}
    from rare_collection_state import catalog
    cards = catalog()[0]
    result = {}
    for key,row in resources()['policy']['original_box_records'].items():
        if row != sources[key]:
            raise ValueError('奇珍商人回礼完整原记录已变更：'+key)
        ids = list(range(1658+(int(key)-18187)*6,1664+(int(key)-18187)*6))
        goods = [reward['m_nItemIdArray'][0] for reward in resources()['policy']['original_appearance_rewards'].values()]
        goods += [tid for cid in ids for tid in cards[cid]['goods'][1:]]
        rule = compile_row(dict(row, other_effect=';'.join(f'AddGoods({tid},1,true)' for tid in goods)), items, bindings)
        rule.update(script=row['other_effect'], mode=MODE, batch_max=1, card_ids=ids)
        for grant in rule['grants']:
            grant['container'] = 53 if grant['template_id'] in catalog()[1] else 2
        result[key] = rule
    return result


def apply_rules(doc):
    for key,rule in box_rules().items():
        doc['items'][key] = rule
        doc['unsupported'].pop(key,None)


def choices(state, rule):
    from rare_collection_state import catalog
    cards = catalog()[0]
    owned = {item.template_id for item in (*state.rare_items,*state.items)}
    eligible = {row['m_nItemIdArray'][0] for row in resources()['policy']['original_appearance_rewards'].values()}
    for cid in rule['card_ids']:
        times = state.rare_collection.get(str(cid),[0,0,0])
        if not times[0] or all(times) or owned.intersection(cards[cid]['goods'][1:]):
            continue
        stage = next(index for index in (1,2) if not times[index])
        eligible.add(cards[cid]['goods'][stage])
    return [grant for grant in rule['grants'] if grant['template_id'] in eligible]


def draw(store, state, rule, randbelow):
    from copy import deepcopy
    from native_purchase_store import Offer
    from native_rare_bag import deliver_reward
    pool = choices(state,rule)
    for grant in pool:
        proposed = deepcopy(state)
        offer = Offer('rare.box.capacity',grant['template_id'],grant['count'],'points',0,1)
        if grant['container']==53:
            deliver_reward(store,proposed,offer,1)
        else:
            store._offer(offer)
            store._deliver(proposed,offer,1)
    grant = pool[randbelow(len(pool))]
    return [(grant,1)], [dict(policy=MODE,candidates=len(pool),template_id=grant['template_id'])]


def worlds():
    data = resources()
    definitions = {int(row['dwNpcID']): dict(id=int(row['dwNpcID']),name=row['szName'],type=1,
        level=int(row['nLevel']),avatar_id=int(row['iAvatarID']),selectable=1) for row in data['npc_definitions']}
    routes = {int(row['iRouteId']): row for row in data['routes']}
    result = {}
    for index,(npc,rid) in enumerate(zip(merchants(),data['local_placement_routes'],strict=True)):
        route = routes[rid]
        manifest,func = result.setdefault(int(route['iMapId']),(dict(map_id=int(route['iMapId']),npcs=[],definitions={}),dict(npcs={})))
        manifest['npcs'].append(dict(instance_id=150004000+index,template_id=npc,
            position={axis:int(route['begin_'+axis]) for axis in ('x','y','z')},
            layer=int(route['begin_layer']),heading=float(route['begin_dir'])))
        manifest['definitions'][str(npc)] = definitions[npc]
        func['npcs'][str(npc)] = dict(unconditional_roots=[npc*100])
    return result
