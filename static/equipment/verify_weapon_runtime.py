"""逐条核查原始武器栏模板的属性接入与未恢复边界，不修改存档。"""
from pathlib import Path
import collections,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_equipment_catalog import catalog
from equipment_attributes import sources
from native_items import EquipmentItem

HERE=Path(__file__).resolve().parent


def main():
    rows=json.loads((HERE/'catalog.json').read_bytes())['items']
    original=json.loads((HERE/'66c2dd3a51a647f380f1c5746368e820_weapon_resources.json').read_bytes())['conditions']['items']
    passed=[];failures=[];modelled=0
    for key,row in rows.items():
        if not any(pos in (0,1,2)for pos in row['positions']):continue
        career=next((c for c in row['martial_art_demand']if c>=0),0)
        has_model=any(original[key]['avatar'].values())
        if any(pos in (0,1)for pos in row['positions'])and has_model:modelled+=1
        item=EquipmentItem(int(key),1,row['positions'][0],row['durability'],row['allowed_containers'][0])
        try:sources([item],career,150)
        except ValueError as error:
            failures.append(dict(id=int(key),name=row['name'],positions=row['positions'],ext=row['equip_ext_type'],
                has_model=has_model,reason=str(error)))
        else:passed.append(int(key))
    result=dict(total=len(passed)+len(failures),passed=passed,failures=failures,modelled_main_sub=modelled,
        note='通过仅表示属性与装备效果接入校验；不代表全部特殊玩法、界面或实机外观验证。')
    (HERE/'weapon_runtime_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(dict(total=result['total'],passed=len(passed),failed=len(failures),modelled_main_sub=modelled))
    print(dict(collections.Counter(r['reason'].split(' for item')[0].split('membership')[0].strip()for r in failures)))


if __name__=='__main__':main()
