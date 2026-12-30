"""Validate resources, back up local state, atomically activate the65-map policy.

Does not start/stop processes or alter any character save; run after the owned
client has stopped so its latest stores are included in the backup.
"""
from pathlib import Path
import datetime,hashlib,json,os,uuid
from native_all_dungeon_content import supported_maps,content,validate_sources
from native_all_dungeon_rewards import validate_sources as validate_rewards,item_policies
from native_mall_catalog import MallCatalog
from native_all_instance_admission import AllInstanceAdmission
HERE=Path(__file__).resolve().parent

def main():
    from offline_prototype import session_paths,load_record,owned_handle,close
    for record_path in session_paths():
        record=load_record(record_path)
        if record.get('state')=='complete' or not record.get('game'):continue
        handle=owned_handle(record['game'])
        if handle:
            close(handle);raise ValueError('请先关闭当前本地客户端，再启用全部话本')
    maps=sorted(supported_maps());admission=AllInstanceAdmission()
    if len(maps)!=65:raise ValueError('Unexpected dungeon scope')
    validate_sources();validate_rewards();item_policies(MallCatalog().policies)
    for mid in maps:
        e=admission.resolve_map(mid)
        if not admission.quote_entry(dict(actor_id=1,level=200),e['plane_id'])['allowed']:
            raise ValueError('Blocked original-map entry: '+str(mid))
        for boss in content(mid)['bosses']:
            if boss['max_hp']!=int(boss['original_definition']['attributes']['nMAX_HP']):
                raise ValueError('Original HP changed')
    label=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
    folder=HERE/'deployment_backups'/('all_dungeons_'+label);folder.mkdir(parents=True)
    files=[p for p in HERE.glob('*.json') if p.name.startswith(('role_','offline_inventory')) or p.name in ('offline_roles.json','offline_dungeon_rules.json')]
    manifest=[]
    for source in files:
        raw=source.read_bytes();target=folder/source.name;target.write_bytes(raw)
        manifest.append(dict(name=source.name,length=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    (folder/'manifest.json').write_text(json.dumps(dict(purpose='pre-all65-deployment character/rules backup',files=manifest),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    path=HERE/'offline_dungeon_rules.json';rules=json.loads(path.read_text(encoding='utf8'))
    rules.update(version=2,enabled=True,content='all65',policy='offline-dungeon-combat-v1',maps=maps,
        attributes='original_hp_attack_defense_no_scaling_no_damage_compensation',
        entry_limits='offline_unlimited_attempts',party='one_owned_character',rewards='persistent_queue_when_bag_full',
        authorization='User accepted complete offline reconstruction with marked differences; original attributes selected 2026-11-01',
        differences='ALL_DUNGEONS_OFFLINE_RULES_CURRENT.txt')
    temp=path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    with temp.open('w',encoding='utf8',newline='\n') as stream:
        stream.write(json.dumps(rules,ensure_ascii=False,indent=2)+'\n');stream.flush();os.fsync(stream.fileno())
    os.replace(temp,path)
    from native_dungeon_runtime import expanded_enabled
    from native_instance_exit_ui import build_hook
    if not expanded_enabled(HERE) or not build_hook(HERE).startswith('globalThis.__offlineExpandedInstanceExit=true;'):
        raise ValueError('Expanded production startup did not validate')
    print(json.dumps(dict(active=True,maps=len(maps),backup=str(folder),backed_up_files=len(files)),ensure_ascii=False))

if __name__=='__main__':main()
