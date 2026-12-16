"""One owned main-thread predicate diagnostic; no cast/spawn packets or actor input."""
from pathlib import Path
import argparse,hashlib,json,threading,types,uuid
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
QUERY=HERE/'static/npc/fashion_placement_query.js'


def capture(rd,base,proof,exe_hash,request):
    import frida
    at=lambda va:base+va-0x400000
    before=rd(at(0x1b27b20),16);done=threading.Event();messages=[]
    source=QUERY.read_text(encoding='utf8')+'\n'+r'''
(() => {
 const actorExpected=ACTOR_EXPECTED,base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const at=va=>base.add(va-0x400000),caller=at(0x1cec953);
 const hex=p=>Array.from(new Uint8Array(p.readByteArray(5)),v=>v.toString(16).padStart(2,'0')).join('');
 if(hex(at(0x1cec94e))!=='e8cdb1e3ff')throw Error('Original UI frame callsite mismatch');
 const pointer=v=>ptr('0x'+v.toString(16)),functions=new Map();let finished=false,calls=0;
 const reader=globalThis.__offlineFashionPlacementQuery.create({
  read:(p,n)=>new Uint8Array(pointer(p).readByteArray(n)),
  call:(va,bytes,cell)=>{
   if(![0x1b24350,0x1b26510].includes(va))throw Error('Unknown original predicate');
   if(!functions.has(va))functions.set(va,new NativeFunction(at(va),'uint8',['pointer','pointer']));
   const scratch=Memory.alloc(0x48);scratch.writeByteArray(Array.from(bytes));calls++;
   return functions.get(va)(scratch,pointer(cell));
  }
 },BigInt(base.toString()));
 function player(){
  const world=at(0x6ee5058).readPointer();if(world.isNull())return null;
  const root=world.add(0x130).readPointer();if(root.isNull()||!root.readPointer().equals(at(0x54aee18))||root.add(0xe91).readU8()!==0)return null;
  if(String(root.add(0x508).readU64())!==actorExpected)return null;
  const secondary=root.add(0x20),vtable=secondary.readPointer();
  if(!vtable.add(0xe8).readPointer().equals(at(0x1a8e7d0)))throw Error('Original physics view getter mismatch');
  let view=root.add(0x580).readPointer();if(view.isNull())view=root.add(0x578).readPointer();
  if(view.isNull()||!view.readPointer().add(0x1e8).readPointer().equals(at(0x182d240)))return null;
  const physics=view.add(0x100).readPointer();if(physics.isNull())return null;
  const p=physics.add(0x9c),position=[p.readFloat(),p.add(4).readFloat(),p.add(8).readFloat()];
  globalThis.__offlineFashionPlacementQuery.position(position);
  return {world:String(world),root:String(root),position};
 }
 Interceptor.attach(at(0x1b27b20),{onEnter(){
  if(finished||!this.returnAddress.equals(caller))return;
  let initial;
  try{initial=player();if(!initial)return;}catch(error){finished=true;send({known:false,reason:String(error),native_calls:calls});return;}
  finished=true;
  try{
   const result=reader.query(20200822,initial.position),after=player();
   send({kind:'placement_native_diagnostic',...result,native_calls:calls,thread:Process.getCurrentThreadId(),
    point_source:'actual current main-player physics position;diagnostic,not C2S',before:initial,after,
    same_actor:after!==null&&initial.root===after.root&&initial.world===after.world,
    actor_position_unchanged:after!==null&&JSON.stringify(initial.position)===JSON.stringify(after.position)});
  }catch(error){send({kind:'placement_native_diagnostic',known:false,reason:String(error),native_calls:calls,before:initial});}
 }});
 send({kind:'placement_probe_armed',original_ui_caller:'0x1cec953'});
})();
'''.replace('ACTOR_EXPECTED',json.dumps(str(request['actor'])))
    def message(value,data):
        if value.get('type')=='send':
            payload=value['payload'];messages.append(payload)
            if payload.get('kind')=='placement_native_diagnostic'or'known'in payload:done.set()
        elif value.get('type')=='error':messages.append(dict(known=False,script_error=value));done.set()
    session=frida.attach(request['pid']);script=None;unloaded=False
    try:
        script=session.create_script(source,name='owned-fashion-placement-diagnostic');script.on('message',message);script.load()
        completed=done.wait(5)
    finally:
        try:
            if script is not None:script.unload();unloaded=True
        finally:session.detach()
    after=rd(at(0x1b27b20),16)
    result=next((m for m in reversed(messages)if'known'in m),dict(known=False,reason='No ready owned actor/UI frame within five seconds',native_calls=0))
    metadata=dict(
        read_only=False,method='Owned temporary Frida listener and original native predicate calls',native_calls=result.get('native_calls',0),
        process_writes=True,resource_loading='Native terrain query may maintain caches;no explicit game asset loading requested',
        mainplayer_required=True,cast_packet_sent=False,npc_packet_sent=False,actor_input_sent=False,
        own_script_unloaded=unloaded,frame_hook_bytes_equal=before==after,frame_hook_before=before.hex(),frame_hook_after=after.hex(),observation_completed=completed)
    return dict(conditions=dict(capture_complete=result.get('known')is True,diagnostic=result,messages=messages),native_probe_metadata=metadata)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);args=parser.parse_args();original.validate_session(args.session)
    record=json.loads((HERE/'offline_sessions'/(args.session+'.json')).read_bytes())
    selected=[]
    for line in (HERE/'offline_sessions'/(args.session+'.server.jsonl')).open(encoding='utf8'):
        event=json.loads(line)
        if event.get('kind')=='local_role_selected':selected.append(event['actor'])
    if not selected:raise ValueError('An actually selected owned role is required')
    request=dict(actor=selected[-1],pid=record['game']['pid'])
    paths=[Path(__file__),QUERY,HERE/'static/mall/fashion_resources/pendant_spatial_native_20261111.txt']
    sources=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    runner=types.FunctionType(original.run.__code__,dict(original.run.__globals__,load_request=lambda:request,source_hashes=sources,capture=capture))
    result=runner(args.session)
    result.update(result.pop('native_probe_metadata'))
    result['schema']='owned-original-fashion-predicate-diagnostic-v1'
    destination=HERE/'static/mall/fashion_resources'/(args.session+'_placement_native_probe_'+uuid.uuid4().hex[:8]+'.json')
    with destination.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(destination)


if __name__=='__main__':main()
