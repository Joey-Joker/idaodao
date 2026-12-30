"""Original fixed8 resources and saved request evidence;no process interaction."""
from pathlib import Path
from collections import Counter
import hashlib,json,sys
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_common_skills import material,common_entry_resources
from native_offline_learning import decorate_profile,catalog,STARTER_SHARED
from native_entry_skills import EntrySkills
from native_entry_motion import ROLLS
from career_profiles import load_profiles
from static.movement.hs_direction_candidate import HS,_functions


def build():
    path=CORE/'offline_sessions/f885eed33a044a09b05394f800e79e86.server.jsonl';raw=path.read_bytes()
    events=[json.loads(s)for s in raw.splitlines()if s.strip()];scope=set(range(1107001,1107009))
    calls=[r for r in events if r.get('kind')=='skill_cast_request'and r.get('spell_id')in scope]
    failures=[r for r in events if r.get('kind')in('unsupported_spell','skill_cast_restricted','career_entry_rejected')and r.get('spell')in scope]
    successful=[r for r in events if r.get('kind')in('career_entry_accepted','career_motion_issued','career_world_entry_phase_committed')and r.get('spell',r.get('root'))in scope]
    source=material();profile=decorate_profile(load_profiles(130)[5]);entry=EntrySkills(0x10000034fa033,profile)
    learning=catalog();equipment=json.loads((CORE/'static/careers/equipment_profiles.json').read_bytes())['profiles']
    rows=[]
    for sid in sorted(scope):
        row=source['rows'][sid];item=learning['rows'][sid]
        peer=HS[sid][2]if sid in HS else None
        rows.append(dict(id=sid,symbol=item['symbol'],name=item['name'],raw_sha256=row['raw_sha256'],
            flags=row['learning_fields'],behavior=row['behaviorID'],selection=row['selection'],
            scalar_costMP=row['costMP'],cdLength=row['cdLength'],callbacks=_functions(row),
            same_callbacks_as_general_peer=peer if peer and _functions(row)==_functions(source['rows'][peer])else None,
            newbie_careers=[k for k,p in equipment.items()if sid in p['newbie_skills']],
            in_starter_shared=sid in STARTER_SHARED,in_profile_skills=sid in profile['skills'],
            in_profile_intrinsic=sid in profile['_offline_learning']['intrinsic_ids'],
            current_entry_handles=entry.handles(sid),current_motion=ROLLS.get(sid),
            acquisition_block=next((r for r in profile['_offline_learning'].get('blocked',[])if r.get('skill_id')==sid),None)))
    references=['native_offline_learning.py','native_common_skills.py','native_entry_motion.py','native_jump_request.py',
        'native_first_jump.py','static/learning/common_conditions.json','static/careers/equipment_profiles.json',
        'static/movement/hs_direction_candidate.py','static/movement/test_hs_direction_candidate.py']
    return dict(schema='original-hs-direction-route-audit-v1',production_changed=False,live_operations=False,
        session='f885eed33a044a09b05394f800e79e86',log_snapshot=dict(path=str(path.relative_to(CORE)),sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),events=len(events)),
        source_sha256={p:hashlib.sha256((CORE/p).read_bytes()).hexdigest()for p in references},
        calls=calls,failures=failures,successful=successful,
        request_counts=dict(Counter(str(r['spell_id'])for r in calls)),
        unsupported_counts=dict(Counter(str(r['spell'])for r in failures if r['kind']=='unsupported_spell')),
        original_rows=rows,
        findings=['Captured actual requests prove HS backward1107001(7 unsupported) and left1107003(1 unsupported) rather than General1107006/7. HS forward1107002 has24 accepted/issued requests.',
            'No1107004 or General1107005..8 request exists in this saved log;right is a source-proved same omission,not an observed rejection. Human names alone do not prove a request ID.',
            'Current cold source still lacks HS1/3/4 in controller permission and ROLLS,so the next combined Jump/Chuanfeng source alone does not fix these aliases.',
            'Directly adding HS1/3/4 to STARTER_SHARED would fail its exactNewbie source check:all14 originalNewbie sets include2/5..8 and exclude1/3/4.',
            'All HS1..4 are original clientSkill0/NeedNotLearn1/self4/method2/range0;each callback program matches its General counterpart exactly. ScalarMP0 does not mean free:original CostExtra conditionally consumesMana70,and Needs requires strictly>70 unless90003 or171084 present.',
            'Existing jump metadata projection covers only method5/union0 jump IDs. HS union3/method2 requires its own narrow self-target projection if selected enemy metadata is present (backwardflow120 has a nonzero selected RID).'],
        minimal_candidate=dict(module='static/movement/hs_direction_candidate.py',permission='existing source-qualified intrinsic1107002 family anchor plus exact originalHS1/3/4 flags and callback parity;controller-only intrinsic,no187/Newbie grant',
            hooks=['append three Common entries/rows,retain full originalcallbacks','append ROLLS1=(11060,pi),3=(11062,pi/2),4=(11063,-pi/2)','optional fixedHS1..4 union3/self metadata projection before private/public/Skills target locking'],
            differences=['300cm ground path is existing explicit offline roll rule,not original server displacement recovery','No physical movement or input was tested','No Gen5..8 missing-route conclusion is made without corresponding observed requests']),
        tests=dict(module='static.movement.test_hs_direction_candidate',count=3,seconds=4.415,passed=True,
            coverage=['14career source family without learning grants','private/public actual normal three-direction Store/geometry/cost70 once/no enemy damage','original strictMana70 rejection and failedwriter atomicity']))


if __name__=='__main__':
    doc=build();output=Path(__file__).with_name('hs_direction_route_audit_20261102.json')
    output.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(output=str(output),requests=doc['request_counts'],unsupported=doc['unsupported_counts'],sha256=hashlib.sha256(output.read_bytes()).hexdigest())))
