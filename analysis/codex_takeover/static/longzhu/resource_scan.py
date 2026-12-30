"""Retained resource discovery only; no runtime/game/save access."""
import hashlib,json,mmap,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
SOURCE=ROOT.parent/'server_build/out/tablebin_decomp.bin'
PATTERN=re.compile(r'ZhuanzhiLongzhu|XinYuan|EquipGrow|EquipStrength|EquipmentStrength|EquipRefine|EquipLevel|EquipTeji|EquipEnhance|JinglianProbability',re.I)
def main():
    objects=[];contexts={}
    with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
        for m in re.finditer(rb'ObjName="([^"]+)"',data):
            name=m[1].decode('utf-8','replace')
            if not PATTERN.search(name):continue
            start=max(data.rfind(b'<NewObj',max(0,m.start()-40),m.start()),data.rfind(b'<[NewObj]',max(0,m.start()-40),m.start()))
            close=b'</[NewObj]>'if start>=0 and data[start:start+2]==b'<[' else b'</NewObj>'
            end=data.find(close,m.end(),m.end()+30_000_000)
            if start<0 or end<0:continue
            raw=data[start:end+len(close)];file=f'{name.replace(".","_")}_{start}.xml'
            (HERE/file).write_bytes(raw)
            objects.append(dict(name=name,offset=start,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=file))
        seen={r['offset']for r in objects}
        for table in ['EquipTeJiTable','EquipPosTejiLevelTable','TeJiItemTable','TeJiSplitTable','EquipTeJiBehaviorDecoTable',
          'EquipEnhanceParam','EquipEnhanceLevelTable','EquipEnhanceRateTable','EquipEnhanceExpTable','EquipMaterialTable']:
            at=0
            while (at:=data.find(('<'+table+'>').encode(),at))>=0:
                start=max(data.rfind(b'<NewObj',max(0,at-300),at),data.rfind(b'<[NewObj]',max(0,at-300),at))
                close=b'</[NewObj]>'if start>=0 and data[start:start+2]==b'<[' else b'</NewObj>'
                end=data.find(close,at,at+30_000_000)
                at+=len(table)+2
                if start<0 or end<0 or start in seen:continue
                seen.add(start);raw=data[start:end+len(close)];file=f'anonymous_{table}_{start}.xml';(HERE/file).write_bytes(raw)
                objects.append(dict(name=table,offset=start,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=file))
        for term in ['珑铸','心元','LongZhu','XinYuan','EquipGrow']:
            needle=term.encode();at=0;hits=[]
            while len(hits)<12:
                at=data.find(needle,at)
                if at<0:break
                start=data.rfind(b'<NewObj',max(0,at-20_000_000),at)
                hits.append(dict(offset=at,header=data[start:start+160].decode('utf-8','replace') if start>=0 else None,
                    context=data[max(0,at-100):at+300].decode('utf-8','replace')))
                at+=len(needle)
            contexts[term]=hits
    out=dict(source=str(SOURCE),objects=objects,contexts=contexts)
    (HERE/'resource_scan.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print('objects',[(r['name'],r['length'])for r in objects]);print('context_counts',{k:len(v)for k,v in contexts.items()})
if __name__=='__main__':main()
