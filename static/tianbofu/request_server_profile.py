"""仅向身份已核验的本项目Python服务请求一次资料诊断。"""
import json,sys
from pathlib import Path
CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
import offline_prototype as owned
output=Path(__file__).with_name('live_profile_shape_driver.json')
try:
    record=owned.load_record(CORE/'offline_sessions'/(sys.argv[1]+'.json'))
    if record['state']!='running':raise RuntimeError('Owned session is not running')
    handle=owned.owned_handle(record['owner'])
    if not handle:raise RuntimeError('Owned Python process identity changed')
    try:sys.remote_exec(record['owner']['pid'],str(Path(__file__).with_name('capture_server_profile.py')))
    finally:owned.close(handle)
except Exception as error:
    output.write_text(json.dumps(dict(error=repr(error))),encoding='utf8')
    raise
output.write_text(json.dumps(dict(requested=True,pid=record['owner']['pid'])),encoding='utf8')
