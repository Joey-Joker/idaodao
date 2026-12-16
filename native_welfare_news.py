"""仅在原资讯页复制旧预约行时构造本地说明视图，沿用原查看详情入口。"""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def configuration():
    data=json.loads((HERE/'static/welfare/3151aab5fc4e4de4b188774695fee73e_tabs_growth_resources.json').read_bytes())
    row=next(r for r in data['tables']['latest']if r['id']==1012)
    if row['title']!='BANNER_1012'or row['start']!=[2022,6,11,18,0,0]or row['end']!=[]or row['jump_type']!=2:raise ValueError('资讯原始旧预约行发生改变')
    images=HERE/'static/welfare'
    values={8:'UI_BACKFLOWPANEL_TITLE',0x30:row['image'],
        0x40:(images/'news_small.png').as_posix(),0x58:'QSConfig.BackFlowCfg.ShowOfflineWelfareInfo()',0x68:'',
        0x78:'签到、会员、每月福利<br>点击查看领取规则'}
    return dict(id=1012,title=row['title'],url=row['jump_url'],strings=[dict(offset=k,bytes=list(v.encode('utf8')))for k,v in values.items()])
def build_hook():
    return(HERE/'native_welfare_news.js').read_text('utf8').replace('__WELFARE_NEWS_CONFIG__',json.dumps(configuration(),ensure_ascii=False,separators=(',',':')))
