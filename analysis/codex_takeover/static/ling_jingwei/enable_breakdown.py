from pathlib import Path
p=Path('analysis/codex_takeover/native_jingwei_catalog.py');s=p.read_text(encoding='utf8').replace("elif action in ('mount','unmount','upgrade_on_board'):","elif action in ('mount','unmount'):")
s=s.replace("if type(selected) is not list or not selected or len(selected)>450:","if type(selected) is not list or not selected or len(selected)>30:")
s=s.replace("        if silver:raise ValueError('此经纬分解包含尚未核验的碎银奖励')", "        wallet_grants={'bound_silver':silver} if silver else {}")
s=s.replace("grants=[];mid=None","grants=[];wallet_grants={};mid=None")
s=s.replace("grants=grants,skills=base_skills(out)","grants=grants,wallet_grants=wallet_grants,skills=base_skills(out)")
p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/jingwei_protocol.py');s=p.read_text(encoding='utf8').replace("    if mid in (0x8a1b,0x8a1d):",'''    if mid==0x1a03:
        if len(body)<4:raise ValueError('short chess breakdown list')
        count=struct.unpack_from('>i',body)[0]
        if not 0<=count<=30 or len(body)!=4+12*count:raise ValueError('chess breakdown list capacity or length')
        return {'mid':mid,'entries':[list(struct.unpack_from('>iii',body,4+12*i)) for i in range(count)]}
    if mid in (0x8a1b,0x8a1d):''');p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/native_jingwei.py');s=p.read_text(encoding='utf8').replace('0x1a01,0x1a09','0x1a01,0x1a03,0x1a09')
s=s.replace('    if mid==0x19fd:', '''    if mid==0x1a03:
        pieces=[]
        for bag_index,piece,count in row['entries']:
            if not 0<=bag_index<450:raise ValueError('经纬背包索引无效')
            pieces.append({'piece':piece,'count':count,'bag_index':bag_index})
        return {'mid':mid,'action':'breakdown','pieces':pieces}
    if mid==0x19fd:''')
s=s.replace('0x1a01:0x1a02,','0x1a01:0x1a02,0x1a03:0x1a04,')
p.write_text(s,encoding='utf8')
