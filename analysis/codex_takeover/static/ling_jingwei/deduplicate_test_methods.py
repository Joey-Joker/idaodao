from pathlib import Path
import ast
root=Path('analysis/codex_takeover/static/ling_jingwei')
for p in root.glob('test_*.py'):
 s=p.read_text(encoding='utf-8-sig').replace('(8102012,10200,10000),(8101012,10100,10000),(8101022,10000,10000)','(8102012,1200,1000),(8101012,1100,1000),(8101022,1000,1000)')
 lines=s.splitlines(keepends=True);tree=ast.parse(s)
 for cls in [n for n in tree.body if isinstance(n,ast.ClassDef)]:
  seen=set()
  for method in reversed([n for n in cls.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]):
   if method.name in seen:
    for i in range(method.lineno-1,method.end_lineno):lines[i]=''
   seen.add(method.name)
 p.write_text(''.join(lines),encoding='utf8')
