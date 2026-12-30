"""Original career-specific physical gift rewards."""
import json
import hashlib
import re
from pathlib import Path
from gift_catalog import compile_row

ROOT = Path(__file__).resolve().parent
BRANCH = re.compile(r'(?:if|elseif)\s+GetActorCareer\(\)\s*==\s*(\d+)\s+then\s*(.*?)\s*(?=elseif|end\s*$)', re.S)

def apply_career_rules(catalog):
    for filename in ('career_gift_catalog.json','timed_career_gift_catalog_20261112.json'):
        doc = json.loads((ROOT/'static/gifts'/filename).read_bytes())
        if doc['schema'] != 'tianya-career-gifts' or doc['version'] != 1:
            raise ValueError('invalid career gift catalog')
        if filename=='timed_career_gift_catalog_20261112.json':
            for name,digest in doc['sources'].items():
                if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:
                    raise ValueError('Timed career gift resource changed: '+name)
        for key, row in doc['items'].items():
            row['career_grants'] = {int(career): grants for career, grants in row['career_grants'].items()}
            catalog['items'][key] = row
            catalog['unsupported'].pop(key, None)

    rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    row = rows['1001540']
    if row['careers'] != [6]:
        raise ValueError('Original Yunhua Yujing gift career restriction changed')
    items = json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    rule = compile_row(dict(row, careers=[-1]), items, {int(key): value['binding'] for key, value in policies.items()})
    grants = rule.pop('grants')
    rule.update(mode='native_career', career_grants={6: grants})
    catalog['items']['1001540'] = rule
    catalog['unsupported'].pop('1001540', None)
