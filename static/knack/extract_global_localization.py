from pathlib import Path
import mmap,re,json,hashlib,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
source=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
doc={'sources':[],'localization':[],'global_hits':[]};seen=set()
with source.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
    for term in (b'KnackGlobalConfig',b'KnackGlobal',b'KnackPage',b'KnackMax',b'KnackSelectCost',b'KnackChangeCost'):
        p=0;hits=[]
        while len(hits)<50:
            at=mm.find(term,p)
            if at<0:break
            p=at+len(term);hits.append(dict(offset=at,context=mm[max(0,at-140):at+420].decode('utf-8','replace')))
            start=max(mm.rfind(t,max(0,at-4000),at+1) for t in (b'<NewObj',b'<[NewObj]'))
            if start<0 or start in seen:continue
            window=mm[start:start+4_000_000];depth=0;raw=None
            for tag in re.finditer(rb'<(?:NewObj|\[NewObj\])\b|<\[NewObj\]|</(?:NewObj|\[NewObj\])>',window):
                depth+=-1 if tag[0].startswith(b'</') else 1
                if not depth:raw=window[:tag.end()];break
            if raw is None:continue
            name=f'global_source_{start}.xml';(HERE/name).write_bytes(raw);seen.add(start)
            doc['sources'].append(dict(source=str(source.relative_to(ROOT)),offset=start,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=name))
        doc['global_hits'].append(dict(term=term.decode(),hits=hits))
    localized=set()
    for hit in re.finditer(rb'(?:Key|key)="(?:[^"\r\n]*KNACK[^"\r\n]*|AS_SKILL_INFO_DEL_ONLY_IF_CFGS[^"\r\n]*)"',mm):
        at=hit.start();start=mm.rfind(b'<mItems',max(0,at-400),at+1)
        if start<0:continue
        end=mm.find(b'/>',at,at+12000)
        if end<0:continue
        raw=mm[start:end+2]
        # Some shipped XML carries literal <Font> inside quoted Value and is
        # not well-formed XML. Preserve exact quoted attributes, do not fix text.
        r={k.decode():v.decode('utf-8','replace') for k,v in re.findall(rb'([A-Za-z_][A-Za-z0-9_]*)="([^\"]*)"',raw)}
        key=tuple(sorted(r.items()))
        if key in localized:continue
        localized.add(key);doc['localization'].append(dict(offset=start,attributes=r))
(HERE/'global_localization.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'sources':doc['sources'],'globals':doc['global_hits'],'localization':doc['localization']},ensure_ascii=False,indent=2))
