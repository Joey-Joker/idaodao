"""限时 ReadProcessMemory 读取飞行对象；无注入、钩子、原生调用或游戏写入。"""
from pathlib import Path
import argparse,ctypes as c,datetime,json,struct,sys,time
from ctypes import wintypes as w
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import offline_prototype as owned
from run_skill_autotest import verify
from read_panel_attributes import MODULEENTRY32W

def capture(token):
 record=verify(token);game=record['game'];api=owned.api
 read=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
 snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
 first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
 following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
 handle=owned.open_process(0x1000|0x10,False,game['pid']);owned.checked(handle)
 result=dict(session=token,game=game,read_only=True,method='ReadProcessMemory',samples=[],errors=[])
 try:
  expected={k:game[k]for k in('exe','created')}
  if owned.identity(handle)!=expected:raise ValueError('Owned game identity changed')
  snap=snapshot(0x18,game['pid']);owned.checked(bool(snap)and snap!=c.c_void_p(-1).value)
  try:
   item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None
   for _ in range(1024):
    if not ok:break
    if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
    ok=following(snap,c.byref(item))
   if base is None:raise ValueError('Owned main module missing')
  finally:owned.close(snap)
  result['module_base']=base;total=0
  def rd(address,size):
   nonlocal total
   if not 0x10000<=address<0x800000000000 or not 0<size<=4096 or total+size>8*1024*1024:raise ValueError('Projectile read bounds')
   total+=size;buf=c.create_string_buffer(size);got=c.c_size_t()
   owned.checked(read(handle,address,buf,size,c.byref(got)))
   if got.value!=size:raise ValueError('Partial projectile read')
   return buf.raw
  def u64(address):return struct.unpack('<Q',rd(address,8))[0]
  end=time.monotonic()+15
  while time.monotonic()<end:
   at=time.time()
   try:
    manager=u64(base+0x67ef850-0x400000);objects=[]
    if manager:
     start,finish,capacity=struct.unpack('<3Q',rd(manager,24))
     if not start<=finish<=capacity or (finish-start)%8 or finish-start>512:raise ValueError('Projectile vector changed/bounds')
     for address in range(start,finish,8):
      obj=u64(address);raw=rd(obj,0x100);name_ptr=struct.unpack_from('<Q',raw,0x48)[0]
      name=rd(name_ptr,128).split(b'\0')[0].decode('utf8')
      if name not in('ZW_air_004_a','ZW_air_020'):continue
      entity=struct.unpack_from('<Q',raw,0x20)[0]
      objects.append(dict(address=obj,vtable=struct.unpack_from('<Q',raw)[0]-base+0x400000,name=name,
       owner=struct.unpack_from('<Q',raw,0x98)[0],target=struct.unpack_from('<Q',raw,0xa0)[0],
       destination=struct.unpack_from('<3f',raw,0x80),position=struct.unpack('<3f',rd(entity+0x1f0,12)),
       fly_type=struct.unpack_from('<I',raw,0x60)[0],speed=struct.unpack_from('<f',raw,0x30)[0],
       lifetime=struct.unpack_from('<f',raw,0x3c)[0],elapsed=struct.unpack_from('<f',raw,0x70)[0]))
    result['samples'].append(dict(time=at,objects=objects))
   except OSError as error:
    # 飞行对象在读取期间销毁可导致外部读失败；保留该帧错误，不能视为无对象。
    result['errors'].append(dict(time=at,error=repr(error)))
   time.sleep(.05)
  result['bytes_read']=total
  if owned.identity(handle)!=expected:raise ValueError('Owned game changed during capture')
 finally:owned.close(handle)
 return result

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--session',required=True);a=p.parse_args()
 out=Path(__file__).with_name(a.session+'_projectile_runtime_'+datetime.datetime.now().strftime('%H%M%S')+'.json')
 try:result=capture(a.session)
 except Exception as error:
  out.with_suffix('.error.json').write_text(json.dumps(dict(error=repr(error))),encoding='utf8');raise
 out.write_text(json.dumps(result,ensure_ascii=False),encoding='utf8');print(out)
