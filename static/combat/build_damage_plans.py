"""Verified resource plans, separating original fields from local damage policy."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from skill_damage_sources import damage_source

def clean_cell(cell):
    return dict(function=cell.get('operation_name'),
      operands=[dict(offset=x['offset'],**{k:v for k,v in x.items() if k!='offset'}) for x in cell.get('operand_strings',[])],
      raw=cell.get('raw'),payload_raw=cell.get('payload_raw'))

def main():
    captured=json.loads((HERE/'current_combat_capture.json').read_text(encoding='utf-8'))
    snapshot=captured['snapshot']
    if captured['identity'].get('read_only') is not True or snapshot['skills'].get('truncated') or snapshot.get('unresolved_dynamic_children'):
        raise ValueError('Incomplete/non-pure source capture')
    if snapshot['skills'].get('missing') or snapshot['statements'].get('missing'):raise ValueError('Missing exact skill dependencies')
    rows={r['id']:r for r in snapshot['skills']['rows']};statements={r['id']:r for r in snapshot['statements']['rows']}
    nodes={}
    for sid,row in rows.items():
        out=damage_source(row);out['selection']=row.get('selection');out['declared_subskills']=row.get('subSkills',{}).get('values',[])
        out['cooldown']=dict(check_type=row.get('cdCheckType'),length_ms=row.get('cdLength'),no_cd_count=row.get('noCDCount'))
        out['cost_mp']=row.get('costMP');out['functions']={}
        for name,fn in statements[sid].get('functions',{}).items():
            if fn.get('pointer')=='0x0':continue
            out['functions'][name]=dict(rtti=fn.get('rtti'),frames=[dict(
                conditions=[clean_cell(c) for c in frame.get('conditions',[])],
                operations=[clean_cell(c) for c in frame.get('operations',[])]) for frame in fn.get('frames',[])],
                errors={k:v for k,v in fn.items() if k.endswith('_error')})
        nodes[str(sid)]=out
    doc=dict(schema='verified-offline-combat-source-plans',version=1,
      source=dict(path=captured['source'],sha256=captured['sha256'],read_only=True,passes=snapshot.get('passes')),
      nodes=nodes,wudu=dict(main_slots=[17100001,17105001,17106001,17107001],
        original_combo_children=[17100101,17100201,17100301],existing_offline_first_child=17100101,
        unconditional_logic_child=dict(parent=17106001,child=17106501)),
      npc_ai_literals={'10105649':[62105,26261,62805,62600,62400,62350,62340],
        '10105653':[61001,61535,61555,61565,61545,66618,70020],
        '10105666':[66601,66576,26261,66602,66610,66515]},
      source_limits=['AI action/condition numeric enums not recovered; these lists are original literals, not executed priorities.',
        'A declared subSkills list does not establish timing or unconditional execution of every child.',
        'Original full damage formula and mitigation/hit/crit/block engine absent from capture; default direct-damage C++ behavior was not observed.',
        'NeedsStatus CompareHeight must not be interpreted as absolute worldZ; original height predicate consumer needs separate evidence.',
        'QS payload operand sampler reports first3 slots irrespective of true function arity; trailing read errors for unary functions are not invented extra arguments.'],
      optional_local_formula=dict(policy='offline-original-coeff-linear-outer-inner-v1',original_server_formula=False,
        expression='max(0, truncate(flat + factor*mean_external_attack + param*mean_internal_attack + gongli_factor*gongli))',
        caveat='Factor/Param association with external/internal attacks is an explicit local reconstruction choice, not an independently recovered original formula. No invented constant-per-key damage; original skill coefficients retained. Defense, crit/block, status/buff corrections absent.'))
    (HERE/'minimal_damage_action_plans.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    print('nodes',len(nodes),'source',captured['sha256'])
if __name__=='__main__':main()
