"""One truthful system-channel notice to the one owned offline client."""
import json,time,os
from pathlib import Path
import offline_prototype as owned
from native_system_chat import build_system_chat
live=[]
for path in owned.session_paths():
    record=owned.load_record(path)
    if record.get('state')!='running' or not record.get('game'):continue
    handle=owned.owned_handle(record['game'])
    if handle:owned.close(handle);live.append(path)
if len(live)!=1:raise RuntimeError('One owned offline client required')
path=live[0];marker=path.with_suffix('.dungeon-notice-probe.json')
if marker.exists():raise RuntimeError('Notice already submitted in this session')
packet=build_system_chat('【离线话本】击杀和掉落自动保存；Boss在60%和30%生命进入离线下一阶段，背包满时奖励暂存。',server_time=int(time.time()))
with path.with_suffix('.server.control.jsonl').open('a',encoding='utf8') as f:
    f.write(json.dumps(dict(action='send_native',inner_hex=packet.hex()))+'\n');f.flush();os.fsync(f.fileno())
marker.write_text(json.dumps(dict(session=path.stem,time=time.time(),mid=0x1343)),encoding='utf8')
print('Queued one system notice for '+path.stem)
