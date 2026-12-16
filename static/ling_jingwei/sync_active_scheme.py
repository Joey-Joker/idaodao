from pathlib import Path
p=Path('analysis/codex_takeover/native_jingwei_catalog.py');s=p.read_text(encoding='utf8')
s=s.replace("            index=len(schemes)-1;mid=0x8a1c", "            index=len(schemes)-1;out['active_scheme']=index;mid=0x8a1c")
s=s.replace("    return dict(progress=out,costs=costs",'''    if action in ('mount','unmount'):
        active=out.get('active_scheme',0);schemes=out.get('schemes',[])
        if type(active) is int and 0<=active<len(schemes):schemes[active]['boards']=copy.deepcopy(out.get('boards',[]))
    return dict(progress=out,costs=costs''')
p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/static/ling_jingwei/test_jingwei_catalog.py');s=p.read_text(encoding='utf8')
s=s.replace("if __name__=='__main__'",''' def test_active_scheme_records_current_mount_layout(self):
  created=quote({'level':130},{'bag':{'101':1}},{'action':'scheme_create','name':'当前'},0)['progress']
  mounted=quote({'level':130},created,{'action':'mount','board':1,'col':1,'row':0,'piece':101},0)['progress']
  self.assertEqual(mounted['active_scheme'],0)
  self.assertEqual(mounted['schemes'][0]['boards'],mounted['boards'])
  switched=quote({'level':130},mounted,{'action':'scheme_switch','index':0},0)['progress']
  self.assertEqual(switched['boards'],mounted['boards']);self.assertEqual(switched['bag'],{})
if __name__=='__main__' ''');p.write_text(s,encoding='utf8')
