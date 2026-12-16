"""Activate scoped presentation only with the owned client stopped."""
from pathlib import Path
import datetime,hashlib,json,os,uuid
HERE=Path(__file__).resolve().parent

def main():
    import offline_prototype as owned
    for path in owned.session_paths():
        record=owned.load_record(path)
        if record.get('state')=='complete' or not record.get('game'):continue
        handle=owned.owned_handle(record['game'])
        if handle:owned.close(handle);raise ValueError('请先关闭当前本地客户端再部署登场表现')
    from native_dungeon_intro_catalog import validate_sources
    from native_all_dungeon_content import supported_maps
    from native_dungeon_presentations import plan
    validate_sources()
    plans=[plan(mid,b['boss_id']) for mid in supported_maps() for b in __import__('native_all_dungeon_content').content(mid)['bosses']]
    if len(plans)!=235 or sum(p['mode']=='original' for p in plans)!=81:raise ValueError('Presentation source scope changed')
    label=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
    folder=HERE/'deployment_backups'/('boss_appearances_'+label);folder.mkdir(parents=True)
    manifest=[]
    for source in HERE.glob('*.json'):
        if not (source.name.startswith(('role_','offline_inventory')) or source.name in ('offline_roles.json','offline_dungeon_rules.json')):continue
        raw=source.read_bytes();(folder/source.name).write_bytes(raw)
        manifest.append(dict(name=source.name,length=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    (folder/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    path=HERE/'offline_dungeon_rules.json';data=json.loads(path.read_text(encoding='utf8'))
    data['boss_appearances']=dict(enabled=True,policy='offline-born-and-scoped-camera-v1',
        details='BOSS_APPEARANCES_OFFLINE_RULES_CURRENT.txt',original_server_trigger_restored=False)
    temp=path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    with temp.open('w',encoding='utf8',newline='\n') as stream:
        stream.write(json.dumps(data,ensure_ascii=False,indent=2)+'\n');stream.flush();os.fsync(stream.fileno())
    os.replace(temp,path)
    from native_dungeon_intros import enabled
    if not enabled(HERE):raise ValueError('Presentation deployment flag did not validate')
    print(json.dumps(dict(enabled=True,bosses=len(plans),backup=str(folder)),ensure_ascii=False))

if __name__=='__main__':main()
