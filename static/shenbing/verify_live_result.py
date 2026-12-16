"""Compare saved, originally defined and actual post-restart outbound state."""
from pathlib import Path
import json,sys,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_role_store import load_roles
from shenbing_state import decode_progress
from native_shenbing_catalog import ShenbingCatalog
from shenbing_protocol import build_shenbing_data
from career_profiles import load_profiles
from native_shenbing_profile import compose_profile
from build_full_attr_cache_probe import build_cache_sync

def verify(token,actor):
    record_path=ROOT/'offline_sessions'/f'{token}.json'
    record=json.loads(record_path.read_text(encoding='utf-8'))
    if record['state']!='running':raise ValueError('verification session not running')
    events=[json.loads(line) for line in record_path.with_suffix('.server.jsonl').read_text(encoding='utf-8').splitlines()]
    selected=[e for e in events if e['kind']=='local_role_selected'][-1]
    if selected['actor']!=actor:raise ValueError('wrong selected role')
    events=[e for e in events if e['time']>=selected['time'] and e['kind']=='response']
    def packet(mid):return bytes.fromhex([e for e in events if e.get('mid')==mid][-1]['hex'])
    role=next(r for r in load_roles(ROOT/'offline_roles.json') if r['actor_id']==actor)
    save=json.loads((ROOT/f'role_inventory_{actor}.mall.json').read_text(encoding='utf-8'))
    progress=decode_progress(save['shenbing']);catalog=ShenbingCatalog()
    expected=build_shenbing_data(actor,catalog.snapshot_rows(progress),qls_enabled=progress['qls_enabled'],last_toggle_time=progress['last_toggle'])
    if packet(0x76c9)!=expected:raise ValueError('live Shenbing data differs from saved resources')
    profile=compose_profile(load_profiles(role['level'])[role['career']],progress)
    if packet(0x515)!=build_cache_sync(profile['primary_cache'],profile['fight']):raise ValueError('live attributes differ from composed save')
    result=dict(verified_at=time.time(),session=token,actor=str(actor),role=role['name'],level=role['level'],
        saved_progress=save['shenbing'],primary=profile['primary'],
        checks=dict(c9_matches_saved_progress=True,inactive_chapters_have_wire_zero=True,
                    live_attribute_cache_matches_resources=True),
        human_confirmed=['activation and first level','chapter cultivation and visible attributes','progress and attributes survive ordinary restart'],
        remaining=['conditional combat passives and skill decorators remain guarded before cost'])
    (Path(__file__).with_name('LIVE_VERIFICATION.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':verify(sys.argv[1],int(sys.argv[2]))
