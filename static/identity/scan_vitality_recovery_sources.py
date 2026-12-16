"""Bounded mmap search for original natural-recovery defaults/consumer sources."""
from pathlib import Path
import collections,hashlib,json,mmap,re
HERE=Path(__file__).resolve().parent
SOURCE=Path('D:/天涯明月刀/analysis/server_build/out/tablebin_decomp.bin')
TERMS=('VitalityRestore','RestoreVitality','vitality_restore','vitalityRestore',
       'HuoliRestore','HuoLiRestore','huoli_restore','restore_vitality',
       'iRestore_sec','iRestore_count','iVitalityRestoreInterval','iVitalityRestoreCount',
       'mRestoreVitalityInterval','mRestoreVitalityCount','iVitalityInit','vitality_init',
       '活力恢复','活力回复','活力值恢复','活力值回复','活力恢复间隔','活力恢复速度','活力回复间隔','活力回复速度')
def main():
    report={'source':str(SOURCE),'source_size':SOURCE.stat().st_size,
            'per_term_hit_limit':200,'per_term_retained_windows':6,'terms':[],'xml_owners':{}}
    with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        for term in TERMS:
            token=term.encode();at=0;hits=[];owners=collections.Counter()
            while len(hits)<200:
                found=mm.find(token,at)
                if found<0:break
                at=found+len(token)
                prev=mm.rfind(b'<NewObj ',max(0,found-2**20),found)
                close=mm.rfind(b'</NewObj>',max(0,found-2**20),found)
                owner=None
                if prev>=0 and prev>close:
                    head=mm[prev:prev+600];m=re.search(rb'ObjName="([^"]+)"',head)
                    if m:owner=m[1].decode('utf-8','replace');owners[owner]+=1
                low=max(0,found-200);high=min(len(mm),found+400)
                hits.append({'offset':found,'xml_owner':owner,'window_offset':low,
                             'window_sha256':hashlib.sha256(mm[low:high]).hexdigest(),
                             'window':mm[low:high].decode('utf-8','replace')})
            report['terms'].append({'term':term,'hits_found_bounded':len(hits),
                                    'truncated':len(hits)==200,'xml_owners':dict(owners),
                                    'windows':hits[:6]})
            for owner,count in owners.items():report['xml_owners'][owner]=report['xml_owners'].get(owner,0)+count
    (HERE/'vitality_recovery_source_search.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'bounded_counts':{r['term']:r['hits_found_bounded'] for r in report['terms']},
                      'xml_owners':report['xml_owners']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
