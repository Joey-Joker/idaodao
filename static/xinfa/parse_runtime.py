"""Extract requested Xinfa resource rows from parent-collected passive events."""
import json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
KINDS={'xinfa_skill_client_rows':'skill_client_rows.json',
       'xinfa_item_rows':'item_rows.json',
       'xinfa_additional_attribute_rows':'additional_attribute_rows.json'}
def parse(path):
    batches={};conditions=[];done=[]
    for line in Path(path).read_text('utf-8').splitlines():
        event=json.loads(line);payload=event.get('payload',{})
        kind=payload.get('kind','')
        if kind in KINDS:batches.setdefault(kind,[]).extend(payload['rows'])
        if kind.startswith('xinfa_tengxin_'):conditions.append(payload)
        if kind.startswith('xinfa_') and kind.endswith('_done'):done.append(payload)
    for kind,values in batches.items():
        if len({r['id'] for r in values})!=len(values):raise ValueError('duplicate resource '+kind)
        (HERE/KINDS[kind]).write_text(json.dumps(values,ensure_ascii=False,indent=2),'utf-8')
    if conditions:(HERE/'tengxin_conditions.json').write_text(json.dumps(conditions,ensure_ascii=False,indent=2),'utf-8')
    report={'source':str(path),'counts':{kind:len(values) for kind,values in batches.items()},'done':done,'conditions':conditions}
    (HERE/'runtime_parse_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
    return report
if __name__=='__main__':print(json.dumps(parse(sys.argv[1]),ensure_ascii=False))
