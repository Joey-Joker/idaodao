"""Original XP numeric inputs/current initializer and bounded gain-source audit."""
from pathlib import Path
import hashlib,json,re,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path.insert(0,str(CORE))
from career_profiles import load_profiles
from native_power4 import aligned_pair,POLICY as XP_POLICY

def stamp(path):return dict(path=str(path.relative_to(CORE)).replace('\\','/'),sha256=hashlib.sha256(path.read_bytes()).hexdigest())

def build():
    profiles=load_profiles(130);rows=[];nuqi={};nuqi_copies=0
    for cid,p in profiles.items():
        # Current Items constructor plus its explicit XP4 alignment. These are profile
        # integer inputs,not a request to instantiate Items on a real save.
        initial={i:(v,v)for i,v in enumerate(p['powers'])if i in(0,1)or v>0}
        legacy_has_xp4=4 in initial;initial[4]=aligned_pair(p)
        rows.append(dict(career=cid,name=p['name'],level=130,original_xp_max=p['fight'][64],
            original_xp_restore_literal=p['fight'][65],profile_power4_literal=p['powers'][4],
            items_initializer_has_xp4=4 in initial,initialized_power4=initial.get(4),
            missing_server_current_max_pair=4 not in initial,
            legacy_positive_only_initializer_has_xp4=legacy_has_xp4))
        for row in p['resources']['rows']:
            value=row['words'][29]
            if value:
                nuqi_copies+=1
                old=nuqi.setdefault(row['id'],dict(skill=row['id'],original_m_nNuqiAddValue=value,profiles_containing_resource=[]))
                if old['original_m_nNuqiAddValue']!=value:raise ValueError('Contradictory original Nuqi field for exactID')
                old['profiles_containing_resource'].append(cid)
    common=CORE/'static/dungeons/event_chain/common_logic';calls=[];files=list(common.glob('Common_*.lua'))
    for path in files:
        for line,text in enumerate(path.read_text(encoding='utf8-sig').splitlines(),1):
            names=re.findall(r'qs\.([A-Za-z_]\w*)\s*\(',text)
            for name in names:
                if 'XP'in name or 'Xp'in name:calls.append(dict(source=stamp(path),line=line,function=name,text=text.strip()))
    report=dict(schema='xp4-initialization-and-retained-source-audit-v1',read_only=True,
        sources=[stamp(CORE/p)for p in ('career_profiles.py','native_gameplay.py','native_power4.py','native_growth_profile.py',
            'progression_state.py','static/attr_definition_original.xml','static/attr_level_rows.json','static/careers/career_runtime_profiles.json',
            'static/combat/gaibang_xp_power_evidence.json','static/combat/audit_xp_initialization_sources.py')],
        original_native_mapping='static/combat/gaibang_xp_power_evidence.json',power_index=4,
        original_attribute_indices=dict(maximum=64,restore=65),original_raw_precision=1,
        initialization=rows,
        current_offline_recovery=dict(policy=XP_POLICY,current_when_missing=0,login_refill=False,
            interpretation='Original maximum/restore literal;active1point/second eligibility and unit are explicitly reconstructed,not recovered official acquisition.'),
        retained_common_scope=dict(files=len(files),xp_named_qs_calls=calls,
            interpretation='These retained calls are ShowActorXp presentation;native21B7870->1ADE1F0 invokes three UI showXP methods. This is not a proved resource4 grant;AS3 internals/server tutorial reward are not recovered here.'),
        positive_numeric_input=dict(field='E_RES_ATTR_XP_RESTORE',index=65,
            known='Original positive integer restore literal is captured;it is a legitimate numeric candidate for an explicit offline restore rule.',
            unknown='Original tick unit,eligibility,combat gain and authoritative restore consumer are not recovered by this audit. Do not claim1point/second is proved.'),
        distinct_field=dict(name='m_nNuqiAddValue',offset='0x74',reflection='49EB528..49EB54A',nonzero_unique_definitions=len(nuqi),catalog_row_copies=nuqi_copies,
            samples=list(nuqi.values())[:30],proves_xp_gain=False,
            catalog_scope='Shared resource rows occur in multiple profiles;their presence is not that career learned/cast permission.',
            reason='Name/offset is original,not a proved application to the distinct XP atom/cache120124/power4. Do not reuse it as per-hit XP.'),
        proven_positive_xp_producer=None,
        fix_preconditions=['Server effect state must carry an explicit current/max power4 pair;original max comes from fight64.',
            'Initialization may use current0 when no authoritative existing current exists;never silently fill500/fullXP to bypass the cost gate.',
            'Preserve/clamp an actually owned current when maxima refresh;missing pair is not proof current equals maximum.',
            'Any per-second/per-hit gain still needs recovered execution evidence or a separately labeled explicit offline policy.'],
        limits=['Only named retained Common calls and listed original fields were audited,not every original server/Buff table.',
            'A positive attr restore value or visible XP UI is not a complete original acquisition mechanism.',
            'No live read,career switch,resource grant,save mutation or production route change.'])
    out=HERE/'xp_initialization_source_audit.json';out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return report

if __name__=='__main__':
    d=build();print(json.dumps(dict(careers=len(d['initialization']),missing_xp4=sum(r['missing_server_current_max_pair']for r in d['initialization']),
        original_maxima=sorted({r['original_xp_max']for r in d['initialization']}),original_restore_literals=sorted({r['original_xp_restore_literal']for r in d['initialization']}),
        xp_named_retained_calls=len(d['retained_common_scope']['xp_named_qs_calls']),proven_positive_xp_producer=d['proven_positive_xp_producer']),ensure_ascii=False))
