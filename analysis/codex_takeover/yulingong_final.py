"""羽林宫终局本地规则；只修改调用方 local 草稿，不提交、不读写存档。

可选 local.final 默认为 {}，按 'route_id:node_id' 隔离终局路线。
每项为 {affixes:[], boss_value:0, highest_score:0, best_run:None}；
best_run 为 {affixes:[], boss_value:0, score:0}。仅允许节点原配组中已有
_NPC_EFFECTS 数值实现的怪物词缀，至多40项，不重复且遵守原互斥配置。
本地 boss_value=0..100，只给 ET_BOSS 及原表为ET_ELITE的震木战斗首领
2692003增加对应百分比 HP，向下取整并限
int32。胜利本地分数=10*有效词缀数+boss_value；训练不记分，同分保留先前纪录。

接线：入场 snapshot(local, route_id, node_id) 存进 challenge.final；它是与
后续编辑完全分离的 JSON 快照。每次从资源建行后先补 local base，再调用
apply_npc_row(row, snapshot)，此入口已应用词缀，不能再次叠加普通 affix hook。
正式胜利同一事务调用 record_victory；其他模式继续使用原有行/胜利路径。
捕捉树灵2692001/2不应用战斗增益。准入解锁、活动挑战编辑限制、事务与回执
由主线程负责；本模块不收费用，也不改变普通节点 local.nodes。

本地 GM contract：{action:'yulingong_final',operation:'configure',route_id:int,
node_id:int,affix_ids:list[int],boss_value:int} -> configure 返回的完整记录。
panel_snapshot(state) 供 GM 快照的 yulingong_final 字段使用；合法候选由
candidates 提供。GM 不绕过主线程准入/事务。

协议证据仅来自 tmp/ylg_scripts/ylg_wire_schema.json：43DF 字段顺序为
iLevel/iCamp_pos/iNode_pos/iAffix_num/affix_arr/iBoss_affix_value；43E0 为
iRet/iLevel/iCamp_pos/iNode_pos/stNode_data。该 schema 没证明请求标量宽度、
数组计数编码和坐标基数，故此处不实现或假定字节布局。已独立确认的 stNode
布局见 static/yulingong/node_recon_contract_20261126.txt：4个大端int32，
N个词缀int32，再最高分/boss_value两个int32，总24+4N；不能据此冒认外层。
"""
import copy
from itertools import combinations

from yulingong_affixes import _NPC_EFFECTS, _compatible
from yulingong_affixes import apply_npc_row as apply_affixes
from yulingong_catalog import resources, route_level


_RECORD_FIELDS = {'affixes', 'boss_value', 'highest_score', 'best_run'}
_BEST_FIELDS = {'affixes', 'boss_value', 'score'}
_SNAPSHOT_FIELDS = {'route_id', 'node_id', 'affixes', 'boss_value'}


def initial():
    return {}


def _node(route_id, node_id):
    catalog = resources()
    if type(route_id) is not int or route_level(route_id) != 11:
        raise ValueError('本地终局词缀只支持 route_level==11 的路线')
    if (type(node_id) is not int or node_id <= 0
            or node_id not in catalog['level_nodes'][str(route_id)]):
        raise ValueError('本地终局节点不属于该路线')
    node = catalog['node_catalog'][str(node_id)]
    scene = catalog['maps'][str(route_id)].get(node['PlaneId'])
    if scene is None or scene['node_id'] != node_id:
        raise ValueError('本地终局节点缺少匹配场景')
    return node


def candidates(route_id, node_id):
    """只用该节点自己的组；不借用其他节点、不把视觉 Buff 当数值实现。"""
    node = _node(route_id, node_id)
    catalog = resources()['affix_catalog']
    definitions = catalog['definitions']
    return tuple(dict.fromkeys(int(item['affix_id'])
        for item in catalog['groups'][node['AffixGroupId']]['weighted_affixes']
        if item['weight'] > 0
        and definitions[item['affix_id']]['Type'] == 'E_MAP_AFFIX_MONSTER_BUFF'
        and int(definitions[item['affix_id']]['BuffId']) in _NPC_EFFECTS))


def _selection(route_id, node_id, affix_ids, boss_value):
    allowed = candidates(route_id, node_id)
    if type(boss_value) is not int or not 0 <= boss_value <= 100:
        raise ValueError('本地终局 boss_value 必须为0..100整数')
    if type(affix_ids) is not list or len(affix_ids) > 40:
        raise ValueError('本地终局词缀必须为至多40项的整数列表')
    if any(type(affix) is not int or affix not in allowed for affix in affix_ids):
        raise ValueError('本地终局词缀不在该节点可执行候选中')
    if len(affix_ids) != len(set(affix_ids)):
        raise ValueError('本地终局词缀不能重复')
    definitions = resources()['affix_catalog']['definitions']
    if any(not _compatible(definitions[str(a)], definitions[str(b)])
           for a, b in combinations(affix_ids, 2)):
        raise ValueError('本地终局词缀互斥')


def validate_final(final):
    """可选 local.final 的持久化边界校验；不补字段、不修改输入。"""
    if type(final) is not dict:
        raise ValueError('本地终局 final 必须为字典')
    for key, record in final.items():
        parts = key.split(':') if type(key) is str else []
        if (len(parts) != 2
                or any(not part.isascii() or not part.isdecimal() for part in parts)):
            raise ValueError('本地终局节点键必须为 route_id:node_id')
        route_id, node_id = map(int, parts)
        if key != f'{route_id}:{node_id}':
            raise ValueError('本地终局节点键必须为规范 route_id:node_id')
        if type(record) is not dict or record.keys() != _RECORD_FIELDS:
            raise ValueError('本地终局记录字段错误')
        _selection(route_id, node_id, record['affixes'], record['boss_value'])
        highest = record['highest_score']
        if type(highest) is not int or not 0 <= highest <= 500:
            raise ValueError('本地终局最高分必须为0..500整数')
        best = record['best_run']
        if best is None:
            if highest != 0:
                raise ValueError('本地终局非零最高分缺少 best_run')
        else:
            if type(best) is not dict or best.keys() != _BEST_FIELDS:
                raise ValueError('本地终局 best_run 字段错误')
            _selection(route_id, node_id, best['affixes'], best['boss_value'])
            if (type(best['score']) is not int or best['score'] != highest
                    or best['score'] != 10 * len(best['affixes']) + best['boss_value']):
                raise ValueError('本地终局 best_run 与最高分不一致')


def node_info(local, route_id, node_id):
    _node(route_id, node_id)
    return copy.deepcopy(local.get('final', {}).get(f'{route_id}:{node_id}',
        dict(affixes=[], boss_value=0, highest_score=0, best_run=None)))


def configure(local, route_id, node_id, affix_ids, boss_value):
    _selection(route_id, node_id, affix_ids, boss_value)
    record = node_info(local, route_id, node_id)
    record.update(affixes=list(affix_ids), boss_value=boss_value)
    local.setdefault('final', {})[f'{route_id}:{node_id}'] = record
    return copy.deepcopy(record)


def snapshot(local, route_id, node_id):
    record = node_info(local, route_id, node_id)
    return dict(route_id=route_id, node_id=node_id,
                affixes=record['affixes'], boss_value=record['boss_value'])


def panel_snapshot(state):
    """返回全部终局路线的独立 JSON 视图；不初始化或修改角色 local。"""
    catalog = resources()
    local = state.travel.get('yulingong', {}).get('local', {})
    routes = []
    for route_id in sorted(int(key) for key, level in catalog['route_levels'].items() if level == 11):
        nodes = []
        for node_id in filter(None, catalog['level_nodes'][str(route_id)]):
            nodes.append(dict(node_id=node_id,
                title=catalog['node_catalog'][str(node_id)]['strNodeTitle'],
                candidates=list(candidates(route_id, node_id)),
                **node_info(local, route_id, node_id)))
        routes.append(dict(route_id=route_id, nodes=nodes))
    return dict(policy='local-yulingong-final-v1',
        rules='本地离线规则：只选该节点已实现的词缀，最多40条，不重复、不互斥；'
              '首领气血增加boss_value%；胜利分=10×词缀数+boss_value；训练不记纪录，同分保留原纪录。',
        max_affixes=40, boss_value_range=[0, 100], routes=routes)


def _validate_snapshot(run):
    if type(run) is not dict or run.keys() != _SNAPSHOT_FIELDS:
        raise ValueError('本地终局入场快照字段错误')
    _selection(run['route_id'], run['node_id'], run['affixes'], run['boss_value'])


def apply_npc_row(row, run):
    """仅供匹配挑战的本地基础行调用一次；返回副本，真实属性与HP同时生效。"""
    _validate_snapshot(run)
    if row['template_id'] in (2692001, 2692002):
        return copy.deepcopy(row)
    result = apply_affixes(row, run['affixes'])
    attrs = result['original_definition']['attributes']
    if (attrs['enumNpcType'] == 'ET_BOSS' or row['template_id'] == 2692003) and run['boss_value']:
        result['max_hp'] = min(2**31 - 1, result['max_hp'] * (100 + run['boss_value']) // 100)
        attrs['nMAX_HP'] = str(result['max_hp'])
    return result


def record_victory(local, run, *, training=False):
    """调用方只在胜利事务调用；以入场配置计分，同分/较低分/训练不改纪录。"""
    _validate_snapshot(run)
    if type(training) is not bool:
        raise ValueError('本地终局训练标志必须为布尔值')
    route_id, node_id = run['route_id'], run['node_id']
    score = 10 * len(run['affixes']) + run['boss_value']
    record = node_info(local, route_id, node_id)
    improved = not training and (record['best_run'] is None or score > record['highest_score'])
    if improved:
        record.update(highest_score=score, best_run=dict(
            affixes=list(run['affixes']), boss_value=run['boss_value'], score=score))
        local.setdefault('final', {})[f'{route_id}:{node_id}'] = record
    return dict(score=score, highest_score=record['highest_score'],
                best_run=copy.deepcopy(record['best_run']), improved=improved)
