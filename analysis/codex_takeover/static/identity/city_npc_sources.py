"""Keep literal original city NPC rows despite unescaped HTML in text attrs."""
from pathlib import Path
import re,json,hashlib,mmap,struct
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]

def main():
    path=HERE/'assassination_resources/Data.Table.ShiJing.ShiJingJubenNpcTable_1740353176.xml';raw=path.read_bytes();rows=[]
    for m in re.finditer(rb'<m_Items\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*>',raw):
        attrs={k.decode():v.decode('utf8')for k,v in re.findall(rb'([A-Za-z_][A-Za-z_0-9]*)="([^"]*)"',m[0])}
        if 'npc_id'not in attrs:continue
        rows.append(dict(attributes=attrs,source_offset=m.start(),raw=m[0].hex(),sha256=hashlib.sha256(m[0]).hexdigest()))
    if len({r['attributes']['npc_id']for r in rows})!=len(rows):raise ValueError('city original NPC row duplicate')
    out=dict(source=dict(file=str(path.relative_to(CORE)),sha256=hashlib.sha256(raw).hexdigest()),rows=rows,
        xml_issue='Unescaped literal <Font> in quoted favor_item_desc; retain literal attribute values, do not alter original file.')
    (HERE/'city_npc_sources.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    with (CORE.parent/'server_build/out/tablebin_decomp.bin').open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        terms=(b'EW_PARTTIME_GOTO_MINTIME_TIP',b'EW_PARTTIME_GOTO_BTN_INPUT',b'EW_PARTTIME_GOTO_BTN_MINUS',b'EW_RESET_PLANE_DESC')
        loc=[]
        for key in terms:
            at=mm.find(key)
            if at<0:raise ValueError('city original UI wording missing')
            data=mm[at:at+600];loc.append(dict(key=key.decode(),source_offset=at,raw=data.hex(),sha256=hashlib.sha256(data).hexdigest(),preview=data.decode('utf8','replace')))
    (HERE/'city_ui_units_reset_evidence.json').write_text(json.dumps(loc,ensure_ascii=False,indent=2),encoding='utf8')
    print('NPC count',len(rows),'first fields',list(rows[0]['attributes'])if rows else[])
    print([{k:v for k,v in r['attributes'].items()if any(s in k.lower()for s in('work','pos','npc_id','schedule'))}for r in rows[:5]])
if __name__=='__main__':main()
