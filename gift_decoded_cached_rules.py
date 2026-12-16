"""从完整原NPC掉落表恢复的普通池；保留语义字段，不伪造内存快照。"""
import hashlib,json,math
from pathlib import Path

SOURCE=Path(__file__).resolve().parent/'static/gifts/recovered_cached_pools_20261112.json'
SOURCE_SHA256='58134e99ec3885945175ec450368bd7315e030c4c9bf41816ee24488132a8901'
SHENJIAN_SOURCE=SOURCE.parents[1]/'mall/shenbing_shenjian_split_pool_20261119.json'
SHENJIAN_SHA256='81de681213f2fe9164df84584c4e7cc7325deb81ed745c9f88fa3adb5da9dd28'
SHENJIAN_ITEM=2491816
SHENJIAN_POOL=30202039
FIRST_PURCHASE_ITEM=9554042
FIRST_PURCHASE_POOL=401
FIRST_PURCHASE_DISPATCH=(0.800000011920929,0.20000000298023224)
LEGACY_TOOL_GIFT_POOLS={9554014:398,9554028:400,9554044:402,9554046:404}
QINGLONG_RECRUIT_GIFT=9554038
QINGLONG_RECRUIT_POOL=392
FIRST_PURCHASE_SOURCE=SOURCE.parent/'npc401_resources_20261112/pool401_decoded.json'
FIRST_PURCHASE_SHA256='85d6dc7b3306a1a9170a5cd06d4197e7e31e92cc621fe01f3eda24e1b575179b'
YULINGONG_DIRECT_POOLS = {19011: 1901, 19012: 1902, 19013: 1903, 19014: 1904, 19015: 1905, 19016: 1906, 19021: 1911, 19022: 1912, 19023: 1913, 19024: 1914, 19025: 1915, 19026: 1916, 19031: 1921, 19032: 1922, 19033: 1923, 19034: 1924, 19035: 1925, 19036: 1926, 19037: 1961, 19038: 1962, 19039: 1963, 19040: 1964, 19041: 1965, 19042: 1966, 19111: 1931, 19112: 1932, 19113: 1933, 19121: 1941, 19122: 1942, 19123: 1943, 19131: 1951, 19132: 1952, 19133: 1953, 19134: 1971}
PENDING_SPECIAL_OFFER_BOXES=frozenset((2491252,2491253))
PENDING_WELCOME_GIFT=2491234
SPECIAL_OFFER_UNAVAILABLE='special_offer_gift_drop_pending'
SPECIAL_OFFER_PURCHASE_NOTICE='礼包抽取规则暂未接通，本次未扣款。'
SPECIAL_OFFER_USE_NOTICE='礼包抽取规则暂未接通，礼包已保留。'
ZANHUA_GIFT=1801419
ZANHUA_GIFT_UNAVAILABLE='zanhua_gift_step_probability_pending'
ZANHUA_GIFT_PURCHASE_NOTICE='陌上簪花礼的递增概率规则尚待核实，本次未扣款。'
ZANHUA_GIFT_USE_NOTICE='陌上簪花礼的递增概率规则尚待核实，礼包已保留。'


def load_pools():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Decoded cached pool evidence changed')
    doc=json.loads(raw)
    if doc['schema']!='verified-decoded-cached-pools-v1':
        raise ValueError('Decoded cached pool schema mismatch')
    return {p['m_nId']:p for p in doc['pools']}


def load_shenjian_pool():
    raw=SHENJIAN_SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHENJIAN_SHA256:
        raise ValueError('Original Shenjian split pool evidence changed')
    doc=json.loads(raw)
    pool=doc['pool']
    if doc['item_template']!=SHENJIAN_ITEM or pool['m_nId']!=SHENJIAN_POOL:
        raise ValueError('Original Shenjian split pool identity changed')
    return pool


def load_first_purchase_pool():
    raw=FIRST_PURCHASE_SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=FIRST_PURCHASE_SHA256:
        raise ValueError('Original first purchase box pool evidence changed')
    return json.loads(raw)


def probability(value):
    if not math.isfinite(value)or not 0<=value<=1:
        raise ValueError('invalid_decoded_drop_probability')
    numerator,denominator=value.as_integer_ratio()
    return dict(numerator=numerator,denominator=denominator)


def compile_pool(pool,items,policies,*,item_template=None,allow_random_counts=False,conditional_bindings=None):
    parcels=pool['m_vecNpcDropParcels']
    # The ordinary bag handler rolls this item directly into inventory. Its
    # verified parcels have no NPC or pickup entity. Keep the NPC mode checks
    # for every other source of decoded drops.
    shenjian_bag_roll=(item_template==SHENJIAN_ITEM and pool['m_nId']==SHENJIAN_POOL
        and all(p['m_nEntityID']==0 for p in parcels))
    # The original 401 tooltip lists both one-item groups as rewards. The same
    # dispatch mode and parameters occur on the independently captured pool 397.
    dispatch=(pool['m_fDispatchParam1'],pool['m_fDispatchParam2'])
    direct_special_box=(YULINGONG_DIRECT_POOLS.get(item_template)==pool['m_nId']
        and dispatch==(1,0) and len(parcels)==1)
    legacy_first_purchase=(item_template==FIRST_PURCHASE_ITEM and pool['m_nId']==FIRST_PURCHASE_POOL
        and dispatch==FIRST_PURCHASE_DISPATCH)
    legacy_tool_gift=(LEGACY_TOOL_GIFT_POOLS.get(item_template)==pool['m_nId']
        and dispatch==FIRST_PURCHASE_DISPATCH and len(parcels)==1
        and len(parcels[0]['m_vecNpcDropItemGroups'])==1
        and parcels[0]['m_vecNpcDropItemGroups'][0]['m_nRound']==2)
    if (pool['m_eGroupType']!=0 or probability(pool['m_fPosibility'])!=dict(numerator=1,denominator=1)
        or pool['m_enDispatchMode']!=0 or (dispatch!=(1,1) and not legacy_first_purchase and not direct_special_box and not legacy_tool_gift)
        or pool['m_ePracticePlayType']!=-1 or pool['m_iActivityArray']or pool['is_limitplay']
        or not parcels or ((pool['m_training_nodrop']or pool['m_bNeedCheckPickCondion']) and not shenjian_bag_roll)):
        raise ValueError('unrecovered_decoded_drop_group')
    groups=[]
    for pi,parcel in enumerate(parcels):
        if (parcel['m_eDurationType']!=0 or probability(parcel['m_fPosibility'])!=dict(numerator=1,denominator=1)
            or parcel['m_enParcelType']!=0 or parcel['m_nItemGroupListId']or not parcel['m_vecNpcDropItemGroups']):
            raise ValueError('unrecovered_decoded_drop_parcel')
        for gi,group in enumerate(parcel['m_vecNpcDropItemGroups']):
            chance=probability(group['m_fPosibility']);rounds=group['m_nRound']
            # 青龙招募礼的这组保留原奖表，实际抽取轮数为零。
            minimum_rounds = 0 if (item_template, pool['m_nId'], pi, gi) == (
                QINGLONG_RECRUIT_GIFT, QINGLONG_RECRUIT_POOL, 0, 2) else 1
            if (not minimum_rounds<=rounds<=100 or any(group[f]for f in ('m_nItemListId',
                'm_bPracticePlayDeco','m_nDropCtrlId','m_iMinSvrLevel','m_iMaxSvrLevel'))or not group['m_vecNpcDropItems']):
                raise ValueError('unrecovered_decoded_item_group_control')
            bound=pool['m_bBound']or parcel['m_bBound']or group['m_bBound'];choices=[]
            for ii,node in enumerate(group['m_vecNpcDropItems']):
                kind=node['m_enType'];tid=node['m_nItemId'];count=node['m_nCount'];weight=node['m_nWeight']
                if (weight<=0 or any(node[f]for f in
                    ('m_nIndepDropCtrlId','m_nValueLevelMin','m_nValueLevelMax','m_eEquipPosition','m_eEquipType'))
                    or node['m_nExtCount']and not allow_random_counts):
                    raise ValueError('unrecovered_decoded_item_control')
                ext=node['m_nExtCount']
                if ext and (kind not in(0,1)or not 0<ext<=65535-count):
                    raise ValueError('invalid_decoded_random_quantity')
                if kind==2:
                    money=node['m_enMoneyType']
                    # 原货币节点也保留非零m_nItemId；发放类型由m_enType
                    # 决定，不能把该占位字段当成额外物品奖励或拒绝条件。
                    if money not in(0,1,3,7)or not 1<=count<2**31:
                        raise ValueError('unrecovered_decoded_wallet_reward')
                    choices.append(dict(index=ii,weight=weight,grants=[],
                                        wallet_grants=[dict(currency={0:'silver',1:'bound_silver',3:'bound_points',7:'tiankui'}[money],count=count)]))
                    continue
                if kind not in (0,1) or not 1<=count<=65535:
                    raise ValueError('unrecovered_decoded_item_control')
                if items[str(tid)]['kind']!=('normal'if kind==0 else'equipment'):
                    raise ValueError('decoded_reward_template_kind_mismatch')
                binding=policies[str(tid)]['binding'];item_bound=bound or node['m_bBound']
                if (pool['m_iBoundSvrLevel']or pool['m_iBoundSealLevel']
                    or group['m_iBoundSvrLevel']or group['m_iBoundSealLevel'])and not(item_bound or binding==2):
                    coordinate=f'{pi}:{gi}:{ii}'
                    if conditional_bindings is None or coordinate not in conditional_bindings:
                        raise ValueError('unrecovered_conditional_decoded_binding')
                    item_bound=conditional_bindings[coordinate]
                    if type(item_bound)is not bool:raise ValueError('invalid_original_description_binding')
                grant=dict(template_id=tid,count=count,bound=item_bound,binding=binding)
                if ext:grant['random_count']=ext
                choices.append(dict(index=ii,weight=weight,grants=[grant]))
            groups.append(dict(parcel_index=pi,group_index=gi,probability=chance,rounds=rounds,
                total_weight=sum(c['weight']for c in choices),choices=choices))
    if not any(g['rounds'] and g['probability']['numerator'] for g in groups):
        raise ValueError('no_active_decoded_random_reward')
    return dict(pool_id=pool['m_nId'],groups=groups)
