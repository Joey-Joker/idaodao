"""将只读原生周目标快照编译为可消费目录，保留全部原奖励效果。"""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

def main():
    source = HERE / 'resources_weekly_snapshot.json'
    raw = source.read_bytes()
    snapshot = json.loads(raw)
    if not (snapshot['capture_complete'] and snapshot['read_only'] and not snapshot['process_writes'] and not snapshot['role_store_read']):
        raise ValueError('必须使用完整的只读原生配置快照')
    if snapshot['missing_rewards'] or snapshot['missing_items']:
        raise ValueError('周目标奖励或物品规则快照不完整')
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_text(encoding='utf8'))['items']
    goals = {str(row['iId']): row for row in snapshot['config']['goals'] if row['iMedalType'] == 3}
    levels = {str(row['iId']): row for row in snapshot['config']['level_rewards']}
    static = json.loads((HERE / 'resources_catalog.json').read_text(encoding='utf8'))
    old_goals = {row['iID']: row for row in static['weekly_goals']}
    if set(old_goals) != set(goals):
        raise ValueError('原生周目标ID已改变，须重新核对枚举名称')
    enums = {}
    for name in ('iSttRelation',):
        mapping = {}
        for key, row in goals.items():
            if name not in old_goals[key]:
                continue
            value, label = row[name], old_goals[key][name]
            if value in mapping and mapping[value] != label:
                raise ValueError('原生周目标枚举与XML名称不一致')
            mapping[value] = label
        enums[name] = mapping
    goal_projection = []
    for row in goals.values():
        projected = {key: value for key, value in row.items() if key != 'raw_hex'}
        projected['iID'] = row['iId']
        projected['iRelatedStt'] = ';'.join(map(str, row['iRelatedSttArray']))
        for name in enums:
            projected[name] = enums[name][row[name]]
        goal_projection.append(projected)
    level_projection = [dict({key: value for key, value in row.items() if key != 'raw_hex'}, iID=row['iId']) for row in levels.values()]
    policies = snapshot['item_policies']
    rewards = {}
    for key, row in snapshot['rewards'].items():
        if len({len(row[k]) for k in ('item_ids', 'item_counts', 'item_bind')}) != 1:
            raise ValueError('原CommonReward物品数组长度不一致')
        if len(row['money_types']) != len(row['money_counts']):
            raise ValueError('原CommonReward货币数组长度不一致')
        grants = []
        for tid, count, bound in zip(row['item_ids'], row['item_counts'], row['item_bind']):
            policy = policies[str(tid)]
            if policy['id'] != tid or policy['binding'] not in (0, 1, 2) or bound not in (0, 1) or count <= 0:
                raise ValueError('原奖励物品规则非法')
            if any(policy[field] for field in ('expire_type', 'expire_duration', 'expire_cron_bytes', 'expire_type2', 'expire_duration2', 'expire_cron2_bytes', 'ext_param_type', 'type_param')):
                raise ValueError('周奖励含尚未处理的有效期或扩展属性')
            item = items[str(tid)]
            if item['kind'] != policy['kind']:
                raise ValueError('周奖励物品类型与现有目录不一致')
            grants.append(dict(template_id=tid, count=count, flags=int(bool(bound) or policy['binding'] == 2), name=item['name']))
        effects = dict(xiuwei=row['xiuwei'], money=[dict(type=kind, amount=amount) for kind, amount in zip(row['money_types'], row['money_counts'])])
        other_effects = {k: row[k] for k in ('friendly_value', 'friendly_op_type', 'friendly_op_id', 'title_ids', 'achievement_ids', 'force_ids', 'force_points', 'score_types', 'score_counts', 'tongxin_exp', 'mentor_points') if row[k]}
        rewards[key] = dict(raw=row, grants=grants, effects=effects, other_effects=other_effects)
    missing = {row['iCommonReward'] for row in goals.values() if row['isCommonReward']}
    missing.update(row['CommonRewardid'] for row in levels.values())
    missing -= set(map(int, rewards))
    if missing:
        raise ValueError(('运行时新增奖励未读取', sorted(missing)))
    bands = []
    for lo, hi in sorted({(row['levelmin'], row['levelmax']) for row in levels.values()}):
        subset = sorted((row for row in levels.values() if (row['levelmin'], row['levelmax']) == (lo, hi)), key=lambda row: row['from'])
        bands.append(dict(levelmin=lo, levelmax=hi, ids=[row['iId'] for row in subset], maximum_score=max(row['to'] for row in subset)))
    result = dict(schema='original-calendar-weekly-runtime-v1', source=dict(path=source.name, sha256=hashlib.sha256(raw).hexdigest(),
        session=snapshot['session'], exe_sha256=snapshot['exe_sha256']), goals=goals, levels=levels,
        level_bands=bands, base=snapshot['config']['base'], rewards=rewards, item_policies=policies,
        weekly_goals=goal_projection, weekly_level_rewards=level_projection, original_enum_names=enums,
        original_default_ids=[row['iId'] for row in goals.values() if row['IsWeeklyDefault']],
        notes=['ExpReward is preserved independently; never combine it with CommonReward.xiuwei.',
               'Money types remain original numeric currency IDs; all must be credited before marking a reward claimed.',
               'Task progress requires actual gameplay statistics; the configuration directory does not grant completion.'])
    output = HERE / 'resources_weekly_catalog.json'
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print('原生周目标', len(goals), '等级奖励', len(levels), 'CommonReward', len(rewards), '物品规则', len(policies))

if __name__ == '__main__':
    main()
