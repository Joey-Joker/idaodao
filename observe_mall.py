"""Independent, bounded read-only mall probe; no shared career probe flags."""
from pathlib import Path
import argparse,datetime,json,time
import frida
import offline_prototype as owned
HERE=Path(__file__).resolve().parent
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--trace',action='store_true');args=ap.parse_args()
    print('Mall probe starting',flush=True)
    args.trace=args.trace or (HERE/'mall_load_trace.flag').exists()
    matches=[]
    for p in owned.RUNS.glob('*.json'):
        r=owned.load_record(p)
        if r.get('state')!='running' or not r.get('game'):continue
        h=owned.owned_handle(r['game'])
        if h:owned.close(h);matches.append((p,r))
    if len(matches)!=1:raise RuntimeError('Expected exactly one owned live game')
    path,record=matches[0]
    print('Owned game: '+str(record['game']['pid']),flush=True)
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise RuntimeError('Client build changed')
    target=HERE/'static/mall'/('runtime_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
    target.mkdir()
    (target/'identity.json').write_text(json.dumps({'session':str(path),'game':record['game'],'read_only':True}),encoding='utf-8')
    names=['read_mall_ui_registry.js'] if args.trace else ['read_commodity_catalog.js','read_mall_ui_registry.js']
    if args.trace:names.append('trace_mall_button_route.js')
    if (HERE/'mall_fashion_probe.flag').exists():names=['fashion_resources/read_fashion_catalog.js']
    if (HERE/'mall_fashion_render.flag').exists():names=['fashion_resources/read_fashion_render_state.js']
    active_trace=(HERE/'mall_fashion_active_trace.flag').exists()
    if active_trace:names=['fashion_resources/trace_fashion_active.js']
    source='\n'.join((HERE/'static/mall'/n).read_text(encoding='utf-8') for n in names)
    verification=HERE/'mall_codec_verify.bin'
    if verification.exists():
        packet=verification.read_bytes()
        mid=int.from_bytes(packet[4:8],'big')
        if len(packet)<12 or mid not in (0xbe7,0x48c):raise ValueError('Unsupported codec verification packet')
        verifier='verify_actor_info_codec.js' if mid==0xbe7 else 'verify_wardrobe_codec.js'
        source+='\n'+(HERE/'static/mall'/verifier).read_text(encoding='utf-8').replace('CODEC_BODY_HEX',json.dumps(packet[12:].hex()))
    def message(data,binary):
        with (target/'items.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(data,ensure_ascii=False)+'\n')
    session=frida.get_local_device().attach(record['game']['pid'])
    try:
        script=session.create_script(source);script.on('message',message);script.load()
        print('Mall trace ready: '+str(target),flush=True)
        if args.trace or active_trace:
            until=time.monotonic()+180
            while time.monotonic()<until:time.sleep(.25)
        else:time.sleep(1)
    finally:session.detach()
    print(json.dumps({'output':str(target)}))
if __name__=='__main__':main()
