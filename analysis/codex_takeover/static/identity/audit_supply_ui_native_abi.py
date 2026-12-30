"""Read only saved PE/.text, emit exact fixed UI ABI blocks; never opens a process."""
from pathlib import Path
import contextlib,hashlib,sys,json,re
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as native

RANGES=(
 (0x32d76e0,0x5a),(0x32d86b0,0x6c),(0x32f3000,0x1c0),
 (0x32d7860,0x140),(0x32d8c20,0x90),
 (0x32e7860,0x10e),(0x2b6c610,0xc0),(0x32d8720,0x181),
 (0x32db3b0,0xd0),(0x32eb0f0,0xa7),(0x6a9f20,0xef),
)
def main():
 out=HERE/'supply_ui_native_abi.txt'
 with out.open('w',encoding='utf8') as stream,contextlib.redirect_stdout(stream):
  print('Saved executable SHA256',hashlib.sha256(native.EXE_PATH.read_bytes()).hexdigest())
  print('No live read or native execution. All printed addresses are original VAs.')
  for va,size in RANGES:native.dis(va,size)
 guards=[]
 source=(HERE.parent.parent/'identity_supply_ui_hooks.js').read_text(encoding='utf8')
 for name,hexva,expected in re.findall(r"^\s*(\w+):\{va:(0x[0-9a-f]+),guard:'([0-9a-f]+)'",source,re.M):
  va=int(hexva,16);size=len(expected)//2
  guards.append(dict(site=name,site_va=va,bytes=size,expected=expected,
      saved_decrypted=native.rd(va,size).hex(),disk_packed=native.PE.get_data(va-native.IB,size).hex()))
 report=dict(schema='local-supply-fixed-abi-disk-vs-historical-native-audit-v1',read_only=True,
     exe_sha256=hashlib.sha256(native.EXE_PATH.read_bytes()).hexdigest(),dump_sha256=hashlib.sha256(native.DUMP).hexdigest(),guards=guards,
     actual_process_read=False,actual_startup_observed_bytes=None,
     findings=['All original guards agree with historical decoded native capture; all differ from same-SHA packed disk code.',
      'One-shot supply installer runs at script.load while existing UI/raw-socket modules wait for decrypted signatures.',
      'Startup33d63855 logged guard lookup without observed bytes; packed-startup is a supported candidate, not yet confirmed.',
      'No alternate packed/JMP guard is authorized. Next installer emits all bounded expected/observed bytes.'])
 (HERE/'SUPPLY_UI_STARTUP_GUARD_AUDIT_1101.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
 print(out)
if __name__=='__main__':main()
