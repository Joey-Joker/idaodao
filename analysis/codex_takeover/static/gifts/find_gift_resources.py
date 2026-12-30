from pathlib import Path
import mmap,json,re
HERE=Path(__file__).resolve().parent;SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
 out=[]
 for term in ['GiftDropCtrlTable','GiftDrop','DropCtrl','RewardTable','nUseRewardArray','陨焰之盒']:
  needle=term.encode();p=0;rows=[]
  while (p:=mm.find(needle,p))>=0 and len(rows)<12:
   s=mm.rfind(b'<NewObj',max(0,p-20000000),p);e=mm.find(b'</NewObj>',p,p+20000000)
   row=dict(hit=p,start=s,end=e,context=mm[max(0,p-160):p+250].decode('utf8','replace'))
   if s>=0 and e>=0:
    raw=mm[s:e+9];name=f'term_{term}_{s}.xml';(HERE/name).write_bytes(raw);row['file']=name
   rows.append(row);p+=len(needle)
  out.append(dict(term=term,rows=rows))
 (HERE/'gift_resource_terms.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
 for v in out:
  print(v['term'],len(v['rows']))
  for r in v['rows'][:4]:print(r['hit'],r.get('file'),r['context'])
