"""Original noon schedule + own NPC properties; no live client access."""
from pathlib import Path
import json,re,hashlib,xml.etree.ElementTree as E
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
def seconds(text):
    v=list(map(int,text.split(':')))
    if len(v)!=3 or not 0<=v[0]<=23 or not 0<=v[1]<=59 or not 0<=v[2]<=59:raise ValueError('original schedule time')
    return v[0]*3600+v[1]*60+v[2]
def main():
    doc=json.loads((HERE/'city_sources.json').read_text('utf8'));tables={r['name'].split('.')[-1]:r for r in doc['tables']}
    npc=json.loads((HERE/'city_npc_sources.json').read_text('utf8'));base={int(r['attributes']['nID']):r['attributes']for r in tables['ShiJingScheduleBaseTable']['rows']}
    slots={int(r['attributes']['nID']):r['attributes']for r in tables['ShiJingScheduleSlotTable']['rows']}
    definitions=json.loads((CORE/'static/npc/npc_xml_definitions.json').read_text('utf8'))['rows'];sources={};rows=[];excluded=[]
    for row in npc['rows']:
        a=row['attributes'];nid=int(a['npc_id']);schedule=base.get(int(a.get('init_schedule_id','0')))
        if a['juben_id']!='260001'or not schedule:excluded.append(dict(npc_id=nid,reason='no original main-script initial schedule'));continue
        selected=[slots[int(s)]for s in schedule['time_slot_arr'].split(';')if seconds(slots[int(s)]['start_time'])<=43200<=seconds(slots[int(s)]['end_time'])]
        if len(selected)!=1:excluded.append(dict(npc_id=nid,reason='no unique original noon slot'));continue
        slot=selected[0];position=list(map(int,slot['position'].split(';')))
        if len(position)!=6 or position[0]!=202618 or not position[1]or not position[2]:excluded.append(dict(npc_id=nid,reason='noon slot outside main map/undefined point'));continue
        original=[r for r in definitions if int(r['attributes']['dwNpcID'])==nid]
        if len(original)!=1:excluded.append(dict(npc_id=nid,reason='own original NPC template missing/ambiguous'));continue
        off=original[0]['source_offset']
        with (CORE.parent/'server_build/out/tablebin_decomp.bin').open('rb')as file:
            file.seek(off);m=re.match(rb'<mNpcProperty\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*>',file.read(65536))
        if not m:raise ValueError('original city NPC opening record missing')
        raw=m[0];attrs=dict(E.fromstring(raw if raw.endswith(b'/>')else raw[:-1]+b'/>').attrib)
        if int(attrs['dwNpcID'])!=nid or attrs['enumNpcType']!='ET_NPC':raise ValueError('own original city noncombat NPC identity')
        if not 0<int(attrs.get('nMAX_HP','0'))<2**31 or not 1<=int(attrs['nLevel'])<=255:raise ValueError('original city NPC HP/level')
        rows.append(dict(npc_id=nid,definition=dict(attributes=attrs,source_offset=off,raw=raw.hex(),sha256=hashlib.sha256(raw).hexdigest()),
            npc_row=row,schedule= schedule,slot=slot,position=position))
    for name in('ShiJingScheduleBaseTable','ShiJingScheduleSlotTable'):
        r=tables[name];sources['static/identity/assassination_resources/'+r['file']]=r['sha256']
    for path in('static/identity/city_npc_sources.json','static/npc/npc_xml_definitions.json'):
        sources[path]=hashlib.sha256((CORE/path).read_bytes()).hexdigest()
    out=dict(policy='offline-shijing-original-noon-static-scenery-v1',map_id=202618,clock_seconds=43200,sources=sources,rows=rows,excluded=excluded,
        limitation='Original six position fields retained; last two not interpreted as layer/pose. Native terrain on current actual layer supplies height. Camp10/nature5 and static noon display are local; no AI/menu/relationship/quest grants.')
    (HERE/'city_scenery_sources.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(dict(npcs=len(rows),excluded=excluded))
if __name__=='__main__':main()
