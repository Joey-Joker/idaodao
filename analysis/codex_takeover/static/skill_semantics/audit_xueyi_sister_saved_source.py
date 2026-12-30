"""Reproducible saved-binary/source audit;no live target or production edit."""
from pathlib import Path
import contextlib,hashlib,json,mmap,re,sys,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'static')]
import current_listen_static as code
import native_xueyi_sister_source as source
OUT=Path(__file__).resolve().parent
RAW=ROOT.parent/'server_build/out/tablebin_decomp.bin'
CAT=RAW.with_name('npc_table_full.json')


def sha(path):
    h=hashlib.sha256()
    with path.open('rb')as f:
        while block:=f.read(8*1024*1024):h.update(block)
    return h.hexdigest()


def extract_object(mm,at):
    start=mm.rfind(b'<NewObj',max(0,at-100000),at);data=mm[start:start+1024*1024];depth=0
    if start<0:raise ValueError('Bounded saved XML object unavailable')
    for m in re.finditer(rb'<NewObj\b|</NewObj>',data):
        depth+=1 if m.group().startswith(b'<NewObj')else-1
        if depth==0:return start,data[:m.end()]
    raise ValueError('Bounded saved XML closing tag unavailable')


def main():
    catalog=json.loads(CAT.read_bytes());rows=[];like=[]
    for ti,table in enumerate(catalog):
        for ri,row in enumerate(table['rows']):
            a=row.get('attr',{})
            if row.get('tag')!='mNpcProperty'or 'dwNpcID'not in a:continue
            rows.append(a)
            if a.get('dwTag4Name')=='CTGN_4_PlayerLike':like.append(dict(table=ti,row=ri,**{k:a.get(k)for k in('dwNpcID','dwNpcIDName','szName','iAvatarID')}))
    with RAW.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        hits=[];pos=0
        while(pos:=mm.find(b'm_bXYSisterNpc',pos))>=0:hits.append(pos);pos+=1
        if hits!=[1875909296]:raise ValueError('Saved original sister source coverage changed')
        start,raw=extract_object(mm,hits[0]);tree=ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
        candidates=[n for n in tree.iter('mNpcProperty')if n.get('dwNpcID')]
        if start!=1875907061 or hashlib.sha256(raw).hexdigest()!=source.TABLE_SHA256:raise ValueError('Original source table identity changed')
        cfg_start,cfg_raw=extract_object(mm,mm.find(b'<SisterCfgTable>'))
        if cfg_start!=2290665236 or hashlib.sha256(cfg_raw).hexdigest()!=source.CONFIG_SHA256:raise ValueError('Original source config identity changed')
        binary=[]
        for at in(1870940281,2423131294):
            a=at-7;b=at+1536;block=mm[a:b]
            if block[:7]!=bytes.fromhex('6f002992a900c9')or not block[7:].startswith(b'NPC_XY_MM'):
                raise ValueError('Original serialized sister row prefix changed')
            name='xueyi_sister_serialized_'+str(at)+'.bin';(OUT/name).write_bytes(block)
            binary.append(dict(offset=a,bytes=len(block),file=name,sha256=hashlib.sha256(block).hexdigest(),
                verified='Original serialized row prefix contains record marker6f00 + LEu32 template11113001 + length-prefixed NPC_XY_MM;remaining binary fields not parsed'))
    with(OUT/'xueyi_sister_verified_chain.txt').open('w',encoding='utf8')as f,contextlib.redirect_stdout(f):
        for a,n in[(0x493be32,0x70),(0x1cefa97,0x80),(0x1cf0367,0x95),(0x66ae99,0x18),
                    (0x36cb210,0xd3),(0x36cb470,0xa4),(0x3aee76e,0x22),(0x3aef089,0x22)]:code.dis(a,n)
        for ins in code.MD.disasm(code.rd(0x1d0b070,0x1d23),0x1d0b070):
            if 0x1d0bbcc<=ins.address<=0x1d0bbe0 or 0x1d0bd07<=ins.address<=0x1d0bd1c:
                print(hex(ins.address),ins.bytes.hex(),ins.mnemonic,ins.op_str)
    audit=dict(schema='xueyi-sister-new-raw-source-and-original-constructor-v1',read_only_analysis=True,
        native_execution=False,real_store_changed=False,shared_production_changed=False,
        sources=[dict(path=str(p),bytes=p.stat().st_size,sha256=sha(p))for p in(RAW,CAT,code.DUMP_PATH,code.MAP_PATH,code.EXE_PATH)],
        catalog=dict(tables=len(catalog),npc_properties=len(rows),playerlike=like,
            sister_template_present=any(r['dwNpcID']==str(source.TEMPLATE)for r in rows),
            lesson='23-table JSON is demonstrably incomplete;absence there cannot establish absence from shipped resource'),
        original_raw=dict(table_start=start,bytes=len(raw),sha256=source.TABLE_SHA256,
            xml_declared_count=6,actual_xml_npc_rows=len(candidates),row_offset=source.RAW_ROW_OFFSET,
            caution='XML ArrayCount6 has one actual named row;do not invent five missing templates',attributes=source.original_template(),config=source.original_config(),binary_slices=binary),
        original_chain=dict(source.SOURCES,owner_native_offset=source.NATIVE_OWNER_OFFSET,owner_wire_fixture_cursor=213,
            route='58D decode ->1D0B070 copies native+53D6 to real component4+1238 ->1CEF3D0 reads component ->1CEFA50 template lookup ->property+1DD flag ->QSXYSisterNPC constructor36CB210 ->36CB440 original component initialization',
            flag_correction='1DD is NPC property returned by4936DD0,not a manually-set actor byte',
            rid='58D native+132 is separately supplied NPC RID;owner+53D6 is separate player RID;this audit allocates neither',
            constructor_verified=True,template_verified=True,owner_field_verified=True),
        candidate=dict(helper='native_xueyi_sister_source.py',test='test_xueyi_sister_source.py',test_methods=6,
            codec_variants=8,native_render_verified=False,appearance_extensions_verified=False,
            constraints=['pure bytes only;no entity allocated','exact dedicated template11113001','original58D uniontag0;not DA3/type9 puppet spoof',
                         'no missing inheritance-ratio units guessed','owning lifecycle/Store/terrain/render integration remains parent responsibility']))
    (OUT/'xueyi_sister_new_source_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(template=source.TEMPLATE,constructor=hex(source.SOURCES['constructor']),owner_native=hex(source.NATIVE_OWNER_OFFSET),report='xueyi_sister_new_source_audit.json'),ensure_ascii=False))

if __name__=='__main__':main()
