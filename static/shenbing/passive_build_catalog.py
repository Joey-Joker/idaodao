"""Source-bound, explicitly offline conditional Shenbing passive policy.

The client has no old server implementation for these32 passive definitions.
Chapter completion comes from original advance rows; effect composition is a
declared local rule. No runtime parses prose into numeric combat effects.
"""
from pathlib import Path
import hashlib,json

ROOT=Path(__file__).resolve().parents[2]
POLICY='offline-shenbing-conditional-passives-v1'
ROSE_TEXT=[
 ':释放饮血技后恢复500气血,调息30秒',':释放饮血技后恢复800气血,调息30秒',
 ':释放饮血技后恢复1200气血,调息30秒',':释放饮血技后恢复1500气血,调息30秒',
 ':释放饮血技后恢复1800气血,调息30秒',':释放饮血技后恢复2100气血,调息30秒',
 ':提高饮血技斩杀阈值4%',':提高饮血技斩杀阈值6%']
BLACK_TEXT=[':在无念中对敌方的伤害额外提升4%',':在无念中对敌方的伤害再提升8%',
 ':在无念中对敌方的伤害再提升12%',':在无念中对敌方的伤害再提升16%',
 *[':无念中增伤10%,无念杀意消耗减少75']*4]

def build():
    paths=('static/shenbing/catalog.json','static/shenbing/noadd_audit.json',
           'static/skills/description_lua_audit.json','static/learning/learning_catalog.json',
           'static/learning/common_conditions.json',
           'static/shenbing/a54e965d470840f1848b279d865fed46_passive_resources.json',
           'static/shenbing/a54e965d470840f1848b279d865fed46_drinking_names.json')
    documents={name:json.loads((ROOT/name).read_bytes()) for name in paths}
    data=documents[paths[0]];tables=data['tables'];passives={};unlock={}
    for sid,text in ((11,ROSE_TEXT),(12,BLACK_TEXT)):
        if tables['ShenbingPttTable'][str(sid)]['m_szChapterDescArray']!=text:
            raise ValueError('Original passive chapter descriptions changed')
        rows=sorted((r for r in tables['ShenbingLevelPttTable'].values() if r['m_nShenbingId']==sid),key=lambda r:r['m_nShenbingLevel'])
        if [r['m_nShenbingLevel']for r in rows]!=list(range(33)):raise ValueError('Original32-tier passive progression changed')
        boundaries=[r['m_nShenbingLevel']for r in rows if r['m_bIsAdvanceLevel']]
        if boundaries!=list(range(4,33,4)):raise ValueError('Original chapter advance boundaries changed')
        unlock[str(sid)]=boundaries
        for r in rows[1:17]:
            skill=r['m_nSkillIdArray']
            if len(skill)!=1:raise ValueError('Original passive identity changed')
            evidence=documents[paths[1]]['records'][str(skill[0])]
            if evidence['classification']!='empty_client_definition_combat_passive':raise ValueError('Unexpected conditional passive definition')
            passives[str(skill[0])]=dict(shenbing_id=sid,level=r['m_nShenbingLevel'],
                group_id=evidence['group_id'],rank=evidence['rank_word'])
    drink=[]
    for row in documents[paths[2]]['rows']:
        if row['name'].startswith(('饮血','长生饮血')):
            drink.append(dict(skill_id=row['id'],name=row['name'].strip(),
                text_sha256=hashlib.sha256(row['tips'].encode()).hexdigest()))
    if len(drink)!=14:raise ValueError('Expected source-qualified fourteen drinking roots')
    mode=next(r for r in documents[paths[3]]['rows']if r['skill_id']==2110001)
    if mode['name']!='无念模式'or mode['symbol']!='SKILLL_JH_ZhuanZhu':raise ValueError('Concentrate identity changed')
    native=documents[paths[5]]
    if(native.get('read_only')is not True or native.get('native_calls')is not False or native.get('process_writes')is not False
       or not native['skills'].get('capture_complete')or not native['buffs'].get('capture_complete')
       or native['skills'].get('errors')or native['buffs'].get('expression_errors')or native['buffs'].get('string_errors')):
        raise ValueError('Complete pure native passive capture required')
    actual={r['id']:r for r in native['skills']['rows']}
    for sid in passives:
        if any(fn.get('frames')for fn in actual[int(sid)]['functions'].values()):
            raise ValueError('Original conditional passive is no longer empty across all callbacks')
    raw_mode=actual[2110001]
    if not any(op['operation_name']=='EnterConcentrate' for f in raw_mode['functions']['LogicFunc']['frames']for op in f['operations']):
        raise ValueError('Original concentrate operation missing')
    def compact(frame):
        return {name:[dict(function=op['operation_name'],arguments=[a['value']for a in op['arguments']])
                          for op in frame[name]]for name in ('conditions','operations')}
    costs=[compact(f)for f in raw_mode['functions']['CostExtraFunc']['frames']]
    expected_costs=[int(op['arguments'][3])for frame in costs for op in frame['operations']if op['function']=='cost']
    if expected_costs!=[500,425,350,275,200]:raise ValueError('Original concentrate cost bands changed')
    marker={};active={};props={'WaigongAtkMin':7,'WaigongAtkMax':8,'NeigongAtkMin':2,'NeigongAtkMax':3}
    for row in native['buffs']['rows']:
        if row['group']not in(1199068,1199267):continue
        target=marker if row['group']==1199068 else active
        name='神器无念增加伤害判定'if row['group']==1199068 else'不败刀神'
        if row['name_utf8']!=name or row['maxStack']!=1 or not 1<=row['level']<=32 or str(row['level'])in target:
            raise ValueError('Native Black buff identity/rank mismatch')
        item=dict(buff_id=row['id'],group=row['group'],level=row['level'],name=name,raw_sha256=row['raw_sha256'])
        if row['group']==1199068 and row['categories']!=[0,0,0,0]:raise ValueError('Native Black marker fixed categories changed')
        item['fixed_categories']=list(row['categories'])
        modifiers={}
        for function,fn in row['functions'].items():
            if not fn.get('frames'):continue
            if function!='PersistFunc'or row['group']!=1199267:raise ValueError('Unrestored native Black buff callback')
            for frame in fn['frames']:
                if frame['conditions']:raise ValueError('Conditional native Black Persist requires extra evaluator')
                for op in frame['operations']:
                    args=[a['value']for a in op['arguments']]
                    if op['operation_name']!='ModifyProperty'or len(args)!=3 or args[0]not in props or args[1]!='Add':
                        raise ValueError('Unrestored native Black Persist operation')
                    value=int(args[2])
                    if args[0]in modifiers or not 0<=value<2**31:raise ValueError('Native Black Persist repeated/invalid property')
                    modifiers[args[0]]=value
        if row['group']==1199267 and set(modifiers)!=set(props):raise ValueError('Missing native Black attack property')
        item['attack_add']=modifiers;item['wire_indices']=props if modifiers else{}
        target[str(row['level'])]=item
    if set(marker)!=set(map(str,range(1,33)))or set(active)!=set(marker):raise ValueError('Native32-rank Black mapping incomplete')
    drinking=documents[paths[6]]['drinking'];candidate=documents[paths[6]]['candidate_names']
    if not drinking['capture_complete'] or drinking['missing'] or drinking['expression_errors'] or not candidate['capture_complete']:
        raise ValueError('Complete native drinking callback capture required')
    gates={}
    for row in drinking['rows']:
        frames={}
        for callback in ('PreCastFunc','LogicFunc'):
            selected=[]
            for ordinal,frame in enumerate(row['functions'][callback]['frames']):
                predicates=[op for op in frame['conditions']if op['operation_name']=='MatchRes'
                    and [a['value']for a in op['arguments']][:2]in(['EventTarget','Life'],['EventTarget','Rage'])]
                if predicates:selected.append(dict(ordinal=ordinal,**compact(frame)))
            if selected:frames[callback]=selected
        gates[str(row['id'])]=dict(skill_id=row['id'],group=row['group_at8'],raw_sha256=row['raw_sha256'],functions=frames)
    if len(gates)!=28:raise ValueError('Expected fourteen native drinking roots plus fourteen descendants')
    rose_decos={str(r['m_nShenbingLevel']):r['m_nSkillDecoIdArray']for r in tables['ShenbingLevelPttTable'].values()if r['m_nShenbingId']==11}
    return dict(schema='offline-shenbing-conditional-passives-v1',policy=POLICY,
        original_server_rules_recovered=False,
        sources=[dict(path=name,sha256=hashlib.sha256((ROOT/name).read_bytes()).hexdigest())for name in paths],
        chapter_unlock_levels=unlock,original_descriptions={'11':ROSE_TEXT,'12':BLACK_TEXT},
        passive_skill_ids=passives,drinking_roots=sorted(drink,key=lambda r:r['skill_id']),
        drinking_native=dict(definitions=gates,edges=drinking['edges'],rose_decorators_by_level=rose_decos,
            native_life_threshold_percent={'base':20,'251023017':24,'251023018':30},
            candidate_name_probe=dict(search_boundary=candidate['search_boundary'],selected_groups=candidate['selected_groups'],
                inference_limit=candidate['inference_limit'])),
        concentrate=dict(root_skill=2110001,name=mode['name'],player_only=True,boss_allowed=False,
                         cost_extra_null=raw_mode['functions']['CostExtraFunc']['null'],
                         original_cost_frames=costs,original_needs_cost_frames=[compact(f)for f in raw_mode['functions']['NeedsCostExtraFunc']['frames']],
                         original_cost_values=expected_costs),
        rose=dict(replacement_heals=[500,800,1200,1500,1800,2100,2100,2100],cooldown_seconds=30,
                  description_only_threshold_bonus_bp=[0,0,0,0,0,0,400,600],
                  replacement_threshold_bonus_bp=[0,0,0,0,0,0,400,1000],
                  healing_policy='offline-description-replacement-heal-v1',
                  native_threshold_requires_original_drinking_predicates=True),
        black=dict(additive_damage_bonus_bp=[400,800,1200,1600,1000,1000,1000,1000],
                   additive_xp_reduction=[0,0,0,0,75,75,75,75],
                   native_marker_by_level=marker,native_active_by_level=active,
                   binding_policy='offline-god12-rank-to-original-buff-level-v1',
                   name_only_descriptions_stale_at_advanced_levels=True,
                   execute_local_description_multiplier=False),
        local_rules=[
          'Only completed original advance chapters unlock chapter passives; no guessed inner-tier interpolation.',
          'Rose healing replaces previous chapter value by explicit local fallback; no matching Rose Buff was found in the bounded name probe.',
          'Native drinking original callbacks use20/24/30 percent Life gates, not prose20+6=26. Original target Buff and alternative Rage predicates must also be evaluated.',
          'Black chapter damage increments and late XP reductions accumulate; stacking is an explicit offline policy.',
          'Native Black per-level Persist attack literals take precedence; prose percentage multiplier is research metadata and disabled by default.',
          'Rose starts its30-second clock on an accepted drinking cast, including full HP; no heal or CD on rejected/retried casts.',
          'No passive grants flat login attributes. Lv17..32 retain unlocked conditional chapters alongside original new flat skill effects.',
          'Black requires the actual player-only non-boss concentrate target lease; NPC damage is never boosted.',
          'Original2110001 CostExtra costs500/425/350/275/200 under original mutually exclusive20268204..16 Buff bands.',
          'If original cost was already evaluated against that Buff, do not reduce it again. Zero is not converted into a debit or grant.',
          'Scene ledger and HP proposals install only after the owning resource/damage transaction commits successfully.'])

if __name__=='__main__':
    result=build();target=Path(__file__).with_name('passive_catalog.json')
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(path=str(target),skills=len(result['passive_skill_ids']),drinking_roots=len(result['drinking_roots']))))
