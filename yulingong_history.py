"""羽林宫本地荣誉与历史；只修改胜利 State 草稿，不提交、不发包。

257 可选 local.history 契约：
{first_pass:{str(node_id):{route_id:int,at:int|None}},
 highest_level:0,highest_master_node_id:0,
 final_best:{'route_id:node_id':{score:int,at:int}},
 seasons:{str(season_id):{highest_level:0,highest_master_node_id:0}}}。
at 是本地 Unix 秒；旧档已通但没有日期时为 None，不把重清时间伪作首通时间。
highest_level 是击败路线大统领后的 route_level，不是 route_id 或节点坐标；
同等级保留先前大统领 ID。seasons 只记录宿主实际存在的 season.id。

宿主仅在已确认胜利的同一事务调用 record_victory(proposed,now=...)，
位置在追加历史 cleared_nodes 之前；训练不写。终局须将现有终局
record_victory 返回的 score 传作 final_score，本模块不另造计分算法。
首次日期、最高档和最高分不会因重清、周重置或较低结果倒退。

initial/validate_history 交存档拥有席接入257；本模块不改版本或迁移。
panel_snapshot 全程只读，旧 cleared_nodes 的资格及已有 local.final 最高分
可以投影，缺日期保持未知；返回独立 JSON 数据。本地字段
highest_level/highest_master_node_id 不映射任何未知原生槽或 opcode。
无远端玩家资料时 rankings/world_first_pass 合法为空，不伪造其他角色。
"""
from copy import deepcopy

from yulingong_catalog import campaign_nodes, is_outpost, resources
from yulingong_state import ensure_local


MAX_TIME = 2**63 - 1
_SUMMARY_FIELDS = {'highest_level', 'highest_master_node_id'}
_FIELDS = _SUMMARY_FIELDS | {'first_pass', 'final_best', 'seasons'}


def initial():
    return dict(first_pass={}, highest_level=0, highest_master_node_id=0,
                final_best={}, seasons={})


def _integer(value, minimum, maximum, label):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError('本地羽林宫历史' + label + '错误')
    return value


def _key(value, label):
    if (type(value) is not str or not value.isascii() or not value.isdecimal()
            or str(int(value)) != value):
        raise ValueError('本地羽林宫历史' + label + '必须为规范十进制字符串')
    return _integer(int(value), 1, 2**31 - 1, label)


def _node(route_id, node_id):
    catalog = resources()
    if (type(route_id) is not int or str(route_id) not in catalog['route_levels']
            or type(node_id) is not int
            or node_id not in catalog['level_nodes'][str(route_id)] or node_id == 0):
        raise ValueError('本地羽林宫历史节点不属于该路线')
    return catalog['route_levels'][str(route_id)]


def _highest(previous, cleared_nodes):
    result = {name: previous[name] for name in _SUMMARY_FIELDS}
    cleared = set(cleared_nodes)
    catalog = resources()
    for route_id in sorted(map(int, catalog['route_levels'])):
        level = catalog['route_levels'][str(route_id)]
        master = campaign_nodes(route_id)[1]
        if master in cleared and level > result['highest_level']:
            result.update(highest_level=level, highest_master_node_id=master)
    return result


def _validate_summary(value):
    if type(value) is not dict or value.keys() != _SUMMARY_FIELDS:
        raise ValueError('本地羽林宫历史最高通关字段错误')
    level = _integer(value['highest_level'], 0, 11, '最高已通难度')
    master = _integer(value['highest_master_node_id'], 0, 2**31 - 1, '大统领ID')
    if level == 0:
        if master != 0:
            raise ValueError('本地羽林宫历史未通关不能记录大统领')
    elif not any(ordinal == level and campaign_nodes(int(route))[1] == master
                 for route, ordinal in resources()['route_levels'].items()):
        raise ValueError('本地羽林宫历史最高难度与大统领不匹配')


def validate_history(value):
    """持久化边界校验；无缺省补写，非法值抛 ValueError，I/O 异常不吞。"""
    if type(value) is not dict or value.keys() != _FIELDS:
        raise ValueError('本地羽林宫历史存档字段错误')
    if any(type(value[name]) is not dict for name in ('first_pass', 'final_best', 'seasons')):
        raise ValueError('本地羽林宫历史记录必须为字典')
    _validate_summary({name: value[name] for name in _SUMMARY_FIELDS})
    for key, record in value['first_pass'].items():
        node_id = _key(key, '节点键')
        if type(record) is not dict or record.keys() != {'route_id', 'at'}:
            raise ValueError('本地羽林宫历史首通字段错误')
        _node(record['route_id'], node_id)
        if record['at'] is not None:
            _integer(record['at'], 0, MAX_TIME, '首通时间')
    known = _highest(initial(), map(int, value['first_pass']))
    if known['highest_level'] > value['highest_level']:
        raise ValueError('本地羽林宫历史最高难度低于已记录首通')
    for key, record in value['final_best'].items():
        parts = key.split(':') if type(key) is str else []
        if len(parts) != 2:
            raise ValueError('本地羽林宫历史终局键必须为 route_id:node_id')
        route_id, node_id = (_key(part, '终局键') for part in parts)
        if _node(route_id, node_id) != 11:
            raise ValueError('本地羽林宫历史最高分只记录终局')
        if type(record) is not dict or record.keys() != {'score', 'at'}:
            raise ValueError('本地羽林宫历史终局记录字段错误')
        _integer(record['score'], 0, 500, '终局最高分')
        _integer(record['at'], 0, MAX_TIME, '终局纪录时间')
        first = value['first_pass'].get(str(node_id))
        if first is None or first['route_id'] != route_id:
            raise ValueError('本地羽林宫历史终局纪录缺少正式通关')
    for key, record in value['seasons'].items():
        _key(key, '赛季键')
        _validate_summary(record)
        if record['highest_level'] > value['highest_level']:
            raise ValueError('本地羽林宫历史赛季最高难度超出总纪录')


def outpost_achievement_counts(travel):
    progress = travel.get('yulingong', {})
    cleared = {str(node_id) for node_id in progress.get('cleared_nodes', ()) if is_outpost(node_id)}
    nodes = progress.get('local', {}).get('nodes', {})
    attempts = {node_id: node['attempts'] for node_id, node in nodes.items()
                if node['attempts'] and is_outpost(node_id)}
    return {42001101: sum(attempts.values()) + len(cleared - attempts.keys()),
            42001102: len(cleared)}


def record_victory(proposed, *, now, final_score=None):
    """宿主确认胜利后、追加 cleared_nodes 前调用；只替换 history 草稿。"""
    _integer(now, 0, MAX_TIME, '通关时间')
    challenge = proposed.travel['instance']['yulingong']
    route_id, node_id = challenge['level'], challenge['node_id']
    level = _node(route_id, node_id)
    if type(challenge['training']) is not bool:
        raise ValueError('本地羽林宫历史训练标志错误')
    progress = proposed.travel.get('yulingong', {})
    local = progress.get('local', {})
    previous = local['history'] if 'history' in local else initial()
    if challenge['training']:
        return dict(changed=False, **{name: previous[name] for name in _SUMMARY_FIELDS})
    if 'final' in challenge:
        run = challenge['final']
        if run['route_id'] != route_id or run['node_id'] != node_id or level != 11:
            raise ValueError('本地羽林宫历史终局快照与挑战不匹配')
        _integer(final_score, 0, 500, '终局胜利分；须由终局模块传入')
    elif final_score is not None:
        raise ValueError('本地羽林宫历史非终局挑战不能写终局分')
    season_id = local['season']['id'] if 'season' in local else None
    if season_id is not None:
        _integer(season_id, 1, 2**31 - 1, '赛季ID')
    history = deepcopy(previous)
    key = str(node_id)
    cleared = progress.get('cleared_nodes', [])
    if key not in history['first_pass']:
        history['first_pass'][key] = dict(route_id=route_id,
                                        at=None if node_id in cleared else now)
    history.update(_highest(history, [*cleared, node_id]))
    if season_id is not None:
        season_key = str(season_id)
        summary = history['seasons'].get(season_key, initial())
        history['seasons'][season_key] = _highest(summary, [node_id])
    if final_score is not None:
        final_key = f'{route_id}:{node_id}'
        best = history['final_best'].get(final_key)
        if best is None or final_score > best['score']:
            history['final_best'][final_key] = dict(score=final_score, at=now)
    changed = history != previous
    if changed:
        ensure_local(proposed.travel)['history'] = history
    return dict(changed=changed, **{name: history[name] for name in _SUMMARY_FIELDS})


def panel_snapshot(state):
    """只读本地投影；不发奖、不生成回执、不补写或伪造远端排行榜。"""
    progress = state.travel.get('yulingong', {})
    local = progress.get('local', {})
    history = deepcopy(local['history'] if 'history' in local else initial())
    history.update(_highest(history, progress.get('cleared_nodes', [])))
    for key, record in local.get('final', {}).items():
        best = history['final_best'].get(key)
        if record['best_run'] is not None and (best is None or record['highest_score'] > best['score']):
            history['final_best'][key] = dict(score=record['highest_score'], at=None)
    return dict(policy='local-yulingong-history-v1', local_rules=True,
        rules='本地荣誉：大统领胜利计已通难度；同难度保留已有大统领；'
              '仅记录正式首通，旧档缺失时间显示未知；无远端资料时榜单为空。',
        observation_scope='local_recorded_victories',
        highest_level=history['highest_level'],
        highest_master_node_id=history['highest_master_node_id'],
        first_pass=[dict(node_id=int(key), **record)
                    for key, record in sorted(history['first_pass'].items(), key=lambda item: int(item[0]))],
        unrecorded_cleared_nodes=sorted(set(progress.get('cleared_nodes', []))
                                       - set(map(int, history['first_pass']))),
        final_best=[dict(route_id=int(key.split(':')[0]), node_id=int(key.split(':')[1]), **record)
                    for key, record in sorted(history['final_best'].items(),
                                              key=lambda item: tuple(map(int, item[0].split(':'))))],
        seasons=[dict(season_id=int(key), **record)
                 for key, record in sorted(history['seasons'].items(), key=lambda item: int(item[0]))],
        rankings=[], world_first_pass=[])
