from pathlib import Path
p=Path('analysis/codex_takeover/native_jingwei_catalog.py');s=p.read_text(encoding='utf8').replace("            elif action=='scheme_delete':\n                schemes.pop(index)","            elif action=='scheme_delete':\n                if len(schemes)<=1:raise ValueError('需保留至少一个经纬方案')\n                if index==out.get('active_scheme',0):raise ValueError('请先切换其他方案再删除当前方案')\n                schemes.pop(index)")
p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/static/ling_jingwei/test_jingwei_catalog.py');s=p.read_text(encoding='utf8').replace("{'action':'scheme_delete','index':0},0)['progress']","{'action':'scheme_delete','index':1},0)['progress']")
s=s.replace("if __name__=='__main__'",''' def test_scheme_delete_keeps_last_and_protects_current_layout(self):
  created=quote({'level':130},{},{'action':'scheme_create','name':'保留'},0)['progress']
  with self.assertRaises(ValueError):quote({'level':130},created,{'action':'scheme_delete','index':0},0)
  created=quote({'level':130},created,{'action':'scheme_create','name':'当前'},0)['progress']
  with self.assertRaises(ValueError):quote({'level':130},created,{'action':'scheme_delete','index':1},0)
  removed=quote({'level':130},created,{'action':'scheme_delete','index':0},0)['progress']
  self.assertEqual(removed['active_scheme'],0);self.assertEqual(removed['schemes'][0]['name'],'当前')
if __name__=='__main__' ''');p.write_text(s,encoding='utf8')
