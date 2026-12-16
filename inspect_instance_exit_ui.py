"""Bounded passive UI-dispatch observation; no native calls or game writes."""
import json,time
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
output=HERE/'static/dungeons/instance_exit_ui_observation.jsonl'
source=r'''
const b=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>b.add(v-0x400000);
const cache=at(0x67efa30).readPointer();
send({kind:'identity',base:String(b),cache:String(cache),map_raw:cache.add(0x898).readU32(),
 map_decoded:(cache.add(0x898).readU32()^0xa59cf5b6)>>>0,
 cache_actor_hi:(cache.add(0x10).readU32()^0xa59cf5b6)>>>0,
 cache_actor_lo:(cache.add(0x14).readU32()^0xa59cf5b6)>>>0,
 expected_top_vtable:String(at(0x56ca720))});
let lookups=0,invokes=0;
Interceptor.attach(at(0x331ace0),{
 onEnter(args){this.top=args[1].equals(at(0x68ec2c0));},
 onLeave(result){if(this.top&&lookups++<8){try{send({kind:'top_lookup',pointer:String(result),vtable:String(result.readPointer()),gfx:String(result.add(0x158))});}catch(e){send({kind:'lookup_error',error:String(e)});}}}
});
Interceptor.attach(at(0x18a29e0),{
 onEnter(args){if(invokes++<24){try{send({kind:'invoke',field:String(args[0]),method:args[1].readCString(96),thread:Process.getCurrentThreadId()});}catch(e){send({kind:'invoke_error',error:String(e)});}}}
});
'''
output.write_text(json.dumps(dict(kind='session',session=path.stem,game=record['game']))+'\n',encoding='utf-8')
def message(data,binary):
    with output.open('a',encoding='utf-8') as stream:stream.write(json.dumps(data,ensure_ascii=False)+'\n')
session=frida.get_local_device().attach(record['game']['pid'])
try:
    script=session.create_script(source);script.on('message',message);script.load();time.sleep(3)
finally:session.detach()
print(output)
