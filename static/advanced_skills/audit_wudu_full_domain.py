"""Audit schema3 complete Wudu Buff operands from an existing capture file."""
import collections, hashlib, json, sys
from pathlib import Path

HERE=Path(__file__).resolve().parent


def semantic_function(fn):
    return [{kind:[(c['operation_name'],[a.get('value') for a in c.get('arguments',[])])
                   for c in frame[kind]] for kind in ('conditions','operations')}
            for frame in fn.get('frames',[])]


def audit(source):
    snap=next(x['payload']['snapshot'] for line in source.read_text(encoding='utf-8-sig').splitlines()
              if (x:=json.loads(line)).get('payload',{}).get('kind')=='wudu_regeneration_resources')
    domain=snap['wudu_buff_domain'];rows=domain['actual_rows_data']
    assert len(rows)==domain['actual_rows'] and len({r['id'] for r in rows})==len(rows)
    cells=[];callback_count=0;errors=[];all_functions=[]
    for row in rows:
        assert len(row['functions'])==9 and 171000<=row['id']<=171999
        for name,fn in row['functions'].items():
            callback_count+=1
            all_functions.append({'id':row['id'],'member':name,'pointer':fn.get('pointer'),'frames':fn.get('frames',[])})
            if fn.get('error'):errors.append({'id':row['id'],'member':name,'error':fn['error']})
            for index,frame in enumerate(fn.get('frames',[])):
                for kind in ('conditions','operations'):
                    for cell in frame[kind]:
                        if cell.get('argument_error'):errors.append({'id':row['id'],'member':name,'error':cell['argument_error']})
                        for arg in cell.get('arguments',[]):
                            if arg.get('error'):errors.append({'id':row['id'],'member':name,'error':arg['error']})
                        cells.append({'id':row['id'],'name':row.get('name'),'member':name,'frame':index,'kind':kind,
                                      'operation':cell['operation_name'],
                                      'arguments':[a.get('value') for a in cell.get('arguments',[])],
                                      'argument_cells':cell.get('arguments',[])})
    assert callback_count==domain['callbacks_read'] and not errors
    assert all(r['param']==0 for r in rows)
    assert len(snap['statements'])==7 and all(r['clientLuaStage']==0 and r['clientLuaString']['value']=='' for r in snap['statements'])
    props=[c for c in cells if c['operation']=='ModifyProperty']
    restore_tokens=[c for c in cells if any(any(v in str(a).lower() for v in ('restore','recover','custom0','custom_0','回复','恢复','返还'))
                                         for a in [c['operation'],*c['arguments']])]
    baseline=HERE.parents[1]/'static/cultivation/runtime_20261101_003231/events.jsonl'
    old=next(x['payload']['snapshot'] for line in baseline.read_text(encoding='utf-8-sig').splitlines()
             if (x:=json.loads(line)).get('payload',{}).get('kind')=='wudu_regeneration_resources')
    by_id={r['id']:r for r in rows}
    compared_fields=('actual_id','name','description','behavior','group','level','maxStack','param','categories','flags')
    changes=[]
    for prior in old['buffs']:
        current=by_id.get(prior['id'])
        if current is None:
            # Fixed common Buff1065 lies outside the requested Wudu domain;
            # retain it through the same explicit current snapshot collection.
            current=next(r for r in snap['buffs'] if r['id']==prior['id'])
        for key in compared_fields:
            if current.get(key)!=prior.get(key):changes.append({'id':prior['id'],'field':key})
        for member,fn in prior['functions'].items():
            if semantic_function(fn)!=semantic_function(current['functions'][member]):
                changes.append({'id':prior['id'],'member':member})
    for prior in old['wudu_buff_domain']['negative']:
        current=by_id[prior['id']]
        names=list(dict.fromkeys(c['operation_name'] for fn in current['functions'].values()
                    for frame in fn.get('frames',[]) for kind in ('conditions','operations') for c in frame[kind]))
        if names!=prior['operation_names']:changes.append({'id':prior['id'],'field':'negative_operation_names'})
        for member,pointer in prior['function_pointers'].items():
            if (pointer=='0x0')!=(current['functions'][member].get('pointer')=='0x0'):
                changes.append({'id':prior['id'],'member':member,'field':'nullness'})
    skills_by_id={r['id']:r for r in snap['statements']}
    for prior in old['statements']:
        current=skills_by_id[prior['id']]
        for member,fn in prior['functions'].items():
            if semantic_function(fn)!=semantic_function(current['functions'][member]):
                changes.append({'skill_id':prior['id'],'member':member})
        for key in ('originalTooltipStrings','clientLuaStage'):
            if current.get(key)!=prior.get(key):changes.append({'skill_id':prior['id'],'field':key})
        if current['clientLuaString']['value']!=prior['clientLuaString']['value']:
            changes.append({'skill_id':prior['id'],'field':'clientLuaString.value'})
    assert not changes
    shenlou=[]
    for rank in range(1,11):
        row=next(r for r in rows if r['group']==171301 and r['level']==rank)
        f=semantic_function(row['functions']['BuffOutFunc'])
        assert len(f)==1 and f[0]['conditions']==[('IsEventBuffAttrib',['ID','171300'])]
        assert f[0]['operations']==[
            ('AddBuff',['EventSource','EventTarget',str(171400+rank),'10000','1','0','1','None']),
            ('AddBuff',['EventSource','EventSource','171013','10000','1','0','1','None'])]
        assert all(not semantic_function(fn) for name,fn in row['functions'].items() if name!='BuffOutFunc')
        shenlou.append({'id':row['id'],'rank':rank,'description':row['description'],'frames':f})
    assert not restore_tokens
    out={'source':str(source),'sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
         'human_constraint':'No fabricated regeneration/refund amount permitted.',
         'coverage':{'complete_domain_rows':len(rows),'callback_count':callback_count,'cells':len(cells),'errors':errors},
         'operation_counts':dict(collections.Counter(c['operation'] for c in cells)),
         'comparison_to003231':{'source':str(baseline),'sha256':hashlib.sha256(baseline.read_bytes()).hexdigest(),
             'prior_complete_buff_rows':len(old['buffs']),'prior_negative_rows':len(old['wudu_buff_domain']['negative']),
             'changes':changes,'warning':'Pointer addresses/raw expression headers are deliberately excluded from semantic comparisons.'},
         'original_shenlou_chains':shenlou,
         'all_modify_property_operands':props,'resource_related_atoms':restore_tokens,
         'all_domain_operation_cells':cells,'all_domain_functions':all_functions,
         'actual_buff_rows':rows,'complete_skill_definitions':snap['definitions'],
         'complete_skill_statements':snap['statements'],'complete_behaviors':snap['behaviors'],
         'explicit_auxiliary_buffs':snap['buffs'],'missing_behaviors':snap['behavior_missing'],
         'final_bounded_conclusion':'Original periodic restoration and poison/whiff triggers are textual facts, but no positive gauge gain/rate/tick or refund amount is present in these119complete client Buff rows,7SkillData statement sets,or their captured behavior expressions. This does not establish absence from unexamined resources or the missing original server.',
         'no_guessed_rule_authorized':True}
    (HERE/'wudu_full_domain_audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'coverage':out['coverage'],'modify_property_cells':len(props),
                      'modify_property_targets':sorted({c['arguments'][0] for c in props}),
                      'comparison_changes':changes,'shenlou_rank_chains':len(shenlou),
                      'buff_resource_related_atoms':restore_tokens},ensure_ascii=False,indent=2))


if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Pass one existing schema3 events.jsonl path; this script does not access any client.')
    audit(Path(sys.argv[1]))
