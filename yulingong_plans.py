"""羽林宫本地三套真实 GUID 配装；只改 State 草稿，不提交、不移动物品。

initial() -> {selected:None, entries:{}, shared_snapshot:None}，可选 local.plans。
save(proposed, plan_slot, slots=None, name=None)，load/rename/delete/share 使用
本地 plan_slot=1..3。slots 为 {'card:1':'GUID', 'active:1':'GUID', ...}；
card:1..6、active:1、exclusive:1..3、common:1..3，每位一件且一套内 GUID
唯一；不同方案可引用同一物品。None 捕获现有 smelter 排序的自动战牌选择，
不自动选择羽符；空字典为显式空装。保存当前选中槽会更新其选择，宿主需刷新。

entries 的每项为 {name, slots}，slot 值 {guid,template_id,storage,container,
position}；storage 为 items/equipped，GUID 使用规范 uint64 十进制字符串。
保存/加载整套校验真实物品、永久性、原始战牌槽及羽符兼容性；加载发现缺失、
换模板、移动或引用冶炼待选物品时整笔拒绝。所有操作均不改普通角色装备页。
share 保存独立只读 JSON 快照；没有从分享导入/装配接口，删除不改历史分享。
referenced_guids(travel) 提供引用清单，是否保护销毁由宿主既有规则决定。
apply(proposed, operation, req) 分派五种动作；原 save/load/rename/delete/share
签名不变。req 必须含 plan_slot，save 可带 slots/name，rename 必须带 name。

sources(state, context, *, plan_slot=None) -> gear.sources 同形结果，另附
active_guids/card_guids/yufu_guids/selection/invalid。只在 active/complete 羽林宫
生效；已选 GUID 在允许的背包/装备页移动时属性跟随真实物品；缺失、换模板、
移出允许存储等引用不给属性，并在 invalid 和 details 显式列出。不回退到其他
物品/方案；主动羽符失效时依赖它的辅助羽符也失效。load 仍严格检查保存锚点。
未选方案时按每战牌槽已保留冶炼档位
总和降序、GUID 升序选择（无冶炼记录视作0），羽符须明确配置。此入口同时
合成所选 gear 与已保留 forge 属性，宿主用它替换旧 smelter.bonus，不能再叠加
自动选牌。返回 sources 交 apply_sources 一次，再 gear.apply_multipliers 一次；
成长、印记等由宿主继续合成。已选装备正冶炼时属性只读旧保留值，不采纳候选。

panel_snapshot(state, profile=None) 只读返回三套 entries、selected、share 快照、
equipment_slots、available_items、automatic_slots；各方案列出 current_slots、
invalid、moved_slots、pending_guids 和 load_enabled/reason。候选物品标明当前
定位及可用装备位；冶炼待选物品仍列出但不可保存。传入 profile 才附 rating。

rating(profile) -> {zhanli,policy,basis,instance,scope,local_rules}，输入为实际
已合成 primary/fight；无 _yulingong_local 的世界属性返回 instance=None、
scope=world，有有效 marker 则返回真实 instance、scope=yulingong。完全不读
_ratings/_rating_basis。按部署小目录保留的 YulingongZhanliTable 24行字段，以现有
wire_precision 还原数值单位后精确加权，最后统一向下取整，负总值记0，溢出
int32 拒绝。这是明确本地线性计分，不声称原服公式；不新建 local.zhanli。
当前显示及 season.observe 的最高值必须由宿主统一使用本入口返回的 zhanli。

证据：static/yulingong/local_feature_coverage_20261128.json features.plans_zhanli；
yulingong_gear.sources、yulingong_smelter.bonus；static/yulingong/zhanli_catalog.json
保留原表字段、source SHA 与本地 policy，运行时不依赖 tmp 整表。
不编码未知 stPlan_data/stAttr 原生包。共享存档白名单/版本、场景和孔位解锁、
事务锁、回执、profile 更新及赛季观察由宿主接线。业务拒绝 ValueError；
OSError 原样传播。方案不再保存/恢复印记和 final，不触碰奖励或通关纪录。
"""
from copy import copy, deepcopy
from decimal import Decimal, ROUND_FLOOR, localcontext
from functools import cache
import json
from pathlib import Path

from additional_attributes import definitions
from native_attribute_units import wire_precision
from native_items import EquipmentItem
import yulingong_gear as gear
import yulingong_smelter as smelter
from yulingong_state import ensure_local, local_progress


MAX_PLANS = 3
MAX_NAME_LENGTH = 32
SLOTS = (*(f'card:{i}' for i in range(1, 7)), 'active:1',
         *(f'exclusive:{i}' for i in range(1, 4)),
         *(f'common:{i}' for i in range(1, 4)))
RATING_POLICY = 'local-yulingong-table-native-units-linear-floor-once-v1'
_ANCHOR_FIELDS = {'guid', 'template_id', 'storage', 'container', 'position'}
_RATING_ATTRS = {
    'MaxHP': 'MAX_HP', 'WaigongAtkMin': 'WAIGONG_ATK_MIN',
    'WaigongAtkMax': 'WAIGONG_ATK_MAX', 'NeigongAtkMin': 'NEIGONG_ATK_MIN',
    'NeigongAtkMax': 'NEIGONG_ATK_MAX', 'WaigongDef': 'WAIGONG_DEF',
    'NeigongDef': 'NEIGONG_DEF', 'SnowAtk': 'SNOW_ATK', 'ThunderAtk': 'THUNDER_ATK',
    'SunshineAtk': 'SUNSHINE_ATK', 'SnowDef': 'SNOW_DEF', 'ThunderDef': 'THUNDER_DEF',
    'SunshineDef': 'SUNSHINE_DEF', 'HitRate': 'HIT_RATE', 'EvadeRate': 'EVADE_RATE',
    'CritRate': 'CRIT_RATE', 'CritMultiple': 'CRIT_MULTIPLE',
    'RisistCritRate': 'RISIST_CRIT_RATE', 'DmgEnhanceLvl': 'DMG_ENHANCE_LVL',
    'NeigongAvoidDmgLvl': 'NEIGONG_AVOID_DMG_LVL', 'ExtraAtkMin': 'EXTRA_ATK_MIN',
    'ExtraAtkMax': 'EXTRA_ATK_MAX', 'ExtraDef': 'EXTRA_DEF',
}


def initial():
    return dict(selected=None, entries={}, shared_snapshot=None)


def _plan_key(slot):
    if type(slot) is not int or not 1 <= slot <= MAX_PLANS:
        raise ValueError('本地方案编号必须为1..3整数')
    return str(slot)


def _guid(value):
    if (type(value) is not str or not value.isascii() or not value.isdecimal()
            or not 1 <= int(value) < 2**64 or str(int(value)) != value):
        raise ValueError('本地方案 GUID 必须为规范十进制 uint64 字符串')
    return int(value)


def _name(name):
    if (type(name) is not str or not 1 <= len(name) <= MAX_NAME_LENGTH
            or name != name.strip() or not name.isprintable()):
        raise ValueError('本地方案名称须为1..32个可显示字符，首尾不能为空白')


def _slot_template(slot, template_id):
    if type(slot) is not str or slot not in SLOTS:
        raise ValueError('本地方案装备位不存在')
    if type(template_id) is not int or not 1 <= template_id < 2**32:
        raise ValueError('本地方案装备模板错误')
    cat = gear.catalog()
    if slot.startswith('card:'):
        row = cat['cards'].get(str(template_id))
        if row is None or row['slot'] != int(slot.split(':')[1]):
            raise ValueError('真实战牌与方案装备位不匹配')
    else:
        row = cat['yufu'].get(str(template_id))
        if row is None or row['kind'] != slot.split(':')[0]:
            raise ValueError('真实羽符与方案装备位不匹配')


def _validate_entry(entry):
    if type(entry) is not dict or entry.keys() != {'name', 'slots'}:
        raise ValueError('本地配装方案字段错误')
    _name(entry['name'])
    slots = entry['slots']
    if type(slots) is not dict or len(slots) > len(SLOTS):
        raise ValueError('本地配装方案装备位错误')
    seen = set()
    for slot, record in slots.items():
        if type(record) is not dict or record.keys() != _ANCHOR_FIELDS:
            raise ValueError('本地方案真实物品定位字段错误')
        guid = _guid(record['guid'])
        if guid in seen:
            raise ValueError('同一 GUID 不能跨装备位重复引用')
        seen.add(guid)
        _slot_template(slot, record['template_id'])
        storage, container, position = record['storage'], record['container'], record['position']
        if (type(container) is not int or type(position) is not int
                or storage not in ('items', 'equipped')
                or storage == 'items' and (container != 2 or not 0 <= position <= 65535)
                or storage == 'equipped' and (container not in (1, 8) or not 0 <= position <= 50)):
            raise ValueError('本地方案背包或装备页定位错误')


def validate_plans(value):
    """持久化边界校验；旧物品可以缺失，实际持有/移动只在加载和合成时校验。"""
    if type(value) is not dict or value.keys() != {'selected', 'entries', 'shared_snapshot'}:
        raise ValueError('本地方案存档字段错误')
    entries = value['entries']
    if type(entries) is not dict or entries.keys() - {'1', '2', '3'}:
        raise ValueError('本地方案只允许1..3三套')
    if value['selected'] is not None and _plan_key(value['selected']) not in entries:
        raise ValueError('本地方案已选编号不存在')
    for entry in entries.values():
        _validate_entry(entry)
    shared = value['shared_snapshot']
    if shared is not None:
        if (type(shared) is not dict
                or shared.keys() != {'plan_slot', 'plan', 'read_only', 'local_rules'}
                or shared['read_only'] is not True or shared['local_rules'] is not True):
            raise ValueError('本地分享必须为只读快照')
        _plan_key(shared['plan_slot'])
        _validate_entry(shared['plan'])


def info(travel):
    return deepcopy(local_progress(travel).get('plans', initial()))


def referenced_guids(travel):
    return tuple(sorted({_guid(row['guid']) for entry in info(travel)['entries'].values()
                         for row in entry['slots'].values()}))


def _bind(state, slots, *, check_pending):
    if type(slots) is not dict or len(slots) > len(SLOTS):
        raise ValueError('本地方案装备位必须为 GUID 字典')
    bound = {}
    seen = set()
    pending = local_progress(state.travel)['forge']['pending']
    for slot, key in slots.items():
        guid = _guid(key)
        if guid in seen:
            raise ValueError('同一 GUID 不能跨装备位重复引用')
        seen.add(guid)
        matches = [(storage, item) for storage, items in
                   (('items', state.items), ('equipped', state.equipped))
                   for item in items if item.guid == guid]
        if len(matches) != 1:
            raise ValueError('本地方案引用的真实 GUID 已丢失或不唯一')
        storage, item = matches[0]
        if (type(item) is not EquipmentItem or item.expire_time or item.expire_duration
                or item.lingshi is not None or item.wenxin is not None or item.use_count):
            raise ValueError('本地方案只接受永久真实战牌和羽符装备')
        _slot_template(slot, item.template_id)
        if check_pending and pending is not None and pending['guid'] == guid:
            raise ValueError('请先处理方案引用物品的冶炼待选候选')
        bound[slot] = dict(guid=key, template_id=item.template_id, storage=storage,
                           container=item.container, position=item.position)
    _validate_entry(dict(name='校验', slots=bound))
    cards = [r['guid'] for s, r in bound.items() if s.startswith('card:')]
    yufu = [r['guid'] for s, r in bound.items() if not s.startswith('card:')]
    gear.sources(state, cards, yufu)  # 一并执行现有羽符数量/兼容性及真实属性契约。
    return bound


def automatic_slots(state):
    """兼容原冶炼每槽排序；普通角色物品与装备页均不变。"""
    saved = local_progress(state.travel)['forge']['items']
    cards = gear.catalog()['cards']
    selected = {}
    for item in (*state.items, *state.equipped):
        if (type(item) is not EquipmentItem or item.container not in (1, 2, 8)
                or item.expire_time or item.expire_duration or item.lingshi is not None
                or item.wenxin is not None or item.use_count or str(item.template_id) not in cards):
            continue
        slot = f"card:{cards[str(item.template_id)]['slot']}"
        rank = (-sum(saved.get(str(item.guid), {}).values()), item.guid)
        if slot not in selected or rank < selected[slot][0]:
            selected[slot] = (rank, str(item.guid))
    return {slot: selected[slot][1] for slot in SLOTS if slot in selected}


def _entry(state, plan_slot, *, check_pending):
    key = _plan_key(plan_slot)
    saved = info(state.travel)['entries']
    if key not in saved:
        raise ValueError('本地方案尚未保存')
    entry = saved[key]
    current = _bind(state, {slot: row['guid'] for slot, row in entry['slots'].items()},
                    check_pending=check_pending)
    if current != entry['slots']:
        raise ValueError('方案物品已移动或模板已变化，请重新保存整套方案')
    return entry


def _allowed_location(storage, item):
    return (storage == 'items' and item.container == 2 and 0 <= item.position <= 65535
            or storage == 'equipped' and item.container in (1, 8) and 0 <= item.position <= 50)


def _live_entry(state, entry):
    """持续读取只跟随真实 GUID；保存时的定位锚点不限制普通背包操作。"""
    bound, invalid = {}, []
    messages = {
        'missing': '真实物品已不存在',
        'ambiguous_guid': '真实 GUID 不唯一',
        'template_changed': '真实物品类型或模板已变化',
        'not_permanent': '真实物品不再是永久无扩展装备',
        'disallowed_storage': '真实物品已移出允许的背包或装备页',
        'active_yufu_required': '所需主动羽符已失效',
        'incompatible_yufu': '与当前主动羽符不兼容',
    }

    def reject(slot, record, reason):
        invalid.append(dict(kind='invalid', slot=slot, guid=record['guid'],
                            template_id=record['template_id'], reason=reason,
                            message=messages[reason]))

    for slot in SLOTS:
        if slot not in entry['slots']:
            continue
        record = entry['slots'][slot]
        guid = _guid(record['guid'])
        matches = [(storage, item) for storage, items in
                   (('items', state.items), ('equipped', state.equipped))
                   for item in items if item.guid == guid]
        if len(matches) != 1:
            reject(slot, record, 'missing' if not matches else 'ambiguous_guid')
            continue
        storage, item = matches[0]
        if type(item) is not EquipmentItem or item.template_id != record['template_id']:
            reject(slot, record, 'template_changed')
        elif (item.expire_time or item.expire_duration or item.lingshi is not None
              or item.wenxin is not None or item.use_count):
            reject(slot, record, 'not_permanent')
        elif not _allowed_location(storage, item):
            reject(slot, record, 'disallowed_storage')
        else:
            bound[slot] = dict(record, storage=storage, container=item.container, position=item.position)
    cat = gear.catalog()
    active = (cat['yufu'][str(bound['active:1']['template_id'])]
              if 'active:1' in bound else None)
    for slot, record in list(bound.items()):
        if not slot.startswith(('exclusive:', 'common:')):
            continue
        row = cat['yufu'][str(record['template_id'])]
        reason = ('active_yufu_required' if active is None else
                  'incompatible_yufu' if row['compatible_groups']
                  and active['active_group'] not in row['compatible_groups'] else None)
        if reason is not None:
            reject(slot, record, reason)
            del bound[slot]
    invalid.sort(key=lambda row: SLOTS.index(row['slot']))
    return bound, invalid


def save(proposed, plan_slot, slots=None, name=None):
    key = _plan_key(plan_slot)
    value = info(proposed.travel)
    if name is None:
        name = value['entries'][key]['name'] if key in value['entries'] else f'方案{plan_slot}'
    _name(name)
    selection = automatic_slots(proposed) if slots is None else slots
    entry = dict(name=name, slots=_bind(proposed, selection, check_pending=True))
    value['entries'][key] = entry
    ensure_local(proposed.travel)['plans'] = value
    return dict(plan_slot=plan_slot, plan=deepcopy(entry), message='本地规则：真实 GUID 配装方案已保存。')


def load(proposed, plan_slot):
    entry = _entry(proposed, plan_slot, check_pending=True)
    value = info(proposed.travel)
    value['selected'] = plan_slot
    ensure_local(proposed.travel)['plans'] = value
    return dict(plan_slot=plan_slot, plan=deepcopy(entry), message='本地规则：已切换羽林宫配装，普通装备未移动。')


def rename(proposed, plan_slot, name):
    key = _plan_key(plan_slot)
    _name(name)
    value = info(proposed.travel)
    if key not in value['entries']:
        raise ValueError('本地方案尚未保存')
    value['entries'][key]['name'] = name
    ensure_local(proposed.travel)['plans'] = value
    return dict(plan_slot=plan_slot, name=name, message='本地规则：方案已改名。')


def delete(proposed, plan_slot):
    key = _plan_key(plan_slot)
    value = info(proposed.travel)
    if key not in value['entries']:
        raise ValueError('本地方案尚未保存')
    del value['entries'][key]
    if value['selected'] == plan_slot:
        value['selected'] = None
    ensure_local(proposed.travel)['plans'] = value
    return dict(plan_slot=plan_slot, message='本地规则：方案已删除；未选择方案时沿用自动选牌。')


def share(proposed, plan_slot):
    key = _plan_key(plan_slot)
    value = info(proposed.travel)
    if key not in value['entries']:
        raise ValueError('本地方案尚未保存')
    snapshot = dict(plan_slot=plan_slot, plan=deepcopy(value['entries'][key]),
                    read_only=True, local_rules=True)
    value['shared_snapshot'] = snapshot
    ensure_local(proposed.travel)['plans'] = value
    return deepcopy(snapshot)


def apply(proposed, operation, req):
    """GM 动作纯分派；事务、回执、场景及 profile 刷新归宿主。"""
    allowed = {'save': {'plan_slot', 'slots', 'name'},
               'load': {'plan_slot'}, 'rename': {'plan_slot', 'name'},
               'delete': {'plan_slot'}, 'share': {'plan_slot'}}
    if type(operation) is not str or operation not in allowed:
        raise ValueError('本地方案动作不存在')
    required = {'plan_slot', 'name'} if operation == 'rename' else {'plan_slot'}
    if type(req) is not dict or not required <= req.keys() or req.keys() - allowed[operation]:
        raise ValueError('本地方案动作参数错误')
    if operation == 'save':
        result = save(proposed, req['plan_slot'], req.get('slots'), req.get('name'))
    elif operation == 'rename':
        result = rename(proposed, req['plan_slot'], req['name'])
    else:
        result = {'load': load, 'delete': delete, 'share': share}[operation](proposed, req['plan_slot'])
    return dict(result, operation=operation, local_rules=True)


def panel_snapshot(state, profile=None):
    """只读当前定位和身份资格；宿主显示 invalid，并在事务内再次执行动作校验。"""
    value = info(state.travel)
    pending = local_progress(state.travel)['forge']['pending']
    result = dict(selected=value['selected'], entries={},
                  shared_snapshot=value['shared_snapshot'], equipment_slots=list(SLOTS),
                  available_items=[], automatic_slots=automatic_slots(state), local_rules=True)
    for number in range(1, MAX_PLANS + 1):
        key = str(number)
        entry = value['entries'].get(key)
        current, invalid = _live_entry(state, entry) if entry is not None else ({}, [])
        moved = [slot for slot in current if current[slot] != entry['slots'][slot]]
        pending_guids = [row['guid'] for row in current.values()
                         if pending is not None and _guid(row['guid']) == pending['guid']]
        reason = ('方案尚未保存' if entry is None else '方案含失效引用' if invalid else
                  '物品定位已变化，请重新保存' if moved else
                  '请先处理冶炼待选候选' if pending_guids else '')
        result['entries'][key] = dict(plan_slot=number, saved=entry is not None,
            name=entry['name'] if entry is not None else f'方案{number}',
            slots=entry['slots'] if entry is not None else {}, current_slots=current,
            invalid=invalid, moved_slots=moved, pending_guids=pending_guids,
            selected=value['selected'] == number, load_enabled=not reason, reason=reason)
    cat = gear.catalog()
    for storage, items in (('items', state.items), ('equipped', state.equipped)):
        for item in items:
            if (type(item) is not EquipmentItem or not _allowed_location(storage, item)
                    or item.expire_time or item.expire_duration or item.lingshi is not None
                    or item.wenxin is not None or item.use_count):
                continue
            tid = str(item.template_id)
            if tid in cat['cards']:
                row = cat['cards'][tid]
                slots = [f"card:{row['slot']}"]
            elif tid in cat['yufu']:
                row = cat['yufu'][tid]
                slots = [slot for slot in SLOTS if slot.startswith(row['kind'] + ':')]
            else:
                continue
            blocked = pending is not None and pending['guid'] == item.guid
            result['available_items'].append(dict(item_guid=str(item.guid),
                template_id=item.template_id, name=row['name'], storage=storage,
                bag_type=item.container, bag_pos=item.position, slots=slots,
                selectable=not blocked, reason='请先处理冶炼待选候选' if blocked else ''))
    if profile is not None:
        result['rating'] = rating(profile)
    return result


def _active_context(context):
    return bool(context and 'yulingong' in context and context['phase'] in ('active', 'complete'))


def active_equipment(state):
    if not _active_context(state.travel.get('instance')):
        return {}
    bound, _, _ = _effective_bindings(state)
    return bound


def _effective_bindings(state, plan_slot=None):
    plans = info(state.travel)
    selected = plans['selected'] if plan_slot is None else plan_slot
    if selected is None:
        return _bind(state, automatic_slots(state), check_pending=False), [], 'automatic'
    key = _plan_key(selected)
    if key not in plans['entries']:
        raise ValueError('本地方案尚未保存')
    bound, invalid = _live_entry(state, plans['entries'][key])
    return bound, invalid, selected


def sources(state, context, *, plan_slot=None):
    """合成已选 gear + 同 GUID 已保留 forge；宿主勿再追加 smelter.bonus。"""
    result = dict(sources=[], multipliers=dict(max_hp_bp=0, attack_bp=0), details=[],
                  active_guids=[], card_guids=[], yufu_guids=[], selection=None,
                  invalid=[], local_rules=True)
    if not _active_context(context):
        return result
    bound, result['invalid'], result['selection'] = _effective_bindings(state, plan_slot)
    cards = [bound[s]['guid'] for s in SLOTS if s in bound and s.startswith('card:')]
    yufu = [bound[s]['guid'] for s in SLOTS if s in bound and not s.startswith('card:')]
    result.update(gear.sources(state, cards, yufu))
    result['details'].extend(deepcopy(result['invalid']))
    chosen = {_guid(key) for key in cards}
    view = copy(state)
    view.items = [item for item in state.items if item.guid in chosen]
    view.equipped = [item for item in state.equipped if item.guid in chosen]
    extra = smelter.bonus(view, context)
    if extra['active_guids']:
        result['sources'].append(extra)
    result.update(card_guids=cards, yufu_guids=yufu, active_guids=[*cards, *yufu])
    return result


@cache
def _rating_fields():
    catalog = json.loads((Path(__file__).resolve().parent / 'static/yulingong/zhanli_catalog.json')
                         .read_text(encoding='utf-8'))
    if (catalog['schema'] != 'yulingong-local-zhanli-catalog-v1'
            or catalog['policy']['id'] != RATING_POLICY):
        raise ValueError('羽林宫战力部署目录版本或 policy 错误')
    rows = catalog['rows']
    defs = definitions()
    fields = []
    for row in rows:
        name = row['attr']['szAttrName']
        ratio = Decimal(row['attr']['fRatio'])
        if not ratio.is_finite() or ratio < 0:
            raise ValueError('羽林宫战力原表系数错误')
        if row['tag'] == 'mPrimeAttrTransCfg':
            index = {'LiDao': 0}[name]
            fields.append(('primary', index, Decimal(1), ratio))
        elif row['tag'] == 'mCommonAttrTransCfg':
            definition = defs['E_RES_ATTR_' + _RATING_ATTRS[name]]
            index = int(definition['Id']) - 1
            fields.append(('fight', index, wire_precision(index, definition['m_fPrecision']), ratio))
        else:
            raise ValueError('羽林宫战力原表字段组未映射')
    return tuple(fields)


def rating(profile):
    """世界/YLG 实际合成属性同一公式；不读取/修改全局缓存，不保存最高值。"""
    if '_title_primary'in profile:
        from native_title_attributes import primary_base
        profile=dict(profile,**primary_base(profile))
    instance, scope = None, 'world'
    if '_yulingong_local' in profile:
        context = profile['_yulingong_local']
        if (type(context) is not dict or type(context.get('instance')) is not int
                or not 1 <= context['instance'] < 2**64):
            raise ValueError('本地羽林宫战力的已合成 marker 格式错误')
        instance, scope = context['instance'], 'yulingong'
    for key, size in (('primary', 6), ('fight', 169)):
        values = profile[key]
        if (type(values) not in (list, tuple) or len(values) != size
                or any(type(v) is not int or not -2**31 <= v < 2**31 for v in values)):
            raise ValueError('本地羽林宫战力输入必须为实际整数 primary6/fight169')
    with localcontext() as ctx:
        ctx.prec = 40
        total = sum((Decimal(profile[key][index]) * precision * ratio
                     for key, index, precision, ratio in _rating_fields()), Decimal(0))
        score = max(0, int(total.to_integral_value(rounding=ROUND_FLOOR)))
    if score >= 2**31:
        raise ValueError('本地羽林宫战力超出 int32 范围')
    return dict(zhanli=score, policy=RATING_POLICY, basis='composed-primary-fight',
                instance=instance, scope=scope, local_rules=True)
