"""Locate original region/area reflection and loader names from saved native code."""
from pathlib import Path
import contextlib,io,json,re,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent));import current_listen_static as n
TERMS=['QSAreaConfigGroupComponent','QSBaseAreaConfiguration','BaseAreaConfig',
       'QSPlaneAreaConfiguration','TriggerAreaConfig','QSTriggerAreaIndexConfiguration',
       'PlaneAreaConfig','NewPlaneAreaConfig','AreaItem.xml','RegularArea.xml','HDRegularArea.xml',
       'RegionBasic','RegionTrigger','mRegionID','uiRegionID','mExistWithOtherRegion','PlaneArea',
       'mIsPlaneArea','mRegionHeight','mRegionHeight2','ActorIsInRegion','AreaManager','SetRegionType',
       'AreaCfg','ResAreaCfg','m_vecArea','AreaID','AreaType','LRange','LWidth','LHeight',
       'PosX','PosY','PosZ','EnableRH','RegionHeight','RegionHeight2','AlignedLayer','OneArea']

def main():
    raw=n.EXE_PATH.read_bytes();targets={}
    for term in TERMS:
        needle=term.encode()+b'\0';start=0
        while(at:=raw.find(needle,start))>=0:
            start=at+len(needle);va=n.IB+n.PE.get_rva_from_offset(at);targets[va]=term
    refs=[];out=io.StringIO()
    for r in n.MAP['regions']:
        data=n.DUMP[r['off']:r['off']+r['size']]
        for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',data):
            at=m.start()
            if at+7>len(data):continue
            va=r['va']+at;target=va+7+struct.unpack_from('<i',data,at+3)[0]
            if target not in targets:continue
            refs.append(dict(va=hex(va),name=targets[target],target=hex(target)))
            with contextlib.redirect_stdout(out):n.dis(va,0x100)
    # Also retain direct pointer-table references to names without code xrefs.
    pointers=[]
    for va,name in targets.items():
        needle=struct.pack('<Q',va);start=0;found=[]
        while(at:=raw.find(needle,start))>=0:
            start=at+8
            try:found.append(hex(n.IB+n.PE.get_rva_from_offset(at)))
            except Exception:pass
        if found:pointers.append(dict(name=name,va=hex(va),pointers=found))
    report=dict(strings=[dict(va=hex(va),name=name)for va,name in targets.items()],refs=refs,pointers=pointers)
    (HERE/'fishing_geometry_discovery.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    (HERE/'fishing_geometry_discovery.txt').write_text(out.getvalue(),encoding='utf-8')
    print(json.dumps(dict(refs=refs,pointers=pointers),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
