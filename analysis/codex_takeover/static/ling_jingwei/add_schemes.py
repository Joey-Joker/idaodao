from pathlib import Path
p=Path('analysis/codex_takeover/native_jingwei_catalog.py')
s=p.read_text(encoding='utf-8').replace('from jingwei_protocol import i32','from jingwei_protocol import i32,text')
s=s.replace("    else:raise ValueError('经纬操作尚未核验')",'''    elif action in ('scheme_create','scheme_rename','scheme_delete','scheme_switch'):
        schemes=out.setdefault('schemes',[])
        if action=='scheme_create':
            if len(schemes)>=10:raise ValueError('经纬方案已达上限')
            name=request['name'];text(name)
            if not name.strip():raise ValueError('经纬方案名称不能为空')
            schemes.append({'name':name,'boards':copy.deepcopy(out.get('boards',[]))})
            index=len(schemes)-1;mid=0x8a1c
            ack=i32(0)+i32(index)+text(name)
        else:
            index=_integer(request['index'],0,len(schemes)-1)
            if action=='scheme_rename':
                name=request['name'];text(name)
                if not name.strip():raise ValueError('经纬方案名称不能为空')
                schemes[index]['name']=name;mid=0x8a1e
                ack=i32(0)+i32(index)+text(name)
            elif action=='scheme_delete':
                schemes.pop(index);mid=0x8a20;ack=i32(0)
                active=out.get('active_scheme',0)
                out['active_scheme']=max(0,active-1) if active>=index else active
            else:
                # A saved plan is a layout, not another set of owned pieces.
                # Return all equipped pieces before mounting the target layout.
                old_boards=copy.deepcopy(out.get('boards',[]))
                for b in old_boards:
                    for key in b['slots']:
                        if key:_bag_add(out,key,1)
                wanted=copy.deepcopy(schemes[index].get('boards',[]))
                seen=set()
                for b in wanted:
                    if b['id'] in seen or len(b['slots'])!=25:raise ValueError('经纬方案棋盘无效')
                    seen.add(b['id'])
                    for pos,key in enumerate(b['slots']):
                        if not key:continue
                        slot=_slot(role,b['id'],pos%5,pos//5);piece=_piece(key)
                        expected={'CHESS_SLOT_TYPE_ATTACK':'CHESS_TYPE_ATTACK','CHESS_SLOT_TYPE_DEFEND':'CHESS_TYPE_DEFEND','CHESS_SLOT_TYPE_CENTER':'CHESS_TYPE_XINGYUAN'}[slot['eSlotType']]
                        if piece['eChessType']!=expected:raise ValueError('经纬方案棋子类型不符')
                        _bag_add(out,key,-1)
                out['boards']=wanted;out['active_scheme']=index;mid=0x8a1a;ack=i32(0)+i32(index)
    else:raise ValueError('经纬操作尚未核验')''')
s=s.replace('response=response(mid,i32(0)))','response=response(mid,ack if action.startswith(\'scheme_\') else i32(0)))')
p.write_text(s,encoding='utf-8')
