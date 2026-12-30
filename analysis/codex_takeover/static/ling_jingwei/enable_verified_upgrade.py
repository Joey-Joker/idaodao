from pathlib import Path
p=Path('analysis/codex_takeover/native_jingwei.py');s=p.read_text(encoding='utf8').replace('0x19fb,0x19ff,','0x19fb,0x19fd,0x19ff,').replace('Upgrade19FD remains disabled.','Upgrade19FD uses the audited bagpos/currentPiecesID sender and current-row cost.').replace('# This normalizer is not enabled as a network route before a live click audit.','# Numeric fields are recovered from the original sender and GFX converter.')
p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/static/ling_jingwei/test_jingwei_items.py');s=p.read_text(encoding='utf8')
s=s.replace("if __name__=='__main__'",''' def test_original_upgrade_request_bagpos_current_piece_and_current_cost(self):
  import native_jingwei,struct
  raw=struct.pack('>IIQQIii',36,0x19fd,0,123,0x19fd,0,102)
  command=native_jingwei.decode_request(raw,123)
  self.assertEqual(command,{'mid':0x19fd,'action':'upgrade_current','current_id':102,'bag_index':0})
  plan=native_jingwei.quote({'level':130},{'bag':{'102':1}},command,0)
  self.assertEqual(plan['progress']['bag'],{'103':1})
  self.assertEqual(plan['costs'],{'bound_silver':50000});self.assertEqual(plan['materials'],[{'template_id':45000101,'count':1}])
  with self.assertRaises(ValueError):native_jingwei.decode_request(raw,124)
if __name__=='__main__' ''');p.write_text(s,encoding='utf8')
