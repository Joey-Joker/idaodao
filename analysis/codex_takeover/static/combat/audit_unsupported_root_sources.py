"""Historical original-source evidence for66 initially unsupported non-XP roots.

No game process, gameplay request, skill permission or production profile edit.
Learn/perk identity, declared membership and actual executable CastSkill edges
remain distinct. A source vector proves neither exclusion nor full scheduling.
"""
from pathlib import Path
from collections import Counter
import hashlib,json,mmap,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];GAME=CORE.parents[1]
NAMES=('CostExtraFunc','NeedsCostExtraFunc','NeedsStatusFunc','SelectPositionFunc','OnLearnFunc','PreCastFunc','LogicFunc','ShowInDynamicFunc')
FOCUS=(13101001,13102101,17101001,17102001,18103001)

def load(path):return json.loads((CORE/path).read_text(encoding='utf8-sig'))
def stamp(path):
    p=CORE/path;raw=p.read_bytes()
    return dict(path=path,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def compact(fn):
    return dict(pointer=fn.get('pointer'),frames=[dict(index=fr.get('index'),**{key:[dict(
        operation=c.get('operation_name'),arguments=[a.get('value')for a in c.get('arguments',[])])
        for c in fr.get(key,[])]for key in('conditions','operations')})for fr in fn.get('frames',[])])
def complete(r):
    if set(r.get('functions',{}))!=set(NAMES):return False
    return all('pointer'in f and not any(k.endswith('error')for k in f) and
        (f['pointer']=='0x0'or isinstance(f.get('frames'),list))for f in r['functions'].values())

def build():
    paths=['static/combat/entry_roots_normal_baseline.json','static/careers/career_runtime_profiles.json',
        'static/careers/career_skill_profiles.json','static/combat/minimal_damage_action_plans.json',
        'static/advanced_skills/wudu_full_domain_audit.json',
        'static/cultivation/runtime_20261031_222235/events.jsonl',
        'static/skills/CHILD_VISUAL_AUDIT.txt','static/skills/SkillLearnTable_1.xml',
        'static/dungeons/event_chain/common_logic/Common_88894565.lua',
        'static/jingmai/Data.Table.Acupoint.AcupointKnackTable_1265070484.xml']
    route=load(paths[0]);profiles=load(paths[1])['profiles'];catalog=load(paths[2])['careers']
    old=load(paths[3]);domain=load(paths[4]);source=CORE/paths[5]
    snapshot=next(json.loads(s)['payload']['snapshot']for s in source.read_text(encoding='utf-8-sig').splitlines()
        if json.loads(s).get('payload',{}).get('kind')=='wudu_tracking_resources')
    if snapshot.get('read_only')is not True or snapshot['definitions'].get('missing'):raise ValueError('Original tracking source incomplete')
    qs={r['id']:(r,paths[5])for r in snapshot['statements']if complete(r)}
    for r in domain['complete_skill_statements']:
        if complete(r):qs.setdefault(r['id'],(r,paths[4]))
    lua=(CORE/paths[8]).read_text(encoding='utf8')
    match=re.search(r'XP_SKILL_ID\s*=\s*\{(.*?)\}',lua,re.S)
    if not match:raise ValueError('Original career XP map unavailable')
    xp_ids=[int(x)for x in re.findall(r'^\s*(\d+)\s*,',match.group(1),re.M)]
    if len(xp_ids)!=14:raise ValueError('Exact14 career XP identities required')
    wanted=[r for r in route['rows']if r['baseline']['classification']=='unsupported_career_branch'and r['spell']not in xp_ids]
    if len(wanted)!=66:raise ValueError('Retained normal-route audit changed;review scope before rebuilding')
    sources=[stamp(p)for p in paths];rows=[];requests=[]
    for r in wanted:
        career=r['career'];sid=r['spell'];profile=profiles[str(career)];defs={d['id']:d for d in profile['resources']['rows']}
        d=defs[sid];principal=next((x for x in catalog[career]['principal_skills']if x['skill_id']==sid),None)
        chain=[];seen=set();todo=[sid]
        while todo:
            cur=todo.pop(0)
            if cur in seen:continue
            seen.add(cur);row=defs.get(cur)
            if row is None:chain.append(dict(id=cur,missing=True));continue
            chain.append(dict(id=cur,behavior_id=row['behaviorID'],declared_children=row['subSkills']['values'],
                logic_pointer=row['logicFunction'],precast_pointer=row['preCastFunction'],selection=row['selection'],
                cost_mp=row['costMP'],cooldown_ms=row['cdLength'],gcd_groups=row['gcdGroups']['values'],
                gcd_lengths_ms=row['gcdLengths']['values'],gcd_factors=row['gcdFactors']['values']))
            todo.extend(row['subSkills']['values'])
        captured={str(x):(dict(source=qs[x][1],functions={name:compact(f)for name,f in qs[x][0]['functions'].items()}))for x in seen if x in qs}
        missing=sorted(x for x in seen if x not in qs)
        native_passive=(d['words'][15]>>16)&255
        edges=[]
        for cur in seen:
            if cur in qs:
                for name,fn in qs[cur][0]['functions'].items():
                    for i,fr in enumerate(fn.get('frames',[])):
                        for op in fr.get('operations',[]):
                            if op.get('operation_name')=='CastSkill':
                                edges.append(dict(parent=cur,member=name,frame=i,conditions=compact(dict(frames=[fr]))['frames'][0]['conditions'],
                                    arguments=[a.get('value')for a in op.get('arguments',[])]))
        classification=('confirmed_passive_ui'if native_passive else 'original_dispatch_edge_reviewable'if edges else
            'needs_complete_original_qs_capture'if missing else 'complete_gates_unknown_execution_topology')
        row=dict(career=career,career_name=r['career_name'],entry=sid,name=r['name'],
            actual_normal_route=r['baseline']['classification'],classification=classification,
            original_entry_reference=dict(current_skill_explain_symbol=principal['symbol']if principal else None,
                original_passive_symbol=principal.get('passive_symbol')if principal else None,native_passive_byte=native_passive,
                source='static/careers/career_skill_profiles.json;SkillExplain acquisition/UI identity only,not dispatch'),
            original_declared_graph=chain,complete_qs_sources=captured,uncaptured_qs_ids=missing,
            original_executable_edges=edges,original_execution_topology='unknown',
            dispatcher_restored=False,original_default_child_proved=False,
            boundaries=['Original child membership/order and a positive damage descendant are not normal Skills dispatch.',
                'Null Logic/PreCast pointers from the older prefix do not imply NeedsStatus/Cost/SelectPosition are null.',
                'Learn,SkillDeco/perk association and original naming may identify a skill family but do not establish its phase scheduler.'])
        rows.append(row)
        requests.append(dict(career=career,entry=sid,priority='focus'if sid in FOCUS else 'normal',
            full_qs_ids=missing,client_stage_source_tail_ids=sorted(seen),
            behavior_ids=sorted({x['behavior_id']for x in chain if x.get('behavior_id')}),
            purpose='Fixed exact membership literals only;capture gates/tails before any declared offline schedule.',
            limit='One bounded exact-bucket batch per reviewed subset;<=1MiB/10s,not all66 at once.'))
    callbacks=[]
    for f in domain['all_domain_functions']:
        for i,fr in enumerate(f.get('frames',[])):
            if any(o.get('operation_name')=='CastSkill'for o in fr.get('operations',[])):
                callbacks.append(dict(buff_id=f['id'],member=f['member'],frame=i,
                    condition_and_actions=compact(dict(frames=[fr]))['frames'][0],source=paths[4],
                    restriction='Buff callback only;does not prove this Buff is installed by an unsupported root or dispatches its initial phase.'))
    focus=[r for r in rows if r['entry']in FOCUS]
    result=dict(schema='unsupported-nonxp-root-original-source-audit-v1',read_only=True,no_live_operations=True,
        sources=sources,excluded_original_xp_ids=xp_ids,rows=rows,focus=focus,
        related_original_conditional_buff_edges=callbacks,
        existing_association_evidence=[
            dict(source=paths[6],kind='historical_original_perk_association',
                meaning='15303001/15303101 and15306001/15306101..2 identity relations;the source explicitly labels current base-child choice an offline policy.',
                proves_official_default_dispatch=False,within_nonxp_unsupported66=False),
            dict(source=paths[7],kind='legacy_learning_table',
                meaning='13101001 is an original learnable GB entry;legacy table also has outdated names/IDs,so cannot supply current child routing.',proves_official_default_dispatch=False),
            dict(source=paths[9],kind='different_namespace_skill_decorator',
                meaning='m_nSkillDecoID13102101 appears in an Acupoint effect;equal numeric value is not a Skill CastSkill edge.',proves_official_default_dispatch=False)],
        summary=dict(nonxp_unsupported=len(rows),classes=dict(Counter(r['classification']for r in rows)),
            proven_normal_entry_dispatches=sum(bool(r['original_executable_edges'])for r in rows),
            currently_working_claimed=0),
        source_boundaries=['This classifies retained original sources;no production router or profile was changed.',
            'These66 were unsupported in the frozen entry_roots_normal_baseline audit;this is historical scope,not current routing status.',
            'Unknown topology means neither mutual exclusion nor full sequential execution has been proved.',
            'CompareHeight threshold300 is an original predicate,not absolute worldZ;its native consumer must be respected.',
            'Existing complete Wudu predicates need no duplicate QS read;missing behavior timing and client-stage source remain separate requests.'])
    request=dict(schema='unsupported-root-minimal-metadata-requests-v1',read_only_plan=True,
        audit_source='static/combat/unsupported_root_source_audit.json',requests=requests,
        next_focus_missing_qs_ids=sorted({v for r in requests if r['priority']=='focus'for v in r['full_qs_ids']}),
        no_live_execution=True)
    return result,request

def main():
    result,request=build()
    (HERE/'unsupported_root_source_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (HERE/'unsupported_root_metadata_requests.json').write_text(json.dumps(request,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(result['summary'],ensure_ascii=False));print('focus missingQS',request['next_focus_missing_qs_ids'])

if __name__=='__main__':main()
