"""Passive native observer plus the bounded existing appearance packet probe."""
from pathlib import Path
import argparse,datetime,json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from run_skill_autotest import verify
import frida

def main():
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);a=p.parse_args()
    record=verify(a.session)
    out=Path(__file__).with_name(a.session+'_shadow_buff_'+datetime.datetime.now().strftime('%H%M%S')+'.jsonl')
    with out.open('x',encoding='utf8')as stream:
        session=frida.get_local_device().attach(record['game']['pid'])
        try:
            def message(value,data):stream.write(json.dumps(value,ensure_ascii=False)+'\n');stream.flush()
            script=session.create_script(Path(__file__).with_suffix('.js').read_text(encoding='utf8'))
            script.on('message',message);script.load()
            result=subprocess.run([sys.executable,'-B',str(ROOT/'probe_zhenwu_puppet_sync.py'),a.session,'--appearance-only'],capture_output=True)
            message(dict(probe_returncode=result.returncode,stderr=result.stderr.decode('utf8',errors='replace')),None)
            result.check_returncode()
            time.sleep(8)
        finally:session.detach()
    print(out)

if __name__=='__main__':main()
