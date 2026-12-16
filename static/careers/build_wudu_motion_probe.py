from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
targets=json.loads((HERE/'rush_probe_targets.json').read_text(encoding='utf-8'))
targets=[r for r in targets if r['skill'] in (17100101,17103001,17105001)]
assert len(targets)==3
text=(HERE/'read_career_rush.template.js').read_text(encoding='utf-8')
text=text.replace('__TARGETS__',json.dumps(targets,separators=(',',':')))
text=text.replace('career_rush_behavior','wudu_motion_behavior').replace('career_rush_scan_done','wudu_motion_scan_done')
(HERE/'read_wudu_motion.js').write_text(text,encoding='utf-8')
print([(r['skill'],r['behavior']) for r in targets])
