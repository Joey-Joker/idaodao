from pathlib import Path
p=Path('analysis/codex_takeover/lingshi_equipment.py');s=p.read_text(encoding='utf8').replace('1+refine/10000','1+refine/1000').replace("'scale_numerator':10000+refine,'scale_denominator':10000","'scale_numerator':1000+refine,'scale_denominator':1000");p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/static/ling_jingwei/test_lingshi_equipment.py');s=p.read_text(encoding='utf8').replace('(8102012,10200,10000),(8101012,10100,10000),(8101022,10000,10000)','(8102012,1200,1000),(8101012,1100,1000),(8101022,1000,1000)');p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/static/ling_jingwei/AUDIT.txt');s=p.read_text(encoding='utf8').replace('1+refine/10000','1+refine/1000');s+='''
  2026-10-31关键常量校正：582FD98原字节00007A44为float32 1000.0，
  582E8BC为1.0；之前未读取常量误写10000已经修正。满淬300=+30%。
  本次修正前真实存档仅有refine0低阶灵势，所以没有已付淬灵数值受影响。
''';p.write_text(s,encoding='utf8')
