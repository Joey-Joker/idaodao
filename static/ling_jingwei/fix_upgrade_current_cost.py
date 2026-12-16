from pathlib import Path
p=Path('analysis/codex_takeover/native_jingwei_catalog.py');s=p.read_text(encoding='utf8')
a=s.index("        if level>1:");b=s.index("        mid=0x19fe",a)
s=s[:a]+'''        if level<=1:raise ValueError('初始棋子须使用普通棋子物品导入，不能通过升级创建')
        previous=next((r for r in tables()['ChessPieceCfgTable'] if r['iGroupID']==group and int(r['iChessLevel'])==level-1),None)
        if previous is None:raise ValueError('经纬升级前级数据缺失')
        _bag_add(out,int(previous['iID']),-count)
        _bag_add(out,int(target['iID']),count)
        #336F061 queries the CURRENT group/level before336DC50 sends upgrade.
        # Original breakdown refunds equal cumulative current-row costs, too.
        costs={'bound_silver':int(previous.get('iCostSuiYinNum','0'))*count}
        materials=[{'template_id':int(previous['iCostItemID']),'count':int(previous['iCostItemNum'])*count}]
'''+s[b:];p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/native_jingwei.py');s=p.read_text(encoding='utf8').replace('quote as transition,ensure_open_boards','quote as transition,ensure_open_boards,tables')
s=s.replace("    if mid==0x19ff:",'''    if mid==0x19fd:
        bag_index,current_id=values
        if not 0<=bag_index<450:raise ValueError('经纬背包索引无效')
        return {'mid':mid,'action':'upgrade_current','current_id':current_id,'bag_index':bag_index}
    if mid==0x19ff:''')
s=s.replace('    result=transition(role,progress,request,wall_now)', '''    command=request
    if request.get('action')=='upgrade_current':
        current=next((r for r in tables()['ChessPieceCfgTable'] if int(r['iID'])==request['current_id']),None)
        if current is None:raise ValueError('经纬升级来源未知')
        target=next((r for r in tables()['ChessPieceCfgTable'] if r['iGroupID']==current['iGroupID'] and int(r['iChessLevel'])==int(current['iChessLevel'])+1),None)
        if target is None:raise ValueError('此经纬棋子已达最高级')
        command={'mid':request['mid'],'action':'upgrade','target_id':int(target['iID']),'count':1}
    result=transition(role,progress,command,wall_now)''');p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/static/ling_jingwei/test_jingwei_catalog.py');s=p.read_text(encoding='utf8')
s=s.replace("initial={};plan=quote({'level':130},initial,{'action':'upgrade','target_id':101,'count':2},0)\n  self.assertEqual(initial,{})", "initial={'bag':{'101':2}};plan=quote({'level':130},initial,{'action':'upgrade','target_id':102,'count':2},0)\n  self.assertEqual(initial,{'bag':{'101':2}})").replace("plan['progress']['bag'],{'101':2}","plan['progress']['bag'],{'102':2}")
s=s.replace("if __name__=='__main__'",''' def test_upgrade_cost_is_current_level_not_target_and_first_level_import_only(self):
  plan=quote({'level':130},{'bag':{'102':1}},{'action':'upgrade','target_id':103},0)
  self.assertEqual(plan['costs'],{'bound_silver':50000})
  self.assertEqual(plan['materials'],[{'template_id':45000101,'count':1}])
  self.assertEqual(plan['progress']['bag'],{'103':1})
  with self.assertRaises(ValueError):quote({'level':130},{},{'action':'upgrade','target_id':101},0)
if __name__=='__main__' ''');p.write_text(s,encoding='utf8')
