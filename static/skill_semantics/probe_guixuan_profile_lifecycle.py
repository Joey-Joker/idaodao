"""复现归玄测试夹具原地开关失配，并对照正式初始化/资料刷新。"""
from pathlib import Path
import copy,hashlib,json,sys,traceback
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as audit
from native_zhenwu_shadow import CareerPuppet

FILES=('native_zhenwu_target_visuals.py','native_career_sequence.py','native_career_cast_bridge.py',
    'native_entry_skills.py','native_gameplay.py','native_career_entry_resources.py',
    'native_career_description_gate.py','native_growth_profile.py','career_session.py',
    'static/skill_semantics/probe_guixuan_profile_lifecycle.py')

def stamps():return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()for p in FILES}

def probe(mode):
    profile=copy.deepcopy(audit.load_profiles(130)[0])
    if mode=='enabled_before_construction':profile['_description_semantics_enabled']=True
    f=audit.RouteCase(profile);e=f.skills.entry_skills
    f.c.shadow=CareerPuppet(dict(actor_id=e.actor,career=0,model='00000000'),lambda *a,**kw:None)
    f.c.shadow.on_ground_sample(f.movement)
    if mode!='enabled_before_construction':
        f.profile['_description_semantics_enabled']=True
        if mode=='enabled_then_update_profile':f.skills.update_profile(f.profile)
    result=dict(mode=mode,profile_enabled=e.profile['_description_semantics_enabled'],
        entry_enabled=e.data['entries'][18112101].get('description_semantics')is True)
    try:
        f.route(18112101,777)
        result['plan_sequence']=type(e.pending['plan'].get('_career_sequence')).__name__
        packets=e.poll()
        result['first_phase_sequence']=[type(p.get('career_sequence')).__name__ for p in e.issued.values()if p['kind']=='default']
        result['accepted_packets']=len(f.r.accepted(packets));result['accept_success']=True
    except AttributeError as exc:
        result.update(accept_success=False,error=str(exc),traceback=traceback.format_exc())
        if mode!='enabled_after_construction_without_refresh':raise
    finally:f.close()
    return result

def main():
    before=stamps();audit.fixture.RuntimeTests.setUpClass()
    rows=[probe(mode)for mode in('enabled_before_construction','enabled_after_construction_without_refresh','enabled_then_update_profile')]
    if [row['accept_success']for row in rows]!=[True,False,True]:raise AssertionError(rows)
    after=stamps();report=dict(schema='guixuan-profile-lifecycle-probe-v1',source_before=before,source_after=after,
        source_stable=before==after,observations=rows,
        conclusion='归玄None错误来自Entry构造后原地启用描述开关却未刷新entry资源的夹具违约；正式初始化/资料刷新成功，无运行时补丁。',
        production_contract=['native_career_description_gate.project在compose_profile入口生成启用profile',
            'career_session.activate和sync_shenbing_profile调用Skills.update_profile',
            'Skills.update_profile调用EntrySkills.update_profile，后者刷新description entry资源'],
        runtime_modified=False,client_validated=False)
    path=Path(__file__).with_name('guixuan_profile_lifecycle_probe_20261116.json')
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(report=str(path),source_stable=report['source_stable'],observations=[{k:v for k,v in r.items()if k!='traceback'}for r in rows]),ensure_ascii=False))

if __name__=='__main__':main()
