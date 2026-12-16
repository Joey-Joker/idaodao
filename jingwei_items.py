"""Normal inventory -> native Chess bag import; only audited original use rows.

The owning cultivation transaction consumes the clicked GUID and commits Chess
progress together. Unavailable or complex item rules fail before any changes.
"""
from pathlib import Path
from functools import lru_cache
import copy,json
from native_jingwei_catalog import tables,_bag_add,base_skills,ensure_open_boards
from jingwei_protocol import data
HERE=Path(__file__).resolve().parent/'static/ling_jingwei'

@lru_cache(maxsize=1)
def item_rules():
    path=HERE/'item_use_rules.json'
    if not path.exists():raise ValueError('经纬棋子使用资源尚未核验')
    document=json.loads(path.read_text(encoding='utf8'))
    if document.get('schema')!='audited-original-chess-item-use':raise ValueError('经纬棋子规则格式无效')
    return document['items']

def import_item_quote(role,progress,template_id,count=1,flags=0,*,guid=None):
    if role['level']<130:raise ValueError('经纬需要角色130级')
    if type(flags) is not int or flags not in (0,1):raise ValueError('此棋子的绑定状态不支持导入')
    rule=item_rules().get(str(template_id))
    if rule is None:raise ValueError('该物品不是已核验的经纬棋子')
    if type(count) is not int or not 1<=count<=rule['max_batch']:raise ValueError('棋子批量使用数量超出原配置')
    if role['level']<rule['min_level'] or (rule['max_level'] and role['level']>rule['max_level']):raise ValueError('棋子使用等级不符')
    matches=[r for r in tables()['ChessPieceCfgTable'] if int(r['iItemID'])==template_id]
    if len(matches)!=1 or int(matches[0]['iID'])!=rule['piece_id']:raise ValueError('经纬棋子原物品映射不符')
    consumes=[]
    if guid is not None:
        owned=[i for i in role.get('inventory',[]) if i.get('guid')==guid and i.get('container')==2]
        if len(owned)!=1:raise ValueError('经纬棋子实例不存在')
        source=owned[0]
        if (source['template_id']!=template_id or source.get('count',0)<count or source.get('subtype')!=0 or source.get('flags',0)!=flags):raise ValueError('经纬棋子实例不匹配')
        consumes=[{'guid':guid,'count':count}]
    new=ensure_open_boards(role,progress);_bag_add(new,rule['piece_id'],count)
    return {'progress':new,'costs':{},'materials':[] if consumes else [{'template_id':template_id,'count':count}],
      'consumes':consumes,'grants':[],'skills':base_skills(new),'response':data(new),
      'source':{'template_id':template_id,'piece_id':rule['piece_id']}}
# Canonical root integration name; retain compatibility with gem import naming.
quote_import_item=import_item_quote
