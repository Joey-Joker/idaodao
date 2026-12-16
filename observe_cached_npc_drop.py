"""One-second parent-owned pure read of an already cached original drop table."""
import json,time,hashlib,uuid,argparse,os
from pathlib import Path
import frida
import offline_prototype as owned
HERE=Path(__file__).resolve().parent
live=[]
for path in owned.session_paths():
    record=owned.load_record(path)
    if record.get('state')!='running' or not record.get('game'):continue
    handle=owned.owned_handle(record['game'])
    if handle:owned.close(handle);live.append((path,record))
if len(live)!=1:raise RuntimeError('Expected one owned game')
path,record=live[0]
if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise RuntimeError('Unsupported client build')
parser=argparse.ArgumentParser();group=parser.add_mutually_exclusive_group();group.add_argument('--npc-candidates',action='store_true');group.add_argument('--nested',action='store_true');group.add_argument('--external-lists',action='store_true');group.add_argument('--all-ui-drops',action='store_true');group.add_argument('--all-assets',action='store_true');parser.add_argument('--max-ms',type=int,default=2000);parser.add_argument('--request',type=Path);parser.add_argument('--boss-definitions',action='store_true');args=parser.parse_args()
if not 1<=args.max_ms<=20000:parser.error('--max-ms must be 1..20000')
if args.request and not (args.all_ui_drops or args.all_assets):parser.error('--request requires --all-ui-drops or --all-assets')
helper=HERE/('static/dungeons/drop_rules/read_cached_external_drop_lists.js' if args.external_lists else 'static/dungeons/drop_rules/read_cached_npc_drop_nested.js' if args.nested else 'static/dungeons/drop_rules/read_npc_drop_candidates.js' if args.npc_candidates else 'static/dungeons/drop_rules/read_cached_npc_drop.js')
source=helper.read_text(encoding='utf-8')
call='readCachedExternalDropLists(manager)' if args.external_lists else 'readCachedNpcDropNested(manager)' if args.nested else 'readNpcDropCandidates(manager)' if args.npc_candidates else 'readCachedNpcDropClient(manager)'
helper_paths=[helper];request_meta=None
if args.all_ui_drops or args.all_assets:
    folder=HERE/'static/dungeons/drop_rules'
    helper_paths=[folder/name for name in ('read_cached_npc_drop_nested.js','read_cached_external_drop_lists.js','read_all_ui_drop_caches.js')]
    helper=helper_paths[-1];source='\n'.join(p.read_text(encoding='utf8') for p in helper_paths)
    request_path=(args.request or folder/'all_drop_requests.json').resolve();request_raw=request_path.read_bytes();request=json.loads(request_raw)
    for ref in request.get('sources',[request['source']]):
        ui_path=HERE/'static/dungeons'/ref['path']
        if hashlib.sha256(ui_path.read_bytes()).hexdigest()!=ref['sha256']:raise RuntimeError('Original UI request source hash changed')
    for ref in request.get('resume_sources',[]):
        if hashlib.sha256(Path(ref['path']).read_bytes()).hexdigest()!=ref['sha256'] or hashlib.sha256(Path(ref['identity_path']).read_bytes()).hexdigest()!=ref['identity_sha256']:raise RuntimeError('Resume capture source hash changed')
    call='readAllUiDropCaches(manager,'+json.dumps(request,ensure_ascii=True)+','+json.dumps({'maxMs':args.max_ms})+')'
    request_meta=dict(path=str(request_path.relative_to(HERE)),sha256=hashlib.sha256(request_raw).hexdigest(),max_ms=args.max_ms)
source+="\n(() => {try { const b=Process.getModuleByName('WuXia_Client_dx12.exe').base;const manager=b.add(0x6ee5058-0x400000).readPointer();send({kind:'cached_npc_drop',snapshot:"+call+"});} catch(error) {send({kind:'cached_npc_drop_error',error:String(error)});} })();"
if args.all_assets:
    map_helper=HERE/'static/dungeons/read_all_dungeon_map_config.js'
    npc_helper=HERE/'static/dungeons/read_all_entry_npc_definitions.js'
    helper_paths.extend([map_helper,npc_helper])
    source+='\n'+map_helper.read_text(encoding='utf8')
    source+="\ntry { send({kind:'all_dungeon_map_config',snapshot:readAllDungeonMapConfig(Process.getModuleByName('WuXia_Client_dx12.exe').base,{maxMs:5000})}); } catch(error) {send({kind:'all_dungeon_map_config_error',error:String(error)});}\n"
    source+=npc_helper.read_text(encoding='utf8')
if args.boss_definitions:
    boss_helper=HERE/'static/dungeons/read_all_selected_boss_definitions.js'
    boss_request=HERE/'static/dungeons/all_selected_npc_skills.json'
    npc_ids=json.loads(boss_request.read_text(encoding='utf8'))['template_ids']
    if not 1<=len(npc_ids)<=512 or any(type(n)is not int or n<=0 for n in npc_ids):raise RuntimeError('Selected boss filter invalid')
    helper_paths.append(boss_helper);source+='\n'+boss_helper.read_text(encoding='utf8')
    source+="\ntry { const b=Process.getModuleByName('WuXia_Client_dx12.exe').base;send({kind:'all_dungeon_boss_definitions',snapshot:readAllSelectedBossDefinitions(b.add(0x6ee5058-0x400000).readPointer(),{npcIds:"+json.dumps(npc_ids)+",maxMs:5000})}); }catch(error){send({kind:'all_dungeon_boss_definitions_error',error:String(error)});}\n"
root=HERE/'static/dungeons/drop_rules'/('runtime_'+time.strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:6]);root.mkdir()
(root/'identity.json').write_text(json.dumps(dict(read_only=True,session=path.stem,game=record['game'],exe_sha256=owned.EXPECTED_EXE,
    observer=dict(pid=os.getpid(),**owned.identity(owned.current_process())),
    helper=str(helper.relative_to(HERE)),helper_sha256=hashlib.sha256(helper.read_bytes()).hexdigest(),
    helpers=[dict(path=str(p.relative_to(HERE)),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in helper_paths],requests=request_meta),indent=2),encoding='utf-8')
def message(data,binary):
    with (root/'runtime.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps(data,ensure_ascii=False)+'\n')
session=frida.get_local_device().attach(record['game']['pid'])
try:
    script=session.create_script(source);script.on('message',message);script.load();time.sleep(1)
finally:session.detach()
raw_path=root/'runtime.jsonl'
if raw_path.exists():
    raw=raw_path.read_bytes();(root/'capture_hash.json').write_text(json.dumps(dict(path=raw_path.name,length=len(raw),sha256=hashlib.sha256(raw).hexdigest()),indent=2),encoding='utf8')
print(str(root))
