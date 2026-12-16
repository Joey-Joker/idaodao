"""User-approved offline equal-choice rules, separate from original odds.

Only the generated, audited allowlist is merged. This is never a fallback
for arbitrary Lua/unknown reward IDs. The builder retains pool provenance.
"""
import json
from pathlib import Path

PATH=Path(__file__).resolve().parent/'static/gifts/offline_equal_catalog.json'

def apply_offline_rules(catalog):
    doc=json.loads(PATH.read_text(encoding='utf-8'))
    if doc.get('schema')!='tianya-offline-equal-gifts' or doc.get('version')!=1:
        raise ValueError('unsupported offline gift catalog')
    for key,row in doc['rules'].items():
        if str(row['id'])!=key or row.get('mode')!='offline_equal_choice':raise ValueError('invalid offline gift identity')
        choices=row['random_choices']
        if not 2<=len(choices)<=128 or any(len(choice)!=1 for choice in choices):raise ValueError('invalid offline choice count')
        for choice in choices:
            grant=choice[0]
            if type(grant['template_id']) is not int or not 0<grant['template_id']<2**32 or type(grant['count']) is not int or not 0<grant['count']<=65535:
                raise ValueError('invalid offline gift reward')
        catalog['items'][key]=row
        catalog['unsupported'].pop(key,None)
