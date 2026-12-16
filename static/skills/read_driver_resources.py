"""读取当前离线会话的驱影原始标记、子技能及动作资源。"""
from pathlib import Path
import argparse,json,sys,threading,hashlib,datetime
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from run_skill_autotest import verify
import frida

p=argparse.ArgumentParser();p.add_argument('--session',required=True);a=p.parse_args()
record=verify(a.session)
source=(ROOT/'static/careers/read_zhenwu_visual_resources.js').read_text(encoding='utf8')
source=source.replace('const skillIds=[18106001,18109501,18112301,18112201,18107001]',
 'const skillIds=[18102001,18103001,18103101,18103201,18103301,18103401,18103501,18105001,18105101,18108001,18108101,18108201,18108106,18114001,18115101,18115201]')
source=source.replace('new Set([180001,180018,180019,181501,181503,180005])',
 'new Set([180101,180106,180107,180108,1004])')
out=Path(__file__).with_name(a.session+'_driver_resources_'+datetime.datetime.now().strftime('%H%M%S')+'.jsonl')
done=threading.Event()
with out.open('x',encoding='utf8')as stream:
 stream.write(json.dumps(dict(session=a.session,game=record['game'],read_only=True,script_sha256=hashlib.sha256(source.encode()).hexdigest()))+'\n')
 def message(value,data=None):
  stream.write(json.dumps(value,ensure_ascii=False)+'\n');stream.flush()
  if value.get('payload',{}).get('kind')=='zhenwu_visual_resources_done'or value['type']=='error':done.set()
 session=frida.get_local_device().attach(record['game']['pid'])
 try:
  script=session.create_script(source);script.on('message',message);script.load()
  if not done.wait(45):raise TimeoutError('Driver resource read incomplete')
 finally:session.detach()
print(out)
