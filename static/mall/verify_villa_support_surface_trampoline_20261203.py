"""独立子进程核验支持面探针的第五float参数与64位根RID。"""
import ast
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import frida


def main():
    source=Path(__file__).with_name('villa_support_surface_probe_20261203.js')
    text=source.read_text(encoding='utf-8');marker='const core=new CModule(['
    if text.count(marker)!=1:raise ValueError('support native wrapper not unique')
    literal='['+text.split(marker,1)[1].split('].join(String.fromCharCode(10))',1)[0]+']'
    code=chr(10).join(ast.literal_eval(literal))
    child=subprocess.Popen([sys.executable,'-B','-c','import time;time.sleep(20)'],creationflags=subprocess.CREATE_NO_WINDOW)
    session=None
    try:
        session=frida.attach(child.pid)
        script=session.create_script(r'''
rpc.exports.run=code=>{
 const stats=Memory.alloc(16),slots=Memory.alloc(32),original=Memory.alloc(8),root=Memory.alloc(8),originalPhysics=Memory.alloc(8),spySlot=Memory.alloc(8);
 stats.writeByteArray(new Uint8Array(16));root.writeU64(uint64('0x7e00000000000001'));
 slots.writePointer(stats);slots.add(8).writePointer(stats);slots.add(16).writePointer(stats);slots.add(24).writePointer(root);
 const fixture=new CModule('typedef unsigned long long u64;extern unsigned int stats[];extern void *spy_slot[];'+
  'void update(void *tool){stats[0]++;}'+
  'unsigned char physics(void *manager,void *ray,int flag,void *out,float len){stats[1]++;return manager==stats&&ray==stats&&out==stats&&((flag==0&&len==100000.0f)||(flag==1&&len==1234.0f));}'+
  'unsigned char frame(void *input,u64 rid,void *out){unsigned char valid;stats[2]++;valid=((unsigned char(*)(void *,void *,int,void *,float))spy_slot[0])(stats,stats,1,stats,1234.0f);return valid&&input==stats&&out==stats&&rid==0x7e00000000000001ULL;}',{stats,spy_slot:spySlot});
 let next=0;const finished=[],observed=[];
 const callbacks={prepare:new NativeCallback(()=>{next++;return next<=2?next:0;},'int',[]),
  finish:new NativeCallback((kind,success)=>finished.push({kind,success}),'void',['int','int']),
  observed:new NativeCallback((ray,flag,out,success)=>observed.push({flag,success,ray:ray.equals(stats),output:out.equals(stats)}),'void',['pointer','int','pointer','int'])};
 const kernel=Process.getModuleByName('kernel32.dll');
 const core=new CModule(code,{original_slot:original,original_physics:originalPhysics,args:slots,prepare:callbacks.prepare,finish:callbacks.finish,observed:callbacks.observed,
  physics:fixture.physics,frame:fixture.frame,get_last_error:kernel.getExportByName('GetLastError'),set_last_error:kernel.getExportByName('SetLastError')});
 globalThis.supportFixtureKeepalive={stats,slots,original,root,originalPhysics,spySlot,fixture,callbacks,core};original.writePointer(fixture.update);
 originalPhysics.writePointer(fixture.physics);spySlot.writePointer(core.spy);
 const run=new NativeFunction(core.wrapper,'void',['pointer'],{traps:'all'});for(let i=0;i<3;i++)run(ptr(0));
 return {updates:stats.readU32(),physics:stats.add(4).readU32(),frames:stats.add(8).readU32(),finished,observed};
};
''')
        script.load();result=script.exports_sync.run(code)
        expected=dict(updates=3,physics=2,frames=1,finished=[dict(kind=1,success=1),dict(kind=2,success=1)],
            observed=[dict(flag=1,success=1,ray=True,output=True)])
        if result!=expected:raise ValueError(('native support ABI differs',result,expected))
    finally:
        if session is not None:session.detach()
        child.terminate();child.wait(timeout=5)
    report=dict(schema='villa-support-surface-trampoline-check-v1',passed=True,source_sha256=sha256(source.read_bytes()).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),native_code_sha256=sha256(code.encode()).hexdigest(),
        child_cleaned=child.poll() is not None,result=result,game_started=False)
    output=source.with_name('villa_support_surface_trampoline_check_20261203.json')
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
    if json.loads(output.read_bytes())!=report:raise ValueError('support preflight readback differs')
    print(json.dumps(dict(path=str(output),passed=True,result=result),ensure_ascii=False))


if __name__=='__main__':main()
