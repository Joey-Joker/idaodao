"""本地战牌冶炼：仅修改调用者的 State 草稿，不提交、不编码物品 union。

本地规则：wire 1/5普通100币，4定向200币，2淬炼300币，3配平200币；
0兼容本地普通。
原UI tab 0/1/2/3/4映射wire 1/5/2/4/3（forge_callback_smelt导出）；
继续回调复用待选类型/目标，5也可首次普通冶炼。3为本地金灵石配平：
至少2条已保存属性，保留ID和总档位，按确定性随机顺序在可行区间抽各条1..7档。
完整候选存pending.attributes；多项候选target_attr/value均为0，非原服算法。
普通和定向必成，淬炼把炉配置的 Rate 解释为百分比、AddLevel 解释为档数。
炉等级将表中 needScore 明确按本地累计门槛解释，不认定为原服每级升级费；
forge_level(score)供查询、forge_data和冶炼共用。普通/定向档位为1..炉等级+1，
最高7档。普通按配置权重抽取；继续时可回传同牌候选属性ID，仍随机抽取。
定向使用配置属性ID，非列表序号。options()提供水灵石页可选CommonAttrArray；
UI SetSelected读renderer.attrID，renderer从AttrID读取，宿主原样写入target_attr。
淬炼目标0按本地规则选择已保存且未满档中档位最低、属性ID最小的一条。
每牌最多保存4条。已有候选只可在同一GUID上重炼，失败保留原候选。
仅普通背包(container=2)可冶炼；本地兼容请求2/0x30映射container2，回复及
候选保留请求值。原回调能发0x30..0x33，但本地不启用其余背包。放弃不退款，
可清除已移走物品的候选。价格、模式降级和背包别名均非原服规则声明。

bonus 返回 apply_sources 可直接接受的 primary6/fight169 属性源。仅在羽林宫
active/complete上下文启用；背包2及装备页1/8中，每个原战牌槽位自动选一牌，
按已保存档位之和降序、GUID升序选择，共最多6牌。未保留候选不生效。
"""
import hashlib
import json
import random
from copy import deepcopy
from functools import cache
from pathlib import Path

from additional_attributes import definitions, normalize
from native_items import EquipmentItem
from yulingong_catalog import resources
from yulingong_state import local_progress, progress


CURRENCY = 'native_money_27'
LOCAL_COSTS = {0: 100, 1: 100, 2: 300, 3: 200, 4: 200, 5: 100}
MAX_ATTRIBUTES = 4
MAX_VALUE = 7
MAX_ROLL = 2**63 - 1


def initial():
    return dict(pending=None, items={}, roll=0)


def forge_level(score):
    """本地累计门槛：最大满足iNeedScoreToUpGrade<=总积分的配置等级。"""
    return max(int(k) for k, row in resources()['forge_levels'].items()
               if int(row['iNeedScoreToUpGrade']) <= score)


@cache
def _catalog():
    root = Path(__file__).resolve().parent
    items = json.loads((root / 'static/mall/item_catalog.json').read_text(encoding='utf8'))['items']
    tables_path = root / 'tmp/yulingong_tables.json'
    if tables_path.exists():
        tables = json.loads(tables_path.read_text(encoding='utf8'))
        war_rows = next(t['rows'] for t in tables if t['table_class'] == 'YulingongZhanpaiTable')
        attr_rows = next(t['rows'] for t in tables if t['table_class'] == 'YulingongZhanpaiAttrTable')
        attributes = {int(r['attr']['iZhanpaiAttrId']):
                      tuple(int(v) for v in r['attr']['iAddAttrId'].split(';'))
                      for r in attr_rows}
        templates = {}
        for record in war_rows:
            row = record['attr']
            tid = int(row['iZhanpaiId'])
            if tid in templates or items[str(tid)]['kind'] != 'equipment':
                raise ValueError('本地冶炼战牌模板身份错误')
            attrs = tuple(int(v) for v in row['iForgeCommonAttrId'].split(';'))
            weights = tuple(int(v) for v in row['iForgeCommonAttrIdWeight'].split(';'))
            if (len(attrs) != len(weights) or not any(weights)
                    or any(w < 0 for w in weights)
                    or any(len(attributes[a]) != MAX_VALUE for a in attrs)):
                raise ValueError('本地冶炼属性配置错误')
            templates[tid] = dict(name=items[str(tid)]['name'],
                                  slot=int(row['eZhanpaiSlotType'].rsplit('_', 1)[1]),
                                  attrs=attrs, weights=weights)
        return templates, attributes
    gear = json.loads((root / 'static/yulingong/gear_catalog.json').read_text(encoding='utf8'))
    attributes = {int(k): tuple(int(v) for v in vals) for k, vals in gear['attribute_groups'].items()}
    templates = {}
    for key, card in gear['cards'].items():
        tid = int(key)
        if tid in templates or items[str(tid)]['kind'] != 'equipment':
            raise ValueError('本地冶炼战牌模板身份错误')
        attrs = tuple(int(a) for a, _ in card['base'])
        weights = tuple(int(w) for _, w in card['base'])
        if (len(attrs) != len(weights) or not any(weights)
                or any(w < 0 for w in weights)
                or any(len(attributes[a]) != MAX_VALUE for a in attrs)):
            raise ValueError('本地冶炼属性配置错误')
        templates[tid] = dict(name=items[str(tid)]['name'], slot=int(card['slot']),
                              attrs=attrs, weights=weights)
    return templates, attributes


def _integer(value, lower, upper, name):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError('本地冶炼' + name + '错误')
    return value


def _key(value, upper, name):
    if type(value) is not str or not value.isascii() or not value.isdecimal():
        raise ValueError('本地冶炼' + name + '错误')
    number = _integer(int(value), 1, upper, name)
    if str(number) != value:
        raise ValueError('本地冶炼' + name + '错误')
    return number


def validate_forge(value):
    """校验Bacon管理的可选local.forge存档，不修改传入数据。"""
    if type(value) is not dict or value.keys() != {'pending', 'items', 'roll'}:
        raise ValueError('本地冶炼存档字段错误')
    _integer(value['roll'], 0, MAX_ROLL, '轮次')
    if type(value['items']) is not dict:
        raise ValueError('本地冶炼物品记录错误')
    pending = value['pending']
    if not value['items'] and pending is None:
        return
    templates, _ = _catalog()
    known_attrs = {a for row in templates.values() for a in row['attrs']}
    for guid, attrs in value['items'].items():
        _key(guid, 2**64 - 1, 'GUID')
        if type(attrs) is not dict or not 1 <= len(attrs) <= MAX_ATTRIBUTES:
            raise ValueError('本地冶炼属性数量错误')
        for attr, tier in attrs.items():
            if _key(attr, 2**31 - 1, '属性ID') not in known_attrs:
                raise ValueError('本地冶炼属性不在战牌配置中')
            _integer(tier, 1, MAX_VALUE, '属性档位')
    if pending is not None:
        if type(pending) is not dict:
            raise ValueError('本地冶炼待选字段错误')
        fields = {'guid', 'bag_type', 'bag_pos', 'forge_type', 'target_attr', 'value'}
        if pending.get('forge_type') == 3:
            fields.add('attributes')
        if pending.keys() != fields:
            raise ValueError('本地冶炼待选字段错误')
        _integer(pending['guid'], 1, 2**64 - 1, '待选GUID')
        _bag(pending['bag_type'])
        _integer(pending['bag_pos'], 0, 65535, '位置')
        _mode(pending['forge_type'])
        if pending['forge_type'] == 3:
            _integer(pending['target_attr'], 0, 0, '配平目标')
            _integer(pending['value'], 0, 0, '配平单项档位')
            attrs = pending['attributes']
            if type(attrs) is not dict or not 2 <= len(attrs) <= MAX_ATTRIBUTES:
                raise ValueError('本地配平至少需要2条已保存属性，最多4条')
            for tier in attrs.values():
                _integer(tier, 1, MAX_VALUE, '配平档位')
            saved = value['items'].get(str(pending['guid']), {})
            if attrs.keys() != saved.keys() or sum(attrs.values()) != sum(saved.values()):
                raise ValueError('本地配平必须保留已保存属性ID和总档位')
        else:
            if type(pending['target_attr']) is not int or pending['target_attr'] not in known_attrs:
                raise ValueError('本地冶炼待选属性错误')
            _integer(pending['value'], 1, MAX_VALUE, '待选档位')
        if value['roll'] == 0:
            raise ValueError('本地冶炼待选缺少轮次')


def _bag(value):
    if type(value) is not int or value not in (2, 0x30):
        raise ValueError('本地冶炼仅支持普通背包，bag_type可用2或0x30')
    return 2


def _mode(value):
    _integer(value, 0, 255, '操作类型')
    if value not in LOCAL_COSTS:
        raise ValueError('【本地规则】此冶炼模式未支持；1/5普通100币，4定向200币，'
                         '2淬炼300币，3金灵石配平200币，0兼容普通')
    return value


def _item(proposed, req):
    bag = _bag(req['bag_type'])
    pos = _integer(req['bag_pos'], 0, 65535, '位置')
    found = [i for i in proposed.items if (i.container, i.position) == (bag, pos)]
    if len(found) != 1:
        raise ValueError('本地冶炼位置没有唯一物品')
    item = found[0]
    if type(item) is not EquipmentItem or item.template_id not in _catalog()[0]:
        raise ValueError('本地冶炼只接受真实战牌装备，不接受战牌礼包或材料')
    return item


def _source(attr, value):
    source = normalize(_catalog()[1][attr][value - 1], source_kind='local_yulingong_smelter')
    if source['unresolved_nonzero']:
        raise ValueError('本地战牌属性无法合成战斗数值')
    return source


@cache
def _attribute_name(attr):
    source = _source(attr, 1)
    primary = ('力道', '根骨', '气劲', '身法', '洞察', '韧劲')
    labels = {int(row['Id']) - 1: row['m_Desc']
              for row in definitions().values() if row.get('m_Desc')}
    labels.update({0: '气血', 1: '内息'})
    names = [name for name, amount in zip(primary, source['primary']) if amount]
    names.extend(labels.get(index, f'属性{attr}')
                 for index, amount in enumerate(source['fight']) if amount)
    return '、'.join(dict.fromkeys(names)) or f'属性{attr}'


def options(state, req):
    """只读选择数据；宿主可将返回值交给原UI水灵石页的SetOriginData。

    本地AttrValue显示档位，并非原始战斗数值；实际加成由bonus合成。
    CommonAttrArray的AttrID是本地采用的配置ID，不能用列表index替代。
    """
    item = _item(state, req)
    saved = local_progress(state.travel)['forge']['items'].get(str(item.guid), {})
    attrs = [a for a in _catalog()[0][item.template_id]['attrs']
             if len(saved) < MAX_ATTRIBUTES or str(a) in saved]
    return dict(SmeltType=3, CommonAttrArray=[
        dict(AttrID=a, AttrName=f'【本地】{_attribute_name(a)}（档位）',
             AttrValue=saved.get(str(a), 0), AttrQuenchTimes=0,
             AttrValueMin=1, AttrValueMax=MAX_VALUE) for a in attrs],
        message='【本地规则】水灵石页选择属性后定向冶炼，按属性ID而非序号发送；'
                '每次200飞羽币。数值为本地档位，保留后在羽林宫内每槽自动择一牌生效。')


def panel_snapshot(state):
    """只读GM面板数据；currency为飞羽币余额，GUID全部使用十进制字符串。"""
    forge = local_progress(state.travel)['forge']
    templates = _catalog()[0]
    score = progress(state.travel)['forge_total_score']
    items = []
    for item in sorted(state.items, key=lambda item: item.position):
        if (type(item) is not EquipmentItem or item.container != 2
                or item.template_id not in templates):
            continue
        items.append(dict(
            guid=str(item.guid), bag_pos=item.position, name=templates[item.template_id]['name'],
            template_id=item.template_id,
            attributes=dict(forge['items'].get(str(item.guid), {})),
            options=options(state, dict(bag_type=2, bag_pos=item.position))['CommonAttrArray']))
    pending = deepcopy(forge['pending'])
    if pending is not None:
        pending['guid'] = str(pending['guid'])
    return dict(forge_level=forge_level(score), forge_score=score,
                currency=state.wallets.get(CURRENCY, 0),
                costs={str(mode): LOCAL_COSTS[mode] for mode in (1, 5, 2, 4, 3)},
                items=items, pending=pending)


def smelt(proposed, req):
    """req沿用解码字段；返回fields/提示/costs，外层负责锁、receipt和commit。

    需要调用者先初始化travel.yulingong.local；fields包含ret/is_success/
    item_guid/bag_type/bag_pos/forge_type/target_attr/result_value。
    """
    item = _item(proposed, req)
    mode = _mode(req['forge_type'])
    target = _integer(req['target_attr'], 0, 2**31 - 1, '目标属性')
    forge = proposed.travel['yulingong']['local']['forge']
    pending = forge['pending']
    if pending is not None and pending['guid'] != item.guid:
        raise ValueError('请先保留或放弃另一块战牌的待选结果')
    saved = forge['items'].get(str(item.guid), {})
    definition = _catalog()[0][item.template_id]
    if mode == 3:
        if not 2 <= len(saved) <= MAX_ATTRIBUTES:
            raise ValueError('【本地规则】金灵石配平需要当前战牌至少2条已保存属性')
        if target:
            raise ValueError('【本地规则】金灵石配平整组属性，目标属性请传0')
    if mode in (0, 1, 5):
        if target and (pending is None or target != pending['target_attr']):
            raise ValueError('普通冶炼目标传0；继续仅可回传同牌候选属性ID，定向请用模式4')
        target = 0
    if mode == 2 and not target:
        choices = [(v, int(a)) for a, v in saved.items() if v < MAX_VALUE]
        if not choices:
            raise ValueError('淬炼需要已保留且未满7档的属性')
        target = min(choices)[1]
    if target and target not in definition['attrs']:
        raise ValueError('目标属性不属于该战牌的普通冶炼配置')
    if mode == 4 and not target:
        choices = options(proposed, req)['CommonAttrArray']
        raise ValueError('【本地规则】定向请选择属性ID（非序号），每次200飞羽币；可选ID：'
                         + '、'.join(str(a['AttrID']) for a in choices))
    if target and str(target) not in saved and len(saved) >= MAX_ATTRIBUTES:
        raise ValueError('本地战牌最多保留4条属性，请选择已有属性重炼')
    if mode == 2 and (str(target) not in saved or saved[str(target)] >= MAX_VALUE):
        raise ValueError('淬炼需要已保留且未满7档的属性')
    roll = _integer(forge['roll'] + 1, 1, MAX_ROLL, '轮次')
    cost = LOCAL_COSTS[mode]
    balance = proposed.wallets.get(CURRENCY, 0)
    if balance < cost:
        raise ValueError(f'本地冶炼需要{cost}飞羽币')
    score = proposed.travel['yulingong']['forge_total_score']
    levels = resources()['forge_levels']
    level = forge_level(score)
    config = levels[str(level)]
    seed = f'local-yulingong-smelter-v1:{roll}:{item.guid}:{mode}:{target}'
    rng = random.Random(int.from_bytes(hashlib.sha256(seed.encode()).digest(), 'big'))
    if not target and mode != 3:
        candidates = [(a, w) for a, w in zip(definition['attrs'], definition['weights'])
                      if w and (len(saved) < MAX_ATTRIBUTES or str(a) in saved)]
        target = rng.choices([a for a, _ in candidates], [w for _, w in candidates])[0]
    success = mode != 2 or rng.randrange(100) < int(config['iForgeCuiLianRate'])
    attributes = None
    if mode == 3:
        order = sorted(saved, key=int)
        rng.shuffle(order)
        remaining = sum(saved.values())
        attributes = {}
        for index, attr in enumerate(order):
            slots_left = len(order) - index - 1
            tier = rng.randint(max(1, remaining - MAX_VALUE * slots_left),
                               min(MAX_VALUE, remaining - slots_left))
            attributes[attr] = tier
            remaining -= tier
        attributes = {a: attributes[a] for a in sorted(attributes, key=int)}
        target, value = 0, 0
        for attr, tier in attributes.items():
            if int(attr) not in definition['attrs']:
                raise ValueError('本地配平属性不属于当前战牌')
            _source(int(attr), tier)
    elif mode == 2:
        value = min(MAX_VALUE, saved[str(target)] + int(config['iForgeCuiLianAddLevel']))
        if not success:
            value = saved[str(target)]
    else:
        value = rng.randint(1, min(MAX_VALUE, level + 1))
    if attributes is None:
        _source(target, value)
    candidate = dict(guid=item.guid, bag_type=req['bag_type'], bag_pos=item.position,
                     forge_type=mode, target_attr=target, value=value)
    if attributes is not None:
        candidate['attributes'] = attributes
    result = dict(fields=dict(ret=0, is_success=int(success), item_guid=item.guid,
                              bag_type=req['bag_type'], bag_pos=item.position, forge_type=mode,
                              target_attr=target, result_value=value),
                  message=(f'【本地规则】已扣{cost}飞羽币；候选属性{target}第{value}档，待保留或放弃。'
                           if success else f'【本地规则】淬炼未成功，已扣{cost}飞羽币；原属性和待选结果保留。'),
                  costs={CURRENCY: cost}, forge_level=level)
    if attributes is not None:
        details = '、'.join(f'{a}第{v}档' for a, v in attributes.items())
        result['message'] = (f'【本地规则】金灵石配平已扣{cost}飞羽币；总档位'
                             f'{sum(attributes.values())}不变，候选{details}；待整组保留或放弃。')
    proposed.wallets[CURRENCY] = balance - cost
    forge['roll'] = roll
    if success:
        forge['pending'] = candidate
    return result


def save(proposed, req):
    """is_save为解码的bool或0/1；放弃只清候选，保留还校验当前位置GUID。"""
    bag = req['bag_type']
    container = _bag(bag)
    pos = _integer(req['bag_pos'], 0, 65535, '位置')
    keep = req['is_save']
    if type(keep) not in (bool, int) or keep not in (0, 1):
        raise ValueError('本地冶炼保留标记错误')
    forge = proposed.travel['yulingong']['local']['forge']
    pending = forge['pending']
    if pending is None or (_bag(pending['bag_type']), pending['bag_pos']) != (container, pos):
        raise ValueError('此位置没有本地冶炼待选结果')
    attrs = None
    if keep:
        item = _item(proposed, req)
        if item.guid != pending['guid']:
            raise ValueError('待选战牌GUID与当前位置物品不符')
        if pending['forge_type'] == 3:
            attrs = dict(pending['attributes'])
        else:
            attrs = dict(forge['items'].get(str(item.guid), {}))
            attrs[str(pending['target_attr'])] = pending['value']
        if len(attrs) > MAX_ATTRIBUTES:
            raise ValueError('本地战牌最多保留4条属性')
        for attr, tier in attrs.items():
            if int(attr) not in _catalog()[0][item.template_id]['attrs']:
                raise ValueError('待选属性不属于当前战牌')
            _source(int(attr), tier)
    result = dict(fields=dict(ret=0, item_guid=pending['guid'], bag_type=bag, bag_pos=pos,
                              is_save=int(keep)),
                  message='【本地规则】冶炼属性已保留，羽林宫内按每槽一牌生效。' if keep
                          else '【本地规则】已放弃候选；原属性保留，冶炼费用不返还。')
    if keep:
        forge['items'][str(pending['guid'])] = attrs
    forge['pending'] = None
    return result


def bonus(state, active_context):
    """纯属性源；主线程将返回值加入apply_sources一次，再同步角色属性/上限。"""
    result = dict(source_key='local_yulingong_smelter', source_kind='local_yulingong_smelter',
                  primary=[0] * 6, fight=[0] * 169, explicit_rating=0, explicit_pve_rating=0,
                  unresolved_nonzero=[], active_guids=[], policy='local-held-best-per-slot-six')
    local = state.travel.get('yulingong', {}).get('local')
    if (not local or not active_context or 'yulingong' not in active_context
            or active_context['phase'] not in ('active', 'complete')):
        return result
    saved = local['forge']['items']
    if not saved:
        return result
    templates = _catalog()[0]
    selected = {}
    for item in (*state.items, *state.equipped):
        if (type(item) is not EquipmentItem or item.container not in (1, 2, 8)
                or item.template_id not in templates or str(item.guid) not in saved):
            continue
        attrs = saved[str(item.guid)]
        slot = templates[item.template_id]['slot']
        rank = (-sum(attrs.values()), item.guid)
        if slot not in selected or rank < selected[slot][0]:
            selected[slot] = (rank, item, attrs)
    for slot in sorted(selected):
        _, item, attrs = selected[slot]
        result['active_guids'].append(item.guid)
        for attr, value in attrs.items():
            if int(attr) not in templates[item.template_id]['attrs']:
                raise ValueError('本地战牌已保存属性与真实模板不符')
            source = _source(int(attr), value)
            for key in ('primary', 'fight'):
                for index, amount in enumerate(source[key]):
                    result[key][index] += amount
            for key in ('explicit_rating', 'explicit_pve_rating'):
                result[key] += source[key]
    return result
