from pathlib import Path
p=Path('analysis/codex_takeover/native_jingwei_catalog.py');s=p.read_text(encoding='utf8').replace('import copy,json','import copy,json\nfrom collections import Counter')
s=s.replace('def quote(role,progress,request,wall_now):','''def validate_scheme_ownership(progress):
    owned=Counter({int(k):v for k,v in progress.get('bag',{}).items()})
    owned.update(k for b in progress.get('boards',[]) for k in b['slots'] if k)
    for scheme in progress.get('schemes',[]):
        requested=Counter(k for b in scheme.get('boards',[]) for k in b['slots'] if k)
        if any(n>owned[k] for k,n in requested.items()):raise ValueError('其他方案仍使用该棋子，请先调整方案后再升级或分解')

def quote(role,progress,request,wall_now):''')
s=s.replace("    elif action=='breakdown':",'''    elif action=='upgrade_on_board':
        board_id=_integer(request['board'],1);col=_integer(request['col'],0,4);row=_integer(request['row'],0,4)
        _slot(role,board_id,col,row);board=_board(out,board_id);index=row*5+col
        if not board['slots'][index]:raise ValueError('经纬位置为空')
        current=_piece(board['slots'][index])
        target=next((r for r in tables()['ChessPieceCfgTable'] if r['iGroupID']==current['iGroupID'] and int(r['iChessLevel'])==int(current['iChessLevel'])+1),None)
        if target is None:raise ValueError('此经纬棋子已达最高级')
        board['slots'][index]=int(target['iID'])
        costs={'bound_silver':int(current['iCostSuiYinNum'])}
        materials=[{'template_id':int(current['iCostItemID']),'count':int(current['iCostItemNum'])}]
        mid=0x1a0a
    elif action=='breakdown':''')
s=s.replace("if action in ('mount','unmount'):","if action in ('mount','unmount','upgrade_on_board'):")
s=s.replace("    return dict(progress=out,costs=costs", "    if action in ('upgrade','upgrade_on_board','breakdown'):validate_scheme_ownership(out)\n    return dict(progress=out,costs=costs")
p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/native_jingwei.py');s=p.read_text(encoding='utf8').replace('0x1a01,0x8a17','0x1a01,0x1a09,0x8a17')
s=s.replace('    if mid==0x1a01:', "    if mid in (0x1a01,0x1a09):").replace("'action':'unmount','board':board", "'action':'unmount' if mid==0x1a01 else 'upgrade_on_board','board':board")
s=s.replace('0x1a01:0x1a02,','0x1a01:0x1a02,0x1a09:0x1a0a,')
p.write_text(s,encoding='utf8')
