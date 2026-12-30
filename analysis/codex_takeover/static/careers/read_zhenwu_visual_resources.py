"""Capture bounded Zhenwu visual resources from an exact owned running session.

The standalone script only reads resources. It does not invoke skills, patch
memory, register hooks, restart the client, or modify production files.
"""
from pathlib import Path
import argparse
import datetime
import hashlib
import json
import re
import sys
import threading

HERE=Path(__file__).resolve().parent
APP=HERE.parents[1]
sys.path.insert(0,str(APP))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session')
    parser.add_argument('--pid',type=int)
    parser.add_argument('--build-only',action='store_true')
    args=parser.parse_args()
    template=HERE/'read_zhenwu_visual_resources.js'
    source=template.read_text(encoding='utf8')
    digest=hashlib.sha256(source.encode()).hexdigest()
    if args.build_only:
        print(json.dumps(dict(script=str(template),script_sha256=digest,read_only=True,
                              skill_ids=[18106001,18109501,18112301,18112201,18107001],config_ids=list(range(10,15)),
                              initial_buff_ids=[180001,180018,180019,181501,181503,180005]),ensure_ascii=False))
        return
    if not args.session or re.fullmatch('[0-9a-f]{32}',args.session)is None or not args.pid:
        parser.error('--session and --pid are required for live reads')
    import offline_prototype as owned
    import frida
    record=owned.load_record(owned.RUNS/(args.session+'.json'))
    if(record.get('token')!=args.session or record.get('state')!='running' or record.get('root')!=str(APP.parents[1])
       or record.get('game_sha256')!=owned.EXPECTED_EXE or record.get('game',{}).get('pid')!=args.pid
       or Path(record['game']['exe']).resolve()!=owned.EXE.resolve() or owned.sha(owned.EXE)!=owned.EXPECTED_EXE):
        raise ValueError('Exact running owned session/PID/build required')
    for key in ('owner','game'):
        handle=owned.owned_handle(record[key])
        if not handle:raise ValueError('Owned process image/creation changed: '+key)
        owned.close(handle)
    stamp=datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    stem=HERE/(args.session+'_zhenwu_visual_resources_'+stamp)
    output=stem.with_suffix('.jsonl');summary_file=stem.with_suffix('.summary.json')
    rows=[];errors=[];done=threading.Event()
    metadata=dict(kind='zhenwu_visual_resources_identity',session=args.session,game=record['game'],owner=record['owner'],
                  read_only=True,script=str(template),script_sha256=digest,native_calls=False,gameplay_actions=False,
                  method='bounded Frida resource reads; NOT REA Evidence')
    with output.open('x',encoding='utf8')as stream:
        stream.write(json.dumps(metadata,ensure_ascii=False)+'\n');stream.flush()
        def message(msg,data):
            row=msg['payload']if msg['type']=='send'else dict(kind='frida_error',message=msg)
            rows.append(row);stream.write(json.dumps(row,ensure_ascii=False)+'\n');stream.flush()
            if msg['type']=='error':errors.append(msg);done.set()
            if row.get('kind')=='zhenwu_visual_resources_done':done.set()
        session=frida.get_local_device().attach(args.pid)
        try:
            script=session.create_script(source);script.on('message',message);script.load()
            if not done.wait(45):raise TimeoutError('Bounded one-shot visual resource capture incomplete')
        finally:session.detach()
    summaries=[row for row in rows if row.get('kind')=='zhenwu_visual_resources_done']
    coverage=summaries[-1]if summaries else None
    summary=dict(session=args.session,game=record['game'],read_only=True,script_sha256=digest,
                 jsonl=str(output),coverage=coverage,frida_errors=errors)
    summary_file.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(output=str(output),summary=str(summary_file),coverage=coverage),ensure_ascii=False))
    if errors or not coverage or coverage['error']or coverage['errors']or any(coverage['missing'].values()):
        raise RuntimeError('Visual resource capture incomplete; inspect retained JSONL and summary')


if __name__=='__main__':main()
