"""羽林宫本地成长/天赋纯业务；只修改传入 State 草稿，不提交、不发包。

local.growth 可选，结构严格为 {level:int, exp:int, talents:{str(id):int}}。
exp 为当前级进度；可用点数由已跨等级发点减一级激活成本推导。
普通/首领正式胜利分别10/100经验，训练0；胜利真实性、幂等和事务由宿主负责。
四系各自按源表天赋ID顺序激活，前项激活即可继续，不要求前项升满。
天赋升级每次固定100飞羽币，是本地费用；一级激活只花表内点数。

sources(state, context) 返回 apply_sources 可接收的独立属性源列表，等级及
同一天赋仅取当前行。combat_bonuses 返回 max_hp_multiplier、
outgoing_damage_multiplier、incoming_damage_multiplier，生命倍率在平面
属性合成后用一次，伤害倍率在实际HP伤害结算用一次，不要再次加进 sources。
两者仅在羽林宫 active/complete 上下文生效；外部上下文返回空源/中性倍率。

复杂效果明确本地被动化：6生命+5%，12闪避+5个百分点，24生命+20%，
30造成HP伤害+5%，36受到HP伤害-20%，48造成HP伤害+20%。同类百分比
相加。没有额外羽符、熔炼、原生主动技能、治疗事件或移动速度的隐式实现。
只读接口不补 local；首次有效写入才创建 growth，并保留现有 forge/items。
257存档校验与主线程胜利/profile/GM路由集成不在本模块内。
"""
import json
from copy import deepcopy
from functools import cache
from pathlib import Path


CURRENCY = 'native_money_27'
UPGRADE_COST = 100
MAX_LEVEL = 100
VICTORY_EXP = 10
BOSS_VICTORY_EXP = 100


@cache
def _catalog():
    path = Path(__file__).resolve().parent / 'static/yulingong/growth_catalog.json'
    data = json.loads(path.read_text(encoding='utf8'))
    if data['schema'] != 'yulingong-local-growth-catalog-v1':
        raise ValueError('羽林宫成长部署目录版本错误')
    levels = {row['level']: row for row in data['growth']}
    talents = {}
    for row in data['talents']:
        talents.setdefault(row['talent_id'], {})[row['level']] = row
    categories = {}
    for tid in sorted(talents):
        category = talents[tid][1]['category']
        categories.setdefault(category, []).append(tid)
    return data, levels, talents, categories


def initial():
    return dict(level=1, exp=0, talents={})


def _integer(value, lower, upper, label):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError('羽林宫成长' + label + '错误')
    return value


def _points(value):
    _, levels, talents, _ = _catalog()
    earned = sum(levels[level]['talent_points'] for level in range(2, value['level'] + 1))
    spent = sum(talents[int(tid)][1]['points'] for tid in value['talents'])
    return earned, spent


def validate_growth(value):
    """供257存档边界委托；成功返回None，未知字段/越界/断链/超支抛ValueError。"""
    if type(value) is not dict or value.keys() != {'level', 'exp', 'talents'}:
        raise ValueError('羽林宫成长存档字段错误')
    level = _integer(value['level'], 1, MAX_LEVEL, '等级')
    _, levels, talents, categories = _catalog()
    maximum = levels[level]['upgrade_exp'] - 1 if level < MAX_LEVEL else 0
    _integer(value['exp'], 0, maximum, '经验')
    if type(value['talents']) is not dict:
        raise ValueError('羽林宫成长天赋记录错误')
    for key, rank in value['talents'].items():
        if (type(key) is not str or not key.isascii() or not key.isdecimal()
                or str(int(key)) != key or int(key) not in talents):
            raise ValueError('羽林宫成长天赋ID错误')
        _integer(rank, 1, len(talents[int(key)]), '天赋等级')
    for chain in categories.values():
        locked = False
        for tid in chain:
            present = str(tid) in value['talents']
            if locked and present:
                raise ValueError('羽林宫成长天赋必须在各系内线性解锁')
            locked = locked or not present
    earned, spent = _points(value)
    if spent > earned:
        raise ValueError('羽林宫成长天赋点不足')


def _read(state):
    local = state.travel.get('yulingong', {}).get('local', {})
    return local['growth'] if 'growth' in local else initial()


def _put(proposed, value):
    from yulingong_state import ensure_local
    ensure_local(proposed.travel)['growth'] = value


def _summary(value):
    _, levels, _, _ = _catalog()
    earned, spent = _points(value)
    return dict(level=value['level'], exp=value['exp'],
                exp_to_next=levels[value['level']]['upgrade_exp'],
                total_points=earned, spent_points=spent, points=earned - spent,
                talents=dict(value['talents']))


def add_exp(proposed, amount):
    """内部经验入口：amount为0..2**63-1整数；0/满级不创建默认状态。

    返回当前summary，加exp_added（实际接收量）、levels_gained、points_added、
    message。无交易幂等；宿主只对已验证且未结算的正式胜利调用一次。
    """
    _integer(amount, 0, 2**63 - 1, '增加经验')
    before = _read(proposed)
    value = deepcopy(before)
    _, levels, _, _ = _catalog()
    remaining = value['exp'] + amount
    gained = []
    while value['level'] < MAX_LEVEL and remaining >= levels[value['level']]['upgrade_exp']:
        remaining -= levels[value['level']]['upgrade_exp']
        value['level'] += 1
        gained.append(value['level'])
    credited = amount - remaining if value['level'] == MAX_LEVEL else amount
    value['exp'] = 0 if value['level'] == MAX_LEVEL else remaining
    if value != before:
        _put(proposed, value)
    return dict(_summary(value), exp_added=credited, levels_gained=gained,
                points_added=sum(levels[level]['talent_points'] for level in gained),
                message=f'【本地规则】羽林宫获得 {credited} 经验；当前 {value["level"]} 级。')


def award_victory(proposed, *, boss=False, training=False):
    """已验证胜利入口：普通10、首领100、训练0，不核验/提交实例结算。"""
    if type(boss) is not bool or type(training) is not bool:
        raise ValueError('羽林宫成长胜利类型错误')
    result = add_exp(proposed, 0 if training else BOSS_VICTORY_EXP if boss else VICTORY_EXP)
    if training:
        result['message'] = '【本地规则】训练胜利不获得羽林宫经验。'
    return result


def talent_ranks(talent_id):
    _, _, talents, _ = _catalog()
    if type(talent_id) is not int or talent_id not in talents:
        raise ValueError('羽林宫成长天赋ID错误')
    return talents[talent_id]


def unlock_talent(proposed, talent_id):
    """激活一级：扣表内点数，无币费；拒绝不修改草稿。"""
    rows = talent_ranks(talent_id)
    value = deepcopy(_read(proposed))
    key = str(talent_id)
    if key in value['talents']:
        raise ValueError('该羽林宫天赋已激活')
    _, _, _, categories = _catalog()
    chain = categories[rows[1]['category']]
    index = chain.index(talent_id)
    if index and str(chain[index - 1]) not in value['talents']:
        raise ValueError('请先激活本系前一天赋')
    earned, spent = _points(value)
    cost = rows[1]['points']
    if earned - spent < cost:
        raise ValueError('羽林宫天赋点不足')
    value['talents'][key] = 1
    _put(proposed, value)
    return dict(_summary(value), talent_id=talent_id, talent_level=1, points_cost=cost,
                currency=CURRENCY, money_cost=0,
                message=f'【本地规则】已激活 {rows[1]["name"]}，消耗 {cost} 天赋点。')


def upgrade_talent(proposed, talent_id):
    """已激活天赋升一级，固定100飞羽币且不再扣天赋点；拒绝不修改草稿。"""
    rows = talent_ranks(talent_id)
    value = deepcopy(_read(proposed))
    key = str(talent_id)
    if key not in value['talents']:
        raise ValueError('请先激活该羽林宫天赋')
    rank = value['talents'][key]
    if rank == len(rows):
        raise ValueError('该羽林宫天赋已满级')
    balance = proposed.wallets.get(CURRENCY, 0)
    if balance < UPGRADE_COST:
        raise ValueError('升级天赋需要100飞羽币')
    value['talents'][key] = rank + 1
    _put(proposed, value)
    proposed.wallets[CURRENCY] = balance - UPGRADE_COST
    return dict(_summary(value), talent_id=talent_id, talent_level=rank + 1,
                points_cost=0, currency=CURRENCY, money_cost=UPGRADE_COST,
                message=f'【本地费用】{rows[rank + 1]["name"]} 升至 {rank + 1} 级，消耗100飞羽币。')


def _active(context):
    return bool(context and 'yulingong' in context and context['phase'] in ('active', 'complete'))


def _source(key, row):
    primary = [0] * 6
    fight = [0] * 169
    for index, amount in row.get('primary', {}).items():
        primary[int(index)] = amount
    for index, amount in row.get('fight', {}).items():
        fight[int(index)] = amount
    return dict(source_key=key, source_kind='local_yulingong_growth',
                primary=primary, fight=fight,
                explicit_rating=row.get('explicit_rating', 0),
                explicit_pve_rating=row.get('explicit_pve_rating', 0),
                unresolved_nonzero=[], policy='local-current-level-and-current-talent-only')


def sources(state, active_context):
    """只读；返回新建primary6/fight169源，等级行替代、天赋行替代，无技能注入。"""
    if not _active(active_context):
        return []
    data, levels, talents, _ = _catalog()
    value = _read(state)
    aid = levels[value['level']]['attr_id']
    result = [_source(f'local_yulingong_growth:level:{value["level"]}',
                      data['attributes'][str(aid)])]
    for key in sorted(value['talents'], key=int):
        rank = value['talents'][key]
        if key in data['local_passives']:
            row = data['local_passives'][key]
            if row['fight']:
                result.append(_source(f'local_yulingong_growth:passive:{key}', row))
            continue
        row = data['attributes'][str(talents[int(key)][rank]['attr_id'])]
        if row['buffeffect'] or row['unresolved_nonzero']:
            raise ValueError('羽林宫天赋尚无明确本地属性执行规则')
        result.append(_source(f'local_yulingong_growth:talent:{key}:{rank}', row))
    return result


def combat_bonuses(state, active_context):
    """只读；同类本地百分比相加，不含营地印记，宿主对生命和HP伤害各应用一次。"""
    hp = outgoing = incoming = 0
    if _active(active_context):
        data, _, _, _ = _catalog()
        selected = _read(state)['talents']
        for key, row in data['local_passives'].items():
            if key in selected:
                hp += row['max_hp_percent']
                outgoing += row['outgoing_damage_percent']
                incoming += row['incoming_damage_reduction_percent']
    return dict(max_hp_multiplier=1 + hp / 100,
                outgoing_damage_multiplier=1 + outgoing / 100,
                incoming_damage_multiplier=1 - incoming / 100)


def panel_snapshot(state):
    """只读GM接入数据；含实际本地说明与source_description，缺local不写默认。"""
    value = _read(state)
    result = _summary(value)
    data, _, talents, categories = _catalog()
    balance = state.wallets.get(CURRENCY, 0)
    groups = []
    for category, chain in sorted(categories.items()):
        entries = []
        for index, tid in enumerate(chain):
            rows = talents[tid]
            key = str(tid)
            rank = value['talents'].get(key, 0)
            current = rows[rank or 1]
            passive = data['local_passives'].get(key)
            entries.append(dict(talent_id=tid, name=current['name'], level=rank,
                max_level=len(rows), points_cost=rows[1]['points'],
                upgrade_cost=UPGRADE_COST, source_description=current['source_description'],
                description=passive['description'] if passive else current['source_description'],
                local_passive=passive is not None,
                can_unlock=(not rank and result['points'] >= rows[1]['points']
                            and (index == 0 or str(chain[index - 1]) in value['talents'])),
                can_upgrade=bool(rank and rank < len(rows) and balance >= UPGRADE_COST)))
        groups.append(dict(category=category, name=('风', '林', '火', '山')[category - 1],
                           talents=entries))
    result.update(currency=balance, currency_key=CURRENCY, upgrade_cost=UPGRADE_COST,
                  categories=groups,
                  message='【本地规则】普通胜利10经验、首领100、训练0；各系线性激活；'
                          '天赋每升一级100飞羽币。仅羽林宫生效，复杂效果以本地被动说明为准。')
    return result
