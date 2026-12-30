"""Pure supplied-reader snapshot; no process API, target calls or writes."""
import struct

def read_top_rating(rd,base,cache):
    at=lambda va:base+va-0x400000
    u64=lambda p:struct.unpack('<Q',rd(p,8))[0]
    u32=lambda p:struct.unpack('<I',rd(p,4))[0]
    i32=lambda p:struct.unpack('<i',rd(p,4))[0]
    result={'cache':hex(cache),'revision':u32(cache+8),'records':{}}
    for index in (91,99,160,161):
        t,b,m,x=struct.unpack('<Biii',rd(cache+0x948+index*13,13))
        result['records'][str(index)]={'type':t,'basic':b,'merged':m,'transformable':x}
    result['exact_self_branch_loads']={'gongli_at_116d':i32(cache+0x116d),'zhanli_at_117a':i32(cache+0x117a)}
    show=u64(at(0x67f0730))
    result['show']=None if not show else {'pointer':hex(show),'value':i32(show+8),'self_selector':i32(show+12),'other_selector':i32(show+16)}
    try:
        manager=u64(at(0x67f0dd8))
        if not manager:raise ValueError('UI manager unavailable')
        count=u32(manager+0xa0);buckets=u64(manager+0x98)
        if not 0<count<=65536 or not buckets:raise ValueError('UI map bounds')
        keys={at(0x68a1600):'self_player_panel',at(0x6908120):'information_panel'}
        seen=set();found={}
        for i in range(count+1):
            node=u64(buckets+i*8)
            while node and node not in seen:
                seen.add(node)
                if len(seen)>131072:raise ValueError('UI node bounds')
                name=keys.get(u64(node))
                if name:found[name]=u64(node+8)
                node=u64(node+16)
        result['ui_manager']={'address':hex(manager),'bucket_count':count,'nodes_visited':len(seen)}
        result['ui_panels']={}
        for name,container in found.items():
            if not container:continue
            row={'container':hex(container),'vtable':hex(u64(container))}
            if name=='self_player_panel':row['cached_revision_13c']=u32(container+0x13c)
            else:
                row['mode_158']=u32(container+0x158);child=u64(container+0x118);row['child']=hex(child)
                if child:
                    raw=rd(child+0x128,8)
                    row['child_fields']={'mode_128':raw[0],'self_branch_129':raw[1],'override_flag_12a':raw[2],'override_value_12c':i32(child+0x12c),'cached_revision_134':u32(child+0x134)}
            result['ui_panels'][name]=row
    except Exception as error:result['ui_read_error']=repr(error)
    return result
