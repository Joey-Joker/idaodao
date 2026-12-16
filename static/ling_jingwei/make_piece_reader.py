from pathlib import Path
s=Path('analysis/codex_takeover/static/xinfa/read_items.js').read_text(encoding='utf8')
a=s.index('   bindings.push(');b=s.index('   const row=',a)
s=s[:a]+"   if(p.add(0x284).readS32()!==36)continue;\n"+s[b:]
s=s.replace("cooldown:p.add(0x150).readFloat()","cooldown:p.add(0x150).readFloat(),ext_param_type:p.add(0x284).readS32(),type_param:p.add(0x288).readS32()")
s=s.replace('xinfa_','jingwei_')
Path('analysis/codex_takeover/static/ling_jingwei/read_chess_items.js').write_text(s,encoding='utf8')
