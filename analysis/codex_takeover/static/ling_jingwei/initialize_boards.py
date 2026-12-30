from pathlib import Path
p=Path('analysis/codex_takeover/native_jingwei_catalog.py');s=p.read_text(encoding='utf8')
needle='def _integer(value,lo=0,hi=2**31-1):'
new='''def ensure_open_boards(role,progress):
    """Original level/lock gated empty board instances; never create pieces."""
    out=copy.deepcopy(progress);boards=out.setdefault('boards',[])
    definitions={int(r['iId']):r for r in tables()['ChessBoardCfgTable']}
    seen=set()
    for board in boards:
        key=board['id']
        if type(key) is not int or key not in definitions or key in seen:raise ValueError('经纬存档包含不存在或重复棋盘')
        seen.add(key)
        if type(board['slots']) is not list or len(board['slots'])>25:raise ValueError('经纬存档棋盘格数无效')
        board['slots']=[*board['slots'],*([0]*(25-len(board['slots'])))]
    for key,row in sorted(definitions.items()):
        if key not in seen and not int(row.get('iLocked','0')) and role['level']>=int(row['iOpenLv']):
            boards.append({'id':key,'slots':[0]*25})
    return out

'''+needle
s=s.replace(needle,new).replace("action=request['action'];out=copy.deepcopy(progress);costs={};materials=[];grants=[];mid=None","action=request['action'];out=ensure_open_boards(role,progress);costs={};materials=[];grants=[];mid=None")
p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/native_jingwei.py');s=p.read_text(encoding='utf8').replace('from native_jingwei_catalog import quote as transition','from native_jingwei_catalog import quote as transition,ensure_open_boards')
s=s.replace("        reply=data(progress) if request['mid']==0x19fb else scheme_data(progress)","        view=ensure_open_boards(role,progress)\n        reply=data(view) if request['mid']==0x19fb else scheme_data(view)")
p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/jingwei_items.py');s=p.read_text(encoding='utf8').replace('tables,_bag_add,base_skills','tables,_bag_add,base_skills,ensure_open_boards').replace('new=copy.deepcopy(progress);_bag_add','new=ensure_open_boards(role,progress);_bag_add');p.write_text(s,encoding='utf8')
