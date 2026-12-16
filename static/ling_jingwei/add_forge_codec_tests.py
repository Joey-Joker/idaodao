from pathlib import Path
p=Path('analysis/codex_takeover/static/ling_jingwei/test_lingshi_protocol.py')
s=p.read_text(encoding='utf-8')
s=s.replace("if __name__=='__main__'",''' def test_forge_result_original_decoder(self):
  from lingshi_protocol import forge_response
  for sids in ([],[0x7000000000009991,0x7000000000009992],list(range(1,31))):
   packet=forge_response(sids,4)
   cpu=CPU(packet[12:]);ret,used=cpu.run(0x3b53d20)
   self.assertEqual((ret,used),(0,len(packet)-12))
   self.assertEqual(cpu.read(OUTPUT+4,4),len(sids));self.assertEqual(cpu.read(OUTPUT+0xf8,4),4)
   for i,sid in enumerate(sids):self.assertEqual(cpu.read(OUTPUT+8+8*i,8),sid)
if __name__=='__main__' ''')
p.write_text(s,encoding='utf-8')
