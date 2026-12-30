"""在既有导航中提供悬赏交付；基础话本页面与校验保持由原Portal管理。"""
from native_dungeon_portal import Portal as DungeonPortal, _uuid

BOUNTY_JS = r'''
function renderFYBounties(f,body,button){
  if(!f.bounties||!f.bounties.length)return;
  const title=document.createElement('h3');title.textContent='商人悬赏';body.appendChild(title);
  const names={4255:'杂货商人',4256:'装备商人',4267:'奇珍装备商人'};
  for(const t of f.bounties){
    const p=document.createElement('p');
    p.textContent=names[t.shop]+' · 第'+t.progress+'档：'+t.material_name+' '+t.held+'/'+t.count+'；奖励'+t.money+'馥郁令、'+t.rewards.map(r=>r.name+' × '+r.count).join('、')+' ';
    body.appendChild(p);
    const b=button(p,t.claimed?'已交付':'交付材料',{operation:'bounty',task_id:t.task_id,progress:t.progress,day:t.day,shop:t.shop});
    b.disabled=b.disabled||t.claimed||t.held<t.count;
  }
}
function renderFYConsumers(f,body,button){
  if(!f.crafts||!f.shop_offers)return;
  const head=document.createElement('h3');head.textContent='打造与商店';body.appendChild(head);
  const info=document.createElement('p');
  info.textContent='陨照度 '+f.craft_level+'级（累计悬赏 '+f.bounty_total+' 次）；馥郁令 '+(f.wallets['15']||'0')+'；商店余额 '+(f.wallets['31']||'0')+'。每3次悬赏升1级，最高8级。';body.appendChild(info);
  const exchange=document.createElement('p');exchange.textContent='等额兑换：';body.appendChild(exchange);
  const amount=document.createElement('input');amount.type='number';amount.min='1';amount.max='9007199254740991';amount.step='1';amount.value='1000';amount.setAttribute('aria-label','兑换馥郁令数量');exchange.appendChild(amount);
  const exFields={operation:'fy_exchange',amount:1000};const ex=button(exchange,'馥郁令兑换商店余额',exFields);
  const updateExchange=()=>{exFields.amount=Number(amount.value);ex.disabled=busy||!state.active||state.loading||!Number.isSafeInteger(exFields.amount)||exFields.amount<1||BigInt(exFields.amount)>BigInt(f.wallets['15']||'0');};amount.oninput=updateExchange;updateExchange();
  const shopNames={4255:'杂货商人',4256:'装备商人',4267:'奇珍装备商人'};
  function choose(rows,kind){
    const wrap=document.createElement('div');body.appendChild(wrap);
    const select=document.createElement('select');select.setAttribute('aria-label',kind==='fy_craft'?'打造配方':'商店货架');wrap.appendChild(select);
    for(const row of rows){const option=document.createElement('option');option.value=String(row.id);option.textContent=(kind==='fy_craft'?'陨照'+row.level+'级 · ':shopNames[row.shops[0]]+' · ')+row.name+' · '+row.cost+(kind==='fy_craft'?'馥郁令':'商店余额');select.appendChild(option);}
    const count=document.createElement('input');count.type='number';count.min='1';count.max='40';count.step='1';count.value='1';count.setAttribute('aria-label','操作份数');wrap.appendChild(count);
    const detail=document.createElement('p');wrap.appendChild(detail);
    const fields={operation:kind,quantity:1};const action=button(wrap,kind==='fy_craft'?'批量打造':'批量购买',fields);
    function update(){
      const row=rows.find(r=>String(r.id)===select.value);const n=Number(count.value);fields.quantity=n;fields[kind==='fy_craft'?'craft_id':'offer_id']=row.id;
      detail.textContent=kind==='fy_craft'?row.materials.map(m=>m.name+' '+m.held+'/'+m.count*n).join('；'):'每份1件，原货架绑定。';
      const valid=Number.isInteger(n)&&n>=1&&n<=40;
      action.disabled=busy||!state.active||state.loading||!valid||BigInt(row.cost)*BigInt(valid?n:0)>BigInt(f.wallets[kind==='fy_craft'?'15':'31']||'0')||(kind==='fy_craft'&&(f.craft_level<row.level||row.materials.some(m=>m.held<m.count*n)));
    }
    select.onchange=update;count.oninput=update;update();
  }
  choose(f.crafts,'fy_craft');choose(f.shop_offers,'fy_buy');
}
function renderFYTalents(f,body,button){
  if(!f.talents)return;
  const title=document.createElement('h3');title.textContent='天赋批量学习';body.appendChild(title);
  const info=document.createElement('p');info.textContent='有效绝智书 '+f.talent_books+' 本。旧书10520094和当前书10510730等额使用；可同时选择前置与后继节点，一次整笔学习。';body.appendChild(info);
  const hint=document.createElement('p');hint.textContent='属性节点立即生效；招财在下次入场时取最高金额。标有“效果待接通”的节点只保存学习，相关秘技和玩法效果仍在修复。';body.appendChild(hint);
  const wrap=document.createElement('details');const summary=document.createElement('summary');summary.textContent='展开64个原天赋节点';wrap.appendChild(summary);body.appendChild(wrap);
  const selectors=[];const fields={operation:'fy_learn',ids:[]};
  const control=document.createElement('p');wrap.appendChild(control);
  const all=document.createElement('button');all.textContent='选择全部未学';control.appendChild(all);
  const clear=document.createElement('button');clear.textContent='清空选择';control.appendChild(clear);
  for(const row of f.talents){
    const p=document.createElement('label');p.style.display='block';wrap.appendChild(p);
    const check=document.createElement('input');check.type='checkbox';check.disabled=row.learned;p.appendChild(check);
    const text=document.createElement('span');text.textContent=(row.learned?'已学 · ':'')+row.name+' '+row.level+'级 · '+row.cost+'本 · '+row.description.replace(/<[^>]*>/g,'')+(row.effect_status==='pending_gameplay'?'【效果待接通】':'');p.appendChild(text);
    selectors.push({row,check});
  }
  const total=document.createElement('p');wrap.appendChild(total);const action=button(wrap,'整批学习',fields);
  function update(){
    fields.ids=selectors.filter(s=>s.check.checked&&!s.row.learned).map(s=>s.row.id);
    const known=new Set(f.talents.filter(r=>r.learned).map(r=>r.id));for(const id of fields.ids)known.add(id);
    const chosen=f.talents.filter(r=>fields.ids.includes(r.id));const cost=chosen.reduce((n,r)=>n+r.cost,0);
    const missing=chosen.some(r=>r.requirements.some(id=>!known.has(id)));
    total.textContent='已选 '+fields.ids.length+' 个节点，共 '+cost+' 本'+(missing?'；缺少前置节点':'');
    action.disabled=busy||!state.active||state.loading||!fields.ids.length||cost>f.talent_books||missing;
    all.disabled=clear.disabled=busy||!state.active||state.loading;
  }
  for(const s of selectors)s.check.onchange=update;
  all.onclick=()=>{for(const s of selectors)s.check.checked=!s.row.learned;update();};
  clear.onclick=()=>{for(const s of selectors)s.check.checked=false;update();};update();
}
function renderFYImprints(f,body,button){
  if(!f.imprints)return;
  const title=document.createElement('h3');title.textContent='馥郁印记配置';body.appendChild(title);
  const hint=document.createElement('p');hint.textContent='离线配置：每组每部位选一枚，最多24枚；跨场景保留，不扣材料。已恢复的属性立即投射。原抽取、共鸣与未接通战斗效果仍标记待接通。';body.appendChild(hint);
  const wrap=document.createElement('details');const summary=document.createElement('summary');summary.textContent='配置8组印记';wrap.appendChild(summary);body.appendChild(wrap);
  const fields={operation:'fy_imprint_select',ids:[]},selectors=[];
  const groups=[...new Set(f.imprints.map(r=>r.group))];
  for(const group of groups){
    const h=document.createElement('h4');h.textContent=f.imprints.find(r=>r.group===group).group_name;wrap.appendChild(h);
    const parts=[...new Set(f.imprints.filter(r=>r.group===group).map(r=>r.part))];
    for(const part of parts){
      const row=document.createElement('label');row.style.display='block';wrap.appendChild(row);
      const select=document.createElement('select');select.setAttribute('aria-label','印记部位 '+part);row.appendChild(select);
      const empty=document.createElement('option');empty.value='';empty.textContent='不配置';select.appendChild(empty);
      for(const imprint of f.imprints.filter(r=>r.group===group&&r.part===part)){const option=document.createElement('option');option.value=String(imprint.id);option.textContent=imprint.name+' · '+['','蓝','紫','金'][imprint.quality]+' · '+imprint.description+(imprint.effect_status==='pending_gameplay'?'【效果待接通】':'');select.appendChild(option);}
      const saved=f.imprints.find(r=>r.selected&&r.group===group&&r.part===part);select.value=saved?String(saved.id):'';selectors.push(select);select.onchange=update;
    }
  }
  const action=button(wrap,'保存印记配置',fields);
  function update(){fields.ids=selectors.map(s=>Number(s.value)).filter(Boolean).sort((a,b)=>a-b);action.disabled=busy||!state.active||state.loading;}
  update();
}
'''


class Portal(DungeonPortal):
    def _dispatch(self, method, path, headers, body):
        status, result_headers, output = super()._dispatch(method, path, headers, body)
        if method == 'GET' and status == 200 and result_headers.get('Content-Type') == 'text/html; charset=utf-8':
            text = output.decode('utf-8')
            marker = '  function free(c){'
            if text.count(marker) != 1 or text.count('async function fyCommand(fields)') != 1:
                raise ValueError('馥郁悬赏导航插入位置改变')
            text = text.replace(marker, '  renderFYBounties(f,body,button); renderFYConsumers(f,body,button); renderFYTalents(f,body,button); renderFYImprints(f,body,button);'+chr(10)+marker)
            text = text.replace('async function fyCommand(fields)', BOUNTY_JS+chr(10)+'async function fyCommand(fields)')
            output = text.encode('utf-8')
        return status, result_headers, output

    def _validate(self, command, state):
        if command.get('action')=='fybattle' and command.get('operation')=='fy_imprint_select':
            base={'action','command_id','owner_lease','nonce','actor','scene','revision','operation','ids'}
            if set(command)!=base or not _uuid(command['command_id']):
                raise ValueError('馥郁印记配置指令无效')
            for key in ('owner_lease','nonce','actor','scene','revision'):
                if type(command[key]) is not type(state.get(key)) or command[key]!=state.get(key):
                    raise ValueError('角色或场景已变化，请刷新')
            if (not state.get('active') or state.get('loading') or not state.get('in_instance')
                    or self.fybattle is None or state.get('fybattle') is None or state['fybattle']['phase']!='running'):
                raise ValueError('当前不在已加载的馥郁场景')
            from native_fybattle_imprints import validate_command_ids
            validate_command_ids(command['ids'])
            return
        if command.get('action')=='fybattle' and command.get('operation')=='fy_learn':
            base={'action','command_id','owner_lease','nonce','actor','scene','revision','operation','ids'}
            if set(command)!=base or not _uuid(command['command_id']):
                raise ValueError('馥郁天赋指令无效')
            for key in ('owner_lease','nonce','actor','scene','revision'):
                if type(command[key]) is not type(state.get(key)) or command[key]!=state.get(key):
                    raise ValueError('角色或场景已变化，请刷新')
            if (not state.get('active') or state.get('loading') or not state.get('in_instance')
                    or self.fybattle is None or state.get('fybattle') is None or state['fybattle']['phase']!='running'):
                raise ValueError('当前不在已加载的馥郁场景')
            from native_fybattle_talents import ordered
            ordered(command['ids'],[r['id'] for r in state['fybattle']['talents'] if r['learned']])
            return
        if command.get('action')=='fybattle' and command.get('operation') in ('fy_craft','fy_buy','fy_exchange'):
            base={'action','command_id','owner_lease','nonce','actor','scene','revision','operation'}
            fields={'fy_craft':{'craft_id','quantity'},'fy_buy':{'offer_id','quantity'},'fy_exchange':{'amount'}}[command['operation']]
            if set(command)!=base|fields or not _uuid(command['command_id']) or any(type(command[k]) is not int for k in fields):
                raise ValueError('馥郁打造购买指令无效')
            for key in ('owner_lease','nonce','actor','scene','revision'):
                if type(command[key]) is not type(state.get(key)) or command[key]!=state.get(key):
                    raise ValueError('角色或场景已变化，请刷新')
            if (not state.get('active') or state.get('loading') or not state.get('in_instance')
                    or self.fybattle is None or state.get('fybattle') is None or state['fybattle']['phase']!='running'):
                raise ValueError('当前不在已加载的馥郁场景')
            if command['operation']=='fy_exchange':
                if not 1<=command['amount']<2**63:raise ValueError('兑换数量无效')
            else:
                if not 1<=command['quantity']<=40:raise ValueError('请选择1至40份')
                rows,field=('crafts','craft_id') if command['operation']=='fy_craft' else ('shop_offers','offer_id')
                if not any(row['id']==command[field] for row in state['fybattle'][rows]):
                    raise ValueError('该原配方或货架不在当前列表')
            return
        if command.get('action') != 'fybattle' or command.get('operation') != 'bounty':
            return super()._validate(command, state)
        base = {'action','command_id','owner_lease','nonce','actor','scene','revision'}
        if set(command) != base|{'operation','task_id','progress','day','shop'} or not _uuid(command['command_id']):
            raise ValueError('悬赏交付指令无效')
        for key in ('owner_lease','nonce','actor','scene','revision'):
            if type(command[key]) is not type(state.get(key)) or command[key] != state.get(key):
                raise ValueError('角色或场景已变化，请刷新后重试')
        if not state.get('active') or state.get('loading') or not state.get('in_instance'):
            raise ValueError('当前角色不在已加载的馥郁场景')
        if self.fybattle is None or state.get('fybattle') is None:
            raise ValueError('当前没有可用的馥郁悬赏')
        if (any(type(command[k]) is not int for k in ('task_id','progress','shop'))
                or type(command['day']) is not str):
            raise ValueError('悬赏交付字段无效')
        if not any(all(command[k] == entry[k] for k in ('task_id','progress','day','shop'))
                   and not entry['claimed'] for entry in state['fybattle']['bounties']):
            raise ValueError('悬赏已变化或已经交付，请刷新')
