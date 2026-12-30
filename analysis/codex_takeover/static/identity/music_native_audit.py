"""Bounded static music enum/native consumer audit; does not execute client."""
from pathlib import Path
import sys,re,struct,json,io,contextlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
def main():
 terms=(b'MST_GONG',b'MST_SHANG',b'MST_JUE',b'MST_JIA',b'MST_YU',b'Rhythm_time',b'Rhythm_buff',b'Rhythm_partner_buff',b'Qin_num',b'Xiao_num',b'Add_proficiency',b'Max_proficiency',b'Quyi_cost',b'Cd_sec')
 raw=n.EXE_PATH.read_bytes();targets={}
 for term in terms:
  pos=0
  while (hit:=raw.find(term+b'\0',pos))>=0:
   pos=hit+len(term)+1;targets[n.IB+n.PE.get_rva_from_offset(hit)]=term.decode()
 out=io.StringIO();rows=[]
 for region in n.MAP['regions']:
  data=n.DUMP[region['off']:region['off']+region['size']]
  for match in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',data):
   pos=match.start();va=region['va']+pos
   if pos+7>len(data):continue
   target=va+7+struct.unpack_from('<i',data,pos+3)[0]
   if target not in targets:continue
   rows.append({'term':targets[target],'xref':hex(va),'target':hex(target)})
   with contextlib.redirect_stdout(out):n.dis(va-24,90)
 (HERE/'music_native_xrefs.json').write_text(json.dumps(rows,indent=2),encoding='utf8')
 (HERE/'music_native_xrefs.txt').write_text(out.getvalue(),encoding='utf8')
 native=io.StringIO()
 with contextlib.redirect_stdout(native):
  for va,size in((0x4b18a98,0x110),(0x24c4ce0,0x76),(0x39391b0,0x104),
     (0x39392c0,0x160),(0x1d24250,0x80),(0x18e5590,0xe9),
     (0x24c51b0,0xc2),(0x24c52f1,0x88),(0x1a38b10,0x51),
     (0x4b15ba0,0x8e),(0x89fdb0,0x1d),
     (0x831de0,0x24),(0x18e49e0,0x69)):
   n.dis(va,size)
 (HERE/'music_groups_and_notes_native.txt').write_text(native.getvalue(),encoding='utf8')
 print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
