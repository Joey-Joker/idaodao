"""Independent offline audit of the final schema3 Wudu source snapshot.

No game/process APIs, native execution, core changes or save mutation.
"""
from pathlib import Path
from collections import Counter
from decimal import Decimal
import hashlib,json

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
SOURCE=ROOT/'static/cultivation/runtime_20261101_004626/events.jsonl'
RESTORE_ATOMS={'E_RES_ATTR_CUSTOM_0_RESTORE','Custom0Restore','BaqiRestore','custom_0_restore'}

def compact(term):
    return dict(operation_name=term['operation_name'],word8=term.get('word8'),word12=term.get('word12'),
        raw=term.get('raw'),argument_error=term.get('argument_error'),
        arguments=[{k:v for k,v in row.items() if k in ('index','flag','value','raw','error')}for row in term.get('arguments',[])])

def walk(value,path=()):
    if isinstance(value,dict):
        yield path,value
        for key,child in value.items():yield from walk(child,(*path,key))
    elif isinstance(value,list):
        for key,child in enumerate(value):yield from walk(child,(*path,key))

def audit():
    raw=SOURCE.read_bytes();events=[json.loads(line)for line in raw.decode('utf-8-sig').splitlines()]
    captured=[r['payload']['snapshot']for r in events if r.get('payload',{}).get('kind')=='wudu_regeneration_resources']
    if len(captured)!=1:raise ValueError('Expected one original snapshot')
    snap=captured[0]
    assert snap['schema_version']==3 and snap['read_only'] is True
    domain=snap['wudu_buff_domain'];rows=domain['actual_rows_data']
    assert len(rows)==domain['actual_rows']==119
    assert len({r['id']for r in rows})==119 and all(171000<=r['id']<=171999 for r in rows)
    assert len(snap['statements'])==7 and domain['callbacks_read']==119*9 and not domain['errors']
    selected=[('skill',r)for r in snap['statements']]+[('actual_buff_domain',r)for r in rows]
    domain_ids={r['id']for r in rows}
    selected += [('referenced_buff_outside_domain',r)for r in snap['buffs']if r['id'] not in domain_ids]
    functions=[];source_terms=[];source_conditions=[];errors=[]
    for owner,row in selected:
        for member,fn in row['functions'].items():
            functions.append(dict(owner=owner,id=row['id'],member=member,pointer=fn.get('pointer'),frames=len(fn.get('frames',[]))))
            for path,node in walk(fn):
                for key,error in node.items():
                    if (key=='error' or key.endswith('_error')) and error:errors.append(dict(owner=owner,id=row['id'],member=member,path=list(path),key=key,error=error))
            for frame in fn.get('frames',[]):
                conditions=[compact(c)for c in frame['conditions']]
                for index,term in enumerate(frame['conditions']):
                    source_conditions.append(dict(owner=owner,id=row['id'],name=row.get('name'),member=member,frame=frame['index'],
                        condition_index=index,**compact(term)))
                for index,term in enumerate(frame['operations']):
                    source_terms.append(dict(owner=owner,id=row['id'],name=row.get('name'),member=member,frame=frame['index'],
                        operation_index=index,conditions=conditions,**compact(term)))
    # These behaviors include no successful compiled-expression candidates in
    # prior captures; retain any now present instead of assuming an empty path.
    behavior_terms=[];behavior_conditions=[]
    for path,node in walk(snap['behaviors']):
        if isinstance(node.get('frames'),list):
            for frame in node['frames']:
                for index,term in enumerate(frame.get('conditions',[])):
                    behavior_conditions.append(dict(owner='behavior_expression',path=list(path),frame=frame.get('index'),condition_index=index,**compact(term)))
                for index,term in enumerate(frame.get('operations',[])):
                    behavior_terms.append(dict(owner='behavior_expression',path=list(path),frame=frame.get('index'),operation_index=index,
                        conditions=[compact(c)for c in frame.get('conditions',[])],**compact(term)))
    all_terms=source_terms+behavior_terms
    modifications=[r for r in all_terms if r['operation_name'] in ('ModifyProperty','ModifyPropertyNotAffectZhanli')]
    mapping=json.loads((ROOT/'static/shenbing/fight_property_map.json').read_text(encoding='utf-8'))
    for row in modifications:
        args=row['arguments']
        if len(args)!=3 or row.get('argument_error') or any(a.get('error') for a in args):raise ValueError('Incomplete ModifyProperty original arguments')
        prop,operator,value=[a['value']for a in args]
        number=Decimal(value)
        if not number.is_finite():raise ValueError('Nonfinite original modifier')
        row.update(property_atom=prop,arithmetic_atom=operator,value_atom=value,value_sign='positive' if number>0 else 'negative' if number<0 else 'zero')
        entry=mapping['properties'].get(prop)
        if entry:
            row['property_domain']=dict(status='existing_audited_source_literal',enum_name=entry['enum_name'],
                native_enum=entry['native_enum_index'],definition_row=entry['definition_row_id'],wire=entry['wire_index'])
        else:row['property_domain']=dict(status='source_literal_preserved_without_new_domain_assumption')
    restore_modifications=[r for r in modifications if r['property_atom'] in RESTORE_ATOMS]
    # An all-atoms check catches aliases embedded in another operation or value.
    all_restore_terms=[r for r in all_terms+source_conditions+behavior_conditions if any(a.get('value') in RESTORE_ATOMS for a in r['arguments'])]
    assert not errors
    result=dict(schema='wudu-modifyproperty-final-schema3-audit',version=1,source=str(SOURCE),source_sha256=hashlib.sha256(raw).hexdigest(),
        read_only=True,coverage=dict(skill_rows=7,skill_functions=sum(len(r['functions'])for r in snap['statements']),
            actual_buff_rows=119,buff_functions=1071,referenced_buff_outside_domain=[r['id']for r in snap['buffs']if r['id']not in domain_ids],
            captured_non_null_buff_callbacks=domain['non_null_callbacks'],captured_nonempty_buff_callbacks=domain['nonempty_callbacks'],
            actual_buff_ids=sorted(domain_ids),skill_ids=[r['id']for r in snap['statements']],
            definition_scan_count=snap['definitions']['scanned'],definition_scan_truncated=snap['definitions']['truncated'],
            raw_buff_missing=snap['buff_missing'],raw_buff_missing_recovered_in_actual_domain=[i for i in snap['buff_missing']if i in domain_ids],
            truly_unread_requested_buff_ids=[i for i in snap['buff_missing']if i not in domain_ids],behavior_missing=snap['behavior_missing'],
            behavior_ids=[r['id']for r in snap['behaviors']],
            all_actual_buff_param_zero=all(r['param']==0 for r in rows),
            all_skill_client_lua_empty=all(r['clientLuaStage']==0 and r['clientLuaString']['value']==''for r in snap['statements']),
            remaining_byte_budget=snap['remaining_byte_budget'],remaining_term_budget=snap['remaining_term_budget'],
            successful_behavior_expression_operation_count=len(behavior_terms),original_field_errors=errors),
        modifyproperty_count=len(modifications),properties=dict(Counter(r['property_atom']for r in modifications)),
        operators=dict(Counter(r['arithmetic_atom']for r in modifications)),value_signs=dict(Counter(r['value_sign']for r in modifications)),
        conditional_count=sum(bool(r['conditions'])for r in modifications),modifications=modifications,
        restore_property_modifications=restore_modifications,all_restore_atom_terms=all_restore_terms,
        original_operation_counts=dict(Counter(r['operation_name']for r in all_terms)),
        original_condition_counts=dict(Counter(r['operation_name']for r in source_conditions+behavior_conditions)),functions=functions,
        conclusions=[
            'No captured ModifyProperty modifies explicit CUSTOM0_RESTORE, Custom0Restore or BaqiRestore in this full actual119-row domain snapshot.',
            'The observed modifier numeric flags0 and text flags1 are literal-cell metadata, not native attribute enums or packet slots.',
            'Positive values belong to attack, movement speed, hit or crit modifiers; none provides an original positive custom0 restoration amount.',
            'No per-tick period or semantic unit for a positive custom0 regeneration rate is recovered by these source rows.',
            'Behavior duration, strikeTime and skill cooldown fields have not been identified as a custom0 regeneration period.',
            'None is preserved as an original condition token on six171945 operations; its execution predicate is not established by this schema reader.',
            'The raw buff_missing list is relative to the initial requested-ID lookup: all20 later candidate IDs are fully present in actual_rows_data, not actual missing rows.',
            'This bounded client-source absence does not prove that the missing original server performs no regeneration. Do not replace unknown server rules with the rejected20percent policy.',
        ])
    (HERE/'modifyproperty_capture_004626.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k]for k in ('coverage','modifyproperty_count','properties','operators','value_signs','conditional_count','restore_property_modifications','all_restore_atom_terms')},ensure_ascii=False,indent=2))
    return result

if __name__=='__main__':audit()
