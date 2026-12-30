"""Read original dye tables from the owned offline client's memory."""
import ctypes as c
from ctypes import wintypes as w
import json,struct
from pathlib import Path
import offline_prototype as owned
from read_panel_attributes import MODULEENTRY32W

HERE=Path(__file__).resolve().parent

def capture(read_tables):
    matches=[]
    for path in owned.RUNS.glob('*.json'):
        if len(path.stem)!=32:continue
        record=owned.load_record(path)
        if record.get('state')!='running'or not record.get('game'):continue
        h=owned.owned_handle(record['game'])
        if h:owned.close(h);matches.append((path,record))
    if len(matches)!=1:raise ValueError('Expected one owned game')
    path,record=matches[0];game=record['game']
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Client build changed')
    handle=owned.open_process(0x1000|0x10,False,game['pid']);owned.checked(handle)
    try:
        if owned.identity(handle)!={k:game[k]for k in('exe','created')}:raise ValueError('Game identity changed')
        snapshot=owned.api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
        first=owned.api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
        following=owned.api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
        snap=snapshot(0x18,game['pid']);owned.checked(snap)
        try:
            item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None
            while ok:
                if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
                ok=following(snap,c.byref(item))
            if base is None:raise ValueError('Owned module missing')
        finally:owned.close(snap)
        read=owned.api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
        used=0
        def rd(address,size):
            nonlocal used
            used+=size
            if not 0x10000<=address<0x800000000000 or not 0<=size<=16000000 or used>24000000:raise ValueError('Dye resource read bound')
            buffer=c.create_string_buffer(size);got=c.c_size_t()
            owned.checked(read(handle,address,buffer,size,c.byref(got)))
            if got.value!=size:raise ValueError('Partial resource read')
            return buffer.raw
        result=read_tables(rd,base)
        if owned.identity(handle)!={k:game[k]for k in('exe','created')}:raise ValueError('Game identity changed')
        return dict(session=path.stem,game=game,module_base=hex(base),exe_sha256=owned.EXPECTED_EXE,read_only=True,bytes_read=used,**result)
    finally:owned.close(handle)

def read_tables(rd,base):
    world=struct.unpack('<Q',rd(base+0x6ee5058-0x400000,8))[0]
    p=struct.unpack('<Q',rd(world+0x14b0,8))[0]
    header=rd(p+0x78,24);b,e,cap=struct.unpack('<QQQ',header)
    if not b<=e<=cap or (e-b)%0x158 or e-b>8000000:raise ValueError('Original dye table bounds')
    raw=rd(b,e-b);rows=[]
    for off in range(0,len(raw),0x158):
        data=raw[off:off+0x158];fid,gender,entity=struct.unpack_from('<iii',data)
        row=dict(fashion_id=fid,gender=gender,entity=entity,mode=struct.unpack_from('<i',data,0x20)[0],
            limits=list(struct.unpack_from('<9f',data,0x24)),need_hue=bool(data[0x70]),
            add_percent=struct.unpack_from('<i',data,0x150)[0],hair=bool(data[0x154]),bling=bool(data[0x155]))
        for field,offset in [('hue_items',0x78),('hue_counts',0x90),('sat_items',0xa8),('sat_counts',0xc0),
                             ('lum_items',0xd8),('lum_counts',0xf0),('spec_items',0x108),('spec_counts',0x120),('configs',0x138)]:
            vb,ve,vc=struct.unpack_from('<QQQ',data,offset)
            if not vb<=ve<=vc or (ve-vb)%4 or ve-vb>256:raise ValueError('Original dye field vector bounds')
            row[field]=list(struct.unpack('<'+'i'*((ve-vb)//4),rd(vb,ve-vb)))if ve>vb else[]
        rows.append(row)
    if rd(p+0x78,24)!=header:raise ValueError('Dye table changed during read')
    extra={}
    def ints(data,offset):
        vb,ve,vc=struct.unpack_from('<QQQ',data,offset)
        if not vb<=ve<=vc or (ve-vb)%4 or ve-vb>256:raise ValueError('Dye nested integer vector bounds')
        return list(struct.unpack('<'+'i'*((ve-vb)//4),rd(vb,ve-vb)))if ve>vb else[]
    for name,offset,stride in [('colors',0x14a8,0xe8),('prefabs',0x1da0,0x50),('schemes',0x1da8,0x38),('areas',0x1db0,0x1c)]:
        tp=struct.unpack('<Q',rd(world+offset,8))[0];head=rd(tp+0x78,24);tb,te,tc=struct.unpack('<QQQ',head)
        if not tb<=te<=tc or (te-tb)%stride or te-tb>8000000:raise ValueError('Dye extra table bounds')
        data=rd(tb,te-tb);result=[]
        for off in range(0,len(data),stride):
            row=data[off:off+stride];rid=struct.unpack_from('<i',row)[0]
            if name=='colors':
                result.append(dict(id=rid,item=struct.unpack_from('<i',row,0x3c)[0],
                    enabled=[bool(row[i])for i in(0x40,0x54,0x68,0x7c,0x90)],counts=list(struct.unpack_from('<6i',row,0xa4)),
                    add_percent=struct.unpack_from('<i',row,0xd8)[0],genders=list(struct.unpack_from('<3i',row,0xdc))))
            elif name=='areas':
                result.append(dict(zip(('id','type','item','count','fashion_id','force','group'),struct.unpack('<7i',row))))
            elif name=='schemes':
                result.append(dict(id=rid,areas=ints(row,8),gender=struct.unpack_from('<i',row,0x20)[0],
                    fashion_id=struct.unpack_from('<i',row,0x24)[0],values=list(struct.unpack_from('<4f',row,0x28))))
            else:
                genders=[]
                for vector_offset in(8,0x20,0x38):
                    vb,ve,vc=struct.unpack_from('<QQQ',row,vector_offset)
                    if not vb<=ve<=vc or (ve-vb)%0x20 or ve-vb>512:raise ValueError('Dye prefab area vector bounds')
                    entries=rd(vb,ve-vb)if ve>vb else b'';areas=[]
                    for at in range(0,len(entries),0x20):
                        cell=entries[at:at+0x20];areas.append(dict(type=struct.unpack_from('<i',cell)[0],values=ints(cell,8)))
                    genders.append(areas)
                result.append(dict(id=rid,fashion_id=struct.unpack_from('<i',row,4)[0],genders=genders))
        if rd(tp+0x78,24)!=head:raise ValueError('Dye resource changed during capture')
        extra[name]=result
    fashions=json.loads((HERE/'static/mall/fashion_resources/fashion_catalog.json').read_bytes())['fashions']
    by_item={r['item_id']:[]for r in fashions.values()}
    for fid,row in fashions.items():by_item[row['item_id']].append(int(fid))
    equipment=struct.unpack('<Q',rd(world+0x298,8))[0];eh=rd(equipment+0x78,24);eb,ee,ec=struct.unpack('<QQQ',eh)
    if not eb<=ee<=ec or (ee-eb)%0x6e8 or (ee-eb)//0x6e8>100000:raise ValueError('Original equipment table bounds')
    avatar=struct.unpack('<Q',rd(world+0x3d8,8))[0];ab=struct.unpack('<Q',rd(avatar+0x78,8))[0]
    buckets,bucket_count=struct.unpack('<QI',rd(avatar+0xe8,12))
    if not 0<bucket_count<=1000000:raise ValueError('Original avatar bucket bounds')
    sentinel=struct.unpack('<Q',rd(buckets+bucket_count*8,8))[0];cache={}
    def avatar_id(key):
        if key in cache:return cache[key]
        node=struct.unpack('<Q',rd(buckets+(key%bucket_count)*8,8))[0]
        for _ in range(256):
            if node in(0,sentinel):cache[key]=None;return None
            data=rd(node,24);found,index=struct.unpack_from('<Qi',data)
            if found==key:
                cache[key]=struct.unpack('<i',rd(ab+index*0x1a0,4))[0];return cache[key]
            node=struct.unpack_from('<Q',data,16)[0]
        raise ValueError('Original avatar lookup chain bound')
    mapping={}
    for at in range(eb,ee,0x6e8):
        tid=struct.unpack('<I',rd(at,4))[0]
        if tid not in by_item:continue
        refs=struct.unpack('<4Q',rd(at+0x480,32))
        resolved=[avatar_id(refs[i])for i in(2,0,3)]
        for fid in by_item[tid]:mapping[str(fid)]=resolved
    if rd(equipment+0x78,24)!=eh:raise ValueError('Equipment resource changed')
    return dict(table=hex(p),stride=0x158,rows=rows,extra=extra,equipment_mapping=mapping)

if __name__=='__main__':
    result=capture(read_tables)
    out=HERE/'static/mall/dye_resources/original_dye_catalog.json'
    out.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    print(json.dumps(dict(path=str(out),session=result['session'],rows=len(result['rows']),bytes_read=result['bytes_read'])))
