"""Read only seven fixed supply code entries (112B) in the owned process."""
import argparse,ctypes as c,json
from ctypes import wintypes as w
from pathlib import Path
import offline_prototype as owned
from read_panel_attributes import MODULEENTRY32W

SITES={'lookup':0x4c5b420,'append':0x32f3000,'entryCopy':0x32d86b0,'entryDestroy':0x32d76e0,
       'itemTemplate':0x4b4bec0,'refreshFilter':0x32d7860,'refreshSort':0x32d8c20}
def read_guards(session):
 if len(session)!=32 or any(x not in'0123456789abcdef'for x in session):raise ValueError('session')
 record=owned.load_record(owned.RUNS/f'{session}.json');target=record['game']
 current=json.loads((owned.HERE/'IDENTITY_SHARED_WINDOW_CURRENT.json').read_text(encoding='utf-8'))
 if record['state']!='running'or current['session']!=session or current['window_owner']!='identity_qa':raise ValueError('window ownership changed')
 if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('unsupported build')
 expected={k:target[k]for k in('exe','created')}
 snapshot=owned.api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
 first=owned.api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
 following=owned.api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
 read=owned.api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
 handle=owned.checked(owned.open_process(0x1000|0x10,False,target['pid']))
 try:
  if owned.identity(handle)!=expected:raise ValueError('process identity changed')
  snap=owned.checked(snapshot(0x8|0x10,target['pid']))
  try:
   row=MODULEENTRY32W();row.dwSize=c.sizeof(row);ok=first(snap,c.byref(row));base=None
   while ok:
    if Path(row.szExePath).resolve()==owned.EXE.resolve():base=row.modBaseAddr;break
    ok=following(snap,c.byref(row))
   if base is None:raise ValueError('owned module missing')
  finally:owned.close(snap)
  out={}
  for name,va in SITES.items():
   buf=c.create_string_buffer(16);count=c.c_size_t()
   owned.checked(read(handle,base+va-0x400000,buf,16,c.byref(count)))
   if count.value!=16:raise ValueError('partial bounded read')
   out[name]=buf.raw.hex()
  if owned.identity(handle)!=expected:raise ValueError('process identity changed after read')
  return dict(session=session,game=target,read_only=True,bytes=112,guards=out)
 finally:owned.close(handle)
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);args=parser.parse_args()
 result=read_guards(args.session)
 (owned.HERE/'static/identity/supply_live_code_guards.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(result,ensure_ascii=False))
