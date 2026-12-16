"""独立子进程核验跨根探针的原生循环及嵌套观察边界，不启动游戏。"""
import ast
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import frida


def main():
    source=Path(__file__).with_name('villa_native_cross_root_probe_20261203.js')
    text=source.read_text(encoding='utf-8')
    marker='core=new CModule(['
    if text.count(marker)!=1:raise ValueError('native wrapper source not unique')
    literal='['+text.split(marker,1)[1].split('].join(String.fromCharCode(10))',1)[0]+']'
    code=chr(10).join(ast.literal_eval(literal))
    script_source=r'''
rpc.exports.run=code=>{
 Process.setExceptionHandler(d=>{send({kind:'native_fault',type:d.type,address:d.address.toString(),
  rip:d.context.rip.toString(),rax:d.context.rax.toString(),rcx:d.context.rcx.toString(),
  rdx:d.context.rdx.toString(),rsp:d.context.rsp.toString()});return false;});
 const stats=Memory.alloc(16),slots=Memory.alloc(24),original=Memory.alloc(8),left=Memory.alloc(4),right=Memory.alloc(4);
 stats.writeByteArray(new Uint8Array(16));left.writeS32(7);right.writeS32(11);
 slots.writePointer(left);slots.add(8).writePointer(right);
 const fixture=new CModule('extern unsigned int stats[];'+
  'int root(int *a,int *b){volatile int x=*a;return x+*b;}'+
  'void dispatch(void *a,void *b){stats[1]++;stats[2]=root(a,b);}'+
  'void update(void *tool){stats[0]++;}',{stats});
 let prepared=0,finished=0,entered=0,leftCalls=0;
 const callbacks={prepare:new NativeCallback(()=>{prepared++;send({kind:'prepare',prepared});return prepared>1&&prepared<=5?1:0;},'int',['pointer']),
  finish:new NativeCallback(()=>{finished++;},'void',[])};
 const kernel=Process.getModuleByName('kernel32.dll');
 const wrapper=new CModule(code,{original_slot:original,args:slots,dispatch:fixture.dispatch,
  prepare:callbacks.prepare,finish:callbacks.finish,
  get_last_error:kernel.getExportByName('GetLastError'),set_last_error:kernel.getExportByName('SetLastError')});
 send({kind:'wrapper_ready',wrapper:wrapper.wrapper.toString(),dispatch:fixture.dispatch.toString()});
 const listener=Interceptor.attach(fixture.root,{onEnter(){entered++;},onLeave(){leftCalls++;}});
 globalThis.crossRootFixtureKeepalive={stats,slots,original,left,right,fixture,callbacks,wrapper,listener};
 original.writePointer(fixture.update);Interceptor.flush();
 const update=new NativeFunction(wrapper.wrapper,'void',['pointer'],{traps:'all'});
 for(let i=0;i<5;i++)update(ptr(0));
 listener.detach();
 return {original_updates:stats.readU32(),dispatches:stats.add(4).readU32(),last_result:stats.add(8).readU32(),
  prepare_callbacks:prepared,finish_callbacks:finished,root_entries:entered,root_returns:leftCalls};
};
'''
    child=subprocess.Popen([sys.executable,'-B','-c','import time;time.sleep(20)'],creationflags=subprocess.CREATE_NO_WINDOW)
    session=None
    observations=[]
    try:
        session=frida.attach(child.pid)
        session.on('detached',lambda *event:observations.append(dict(detached=[str(x) for x in event])))
        script=session.create_script(script_source)
        script.on('message',lambda data,_:observations.append(data))
        script.load()
        result=script.exports_sync.run(code)
        expected=dict(original_updates=5,dispatches=4,last_result=18,prepare_callbacks=9,
                      finish_callbacks=4,root_entries=4,root_returns=4)
        if result!=expected:raise ValueError(('native wrapper observation differs',result,expected))
    except BaseException as error:
        failure=source.with_name('villa_cross_root_native_trampoline_failure_20261203.json')
        failure.write_text(json.dumps(dict(error=repr(error),observations=observations,child_exit=child.poll(),
            source_sha256=sha256(source.read_bytes()).hexdigest(),native_code=code),ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
        print(json.dumps(dict(failure=str(failure),observations=observations),ensure_ascii=False),flush=True)
        raise
    finally:
        if session is not None:session.detach()
        child.terminate();child.wait(timeout=5)
    report=dict(schema='villa-cross-root-native-trampoline-check-v1',as_of='2026-12-03',passed=True,
        source=dict(path=str(source),sha256=sha256(source.read_bytes()).hexdigest()),
        native_code_sha256=sha256(code.encode()).hexdigest(),result=result,child_cleaned=child.poll() is not None,
        game_started=False,scope='独立子进程中的Frida/CModule夹具；不等同于游戏原动作或画面验收。',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    output=source.with_name('villa_cross_root_native_trampoline_check_20261203.json')
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
    if json.loads(output.read_bytes())!=report:raise ValueError('native wrapper check readback differs')
    print(json.dumps(dict(path=str(output),passed=True,result=result,child_cleaned=True),ensure_ascii=False))


if __name__=='__main__':main()
