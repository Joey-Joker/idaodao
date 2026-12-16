from pathlib import Path
p=Path('analysis/codex_takeover/static/ling_jingwei/test_jingwei_catalog.py');s=p.read_text(encoding='utf8').replace("  empty=quote({'level':130},created,{'action':'unmount'", "  created=quote({'level':130},created,{'action':'scheme_create','name':'临时'},0)['progress']\n  empty=quote({'level':130},created,{'action':'unmount'")
s=s.replace("self.assertEqual(deleted['schemes'],[]);self.assertEqual(deleted['boards'],switched['boards'])", "self.assertEqual(len(deleted['schemes']),1);self.assertEqual(deleted['boards'],switched['boards'])")
p.write_text(s,encoding='utf8')
