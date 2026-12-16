"""在用户真实普攻、入场和返回后各保存只读接收队列，最多等待五分钟。"""
import json,sys,time
from pathlib import Path

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
from read_dungeon_transport_state import run
from native_tianbofu import MAPS

token=sys.argv[1]
source=CORE/'offline_sessions'/(token+'.server.jsonl')
deadline=time.monotonic()+300
captured=set()
while time.monotonic()<deadline:
    state=json.loads(source.with_suffix('').with_suffix('.json').read_text('utf8'))
    if state['state']!='running':break
    rows=[json.loads(line)for line in source.read_text('utf8').splitlines()]
    role=next((row for row in reversed(rows)if row['kind']=='local_role_selected'),None)
    if role:
        loads=[row for row in rows if row['kind']=='request'and row['mid']==0xd47 and row['time']>role['time']]
        enter=next((row for row in rows if row['kind']=='request'and row['mid']==0x7fe9),None)
        for name,mid in (('cast',0x172),('enter',0x7fe9),('return',0xd47)):
            if name in captured:continue
            if name=='return':
                event=next((row for row in reversed(loads)if enter and row['time']>enter['time']and int.from_bytes(bytes.fromhex(row['hex'])[28:32],'big')not in MAPS),None)
            else:event=next((row for row in rows if row['kind']=='request'and row['mid']==mid),None)
            if event is None or time.time()-event['time']<1:continue
            map_id=int.from_bytes(bytes.fromhex(loads[-1]['hex'])[28:32],'big')if loads else 10001
            try:result=run(token,actor=role['actor'],map_id=map_id)
            except Exception as error:result={'error':repr(error)}
            (Path(__file__).parent/(token+'_receive_'+name+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
            captured.add(name)
    if len(captured)==3:break
    time.sleep(.5)
