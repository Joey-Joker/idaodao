"""Next-batch layer evidence/spec; never rewrites active release artifacts."""
from pathlib import Path
import hashlib
import json
import re

CORE=Path(__file__).resolve().parents[2]
OUT=CORE/'static/skill_semantics'


def clean(text):return re.sub(r'<[^>]*>','',text or '').replace('\r','').strip()


def main():
    refs={}
    def read(rel):
        raw=(CORE/rel).read_bytes();refs[rel]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
        return json.loads(raw)
    careers=read('static/careers/career_skill_profiles.json')['careers']
    desc={r['id']:r for r in read('static/skills/description_lua_audit.json')['rows']}
    knack=read('static/knack/catalog.json')['tables']['KnackCfgTable']
    shared=read('static/combat/shared_buff_resources.json')
    roots=[];options=[]
    for career in careers:
        for skill in career['principal_skills']:
            original=desc[skill['skill_id']]['detailed']or desc[skill['skill_id']]['tips']
            if re.search(r'层|下两次|次技能|3次',clean(original)):
                roots.append(dict(career=career['career_id'],name=skill['name'],root=skill['skill_id'],
                                  original=original,plain=clean(original)))
    for row in knack:
        if not row['bIsKnackPoint']and re.search(r'层|下两次|次技能|3次',row.get('szKnackTips','')):
            options.append(dict(career=row['eCareer'],knack_id=row['iKnackID'],name=row['szKnackName'],
                                original=row.get('szKnackTips',''),deco_group=row['iSkillDecoID']))
    rows=[];cells=[]
    for i in range(1,7):
        name=f'static/combat/65b19ffb1e734b85860f414ad20e25c2_entry_conditions_batch{i}.json'
        for row in read(name)['conditions']['rows']:
            rows.append(row)
            for fn,function in row['functions'].items():
                for frame in function['frames']:
                    for part in('conditions','operations'):
                        for cell in frame[part]:
                            values=[a['value']for a in cell['arguments']]
                            if set(values)&{'125105','20003032'}:
                                cells.append(dict(source=name,skill=row['id'],callback=fn,frame=frame['index'],
                                    part=part,operation=cell['operation_name'],arguments=values,
                                    original_cell=cell))
    originals={r['id']:r for r in rows}
    r=shared['definitions']['20003032']
    profile8=next(row for row in knack if row['iKnackID']==47202)
    result=dict(schema='two-buff-local-stack-evidence-candidate-v1',no_live_operations=True,
        active_release_files_written=False,production_hook_applied=False,
        source_fingerprints=refs,
        coverage=dict(principal_roots=sum(len(c['principal_skills'])for c in careers),selectable_knack_options=sum(not r['bIsKnackPoint']for r in knack),
                      root_layer_text_hits=len(roots),knack_layer_text_hits=len(options)),
        original_layer_texts=dict(roots=roots,knack_options=options),original_target_cells=cells,
        enabled_candidate_targets=[125105],deferred_targets=[20003032],
        rules={
            '125105':dict(local_binding='Jianxiang',binding_is_original_proved=False,
                binding_reason='Exact eight original attack CostExtra DelBuffLayer references plus current Jianxiang charge descriptions;original producer callbacks/definition were not captured.',
                original_definition_captured='125105'in shared['definitions'],
                original_group_membership=next(row for row in shared['membership_index']if row['id']==125105),
                original_buff_maximum=None,local_cap=5,local_cap_reason='Largest exact described grant;not a recovered Buff maxStack.',
                grants=[
                    dict(kind='tianxiang_heal_success',root=12101001,condition='current non-healing stance and actual positive healing result',
                         layers=2,lifetime_ms=12000,mode='set/replace;never increment',value_source='current exact root description'),
                    dict(kind='tianxiang_umbrella_wuqu',root=12109001,condition='actual committed selected47202/deco12109001 and current non-healing stance',
                         layers=5,lifetime_ms=5000,mode='set/replace;never increment',layers_source=profile8['szKnackTips'],
                         lifetime_source='existing offline missing-duration fallback5000ms;original selected description has no duration'),
                ],
                local_consumption=dict(amount=1,when='one owning successful accepted cast,not every hit',
                    exact_callback_skills=[12104001,12107001,12108001,12112101,12112201,12112301,12114001,12400001],
                    damage_bonus_percent=23,damage_bonus_source='current exact descriptions;owner damage-order integration remains pending',
                    nonzero_remainder='preserve source,instance,expiry and update only layers',zero_remainder='remove exact instance only'),
                new_timing_or_server_claims=False,
                unknowns=['125105 original definition/name/producer callbacks/maxStack',
                          'AddBuff argument4 and DelBuffLayer argument1 original semantics',
                          'native layer-count update/replace consumer and damage-order integration'],
                local_precedence='New valid heal reward replaces five existing uses with two;new valid Wuqu reward replaces existing uses with five. This precedence is explicit local policy.',
                failure_boundaries=['foreign or missing source/layers/instance rejected','immutable pre-state fingerprint/version quote',
                    'Store failure discards quote and receipts','actor/map/scene/instance scope required',
                    'server cast serial plus root/flow dedup;client flow alone never used',
                    'other Buffs retain existing single-refresh rules']),
            '20003032':dict(enabled=False,original_metadata={k:r[k]for k in('id','group','maxStack','categories','flags','raw_sha256')},
                observed_consumer_skill=20001501,root=20001001,
                original_root_description=desc[20001001]['detailed'],
                original_consumer_precast=originals[20001501]['functions']['PreCastFunc'],
                original_buff_skillout=r['functions']['SkillOutFunc'],
                not_equal_to='Ten-layer Mingyu internal force described for20002001,whose producer Buff ID is unproved here.',
                proposed_offline_window_ms=3000,proposed_rule='min(11,1+floor(clamp(actual_owned_elapsed_ms,0,3000)*11/3000))',
                proposed_window_source='existing offline combo3s,not original charge-step timing',
                required_proof='fresh owning actual third-stage charge elapsed,not input count',
                missing=['producer tick path/step times','original consume or clear timing','owner actual elapsed proof'],
                default_action='defer/reject charge event;noautomatic stack grants'),
        },
        excluded_boundaries=['Tianxiang125105 is not XiangQi resource9 and not proved to be spring-light3-stack healing Buff.',
            'Yihua20003032 cap11 cannot be conflated with ten-layer Mingyu internal force.',
            'No all-career AddBuff stacking or blanket DelBuffLayer interpretation is proposed.',
            'Current candidate is unimported;frozen237-file release remains unchanged.'])
    path=OUT/'skill_buff_layers_candidate_spec.json'
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(result['coverage'],ensure_ascii=False))
    return result


if __name__=='__main__':main()
