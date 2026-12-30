"""Observe original book indices in the single owned offline game for 180 seconds."""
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
output=HERE/'static/fitting_lottery/season_click_observation.jsonl'
source=r'''
const b=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>b.add(v-0x400000);
Interceptor.attach(at(0x2dbfcdf),{onEnter(){send({kind:'book_thumb_before_type',book:String(this.context.rbx),index:this.context.rdx.toInt32(),array_type:this.context.rbx.add(0x11f).readU8()});}});
send({kind:'ready'});
'''
output.write_text(json.dumps(dict(kind='session',session=path.stem,game=record['game']))+'\n',encoding='utf8')
def message(data,binary):
    with output.open('a',encoding='utf8') as stream:stream.write(json.dumps(data,ensure_ascii=False)+'\n')
session=frida.get_local_device().attach(record['game']['pid'])
try:
    script=session.create_script(source);script.on('message',message);script.load()
    for _ in range(180):time.sleep(1)
finally:session.detach()
print(output)
