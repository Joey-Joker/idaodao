"""在临时存档中逐个回放已接入的原始自身动作；不操作真实客户端。"""
from pathlib import Path
from types import SimpleNamespace
import collections,json,sys,time

CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static/learning')]
import audit_normal_skill_routes as audit
from literal_skill_books import material,entry_resources
from native_growth_profile import compose_profile


def main():
    data=material();audit.fixture.RuntimeTests.setUpClass()
    learned={s for b in data['books'].values()for s in b['learns']}
    entries=entry_resources(dict(id=5,_literal_book_skills=sorted(learned)))['entries']
    roots=sorted(learned&entries.keys())
    results=[];started=time.monotonic()
    for gender in range(3):
        base=dict(audit.load_profiles(130)[5],_role_gender=gender)
        profile=compose_profile(base,SimpleNamespace(cultivation={},shenbing={'rows':{},'qls_enabled':0,'last_toggle':0},
            equipped=[],fashion_active=0,fashion_sets={},skill_books={'literal':{'items':sorted(data['books']),'receipts':{}}}))
        case=audit.RouteCase(profile)
        try:
            for index,sid in enumerate(roots,1):
                entry=case.skills.entry_skills;entry.reset();entry.last_result={};case.skills.seen.clear()
                case.r.cooldowns.clear();case.r.casts.clear();case.skills.pending.clear();case.outputs.clear();case.events.clear()
                try:
                    case.route(sid,index);case.drain()
                    phases=[v for k,v in case.events if k in('career_entry_phase_committed','career_world_entry_phase_committed')]
                    results.append(dict(skill=sid,gender=gender,accepted=entry.last_result.get('accepted',False),
                        reason=entry.last_result.get('reason'),visuals=sum(int.from_bytes(v[4:8],'big')==0x15f for v in case.outputs),
                        phases=len(phases),failures=[dict(event=k,**v)for k,v in case.events
                            if k in('career_entry_rejected','dungeon_cast_rejected','dungeon_entry_phase_rejected')
                            or k in('career_entry_phase_committed','career_world_entry_phase_committed')and v.get('reason')is not None]))
                except Exception as exc:
                    results.append(dict(skill=sid,gender=gender,exception=repr(exc)))
        finally:case.close()
    report=dict(schema='isolated-original-self-action-route-audit-v1',live_input=False,store='temporary',
                gender_cases=3,roots=len(roots),temporary_entries=sorted(entries.keys()-learned),elapsed=time.monotonic()-started,results=results)
    target=CORE/'static/mall/fashion_resources/self_action_runtime_audit.json'
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print('cases',len(results),'accepted',sum(r.get('accepted',False)for r in results))
    print('exceptions',[r for r in results if 'exception'in r])
    print('rejects',collections.Counter(r.get('reason')for r in results if not r.get('accepted')))
    if any('exception'in r or r.get('accepted')and(not r['phases']or r['failures'])for r in results):
        raise SystemExit('Original action route audit contains unresolved execution failures')


if __name__=='__main__':main()
