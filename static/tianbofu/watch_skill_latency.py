"""天波府施法后最多四次有界只读收包采样，不控制游戏窗口。"""
import json,sys,time
from pathlib import Path

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
from read_dungeon_transport_state import run
from native_tianbofu import MAPS

token=sys.argv[1];source=CORE/'offline_sessions'/(token+'.server.jsonl')
deadline=time.monotonic()+300;actor=None;map_id=None;wave=False;cast_at=None;captured=[]
with source.open('r',encoding='utf8')as stream:
    while time.monotonic()<deadline and len(captured)<4:
        state=json.loads(source.with_suffix('').with_suffix('.json').read_text('utf8'))
        if state['state']!='running':break
        while True:
            offset=stream.tell();line=stream.readline()
            if not line or not line.endswith(chr(10)):
                stream.seek(offset);break
            row=json.loads(line);kind=row['kind']
            if kind=='local_role_selected':actor=row['actor']
            elif kind=='request'and row['mid']==0xd47:
                map_id=int.from_bytes(bytes.fromhex(row['hex'])[28:32],'big');wave=False
            elif kind=='tianbofu_wave_spawned':wave=True
            elif kind=='skill_cast_request'and wave and map_id in MAPS and cast_at is None:cast_at=row['time']
        if cast_at is not None and time.time()>=cast_at+1+2*len(captured):
            try:result=run(token,actor=actor,map_id=map_id)
            except Exception as error:result=dict(read_only=True,error=repr(error))
            captured.append(result)
            (Path(__file__).parent/(token+'_skill_latency_receive.json')).write_text(
                json.dumps(captured,ensure_ascii=False,indent=2),encoding='utf8')
            if 'error'in result:break
        time.sleep(.5)
