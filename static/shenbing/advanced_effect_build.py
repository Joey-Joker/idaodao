"""Build exact original decorator callbacks from the owned bounded capture."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent

def build(source):
    path=Path(source);raw=path.read_bytes();capture=json.loads(raw)
    if capture.get('schema')!='owned-shenbing-combat-resources-v1'or not capture.get('read_only')or capture.get('native_calls')or capture.get('process_writes'):
        raise ValueError('owned read-only source required')
    data=capture['advanced']
    if not data.get('stable')or data.get('truncated')or data.get('missing')or data.get('expression_errors'):raise ValueError('incomplete advanced capture')
    previous_path=HERE/'catalog_deco.json';previous=json.loads(previous_path.read_bytes())['resources']
    if set(r['id']for r in data['rows'])!={int(k)for k in previous}:raise ValueError('exact20 decorator source required')
    resources={}
    for row in data['rows']:
        old=previous[str(row['id'])]
        for field in('group_id','priority','fields','type','scope','level_group_ids','skill_categories','cast_length','life_damage_value','life_damage_factor','life_damage_param'):
            if row[field]!=old[field]:raise ValueError('new native/binary prefix mismatch '+str(row['id'])+'/'+field)
        combined=dict(old,**row)
        combined.pop('server_supported',None);combined.pop('guard_reason',None)
        if row['id']in(251021137,251021138,251021139,251021140):kind='damage_multiplier'
        elif row['id']==251021120:kind='cast_length'
        elif row['id']==251021124:kind='append_categories'
        elif row['fields']==[68]:kind='append_precast'if not row['functions']['PreCast']['null']else'empty_original_precast'
        elif row['fields']==[72]:kind='penetration_without_client_dispatch'
        else:raise ValueError('unreviewed advanced effect')
        combined['effect_kind']=kind;resources[str(row['id'])]=combined
    result=dict(schema='original-shenbing-advanced-effects-v1',version=1,
        source=dict(path=path.resolve().relative_to(HERE.parents[1]).as_posix(),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),session=capture['session'],
                    prefix_crosscheck_path=previous_path.relative_to(HERE.parents[1]).as_posix(),prefix_crosscheck_sha256=hashlib.sha256(previous_path.read_bytes()).hexdigest()),
        resources=resources,field_dispatch=data['field_dispatch'],field_dispatch_error=data['field_dispatch_error'],
        source_limits=['A null original client callback is not proof of an absent original server effect.',
            'Scope1 targets the actual SkillCategory vector; GroupID text is not a category target.',
            'DF_PENETRATION72 has no original client callback in the captured field-dispatch map.'],
        native_scalar_evidence=dict(path='advanced_effect_dispatch_native.txt',flat='3709EC1..ED5 int->f32 multiply->truncate',
                                   factor='3709F21..2E f32 multiply',cast_length='3709DD3..E0 f32 add'))
    dest=HERE/'advanced_effect_catalog.json';dest.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(dest),rows=len(resources),kinds={k:sum(r['effect_kind']==k for r in resources.values())for k in sorted({r['effect_kind']for r in resources.values()})})))

if __name__=='__main__':build(sys.argv[1])
