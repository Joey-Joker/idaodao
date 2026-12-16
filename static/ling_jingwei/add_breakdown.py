from pathlib import Path
p=Path('analysis/codex_takeover/native_jingwei_catalog.py')
s=p.read_text(encoding='utf8').replace("action=request['action'];out=copy.deepcopy(progress);costs={};materials=[];mid=None","action=request['action'];out=copy.deepcopy(progress);costs={};materials=[];grants=[];mid=None")
s=s.replace("    elif action in ('mount','unmount'):",'''    elif action=='breakdown':
        selected=request['pieces']
        if type(selected) is not list or not selected or len(selected)>450:raise ValueError('经纬分解数量无效')
        seen=set();totals={};silver=0
        for selected_piece in selected:
            key=_integer(selected_piece['piece'],1);count=_integer(selected_piece['count'],1,65535)
            if key in seen:raise ValueError('经纬分解棋子重复')
            seen.add(key);piece=_piece(key);_bag_add(out,key,-count)
            tid=int(piece['iBreakDownItemID']);amount=int(piece['iBreakDownItemNum'])*count
            if amount:totals[tid]=totals.get(tid,0)+amount
            silver+=int(piece.get('iBreakDownSuiYinNum','0'))*count
        # These fields are rewards; no cost fields participate in breakdown.
        grants=[{'template_id':tid,'count':amount,'flags':1} for tid,amount in sorted(totals.items())]
        if silver:raise ValueError('此经纬分解包含尚未核验的碎银奖励')
        mid=0x1a04
    elif action in ('mount','unmount'):''')
s=s.replace('materials=materials,grants=[],skills=','materials=materials,grants=grants,skills=')
p.write_text(s,encoding='utf8')
