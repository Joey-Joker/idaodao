"""生成的Frida连接钩子在Node VM中验证；不加载Frida或运行客户端。"""
from pathlib import Path
import json,shutil,subprocess,sys,unittest

CORE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(CORE))
from native_local_server import connect_hook

VM=r"""
const assert=require('node:assert/strict'),vm=require('node:vm');
const hook=JSON.parse(require('node:fs').readFileSync(0,'utf8')).hook;
const passed=[];
function test(name,body){body();passed.push(name);}
function runtime(missing=[]){
  const hooks={},messages=[],calls=[],peerCalls=[];let current=null,probeReceiver=null,probeArms=0;
  const state={local:{ip:'127.0.0.1',port:60123},peer:{ip:'127.0.0.1',port:61234},
    throwLocal:false,throwPeer:false,clobberError:false};
  class Pointer{
    constructor(buffer,offset=0){this.buffer=buffer;this.offset=offset;}
    add(n){return new Pointer(this.buffer,this.offset+n);}
    readU16(){return this.buffer.readUInt16LE(this.offset);}
    readU8(){return this.buffer[this.offset];}
    writeU8(v){this.buffer[this.offset]=v;}
    readByteArray(n){return this.buffer.subarray(this.offset,this.offset+n);}
    writeByteArray(raw){Buffer.from(raw).copy(this.buffer,this.offset);}
  }
  function sockaddr({port=5002,ip=[127,0,0,1],family=2}={}){
    const raw=Buffer.alloc(16);raw.writeUInt16LE(family);raw.writeUInt16BE(port,2);Buffer.from(ip).copy(raw,4);
    return new Pointer(raw);
  }
  const context={Process:{id:4242,getModuleByName(name){assert.equal(name,'ws2_32.dll');return{
    getExportByName(name){if(missing.includes(name))throw Error('missing export');return name;}};}},
    Memory:{alloc(n){return new Pointer(Buffer.alloc(n));}},
    Interceptor:{attach(address,callbacks){hooks[address]=callbacks;}},
    Socket:{localAddress(handle){assert.equal(typeof handle,'number');assert(Number.isSafeInteger(handle));calls.push(handle);
      if(state.clobberError&&current)current.lastError=99999;
      if(state.throwLocal)throw Error('fixture localAddress error');return state.local;},
      peerAddress(handle){assert.equal(typeof handle,'number');assert(Number.isSafeInteger(handle));peerCalls.push(handle);
        if(state.throwPeer)throw Error('fixture peerAddress error');return state.peer;}},
    recv(type,callback){assert.equal(type,'native_connection_probe');assert.equal(probeReceiver,null);
      probeReceiver=callback;probeArms++;},
    send(message){messages.push(JSON.parse(JSON.stringify(message)));if(state.clobberError&&current)current.lastError=88888;}};
  vm.runInNewContext(hook,context);
  function connect({api='connect',socket='0x1234',length=16,retval=0,lastError=55,...address}={},nested=null){
    const original=sockaddr(address),args=[{toString:()=>socket},original,{toInt32:()=>length}];
    const previous=current,invocation={lastError:17};current=invocation;hooks[api].onEnter.call(invocation,args);
    assert.equal(invocation.lastError,17);invocation.lastError=lastError;
    if(nested)nested();
    hooks[api].onLeave.call(invocation,{toInt32:()=>retval});assert.equal(invocation.lastError,lastError);current=previous;
    return{original,args,invocation};
  }
  function close({socket='0x1234',retval=0,lastError=66}={}){
    const invocation={lastError:18};current=invocation;
    hooks.closesocket.onEnter.call(invocation,[{toString:()=>socket}]);assert.equal(invocation.lastError,18);
    invocation.lastError=lastError;hooks.closesocket.onLeave.call(invocation,{toInt32:()=>retval});
    assert.equal(invocation.lastError,lastError);current=null;
  }
  function request(overrides={}){
    const p=messages.filter(m=>m.kind==='native_connection_endpoint').at(-1);
    return{nonce:'0123456789abcdef0123456789abcdef',sequence:p.sequence,socket:p.socket,
      host:p.host,port:p.port,server_port:p.server_port,...overrides};
  }
  function probe(payload){
    const callback=probeReceiver;probeReceiver=null;assert.equal(typeof callback,'function');
    callback({type:'native_connection_probe',payload});assert.equal(typeof probeReceiver,'function');
    return messages.filter(m=>m.kind==='native_connection_confirmed'||m.kind==='native_connection_rejected').at(-1);
  }
  return{state,hooks,messages,calls,peerCalls,connect,close,request,probe,arms:()=>probeArms,
    proofs:()=>messages.filter(m=>m.kind==='native_connection_endpoint'),
    closed:()=>messages.filter(m=>m.kind==='native_connection_closed')};
}
test('redirect preserves original sockaddr and reports real endpoint',()=>{
  const r=runtime(),x=r.connect();assert.equal(x.original.buffer.readUInt16BE(2),5002);
  assert.notEqual(x.args[1],x.original);assert.equal(x.args[1].buffer.readUInt16BE(2),61234);
  assert.deepEqual(r.calls,[4660]);assert.deepEqual(r.proofs(),[{kind:'native_connection_endpoint',pid:4242,
    sequence:1,socket:'0x1234',host:'127.0.0.1',port:60123,server_port:61234}]);
});
test('only matching loopback redirect calls inspect socket',()=>{
  const r=runtime();for(const x of[{length:15},{family:23},{port:80},{ip:[127,0,0,2]},{ip:[8,8,8,8]}])r.connect(x);
  assert.deepEqual(r.calls,[]);assert.deepEqual(r.proofs(),[]);
});
test('WSAConnect reports the same exact endpoint contract',()=>{
  const r=runtime();r.connect({api:'WSAConnect'});assert.equal(r.proofs()[0].server_port,61234);
});
test('nonblocking minus one still reports a real endpoint',()=>{
  const r=runtime();r.connect({retval:-1,lastError:10035});assert.equal(r.proofs().length,1);
});
test('null and malformed local addresses create no proof',()=>{
  for(const local of[null,{ip:'0.0.0.0',port:60123},{ip:'127.0.0.1',port:0},{ip:'127.0.0.1',port:65536},
    {ip:'127.0.0.1',port:1.5},{ip:'127.0.0.1',port:'60123'}]){
    const r=runtime();r.state.local=local;r.connect();assert.deepEqual(r.proofs(),[]);
  }
});
test('safe socket conversion rejects precision loss',()=>{
  const r=runtime();r.connect({socket:'0x20000000000001'});r.connect({socket:'0xffffffffffffffff'});
  assert.deepEqual(r.calls,[]);assert.deepEqual(r.proofs(),[]);
});
test('socket zero is represented without truncation',()=>{
  const r=runtime();r.connect({socket:'0x0'});assert.deepEqual(r.calls,[0]);assert.equal(r.proofs()[0].socket,'0x0');
});
test('lastError survives socket inspection and send',()=>{
  const r=runtime();r.state.clobberError=true;r.connect({retval:-1,lastError:10035});r.close({lastError:123});
  assert.equal(r.proofs().length,1);assert.equal(r.closed().length,1);
});
test('localAddress exception preserves error and produces no proof',()=>{
  const r=runtime();r.state.throwLocal=true;r.state.clobberError=true;r.connect({lastError:10061});
  assert.equal(r.proofs().length,0);assert(r.messages.some(m=>m.kind==='failed'&&m.error.includes('fixture')));
});
test('nested connect APIs and repeat observations retain the same endpoint',()=>{
  const r=runtime();r.connect({},()=>r.connect({api:'WSAConnect'}));
  r.connect({retval:-1,lastError:10056});
  assert.equal(r.proofs().length,1);assert.deepEqual(r.closed(),[]);
});
test('a new connection attempt replaces a reused endpoint without a close callback',()=>{
  const r=runtime();r.connect();const old=r.request();r.connect({retval:-1,lastError:10035});
  assert.deepEqual(r.proofs().map(m=>m.sequence),[1,2]);
  assert.deepEqual(r.closed(),[{...r.proofs()[0],kind:'native_connection_closed'}]);
  assert.equal(r.probe(old).reason,'endpoint_record_changed');
});
test('changed endpoint and different socket get increasing sequences',()=>{
  const r=runtime();r.connect();r.state.local={ip:'127.0.0.1',port:60124};r.connect();r.connect({socket:'0x1235'});
  assert.deepEqual(r.proofs().map(m=>m.sequence),[1,2,3]);
});
test('null observation does not prevent later real proof',()=>{
  const r=runtime();r.state.local=null;r.connect();r.state.local={ip:'127.0.0.1',port:60123};r.connect();
  assert.equal(r.proofs()[0].sequence,1);
});
test('successful close reuses exact proof identity and endpoints',()=>{
  const r=runtime();r.connect();r.close();assert.deepEqual(r.closed(),[{...r.proofs()[0],kind:'native_connection_closed'}]);
  r.close();assert.equal(r.closed().length,1);
});
test('failed or unrelated close does not revoke proof',()=>{
  const r=runtime();r.connect();r.close({retval:-1});r.close({socket:'0x2222'});
  r.connect({retval:-1,lastError:10056});
  assert.equal(r.closed().length,0);assert.equal(r.proofs().length,1);
});
test('socket reuse after successful close creates new proof',()=>{
  const r=runtime();r.connect();r.close();r.connect();assert.deepEqual(r.proofs().map(m=>m.sequence),[1,2]);
});
test('close captured before replacement cannot revoke newer proof',()=>{
  const r=runtime();r.connect();const old={lastError:0};r.hooks.closesocket.onEnter.call(old,[{toString:()=> '0x1234'}]);
  r.state.local={ip:'127.0.0.1',port:60124};r.connect();r.hooks.closesocket.onLeave.call(old,{toInt32:()=>0});
  assert.deepEqual(r.closed().map(m=>m.sequence),[1]);
  r.close();assert.deepEqual(r.closed().map(m=>m.sequence),[1,2]);
});
test('optional close export and one connect export are supported',()=>{
  const r=runtime(['connect','closesocket']);r.connect({api:'WSAConnect'});assert.equal(r.proofs().length,1);
});
test('missing both connect exports remains a hard failure',()=>{
  assert.throws(()=>runtime(['connect','WSAConnect']),/No supported Winsock connect entrypoint/);
});
test('fresh challenge confirms exact cached and live endpoint with nonce',()=>{
  const r=runtime();r.connect();const request=r.request(),reply=r.probe(request);
  assert.deepEqual(reply,{...r.proofs()[0],kind:'native_connection_confirmed',confirmed:true,nonce:request.nonce});
  assert.deepEqual(r.calls,[4660,4660]);assert.deepEqual(r.peerCalls,[4660]);assert.equal(r.arms(),2);
});
test('malformed nonce and missing payload reject without socket reads',()=>{
  const r=runtime();r.connect();
  for(const nonce of[undefined,null,'x'.repeat(32),'a'.repeat(31),'A'.repeat(32),123]){
    const reply=r.probe(r.request({nonce}));assert.equal(reply.kind,'native_connection_rejected');assert.equal(reply.reason,'invalid_probe');
  }
  assert.equal(r.probe(null).reason,'invalid_probe');assert.deepEqual(r.calls,[4660]);assert.deepEqual(r.peerCalls,[]);
});
test('unknown socket challenge cannot confirm or inspect another handle',()=>{
  const r=runtime();r.connect();const reply=r.probe(r.request({socket:'0x9999'}));
  assert.equal(reply.reason,'endpoint_record_missing');assert.deepEqual(r.calls,[4660]);assert.deepEqual(r.peerCalls,[]);
});
test('old sequence and changed request endpoint reject before live reads',()=>{
  const r=runtime();r.connect();
  for(const changed of[{sequence:2},{port:60124},{host:'127.0.0.2'},{server_port:61235},{sequence:'1'}]){
    assert.equal(r.probe(r.request(changed)).kind,'native_connection_rejected');
  }
  assert.deepEqual(r.calls,[4660]);assert.deepEqual(r.peerCalls,[]);
});
test('changed or missing immediate local endpoint rejects',()=>{
  for(const local of[null,{ip:'127.0.0.2',port:60123},{ip:'127.0.0.1',port:60124}]){
    const r=runtime();r.connect();r.state.local=local;
    assert.equal(r.probe(r.request()).reason,'local_endpoint_changed');
  }
});
test('peer must immediately match loopback target responder',()=>{
  for(const peer of[null,{ip:'127.0.0.2',port:61234},{ip:'127.0.0.1',port:5002}]){
    const r=runtime();r.connect();r.state.peer=peer;assert.equal(r.probe(r.request()).reason,'peer_endpoint_changed');
  }
});
test('closed-socket query errors are expected rejection instead of failed',()=>{
  for(const key of['throwLocal','throwPeer']){
    const r=runtime();r.connect();r.state[key]=true;const reply=r.probe(r.request());
    assert.equal(reply.kind,'native_connection_rejected');assert.equal(reply.reason,'socket_unavailable');
    assert(!r.messages.some(m=>m.kind==='failed'));assert.equal(r.arms(),2);
  }
});
test('challenge after successful close rejects the old cached proof',()=>{
  const r=runtime();r.connect();const old=r.request();r.close();assert.equal(r.probe(old).reason,'endpoint_record_missing');
  assert.deepEqual(r.calls,[4660]);assert.deepEqual(r.peerCalls,[]);
});
test('reused socket and same port require the newly observed sequence',()=>{
  const r=runtime();r.connect();const old=r.request();r.close();r.connect();
  assert.equal(r.probe(old).reason,'endpoint_record_changed');
  const current=r.probe(r.request({nonce:'fedcba9876543210fedcba9876543210'}));
  assert.equal(current.kind,'native_connection_confirmed');assert.equal(current.sequence,2);
  assert.equal(current.nonce,'fedcba9876543210fedcba9876543210');
});
test('probe receive is rearmed after rejected and successful challenges',()=>{
  const r=runtime();r.connect();r.probe(null);r.probe(r.request());r.probe(r.request({socket:'0x9999'}));
  assert.equal(r.arms(),4);
});
console.log(JSON.stringify({passed,count:passed.length}));
"""


class ConnectHookTests(unittest.TestCase):
    def test_generated_hook_in_node_vm(self):
        node=shutil.which('node')
        self.assertIsNotNone(node,'Node runtime is required for generated-hook tests')
        result=subprocess.run([node,'-e',VM],input=json.dumps(dict(hook=connect_hook(61234))),
            text=True,capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)
        report=json.loads(result.stdout)
        self.assertEqual(report['count'],29)
        print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':unittest.main()
