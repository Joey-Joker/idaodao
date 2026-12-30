"""Observe bounded native playback during normal owned skill self-tests."""
from pathlib import Path
import argparse,json,sys,time
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from run_skill_autotest import verify,run
import frida

def main():
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);p.add_argument('--label',required=True)
    a=p.parse_args()
    if a.label not in ('before','after'):raise ValueError('before/after evidence label required')
    record=verify(a.session);out=Path(__file__).with_name(a.session+'_zhenwu_visuals_'+a.label+'.jsonl')
    with out.open('x',encoding='utf8')as stream:
        session=frida.get_local_device().attach(record['game']['pid'])
        try:
            def message(value,data):
                stream.write(json.dumps(value,ensure_ascii=False)+'\n');stream.flush()
            script=session.create_script(Path(__file__).with_suffix('.js').read_text(encoding='utf8'))
            script.on('message',message);script.load()
            for sid in (18106001,18109501,18112101):
                verify(a.session)
                run(argparse.Namespace(session=a.session,actor=281475032260660,enter=False,spell=sid,target='self',execute=True,charge_stage=None))
                time.sleep(8)
        finally:session.detach()
    print(out)

if __name__=='__main__':main()
