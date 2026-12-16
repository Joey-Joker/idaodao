"""从保存的原Force配置构建运行时分配目录，不访问游戏或玩家存档。"""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def build():
    source_paths = ('resources_force_random_catalog.json', 'protocol_force_backend_audit.json')
    documents = [json.loads((HERE / name).read_text(encoding='utf-8')) for name in source_paths]
    random, audit = documents
    groups = {}
    for row in random['groups']:
        raw = row['raw']
        groups[str(raw['iGroup'])] = dict(count=int(raw['iRandNum']), guaranteed=raw['bEnsure'] == 'TRUE',
            probability=int(raw['iRandProb']), weekdays=[int(v) for v in raw['iDays'].split(';')],
            expires_days=int(raw.get('iExpiredDay', 1)), task_ids=row['task_ids'])
    tasks = {}
    for raw in audit['force_task_table']['tasks']:
        tasks[raw['iForceTaskId']] = dict(group=int(raw['iGroup']), min_level=int(raw['iReqMinLevel']),
            max_level=int(raw['iReqMaxLevel']), quest_type=raw['iQuestType'],
            quest_id=int(raw.get('iQuestId', 0)), quick=raw['isQucikComplete'] == 'TRUE', raw=raw)
    if len(tasks) != 84 or len(groups) != 24:
        raise ValueError('原势力分配目录数量发生变化')
    for gid, group in groups.items():
        if sorted(group['task_ids']) != sorted(int(tid) for tid, task in tasks.items() if task['group'] == int(gid)):
            raise ValueError('原势力任务与随机分组不一致')
    return dict(schema='offline-original-force-calendar-catalog-v1',
        sources={name: hashlib.sha256((HERE / name).read_bytes()).hexdigest() for name in source_paths},
        random_limit=int(random['raw_cfg']['iRandomTaskNum']), groups=groups, tasks=tasks,
        local_policy=dict(choice='sha256(actor,period,task), respecting original group quotas and ordinary global cap',
            missing_expiry='one daily refresh period', first_allocation='current period only',
            offline_refresh='replay unexpired refresh periods at last known level',
            level_change='fill newly eligible slots without replacing or regranting earlier assignments',
            end_time='next Beijing 10:00; entry expiry=grant period plus configured days'))


if __name__ == '__main__':
    destination = HERE / 'resources_force_calendar_catalog.json'
    destination.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(destination)
