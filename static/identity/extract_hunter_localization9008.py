"""Bounded, read-only extraction of the two retained ERR_muming XML frames."""
from pathlib import Path
import hashlib,json,mmap,re,sys,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'feature_resources'))
from extract_tables import SOURCE,extract_at

def main():
    out=[]
    with SOURCE.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        for hit in (444610010,1637721175):
            if mm[hit:hit+10]!=b'ERR_muming':raise ValueError('original key offset mismatch')
            header=mm.rfind(b'<CLocalizationTextTable>',max(0,hit-100000),hit)
            if header<0:raise ValueError('bounded localization table missing')
            start,raw=extract_at(mm,header)
            # Other rows contain original non-XML attribute syntax. Parse only
            # the exact, self-contained source row; retain the full raw frame.
            matches=re.findall(rb'<mItems\s+key="ERR_muming"\s+Value="[^"]*"\s*/>',raw)
            rows=[dict(ET.fromstring(row).attrib)for row in matches]
            if len(rows)!=1:raise ValueError('ambiguous exact localization key')
            dest=HERE/f'hunter_Localization_{start}.xml';dest.write_bytes(raw)
            out.append(dict(source=str(SOURCE),offset=start,key_offset=hit,size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=str(dest),rows=rows))
    (HERE/'hunter_localization9008_sources.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
