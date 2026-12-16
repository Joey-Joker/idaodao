"""Bounded pure resource reads from the one identity-verified owned session."""
from pathlib import Path
import datetime,hashlib,json,time
import frida
import offline_prototype as owned

HERE=Path(__file__).resolve().parent

def main():
    matches=[]
    for path in owned.RUNS.glob('*.json'):
        record=owned.load_record(path)
        if record.get('state')!='running' or not record.get('game'):continue
        handle=owned.owned_handle(record['game'])
        if handle:owned.close(handle);matches.append((path,record))
    if len(matches)!=1:raise ValueError('Expected one owned game')
    path,record=matches[0]
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Unsupported client build')
    files=['static/careers/read_all_career_skills.js','static/ratings/read_skill_statements.js',
           'static/combat/read_combat_resources.js','static/dungeons/read_map_config.js']
    sources=[];identity=[]
    for name in files:
        raw=(HERE/name).read_bytes();sources.append(raw.decode('utf-8'));identity.append(dict(path=name,sha256=hashlib.sha256(raw).hexdigest()))
    sources.append("const resourceBase=Process.getModuleByName('WuXia_Client_dx12.exe').base;\n"+
        "try{send({kind:'combat_resource_snapshot',snapshot:readCombatResourceSnapshot(resourceBase)});}catch(e){send({kind:'combat_resource_error',error:String(e)});}\n"+
        "try{send({kind:'dungeon_map_config',snapshot:readDungeonMapConfig(resourceBase)});}catch(e){send({kind:'dungeon_map_config_error',error:String(e)});}\n"+
        "globalThis.NPC_DEFINITION_IDS=[10105543,10105649,10105653,10105666];")
    raw=(HERE/'static/npc/read_npc_definitions.js').read_bytes();sources.append(raw.decode('utf-8'))
    identity.append(dict(path='static/npc/read_npc_definitions.js',sha256=hashlib.sha256(raw).hexdigest()))
    root=HERE/'static/dungeons'/('runtime_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'));root.mkdir()
    (root/'identity.json').write_text(json.dumps(dict(read_only=True,session=path.name,game=record['game'],sources=identity),ensure_ascii=False,indent=2),encoding='utf-8')
    def message(data,binary):
        with (root/'events.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps(data,ensure_ascii=False)+'\n')
    session=frida.get_local_device().attach(record['game']['pid'])
    try:
        script=session.create_script('\n'.join(sources));script.on('message',message);script.load()
        time.sleep(2)
    finally:session.detach()
    print(str(root),flush=True)

if __name__=='__main__':main()
