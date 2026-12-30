"""被动记录当前离线游戏中的驱影按键请求和原始影子动作。"""
from pathlib import Path
import argparse,json,sys,time,datetime
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from run_skill_autotest import verify
import frida

p=argparse.ArgumentParser();p.add_argument('--session',required=True);p.add_argument('--seconds',type=int,default=120);a=p.parse_args()
if not 1<=a.seconds<=180:raise ValueError('Observation bound')
record=verify(a.session)
source=Path(__file__).with_name('observe_zhenwu_visuals.js').read_text(encoding='utf8')
source=source.replace('new Set([18101001,','new Set([18103001,18103101,18103201,18103301,18103401,18103501,18105001,18105101,18108001,18108101,18108201,18114001,18115101,18101001,')
source=source.replace('records++<400','records++<1600')
source+='\n'+Path(__file__).with_name('observe_zhenwu_finisher.js').read_text(encoding='utf8')
out=Path(__file__).with_name(a.session+'_driver_live_'+datetime.datetime.now().strftime('%H%M%S')+'.jsonl')
with out.open('x',encoding='utf8')as stream:
 stream.write(json.dumps(dict(session=a.session,game=record['game'],passive=True,seconds=a.seconds))+'\n')
 def message(value,data=None):
  stream.write(json.dumps(value,ensure_ascii=False)+'\n');stream.flush()
 session=frida.get_local_device().attach(record['game']['pid'])
 try:
  script=session.create_script(source);script.on('message',message);script.load()
  until=time.monotonic()+a.seconds
  while time.monotonic()<until:time.sleep(1)
 finally:session.detach()
print(out)
