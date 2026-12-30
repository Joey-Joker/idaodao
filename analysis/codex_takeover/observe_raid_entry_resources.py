"""One-second pure cached-resource read for the original raid entry NPC."""
import json,time,hashlib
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
root=HERE/'static/dungeons/raid_entry_evidence';root.mkdir(exist_ok=True)
files=['static/dungeons/read_map_config.js','static/npc/read_npc_definitions.js']
sources=[(HERE/name).read_text(encoding='utf-8') for name in files]
(root/'identity.json').write_text(json.dumps(dict(read_only=True,session=path.stem,game=record['game'],
    sources=[dict(file=name,sha256=hashlib.sha256((HERE/name).read_bytes()).hexdigest()) for name in files]),indent=2),encoding='utf-8')
source=sources[0]+"\nsend({kind:'raid_map_config',snapshot:readDungeonMapConfig(Process.getModuleByName('WuXia_Client_dx12.exe').base)});\nglobalThis.NPC_DEFINITION_IDS=[20110039];\n"+sources[1]
output=root/'runtime.jsonl';output.write_text('',encoding='utf-8')
def message(data,binary):
    with output.open('a',encoding='utf-8') as stream:stream.write(json.dumps(data,ensure_ascii=False)+'\n')
session=frida.get_local_device().attach(record['game']['pid'])
try:
    script=session.create_script(source);script.on('message',message);script.load();time.sleep(1)
finally:session.detach()
