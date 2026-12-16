"""一次读取原始剑气/剑墙的完整特效资源；不安装钩子、不执行原生调用。"""
from pathlib import Path
import argparse,datetime,hashlib,json,sys,threading
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from run_skill_autotest import verify
import frida

p=argparse.ArgumentParser();p.add_argument('--session',required=True);a=p.parse_args()
record=verify(a.session)
source=(ROOT/'static/careers/read_zhenwu_visual_resources.js').read_text(encoding='utf8')
source=source.replace('const skillIds=[18106001,18109501,18112301,18112201,18107001]',
 'const skillIds=[18108001,18112301,18112201,14114001,14101301,20002001]')
source=source.replace('const behaviorIds=new Set(),','const behaviorIds=new Set([181123,181125]),')
source=source.replace('row.events.push(out);','row.events.push(out);out.strike_raw=hex(strike,0x48);if(type===13)out.effect_resource_248=hex(event,0x248);')
source=source.replace('phase.events.push(out);','phase.events.push(out);if(type===13)out.effect_resource_248=hex(event,0x248);')
out=Path(__file__).with_name(a.session+'_projectile_resources_'+datetime.datetime.now().strftime('%H%M%S')+'.jsonl')
done=threading.Event()
with out.open('x',encoding='utf8')as stream:
 stream.write(json.dumps(dict(session=a.session,game=record['game'],read_only=True,script_sha256=hashlib.sha256(source.encode()).hexdigest()))+'\n')
 def message(value,data=None):
  stream.write(json.dumps(value,ensure_ascii=False)+'\n');stream.flush()
  if value.get('payload',{}).get('kind')=='zhenwu_visual_resources_done'or value['type']=='error':done.set()
 session=frida.get_local_device().attach(record['game']['pid'])
 try:
  script=session.create_script(source);script.on('message',message);script.load()
  if not done.wait(45):raise TimeoutError('Projectile resource read incomplete')
 finally:session.detach()
print(out)
