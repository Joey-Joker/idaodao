from pathlib import Path
import sys,json,hashlib,inspect
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/learning')]
import test_fashion_private_scene as t
from native_entry_skills import EntrySkills
from native_career_speed_owner import KEY,decode
from native_career_tick_owner import can_poll
f=t.PrivateFashionTests('runTest');result={}
try:
 f.start();f.learn(2020036,56);f.enter();f.cast(20200948);f.drain()
 row=f.e.state['buffs'][str(f.owner)]['401060'];base=decode(next(p for p in f.c.roles.scene_packets if len(p)==32 and p[22]==11))
 result.update(source_poll_sha256=hashlib.sha256(inspect.getsource(EntrySkills.poll).encode()).hexdigest(),source_poll=inspect.getsource(EntrySkills.poll),buff_before=row,base=base,marker_before=f.e.state['status'][KEY].copy(),room_active=f.c.dungeon.active(),career_can_poll=can_poll(f.e))
 f.now=row['until']+.01;f.sample();disk=f.store.path.read_bytes()
 out=f.c.accepted_combat(f.c.active[0].poll_replies())
 speeds=[decode(p)for p in out if len(p)==32 and p[4:8]==b'\0\0\r\xa3'and p[22]==11]
 result.update(speed_packets=speeds,opcodes=[int.from_bytes(p[4:8],'big')for p in out],buff_after=f.e.state['buffs'].get(str(f.owner),{}).get('401060'),temporary_after=f.e.handles(20200949),marker_after=f.e.state['status'].get(KEY),disk_unchanged=f.store.path.read_bytes()==disk,defect_reproduced=not speeds)
finally:
 f.doCleanups();out=HERE/'white_egret_agua_expiry_probe_20261112.json';out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:v for k,v in result.items()if k not in('source_poll','buff_before','marker_before','marker_after')},ensure_ascii=False,indent=2));print('facts',str(out),'sha256',hashlib.sha256(out.read_bytes()).hexdigest())
