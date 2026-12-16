"""Independent original Shenlou chain audit of detached003231 disk evidence."""
import collections, hashlib, json
from pathlib import Path
from audit_wudu_regeneration_runtime import compact

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[1]/'static/cultivation/runtime_20261101_003231/events.jsonl'


def main():
    snap=next(x['payload']['snapshot'] for line in SOURCE.read_text(encoding='utf-8-sig').splitlines()
              if (x:=json.loads(line)).get('payload',{}).get('kind')=='wudu_regeneration_resources')
    domain=snap['wudu_buff_domain']
    assert (domain['actual_rows'],domain['callbacks_read'],domain['candidate_rows'],domain['negative_rows'])==(119,1071,24,95)
    assert domain['errors']==[]
    shenlou=[r['row'] for r in domain['candidates'] if r['row']['group']==171301]
    assert len(shenlou)==10
    chains=[]
    for row in shenlou:
        assert row['param']==0 and '随时间回复蜃气' in row['description']
        nonempty={n:f for n,f in row['functions'].items() if f.get('frames')}
        assert set(nonempty)=={'BuffOutFunc'}
        frames=compact(nonempty['BuffOutFunc'])['frames']
        assert len(frames)==1
        condition=frames[0]['conditions']
        assert [(c['operation_name'],c['arguments']) for c in condition]==[('IsEventBuffAttrib',['ID','171300'])]
        actions=frames[0]['operations']
        target=['EventSource','EventTarget',str(171400+row['level']),'10000','1','0','1','None']
        own=['EventSource','EventSource','171013','10000','1','0','1','None']
        assert [(c['operation_name'],c['arguments']) for c in actions]==[('AddBuff',target),('AddBuff',own)]
        chains.append({'row':row['id'],'group':row['group'],'rank':row['level'],'exact_frames':frames,
                       'null_other_callbacks':[n for n,f in row['functions'].items() if f.get('pointer')=='0x0']})
    for marker in (171013,171300):
        row=next(r for r in domain['negative'] if r['id']==marker)
        assert len(row['function_pointers'])==9 and set(row['function_pointers'].values())=={'0x0'}
    negatives_with_modify=[r for r in domain['negative'] if 'ModifyProperty' in r['operation_names']]
    all_names=set(n for r in domain['negative'] for n in r['operation_names'])
    for row in snap['buffs']:
        for fn in row['functions'].values():
            for fr in fn.get('frames',[]):
                all_names.update(c['operation_name'] for c in (*fr['conditions'],*fr['operations']))
    result={
        'source':str(SOURCE),'sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        'human_constraint':'Original values required;20percent placeholder rejected and must not be enabled.',
        'domain_counts':{k:v for k,v in domain.items() if k not in ('candidates','negative')},
        'shenlou_original_description':shenlou[0]['description'],
        'ranked_outgoing_buff_chains':chains,
        'markers_with_nine_null_callbacks':[r for r in domain['negative'] if r['id'] in (171013,171300)],
        'all_retained_operation_names':sorted(all_names),
        'noncandidate_ModifyProperty_rows_with_missing_operands':negatives_with_modify,
        'candidate_buffs':[{**{k:v for k,v in r.items() if k!='functions'},'functions':{n:compact(f) for n,f in r['functions'].items()}}
                           for r in snap['buffs']],
        'skill_statements':[{**{k:v for k,v in r.items() if k!='functions'},'functions':{n:compact(f) for n,f in r['functions'].items()}}
                           for r in snap['statements']],
        'all_behavior_events':snap['behaviors'],
        'findings':[
            'Original periodic gauge restoration is now explicit from all10Shenlou descriptions; base-level0 never disproved it.',
            'BuffOut IsEventBuffAttrib171300 is a Buff event gate, not evidence of poison expiry; no tick interval or positive resource amount occurs in the retained chain.',
            'The original self ranked Shenlou row picks matching poison row. No proof ties character level130 to poison171405.',
            'All119rows were read in process but95negative rows only retain callback pointers/operation names in schema2. Numeric ModifyProperty operands therefore need preservation before claiming absence of restore modifiers.',
            'All7ClientLua stages are0 with empty source.17130801has8nullfunctions; no restored gauge passive expression was found there.',
        ],
        'generic_restore_field_sources':[
            {'file':'static/attr_definition_original.xml','definition_id':76,'field':'E_RES_ATTR_CUSTOM_0_RESTORE','precision':'1','description':'自定义资源0回复速度'},
            {'file':'static/attr_res_enum_registration.txt','va':['0x4C45784','0x4C457A6'],'native_enum':77,'warning':'Native enum77 is not XMLDefinitionId76 or wire cache index75; do not silently merge these domains.'},
            {'file':'static/advanced_skills/tracking_native_reflection.txt','va':['0x48C2C90','0x48C4CE4'],'finding':'Client stBuff schema has9callbacks/Group/Level/Param4B and flags, no named periodic resource rate/tick field.'},
        ],
        'unknown':['Numeric periodic restoration rate/tick, poison ordinary-vs-boss gain, Feique whiff refund; native/server source of effective restore attribute; actual rank-granting route for permanent Shenlou.'],
        'future_capture_fix':'schema3 reader now retains actual_rows_data and full negative callbacks/operands. This audit did not attach or run it.',
    }
    (HERE/'wudu_shenlou_runtime_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Verified10ranked Shenlou outgoing chains,119actual rows/1071callbacks; no gain amount; negative operand gap recorded.')


if __name__=='__main__':main()
