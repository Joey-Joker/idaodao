from pathlib import Path
p=Path('analysis/codex_takeover/static/ling_jingwei/test_lingshi_protocol.py');s=p.read_text(encoding='utf8').replace("if __name__=='__main__'",''' def test_forge_request_adapter_and_original_decoder(self):
  import native_lingshi
  raw_body=struct.pack('>BBBi',1,1,0,3)
  cpu=CPU(raw_body);ret,used=cpu.run(0x3940e60)
  self.assertEqual((ret,used),(0,7));self.assertEqual(cpu.read(OUTPUT+3,4),3)
  raw=struct.pack('>IIQQI',35,0x206c,0,123,0x206c)+raw_body
  self.assertEqual(native_lingshi.decode_request(raw,123),{'mid':0x206c,'action':'forge','forge_id':111,'count':3})
  raw=raw[:-7]+struct.pack('>BBBi',0,1,0,3)
  with self.assertRaises(ValueError):native_lingshi.decode_request(raw,123)
if __name__=='__main__' ''');p.write_text(s,encoding='utf8')
