from pathlib import Path
import mmap,re,json,hashlib
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[3]/'analysis/server_build/out/tablebin_decomp.bin'
terms=(b'ZUOMO_',b'JIANGXIN_',b'JINGGONG_',b'FUMO_',b'FU_MO_')
rows=[];seen=set()
with SOURCE.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
    for term in terms:
        start=0
        while (at:=mm.find(term,start))>=0:
            start=at+len(term)
            begin=mm.rfind(b'<mItems',max(0,at-500),at)
            end=mm.find(b'/>',at,min(len(mm),at+30000))
            if begin<0 or end<0 or begin in seen:continue
            raw=mm[begin:end+2]
            attributes={k.decode():v.decode('utf8','replace')for k,v in re.findall(rb'([A-Za-z_][A-Za-z0-9_]*)="([^"]*)"',raw)}
            if not any(term.decode()in attributes.get(k,'')for k in ('key','Key')):continue
            rows.append(dict(offset=begin,sha256=hashlib.sha256(raw).hexdigest(),attributes=attributes));seen.add(begin)
doc=dict(source=str(SOURCE),rows=rows)
(HERE/'growth_localization.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
print('rows',len(rows))
for row in rows:
    attrs=row['attributes'];key=attrs.get('key',attrs.get('Key',''))
    if key=='ZUOMO_ATTR_VALUE_TXT'or any(w in attrs.get('Value','')for w in ('基础属性','白字','琢磨等级','自动习得')):print(row)
