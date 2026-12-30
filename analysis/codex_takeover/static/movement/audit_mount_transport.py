"""Read-only saved PE search for original transport-state message consumers."""
from pathlib import Path
import bisect,contextlib,re,struct,sys
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE/'static'))
import current_listen_static as n
import pefile
n.PE.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXCEPTION']])
functions=[(n.IB+e.struct.BeginAddress,n.IB+e.struct.EndAddress)for e in n.PE.DIRECTORY_ENTRY_EXCEPTION]
starts=[x[0]for x in functions]
def owner(va):
 i=bisect.bisect_right(starts,va)-1
 return functions[i]if i>=0 and va<functions[i][1]else(va,va+160)
def refs(targets):
 for r in n.MAP['regions']:
  raw=n.DUMP[r['off']:r['off']+r['size']]
  for m in re.finditer(b'\xe8',raw):
   off=m.start()
   if off+5<=len(raw):
    va=r['va']+off;target=va+5+struct.unpack_from('<i',raw,off+1)[0]
    if target in targets:yield va,target
def main():
 args=sys.argv[1:];out=Path(__file__).with_suffix('.txt')
 with out.open('w',encoding='utf8')as stream,contextlib.redirect_stdout(stream):
  if args:
   targets={int(v,0)for v in args}
   for va,t in refs(targets):
    a,b=owner(va);print('CALL',hex(va),'TO',hex(t),'OWNER',hex(a),hex(b));n.dis(a,min(b-a,0x1800))
  else:
   seen=set()
   for r in n.MAP['regions']:
    raw=n.DUMP[r['off']:r['off']+r['size']]
    for m in re.finditer(rb'\xc7[\x80-\x87]\x14\x05\x00\x00\x01\x00\x00\x00',raw):
     va=r['va']+m.start();a,b=owner(va)
     if a in seen:continue
     seen.add(a);print('WRITE_TRANSPORT1',hex(va),'OWNER',hex(a),hex(b));n.dis(a,min(b-a,0x1800))
 print(out)
if __name__=='__main__':main()
