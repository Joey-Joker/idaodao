"""Bounded retained TableBin name index; never loads/executes the client."""
from pathlib import Path
import mmap,re,json
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];ROOT=CORE.parents[1]


def index():
    path=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
    with path.open('rb')as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ)as data:
        rows=[]
        for match in re.finditer(rb'ObjName="([^"\r\n]{1,180})"',data):
            name=match[1].decode('utf8','replace')
            if any(term in name for term in('SkillLearn','SkillClient','SkillCategory','SkillGroup','SkillList')):
                rows.append(dict(offset=match.start(),name=name))
        return rows


if __name__=='__main__':
    rows=index();(HERE/'table_name_index.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(rows,ensure_ascii=False,indent=2))
