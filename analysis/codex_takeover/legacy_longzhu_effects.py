"""Selected original legacy Longzhu physical decorators and combat operands."""
import copy,json
from functools import lru_cache
from pathlib import Path

PATH=Path(__file__).resolve().parent/'static/longzhu/legacy_decorators.json'

@lru_cache(maxsize=1)
def resources():
    return json.loads(PATH.read_text('utf8'))

def ready_groups():
    return frozenset(resources()['ready_groups'])

def effects(progress,career):
    from legacy_longzhu import effects as original_effects
    result=original_effects(progress,career,ready_groups=ready_groups())
    for row in result:
        row['deco_groups']=row['deco_ids']
        row['deco_ids']=sorted({did for gid in row['deco_groups'] for did in resources()['groups'][str(gid)]})
        row['mode']='legacy'
    return result

def selected(profile,row):
    data=resources();committed=set(profile.get('deco_ids',()))
    groups=profile.get('_legacy_longzhu_deco_groups',())
    output=[]
    for gid in groups:
        ids=data['groups'][str(gid)]
        if not set(ids)<=committed:raise ValueError('Legacy Longzhu physical decorator set incomplete')
        for did in ids:
            definition=data['definitions'][str(did)]
            if definition['scope']==0 and str(row['group_at8']) in definition['level_group_ids']:
                output.append((definition,definition['tail']))
    return sorted(output,key=lambda r:(r[0]['priority'],r[0]['id']))

def scalar_operations(profile,row):
    from native_career_enhancements import FIELD_PREFIX
    return [dict(row_id=d['id'],group_id=d['group_id'],priority=d['priority'],field=field,
                 prefix_name=FIELD_PREFIX[field],operation=('add','multiply','replace')[d['type']],
                 value=d['numeric_prefix'][FIELD_PREFIX[field]],source='legacy_longzhu')
            for d,_ in selected(profile,row) for field in d['fields'] if field in FIELD_PREFIX]

def panel(progress,career):
    from legacy_longzhu import catalog
    from native_longzhu import records
    original=catalog();saved=progress.get('legacy',{});hearts={r['position']:r for r in records(progress,career)}
    return [dict(position=r['position'],group=r['group'],current=r['current'],exp=r['exp'],
                 level=original.by_id[r['current']]['iLevel'],
                 mode=original.selected_mode(saved,career,r['position']),
                 heart_current=hearts[r['position']]['current'],heart_exp=hearts[r['position']]['exp'],
                 ready=r['group'] in ready_groups()) for r in original.records(saved,career)]
