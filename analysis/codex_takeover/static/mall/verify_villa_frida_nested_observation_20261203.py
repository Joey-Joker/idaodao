"""用独立子进程复现Frida回调嵌套观察盲区，并核验原生跳板。"""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import frida


SOURCE = r'''
const stats=Memory.alloc(16), slot=Memory.alloc(Process.pointerSize);
stats.writeByteArray(new Uint8Array(16));
const core=new CModule(`
#include <gum/guminterceptor.h>
extern unsigned int stats[];
int inner(int x){volatile int v=x;int i;for(i=0;i<8;i++)v++;return v;}
int outer(int x){volatile int v=x;int i;for(i=0;i<3;i++)v++;return v;}
void entered(GumInvocationContext *ic){stats[0]++;}
void left(GumInvocationContext *ic){stats[1]++;}
`,{stats});
let jsEntries=0, jsLeaves=0, nested;
const inner=new NativeFunction(core.inner,'int',['int'],{traps:'all'});
const outer=new NativeFunction(core.outer,'int',['int'],{traps:'all'});
Interceptor.attach(core.inner,{onEnter:core.entered,onLeave:core.left});
Interceptor.attach(core.inner,{onEnter(){jsEntries++;},onLeave(){jsLeaves++;}});
const snapshot=()=>({native:[stats.readU32(),stats.add(4).readU32()],js:[jsEntries,jsLeaves]});
const before=new NativeCallback(()=>{},'void',[]), after=new NativeCallback(()=>{},'void',[]);
const fast=new CModule(`
extern void *original_slot[];
extern int inner(int);
extern void before(void);
extern void after(void);
int wrapper(int x){int a;before();a=((int(*)(int))original_slot[0])(x);a+=inner(5);after();return a;}
`,{original_slot:slot,inner:core.inner,before,after});
rpc.exports.run=()=>{
 Interceptor.flush();
 const direct={value:inner(5),counts:snapshot()};
 const listener=Interceptor.attach(core.outer,{onLeave(){nested=inner(5);}});
 Interceptor.flush();
 const attached={root:outer(5),nested,counts:snapshot()};
 listener.detach();Interceptor.flush();
 const original=Interceptor.replaceFast(core.outer,fast.wrapper);
 slot.writePointer(original);Interceptor.flush();
 const trampoline={value:outer(5),counts:snapshot()};
 return {frida:Frida.version,direct,attached,trampoline};
};
rpc.exports.verifyProbe=code=>{
 const trace=Memory.alloc(32), stats=Memory.alloc(128), bytes=Memory.alloc(0x1000);
 const original=Memory.alloc(8), planeSlot=Memory.alloc(8), plane=Memory.alloc(0x100);
 const pointers=Memory.alloc(16), manager=Memory.alloc(0x100), control=Memory.alloc(16);
 const pendingA=Memory.alloc(0x30), pendingB=Memory.alloc(0x30);
 const vector=Memory.alloc(24), action=Memory.alloc(0xa8);
 const event=Memory.alloc(64), results=Memory.alloc(16);
 trace.writeByteArray(new Uint8Array(32));
 stats.writeByteArray(new Uint8Array(128));
 event.writeByteArray(new Uint8Array(64));event.add(4).writeS32(1);event.add(12).writeS32(1);
 action.writeByteArray(new Uint8Array(0xa8));action.add(0x78).writeS32(3);
 vector.writePointer(action);vector.add(8).writePointer(action.add(0xa8));
 control.add(4).writeU32(0);pendingA.add(0x28).writeU32(3);pendingB.add(0x28).writeU32(4);
 manager.add(0x48).writePointer(control);manager.add(0x68).writePointer(pendingA);
 manager.add(0x70).writePointer(pendingB);
 const stub=new CModule(`
 #include <gum/guminterceptor.h>
 extern unsigned int trace[];
 extern unsigned char manager[];
 extern unsigned char *vector[];
 unsigned char fusion(void *owner,unsigned char **items){
   *(unsigned int *)(items[0]+0x78)=4;return 1;
 }
 unsigned char execute(void *owner){return fusion(owner,vector);}
 void update(void *tool){trace[0]++;}
 unsigned char input(void *plane,void *event){
   unsigned int i=trace[1]++;
   trace[2+i]=*(unsigned int *)((unsigned char *)event+8);
   *(unsigned long long *)((unsigned char *)plane+0x88)=123456789;
   if (*(unsigned int *)((unsigned char *)event+8)==1) execute(manager);
   return *(unsigned int *)((unsigned char *)event+8)==1;
 }
 void seen(GumInvocationContext *ic){trace[4]++;}
 `,{trace,manager,vector});
 original.writePointer(stub.update);planeSlot.writePointer(plane);
 const events=[];let submit=true;
 const callbacks={
  begin:new NativeCallback(()=>{events.push('begin');},'void',['pointer']),
  prepare:new NativeCallback(()=>{events.push('prepare');return submit?1:0;},'int',['pointer']),
  finish:new NativeCallback(()=>{events.push('finish');},'void',[])
 };
 const kernel=Process.getModuleByName('kernel32.dll');
 const probe=new CModule(code,{probe_stats:stats,probe_bytes:bytes,
  auto_arg:pointers,fusion_vector:pointers.add(8),
  current_thread:kernel.getExportByName('GetCurrentThreadId'),
  get_last_error:kernel.getExportByName('GetLastError'),set_last_error:kernel.getExportByName('SetLastError'),
  original_update_slot:original,input_plane:planeSlot,input_event:event,input_results:results,
  original_input:stub.input,begin_update:callbacks.begin,prepare_update:callbacks.prepare,finish_input:callbacks.finish});
 Interceptor.attach(stub.input,{onEnter:stub.seen});
 Interceptor.attach(stub.input,{onEnter:probe.auto_enter,onLeave:probe.auto_leave});
 Interceptor.attach(stub.execute,{onEnter:probe.execute_enter,onLeave:probe.execute_leave});
 Interceptor.attach(stub.fusion,{onEnter:probe.fusion_enter,onLeave:probe.fusion_leave});
 original.writePointer(Interceptor.replaceFast(stub.update,probe.update_wrapper));
 stats.writeU32(1);Interceptor.flush();
 const update=new NativeFunction(stub.update,'void',['pointer'],{traps:'all'});
 update(ptr(0));
 const submitted={events:events.slice(),update_calls:trace.readU32(),input_calls:trace.add(4).readU32(),
  actions:[trace.add(8).readU32(),trace.add(12).readU32()],input_hook_entries:trace.add(16).readU32(),
  press:results.readU8(),release:results.add(1).readU8(),clock:results.add(8).readU64().toString()};
 submit=false;update(ptr(0));
 return {submitted,skipped:{events:events.slice(),update_calls:trace.readU32(),input_calls:trace.add(4).readU32()},
  native_counter:{enters:stats.add(4).readU32(),leaves:stats.add(8).readU32(),
    last_result:stats.add(12).readU32(),thread:stats.add(124).readU32(),
    execute:[5,6,7].map(i=>stats.add(i*4).readU32()),
    fusion:[8,9,10,11].map(i=>stats.add(i*4).readU32()),
    manager:[20,21,22].map(i=>stats.add(i*4).readU32()),
    snapshots:{auto_action_before:bytes.add(8).readU32(),auto_action_after:bytes.add(0x48).readU32(),
      fusion_kind_before:bytes.add(0x80+0x78).readU32(),fusion_kind_after:bytes.add(0x680+0x78).readU32()}}};
};
'''


def main():
    child = subprocess.Popen([sys.executable, '-B', '-c', 'import time;time.sleep(20)'],
                             creationflags=subprocess.CREATE_NO_WINDOW)
    session = None
    try:
        session = frida.attach(child.pid)
        script = session.create_script(SOURCE)
        script.load()
        result = script.exports_sync.run()
        assert result['direct'] == dict(value=13, counts=dict(native=[1, 1], js=[1, 1]))
        assert result['attached'] == dict(root=8, nested=13, counts=dict(native=[1, 1], js=[1, 1]))
        assert result['trampoline'] == dict(value=21, counts=dict(native=[2, 2], js=[2, 2]))
        probe = Path(__file__).with_name('villa_native_input_probe_20261203.js')
        probe_text = probe.read_text(encoding='utf-8')
        marker = 'counterModule = new CModule(`'
        assert probe_text.count(marker) == 1
        native_code = probe_text.split(marker, 1)[1].split('`, {probe_stats:', 1)[0]
        native_wrapper = script.exports_sync.verify_probe(native_code)
        assert native_wrapper['submitted'] == dict(events=['begin', 'prepare', 'finish'],
            update_calls=1, input_calls=2, actions=[0, 1], input_hook_entries=2,
            press=0, release=1, clock='123456789')
        assert native_wrapper['skipped'] == dict(events=['begin', 'prepare', 'finish', 'begin', 'prepare'],
            update_calls=2, input_calls=2)
        assert native_wrapper['native_counter']['enters'] == native_wrapper['native_counter']['leaves'] == 2
        assert native_wrapper['native_counter']['last_result'] == 1
        assert native_wrapper['native_counter']['thread'] > 0
        assert native_wrapper['native_counter']['execute'] == [1, 1, 1]
        assert native_wrapper['native_counter']['fusion'] == [1, 0xa8, 1, 0xa8]
        assert native_wrapper['native_counter']['manager'] == [0, 3, 4]
        assert native_wrapper['native_counter']['snapshots'] == dict(auto_action_before=1,
            auto_action_after=1, fusion_kind_before=3, fusion_kind_after=4)
    finally:
        if session is not None:
            session.detach()
        child.terminate()
        child.wait(timeout=5)
    assert child.poll() is not None
    report = dict(schema='villa-frida-nested-observation-v1', as_of='2026-12-03',
        producer=dict(path=str(Path(__file__)), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        javascript_sha256=sha256(SOURCE.encode()).hexdigest(), result=result, child_cleaned=True,
        probe=dict(path=str(probe), sha256=sha256(probe.read_bytes()).hexdigest()),
        native_code_sha256=sha256(native_code.encode()).hexdigest(), native_wrapper=native_wrapper,
        conclusion='回调内再次调用原生函数会漏掉JS及C计数；原生跳板中调用可观察。',
        limits=['这是独立探针验证，不是游戏放置或融合验收。'])
    path = Path(__file__).with_name('villa_frida_nested_observation_20261203.json')
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(report=str(path), **result, child_cleaned=True), ensure_ascii=False))


if __name__ == '__main__':
    main()
