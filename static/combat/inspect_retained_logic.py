import json
from pathlib import Path
HERE=Path(__file__).resolve().parent;BASE=HERE.parents[1]
def main():
    paths=[BASE/'static/feature_resources'/name/'items.jsonl' for name in ('runtime_20261029_141719','runtime_20261029_141517')]
    found=[]
    for path in paths:
        for line in path.open(encoding='utf-8'):
            row=json.loads(line);todo=[row]
            while todo:
                value=todo.pop()
                if isinstance(value,dict):
                    if value.get('id') in (17105001,17106001,17107001):
                        found.append(dict(file=str(path),keys=list(value),row=value))
                    todo.extend(v for v in value.values() if isinstance(v,(dict,list)))
                elif isinstance(value,list):todo.extend(v for v in value if isinstance(v,(dict,list)))
    (HERE/'retained_wudu_logic.json').write_text(json.dumps(found,ensure_ascii=False,indent=2),encoding='utf-8')
    print([(r['file'],r['row']['id'],r['keys']) for r in found])
if __name__=='__main__':main()
