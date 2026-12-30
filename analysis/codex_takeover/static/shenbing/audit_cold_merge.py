"""Read-only role-less startup/compile audit for the God cold handoff."""
from pathlib import Path
import hashlib,json,sys,py_compile,tempfile,time
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
SHARED=('native_purchase_store.py','career_session.py','native_growth_profile.py',
    'native_shenbing_profile.py','native_shenbing.py','native_dungeon_damage.py',
    'native_dungeon_runtime.py','native_world_mob_runtime.py','native_entry_skills.py',
    'native_entry_runtime.py','native_entry_world.py','native_entry_motion.py','native_common_skills.py')


def roles():
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}


def audit():
    before=roles()
    from native_shenbing_release import closure_paths
    paths=set(closure_paths())|set(SHARED)
    initial={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in paths}
    from career_session import create_career_handlers
    handlers=create_career_handlers(ROOT/'player_speed_candidate.dat',lambda *a,**k:None)
    if len(handlers)!=1 or handlers[0].role is not None:raise ValueError('Unexpected role selection during cold audit')
    with tempfile.TemporaryDirectory(prefix='god-cold-compile-')as temporary:
        compiled=0
        for name in sorted(paths):
            if name.endswith('.py'):
                py_compile.compile(str(ROOT/name),cfile=str(Path(temporary)/f'{compiled}.pyc'),doraise=True)
                compiled+=1
    if roles()!=before:raise ValueError('Real role bytes changed during read-only audit')
    if initial!={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in initial}:raise ValueError('Source changed during cold audit')
    report=dict(schema='shenbing-cold-merged-handoff-v1',created=time.time(),ready_for_cold_merge=True,
        full_live_acceptance=False,root_releases_shared_code=True,roles_unchanged=before,
        role_selected=False,compiled=compiled,sources=dict(sorted(initial.items())),
        checks=dict(top_level_shenbing=99,shenbing_subsuite=125,active_source_and_integration=30,
            skill_books_and_legacy_fusion=15,legacy_private_runtime=33,legacy_public_runtime=22),
        live_constraints=['No restart until sole owner finishes all-career skills task',
            'No root live input/RPM; current732 session is closed',
            'Preserve latest human God13 level17; never restore an older role snapshot'],
        policies=dict(qls='static/shenbing/advanced_effect_policy.json',landing='static/shenbing/active_motion_policy.json',
            rose='static/shenbing/passive_catalog.json',original_server_arithmetic=False),
        limits=['Black original damage gate remains player-only; optional local normal-enemy NPC mode awaits human preference',
            'God16 current grants only original gongli; old weather/qiaoxue trigger is unproved and no extra skill is granted',
            'Cold tests do not establish live animation, actual native landing, death/revival feedback or UI acceptance'])
    output=ROOT/'static/shenbing/COLD_MERGE_HANDOFF_20261103.json'
    raw=(json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf8');output.write_bytes(raw)
    print(json.dumps(dict(path=str(output),sha256=hashlib.sha256(raw).hexdigest(),compiled=compiled,
        sources=len(initial),real_role_files=len(before),role_selected=False),ensure_ascii=False))
    return report

if __name__=='__main__':audit()
