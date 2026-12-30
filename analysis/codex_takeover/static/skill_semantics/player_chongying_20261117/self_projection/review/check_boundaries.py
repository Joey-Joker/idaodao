"""独立入口复核：临时实际Entry/Store，无客户端或服务启动。"""
from pathlib import Path
import hashlib,json,sys,time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
sys.path.insert(0,str(ROOT))
from static.skill_semantics import test_career_driver_parent as fixture


def main():
    output=HERE/'observed.json'
    if output.exists():raise FileExistsError('保留已有观察')
    files=('native_zhenwu_self_request.py','native_entry_runtime.py','native_dungeon_runtime.py',
           'native_world_mob_runtime.py','native_gameplay.py','native_career_image_entry.py',
           'native_career_image_damage.py','native_entry_skills.py')
    def sources():return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()for p in files}
    def roles():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
    before=sources();role_before=roles();start=time.perf_counter();results=[]
    fixture.DriverParentTests.setUpClass()
    for name in ('selected_mirror','unlearned','scene_not_ready'):
        x=fixture.DriverParentTests()
        try:
            f,r,e=x.ready();raw=fixture.chongying_request(917,0x1f000000000042 if name=='selected_mirror'else 0,e.actor)
            saved=f.store.path.read_bytes()
            if name=='unlearned':e.profile['skills']=[s for s in e.profile['skills']if s!=18109001]
            if name=='scene_not_ready':r.c.scene_ready=False
            preflight=r.preflight(0x172,raw)
            if preflight is None:r.accepted(f.skills.handle_request(0x172,raw)or[])
            accepted=e.last_result.get('accepted',False)
            results.append(dict(name=name,accepted=accepted,preflight_passed=preflight is None,
                                cast_installed=(18109001,917)in r.casts,store_unchanged=saved==f.store.path.read_bytes(),
                                events=f.events[-5:]))
            if name!='selected_mirror':assert not accepted and saved==f.store.path.read_bytes()
        finally:x.doCleanups()
    after=sources();data=dict(seconds=time.perf_counter()-start,results=results,source_before=before,
        source_after=after,changed_sources=[p for p in before if before[p]!=after[p]],
        real_character_unchanged=role_before==roles(),client_validated=False)
    output.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:data[k]for k in ('seconds','results','changed_sources','real_character_unchanged')},ensure_ascii=False))


if __name__=='__main__':main()
