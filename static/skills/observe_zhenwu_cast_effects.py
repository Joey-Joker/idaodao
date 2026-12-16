"""Observe original effects while issuing bounded normal skill requests."""
from pathlib import Path
import argparse,datetime,json,sys,time,uuid
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from run_skill_autotest import verify,run
from native_skill_test_control import AUTH_FILE,SCHEMA
from native_inventory_store import atomic_replace,no_duplicate_keys
from open_dungeon_portal import read_owned_portal,check_portal_lease
import frida


def drive_shadow(token):
    record=verify(token);url,info=read_owned_portal();state=check_portal_lease(url,info)
    actor=281475032260660
    if state['actor']!=str(actor)or info['pid']!=record['owner']['pid']:raise ValueError('Current Zhenwu scene required')
    role=next(r for r in json.loads((ROOT/'offline_roles.json').read_bytes())['roles']if r['actor_id']==actor)
    if role['career']!=0:raise ValueError('Zhenwu career required')
    path=Path(record['snapshot']).parent/AUTH_FILE;requests={}
    if path.exists():
        raw=path.read_bytes()
        if len(raw)>65536:raise ValueError('Previous grant bound')
        previous=json.loads(raw,object_pairs_hook=no_duplicate_keys)
        if previous.get('session')==token and previous.get('actor')==actor:requests=previous['requests']
    if len(requests)>254:raise ValueError('Request bound')
    ids=[uuid.uuid4().hex for _ in range(2)]
    for rid,spell in zip(ids,[18101001,18102001]):requests[rid]=dict(operation='cast',spell=spell,target='self',scene=state['scene'],instance=str(state.get('instance')or 0))
    raw=json.dumps(dict(schema=SCHEMA,session=token,actor=actor,career=0,level=role['level'],expires=time.time()+120,requests=requests)).encode()
    if len(raw)>65536:raise ValueError('Grant bound')
    tmp=path.with_suffix('.'+ids[0]+'.tmp');tmp.write_bytes(raw);atomic_replace(tmp,path)
    for rid in ids:
        verify(token)
        with(path.parent/(token+'.server.control.jsonl')).open('ab')as f:f.write(json.dumps(dict(action='skill_autotest',request_id=rid,session=token)).encode()+b'\n')
        time.sleep(1.1)
    return ids


def main():
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);a=p.parse_args()
    record=verify(a.session)
    out=Path(__file__).with_name(a.session+'_cast_effects_'+datetime.datetime.now().strftime('%H%M%S')+'.jsonl')
    with out.open('x',encoding='utf8')as stream:
        def message(value,data=None):stream.write(json.dumps(value,ensure_ascii=False)+'\n');stream.flush()
        session=frida.get_local_device().attach(record['game']['pid'])
        try:
            reader=session.create_script((ROOT/'static/careers/read_zhenwu_visual_resources.js').read_text(encoding='utf8'));reader.on('message',message);reader.load();reader.unload()
            source='\n'.join(Path(__file__).with_name(n).read_text(encoding='utf8')for n in ['observe_zhenwu_visuals.js','observe_zhenwu_effects.js'])
            script=session.create_script(source);script.on('message',message);script.load()
            for sid in (18106001,18109501,18112101):
                message(dict(test_spell=sid,timeMs=int(time.time()*1000)))
                run(argparse.Namespace(session=a.session,actor=281475032260660,enter=False,spell=sid,target='self',execute=True,charge_stage=None))
                time.sleep(8)
            message(dict(test_sequence=drive_shadow(a.session)))
            time.sleep(8)
        finally:session.detach()
    print(out)


if __name__=='__main__':main()
