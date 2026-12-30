"""本地周一05:00北京时间周界、路线回合及三次首领失败额度。

不查询地图目录、不提交。宿主显式提供路线节点、首领和五小统领ID。
ensure_cycle的can_reset由宿主结合切图/活动挑战/木系领奖窗口计算；即便为True，
本路线尚未选择的印记也会延后重置。冶炼候选、钱包、历史首通始终保留。
record_result仅处理当前实例，写可选cycle_result=win/loss/training以防重。
"""
from copy import deepcopy


WEEK_SECONDS = 7 * 86400
# 1970-01-05 05:00 Asia/Shanghai；本地周界固定UTC+8，不依赖Windows tzdata。
WEEK_ANCHOR = 334800
MAX_TIME = 2**32 - 1
FAILURE_LIMIT = 3


def _int(value, lower, upper, label):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError('本地羽林宫周期' + label + '错误')
    return value


def _ids(values, limit):
    if type(values) not in (list, tuple) or len(values) > limit:
        raise ValueError('本地羽林宫周期节点列表错误')
    for node in values:
        _int(node, 1, 2**31 - 1, '节点ID')
    if len(set(values)) != len(values):
        raise ValueError('本地羽林宫周期节点重复')
    return set(values)


def _key(value):
    if type(value) is not str or not value.isascii() or not value.isdecimal():
        raise ValueError('本地羽林宫周期编号键错误')
    number = _int(int(value), 1, 2**31 - 1, '编号键')
    if str(number) != value:
        raise ValueError('本地羽林宫周期编号键不规范')


def initial():
    return {}


def week_start(now):
    _int(now, 0, MAX_TIME, '时间')
    return now - (now - WEEK_ANCHOR) % WEEK_SECONDS


def validate_cycles(value):
    """只校验小型存档结构；节点所属路线由准入时传入的目录切片保证。"""
    if type(value) is not dict:
        raise ValueError('本地羽林宫周期存档错误')
    for key, row in value.items():
        _key(key)
        if type(row) is not dict or row.keys() != {
                'id', 'round', 'cleared_nodes', 'boss_failures',
                'leaders_recleared', 'pending_round'}:
            raise ValueError('本地羽林宫周期字段错误')
        _int(row['id'], WEEK_ANCHOR - WEEK_SECONDS, MAX_TIME, '周界')
        if (row['id'] - WEEK_ANCHOR) % WEEK_SECONDS:
            raise ValueError('本地羽林宫周期周界不在周一05:00')
        _int(row['round'], 0, 2**31 - 1, '回合')
        for field, limit in (('cleared_nodes', 30), ('leaders_recleared', 5)):
            if type(row[field]) is not list:
                raise ValueError('本地羽林宫周期节点存档错误')
            nodes = _ids(row[field], limit)
            if row[field] != sorted(nodes):
                raise ValueError('本地羽林宫周期节点未排序')
        if type(row['boss_failures']) is not dict or len(row['boss_failures']) > 30:
            raise ValueError('本地羽林宫周期失败记录错误')
        for boss, failures in row['boss_failures'].items():
            _key(boss)
            _int(failures, 0, FAILURE_LIMIT, '失败次数')
        if type(row['pending_round']) is not bool:
            raise ValueError('本地羽林宫周期待重开标记错误')


def ensure_cycle(proposed, route, *, now, node_ids, can_reset):
    """首次采用历史进度；跨周/首领胜利后的重置仅在允许时执行一次。"""
    _int(route, 1, 2**31 - 1, '路线')
    nodes = _ids(node_ids, 30)
    if not nodes or type(can_reset) is not bool:
        raise ValueError('本地羽林宫周期重置输入错误')
    boundary = week_start(now)
    progress = proposed.travel['yulingong']
    local = progress['local']
    key = str(route)
    row = local['cycles'].get(key)
    if row is None:
        row = dict(id=boundary, round=0,
                   cleared_nodes=sorted(set(progress['cleared_nodes']) & nodes),
                   boss_failures={}, leaders_recleared=[], pending_round=False)
        local['cycles'][key] = row
        return dict(changed=True, reset=False, deferred=False, id=row['id'], round=0)
    due = boundary > row['id'] or row['pending_round']
    candidates = any(camp['candidates'] for camp_key, camp in local['camps'].items()
                     if camp_key.startswith(f'{route}:'))
    if not due or not can_reset or candidates:
        return dict(changed=False, reset=False, deferred=bool(due), id=row['id'], round=row['round'])
    next_round = _int(row['round'] + 1, 0, 2**31 - 1, '回合')
    local['cycles'][key] = dict(id=max(boundary, row['id']), round=next_round,
                               cleared_nodes=[], boss_failures={},
                               leaders_recleared=[], pending_round=False)
    for camp_key in list(local['camps']):
        if camp_key.startswith(f'{route}:'):
            del local['camps'][camp_key]
    # 尝试次数为累计抵达统计，保留；本回合刷新/品质/词缀重新开始。
    for node in nodes:
        record = local['nodes'].get(str(node))
        if record is not None:
            local['nodes'][str(node)] = dict(record, refreshes=0, quality=0, affixes=[])
    return dict(changed=True, reset=True, deferred=False, id=local['cycles'][key]['id'],
                round=next_round)


def challenge_remaining(proposed, route, boss_id):
    return FAILURE_LIMIT - proposed.travel['yulingong']['local']['cycles'][str(route)][
        'boss_failures'].get(str(boss_id), 0)


def require_challenge(proposed, route, node_id, *, boss_id):
    row = proposed.travel['yulingong']['local']['cycles'][str(route)]
    if row['pending_round']:
        raise ValueError('请先处理待选印记并完成本地回合重置')
    if node_id == boss_id and challenge_remaining(proposed, route, boss_id) == 0:
        raise ValueError('大统领三次失败额度已耗尽，重清五小统领可恢复')


def record_result(proposed, *, won, boss_id, leader_ids):
    """在胜负phase变更同一草稿内调用；训练不扣额/推进，不修改历史首通。"""
    if type(won) is not bool:
        raise ValueError('本地羽林宫周期胜负输入错误')
    _int(boss_id, 1, 2**31 - 1, '首领ID')
    leaders = _ids(leader_ids, 5)
    if len(leaders) != 5 or boss_id in leaders:
        raise ValueError('本地羽林宫周期需要五个独立小统领')
    context = proposed.travel['instance']
    challenge = context['yulingong']
    result = 'training' if challenge['training'] else 'win' if won else 'loss'
    if 'cycle_result' in challenge:
        if challenge['cycle_result'] != result:
            raise ValueError('本地羽林宫同一实例的周期结算结果冲突')
        return dict(changed=False)
    route, node = challenge['level'], challenge['node_id']
    row = deepcopy(proposed.travel['yulingong']['local']['cycles'][str(route)])
    if not challenge['training']:
        if won:
            row['cleared_nodes'] = sorted(set(row['cleared_nodes']) | {node})
            if node == boss_id:
                row['pending_round'] = True
            elif node in leaders and row['boss_failures'].get(str(boss_id), 0) == FAILURE_LIMIT:
                row['leaders_recleared'] = sorted(set(row['leaders_recleared']) | {node})
                if set(row['leaders_recleared']) == leaders:
                    row['boss_failures'][str(boss_id)] = 0
                    row['leaders_recleared'] = []
        elif node == boss_id:
            row['boss_failures'][str(boss_id)] = _int(
                row['boss_failures'].get(str(boss_id), 0) + 1, 0, FAILURE_LIMIT, '失败次数')
        proposed.travel['yulingong']['local']['cycles'][str(route)] = row
    challenge['cycle_result'] = result
    return dict(changed=True, remaining=FAILURE_LIMIT - row['boss_failures'].get(str(boss_id), 0),
                pending_round=row['pending_round'])
