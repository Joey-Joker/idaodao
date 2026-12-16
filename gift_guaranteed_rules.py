"""One explicitly accepted offline guaranteed-only box; no rare draw claims."""
from pathlib import Path
import argparse,hashlib,json
from gift_catalog import compile_row
from select_gift_catalog import policy

ROOT=Path(__file__).resolve().parent
PATH=ROOT/'static/gifts/guaranteed_gift_catalog.json'
SOURCE_ID=45110104
TARGET_ID=45110005
ORIGINAL_SCRIPT='LuaActorUseRandomBox(10104)'
RECIPE='AddGoods(45110005,4,true)'
MODE='offline_guaranteed_only'
AUTHORIZATION='2026-11-01: user explicitly accepted one45110104 -> four bound45110005 per use, with no additional rare drops, as a temporary offline rule.'
BOUNDARY='Temporary user-approved offline rule reproduces only the displayed guaranteed four self-choice boxes. Original RandomBox10104 rare-drop pool/probabilities are not recovered or executed.'

def compile_rule(row,items,resources):
    if row.get('id')!=SOURCE_ID or row.get('other_effect','').strip()!=ORIGINAL_SCRIPT:
        raise ValueError('guaranteed_source_id_or_script_mismatch')
    source=policy(SOURCE_ID,items,resources,source=True)
    target=policy(TARGET_ID,items,resources)
    # Reuse every fixed-box condition/cost/effect/body restriction. Only this
    # exact accepted recipe substitutes the unrecovered original random call.
    virtual=dict(row,other_effect=RECIPE)
    result=compile_row(virtual,items,{SOURCE_ID:source['binding'],TARGET_ID:target['binding']})
    result.update(mode=MODE,original_script=row['other_effect'],authorization=AUTHORIZATION,
        boundary=BOUNDARY,source_categories=source['characteristics'],source_count_limit_id=source['count_limit_id'])
    return result

def build_catalog(rows,items,resources):
    if resources.get('schema')!='tianya-choice-bag-resources-v1' or resources.get('read_only')is not True or resources.get('stable')is not True:
        raise ValueError('invalid_or_unstable_guaranteed_snapshot')
    rule=compile_rule(rows[str(SOURCE_ID)],items,resources)
    return dict(schema='tianya-offline-guaranteed-only-gifts',version=1,authorization=AUTHORIZATION,
                boundary=BOUNDARY,items={str(SOURCE_ID):rule})

def apply_guaranteed_rules(catalog,path=None):
    path=Path(path or PATH)
    if not path.exists():return # Unread source policy must not enable a guess.
    doc=json.loads(path.read_text(encoding='utf8'))
    if (doc.get('schema')!='tianya-offline-guaranteed-only-gifts' or doc.get('version')!=1 or
        doc.get('authorization')!=AUTHORIZATION or set(doc.get('items',{}))!={str(SOURCE_ID)}):
        raise ValueError('invalid guaranteed-only gift catalog')
    rule=doc['items'][str(SOURCE_ID)]
    if (rule.get('id')!=SOURCE_ID or rule.get('mode')!=MODE or rule.get('original_script','').strip()!=ORIGINAL_SCRIPT or
        rule.get('script')!=RECIPE or rule.get('authorization')!=AUTHORIZATION or rule.get('boundary')!=BOUNDARY or
        rule.get('grants')!=[dict(template_id=TARGET_ID,count=4,bound=True,binding=2)]):
        raise ValueError('guaranteed-only recipe identity mismatch')
    sources=doc.get('sources')
    if type(sources)is not list or len(sources)!=3 or any(type(s.get('sha256'))is not str or len(s['sha256'])!=64 for s in sources):
        raise ValueError('guaranteed-only source provenance missing')
    catalog['items'][str(SOURCE_ID)]=rule
    catalog['unsupported'].pop(str(SOURCE_ID),None)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--resources',required=True,type=Path)
    args=parser.parse_args()
    rowpath=ROOT/'static/gifts/item_gift_rows.json';itempath=ROOT/'static/mall/item_catalog.json'
    read=lambda p:json.loads(p.read_text(encoding='utf8'))
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    resources=read(args.resources)
    if resources.get('source_sha256')!=digest(rowpath):raise ValueError('guaranteed source rows digest mismatch')
    doc=build_catalog(read(rowpath)['items'],read(itempath)['items'],resources)
    doc['sources']=[dict(path=str(p.resolve()),sha256=digest(p)) for p in (args.resources,rowpath,itempath)]
    PATH.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(path=str(PATH),source=SOURCE_ID,target=TARGET_ID,count=4,mode=MODE),ensure_ascii=False))

if __name__=='__main__':main()
