"""Saved original merchant placements, UI wording and native callback refs."""
from pathlib import Path
import sys,json,re,mmap,struct,hashlib,xml.etree.ElementTree as E,bisect,io,contextlib
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
def main():
    world=CORE/'static/world_mobs';inventory=json.loads((world/'source_inventory.json').read_text('utf8'));placements=[]
    for row in inventory['rows']:
        if row['name']!='MonsterPointConfig.xml':continue
        raw=(world/row['file']).read_bytes();root=E.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw))
        for p in root.iter('PointCfg'):
            if p.get('TypeId')in('168001','168002','168003'):placements.append(dict(map_id=row['map_id'],source=row,point=dict(p.attrib)))
    summary=json.loads((CORE/'static/npc/npc_xml_definitions.json').read_text('utf8'))['rows']
    npcs=[r for r in summary if 168000<=int(r['attributes']['dwNpcID'])<168010]
    terms=(b'UI_SHANGGU_HUOYUEBI_SYSTEM_BUY',b'UI_SHANGGU_HUOYUEBI_SYSTEM_SELL',b'UI_SHANGGU_ITEM_CLOTH',b'UI_SHANGGU_ITEM_RICE',b'UI_SHANGGU_ITEM_SALT',
        b'UI_SHANGGU_MAP_HZ',b'UI_SHANGGU_MAP_JN',b'UI_SHANGGU_MAP_KF',b'UI_SHANGGU_TIME_LIMIT_TIPS',b'GetShangGuItemCfg',b'GetShangGuItemId',b'GetShangGuDynamicGongLi')
    contexts=[]
    with (CORE.parent/'server_build/out/tablebin_decomp.bin').open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        for term in terms:
            at=mm.find(term)
            if at<0:continue
            raw=mm[max(0,at-100):at+1300];contexts.append(dict(term=term.decode(),source_offset=at,raw=raw.hex(),preview=raw.decode('utf8','replace')))
    raw=n.EXE_PATH.read_bytes();targets={}
    for term in(b'ShangGuPanel_SystemBuy',b'ShangGuPanel_GetSystemBuyData',b'ShangGuPanel_GetSystemSellData',b'ShangGuPanel_SaveSystemSellData',b'ShangGuPanel_GetSystemBuyModifyData',b'GetShangGuItemCfg',b'GetShangGuItemId'):
        start=0
        while (at:=raw.find(term+b'\0',start))>=0:
            start=at+1
            try:targets[n.IB+n.PE.get_rva_from_offset(at)]=term.decode()
            except Exception:continue
    d=n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3];fs=list(struct.iter_unpack('<III',n.PE.get_data(d.VirtualAddress,d.Size)));starts=[n.IB+r[0]for r in fs]
    captures=io.StringIO();refs=[];seen=set();pattern=re.compile(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    for region in n.MAP['regions']:
        data=n.DUMP[region['off']:region['off']+region['size']]
        for m in pattern.finditer(data):
            at=m.start()
            if at+7>len(data):continue
            va=region['va']+at;target=va+7+struct.unpack_from('<i',data,at+3)[0]
            if target not in targets:continue
            idx=bisect.bisect_right(starts,va)-1;lo=starts[idx];hi=n.IB+fs[idx][1]
            refs.append(dict(term=targets[target],at=hex(va),function=hex(lo)))
            if lo in seen:continue
            seen.add(lo)
            with contextlib.redirect_stdout(captures):n.dis(lo,min(hi-lo,32000))
    doc=dict(placements=placements,npc_definitions=npcs,ui_and_lua_contexts=contexts,native_callback_refs=refs)
    (HERE/'merchant_routes_ui_sources.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    (HERE/'merchant_ui_native.txt').write_text(captures.getvalue(),encoding='utf8')
    print('placements',[(r['map_id'],r['point']['TypeId'],r['point']['InstanceID'],r['point']['PosX'],r['point']['PosY'])for r in placements])
    print('callbacks',refs)
    print('contexts',[(r['term'],r['preview'][100:600])for r in contexts])
if __name__=='__main__':main()
