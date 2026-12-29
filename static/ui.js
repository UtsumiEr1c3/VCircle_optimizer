const $=id=>document.getElementById(id)
const names=['破招','格挡','会心','闪避'], keys=['box','budget','count','mode','seconds','styleWeight']
const scoreLabels={top3:'最高三项',min:'最低项',attack:'攻击',pressure:'抗压',traits:'特性'}
const tools={O:'开放',T:'特殊',L:'锁定',S:'锁定特殊',X:'禁用'}
const desc={sum:'每种策略取上阵者最高值，再相加。',star:'比较全盘有效星数，含机体星数。',min:'优先提高四项中的最低值。同分时看总星。',top3:'四项最高拼点取前三项相加。'}
const key='xuhuan.v1', coord=p=>'ABCDEF'[p%6]+(Math.floor(p/6)+1)
const fresh=()=>({logic:0,will:0,sense:0,base:[0,0,0,0],attack:40,pressure:400,highest:''})
let data,d,r,brush='O',editing=true,example=true,version=0,cache={}
function restoreBudget(stored,defaultSeconds){
  // 旧版会自动保存默认的 4 秒。只迁移一次，之后用户可自行改回 4 秒。
  const seconds=stored.d.seconds
  return seconds==null||(!stored.defaultSeconds&&seconds===4)?defaultSeconds:seconds
}
function restoreGrid(box,grid){
  // 仅替换和旧版初始盘面完全相同的存档，保留已有的开格和手动调整。
  const old={
    '聚光灯++':'LLSLLL'+'LLSSLL'+'LSOOSS'+'SSOOSL'+'LLSSLL'+'LLLSLL',
    合锋破阵:'LLSSLL'+'LLLSLL'+'SSOOSL'+'LSOOSS'+'LLSLLL'+'LLSSLL'
  }
  return old[box]===grid?data.boxes[box].pve:grid
}
function save(){
  if(shopDemo){$('saved').textContent='商店演示 · 不保存到对局';return}
  try{localStorage.setItem(key,JSON.stringify({d,shop,example,defaultSeconds:data.sample.seconds}));$('saved').textContent=example?'演示数据 · 已自动保存':'本机已自动保存'}
  catch{$('saved').textContent='浏览器未允许保存'}
}
function status(msg,bad=false){
  $('status').textContent=msg;$('status').className=bad?'error':''
}
function runtimeProgress({label,done,total,cached}){
  if(!total){status(label);return}
  if(done===total){
    status(label+(cached?'已从本地缓存读取':'下载完成')+'，正在初始化…')
    return
  }
  const mb=n=>(n/1000000).toFixed(1)
  status('正在加载 '+label+' · '+mb(done)+' / '+mb(total)+' MB · '+Math.floor(done*100/total)+'%')
  const bar=document.createElement('progress')
  bar.setAttribute('aria-label',label)
  bar.max=total
  bar.value=done
  $('status').append(bar)
}
function boxInfo(count,total){
  const box=data.boxes[d.box]
  if(d.box==='村好剑'){
    const stars=total==null?'满 50★':total>=50?'已达 50★':'还差 '+(50-total)+'★'
    const team=count===1?'需至少 2 台，当前未满足':'至少 2 台'
    return box.note+'游刃有余（'+stars+'）在 1 号位对抗属性克制对手时，于对抗结束后使该属性 +25%。百炼成钢（'+team+'）在 2 号位首次登场后使全队驻场增伤 +15%。两项战斗效果不计分。'
  }
  if(!box.growth)return box.note
  const g=box.growth,attr=g.attr==='logic'?'芯盒逻辑':'上阵总感知'
  const minimum=d.box==='合锋破阵'
  const eligible=minimum?count>=box.units:count===box.units
  const state=count?eligible?'人数符合':'人数不符，未加星':'按实际上阵数结算'
  const stars=g.name+'按'+attr+'每满 '+g.step+' 点给'+g.kinds.join('、')+'卡各 +1★，每张最多 +5★。'
  const placement=(minimum?'至少':'恰好')+'上阵 '+box.units+' 台时，'+box.note+'各 +'+box.stars+'★（'+state+'）。'
  if(d.box==='区域骑士')return stars+placement+'区域联动使占用特殊格的机体驻场增伤 +20%，每台只算一次。'
  if(d.box==='三角进攻')return stars+placement+'三位一体在上阵 3 台时使援助增伤 +20%。'
  const threshold=total==null?'满 100★':total>=100?'已达 100★':'还差 '+(100-total)+'★'
  return stars+placement+'锋芒毕露（'+threshold+'）按全部星数每星额外增加 3 抗压、0.1% 驻场增伤。'
}
function changed(clear=true){
  version++;r=null;editing=true
  resetShopResults()
  if(clear)cache={}
  $('report').innerHTML='';$('detail').textContent=''
  $('explain').textContent=desc[d.mode]
  $('scoreLimits').hidden=d.mode!=='mix'
  $('styleSetting').hidden=d.mode!=='mix'
  const active=Object.entries(scoreLabels).filter(([k])=>d.minScores[k]>0)
  $('limitSummary').textContent=active.length?active.map(([k,label])=>label+' ≥ '+d.minScores[k]).join(' · '):'（可选）'
  $('boxRule').textContent=boxInfo(d.count)
  $('presets').hidden=!data.boxes[d.box].pve
  $('pvp').hidden=!data.boxes[d.box].pvp
  $('logic').textContent=d.people.length===1||d.count===d.people.length?d.people.reduce((n,a)=>n+a.logic,0):'求解后显示'
  status(example?'演示对局。请核对持卡、机体属性和盘面。':'修改后点击计算。粉框可解锁，带 ✦ 的格子可激活特性。')
  draw();save()
}
function updateCount(){
  const fixed=data.boxes[d.box].fixedCount
  if(fixed)d.count=fixed
  const select=$('count')
  select.disabled=!!fixed
  select.innerHTML=fixed?'<option value="'+fixed+'">'+fixed+' 台</option>':
    '<option value="0">自动选择</option>'+d.people.map((_,i)=>'<option value="'+(i+1)+'">'+(i+1)+' 台</option>').join('')
  select.value=d.count
}
function unitOf(a){
  return data.units.find(u=>u.vTypeId===a.vTypeId)
}
function openingText(style,will){
  const tier=style?.opening?.findLast(t=>will>=t.will)
  return tier?names.filter(t=>tier[t]).map(t=>t+' +'+tier[t]).join('、'):''
}
function unitOptions(el,a){
  el.append($('unitOptions').content.cloneNode(true))
  const character=el.querySelector('.character'),style=el.querySelector('.style')
  const unit=unitOf(a),selected=unit?.styles.find(s=>s.styleId===a.styleId)
  for(const u of data.units)character.add(new Option(u.name,u.vTypeId))
  character.value=a.vTypeId??''
  character.onchange=()=>{
    delete a.styleId
    delete a.initialLevel
    if(character.value)a.vTypeId=Number(character.value)
    else delete a.vTypeId
    form()
  }
  style.disabled=!unit
  el.querySelector('.initial').hidden=!unit
  if(!unit)return
  el.querySelector('b').textContent+=' · '+unit.mech
  for(const s of unit.styles)style.add(new Option(s.name,s.styleId))
  style.value=a.styleId??''
  style.onchange=()=>{
    if(style.value)a.styleId=Number(style.value)
    else delete a.styleId
    form()
  }
  const level=el.querySelector('.initial select')
  unit.initial.forEach((_,i)=>level.add(new Option((i+1)+' 级',i+1)))
  level.value=a.initialLevel||1
  level.onchange=()=>{
    const [will,logic,sense]=unit.initial[level.value-1]
    el.querySelector('.initial p').textContent='意志 '+will+' · 逻辑 '+logic+' · 感知 '+sense+
      '\n攻击 '+unit.attack+' · 抗压 '+unit.pressure+'\n破 / 格 / 会 / 闪　'+unit.base.join(' / ')
  }
  level.onchange()
  el.querySelector('.initial button').onclick=()=>{
    a.initialLevel=Number(level.value)
    const [will,logic,sense]=unit.initial[a.initialLevel-1]
    Object.assign(a,{will,logic,sense,attack:unit.attack,pressure:unit.pressure,base:[...unit.base]})
    form()
    status('已套用'+unit.name+' '+a.initialLevel+' 级初始属性，可按本回合面板调整。')
  }
  if(!selected)return
  const info=el.querySelector('.duty'),duty=data.duties[selected.duty]
  info.hidden=false
  info.querySelector('strong').textContent=selected.duty
  const hint=['无','任意'].includes(selected.recommend)?'属性不限':'推荐 '+selected.recommend
  info.querySelector('span').textContent=hint+' · '+selected.positions.join('/')+' 号位'
  info.querySelector('.passive').textContent=selected.passive
  const tiers=info.querySelector('.tiers')
  for(const [i,t] of duty.tiers.entries()){
    const line=document.createElement('div')
    line.textContent='意志 ≥ '+t.will+' · 每 '+duty.step+'★ '+(duty.others?'队友':'自身')+scoreLabels[t.field]+(i?' 再':' ')+'+'+t.amount
    tiers.append(line)
  }
  function refresh(){
    duty.tiers.forEach((t,i)=>tiers.children[i].classList.toggle('unlocked',a.will>=t.will))
    const opening=openingText(selected,a.will)
    info.querySelector('.openingHint').textContent=opening?(d.opening?'已计开局 ':'开局未计 ')+opening:''
  }
  refresh()
  return refresh
}
function form(){
  d.styleWeight??=25
  $('opening').checked=!!d.opening
  d.people.forEach(a=>{a.attack??=40;a.pressure??=400;a.highest??=''})
  updateCount()
  for(const id of keys)$(id).value=d[id]
  d.minScores??={}
  for(const input of $('limitFields').querySelectorAll('input'))input.value=d.minScores[input.name]??''
  d.scoringVersion=2
  $('people').replaceChildren()
  d.people.forEach((a,i)=>{
    const el=document.createElement('div');el.className='person'
    el.innerHTML='<b>机体 0'+(i+1)+'</b>'+(d.people.length>1?'<button>移除</button>':'')
    if(a.name)el.querySelector('b').textContent+=' · '+a.name
    const del=el.querySelector('button')
    if(del)del.onclick=()=>{d.people.splice(i,1);d.count=Math.min(d.count,d.people.length);form()}
    const refreshDuty=unitOptions(el,a)
    const noDodge=unitOf(a)?.noDodge
    if(noDodge){
      const notice=document.createElement('p')
      notice.className='noDodge'
      notice.textContent='闪避按 0 计算。闪避卡仍提供星数、面板加成和特性。'
      el.append(notice)
    }
    function row(obj,fields,labels){
      const div=document.createElement('div');div.className='line'
      fields.forEach((k,j)=>{
        const lab=document.createElement('label');lab.textContent=labels[j]
        const inp=document.createElement('input');inp.type='number';inp.min=0;inp.max=9999;inp.value=obj[k]
        if(noDodge&&obj===a.base&&k===3){
          inp.disabled=true;inp.value=0;inp.title='原始闪避 '+obj[k]+'，切换角色后恢复'
        }
        inp.oninput=()=>{obj[k]=Number(inp.value);if(k==='will')refreshDuty?.();changed()}
        lab.append(inp);div.append(lab)
      })
      el.append(div)
    }
    row(a,['logic','will','sense'],['逻辑','意志','感知'])
    row(a.base,[0,1,2,3],names)
    row(a,['attack','pressure'],['攻击','抗压'])
    const lab=document.createElement('label')
    lab.textContent='技能要求'
    const select=document.createElement('select')
    select.className='highest';select.add(new Option('无限制',''))
    for(const t of names){
      const option=new Option(t+'严格最高',t)
      if(noDodge&&t==='闪避'){
        option.disabled=true
        option.textContent='闪避严格最高（无法满足）'
      }
      select.add(option)
    }
    select.value=a.highest
    select.onchange=()=>{a.highest=select.value;changed()}
    lab.append(select);el.append(lab)
    $('people').append(el)
  })
  $('addUnit').disabled=d.people.length>=3
  shopForm();stock();changed()
}
function levelCodes(name){
  return Array.from({length:9},(_,i)=>i?name+'@'+(i+1):name)
}
function stock(){
  $('stock').replaceChildren()
  $('qty').textContent=Object.values(d.stock).reduce((a,b)=>a+b[0],0)+' 张'
  showCard()
  for(const [code,[n,cap]] of Object.entries(d.stock)){
    const c=data.variants[code],k=c.name,el=document.createElement('div');el.className='item'
    el.innerHTML='<div class="row"><b class="t'+names.indexOf(c.kind)+'">'+c.kind[0]+'</b><strong>'+k+'</strong><button>−</button><span>'+n+'</span><button>＋</button></div>'+
      '<div class="row"><select class="level" aria-label="调整一张'+k+'的等级"></select><label>上限 <input type="number" min="1" max="99" value="'+cap+'"></label>'+
      (c.trait?'<label><input type="checkbox"> 必激活</label>':'')+'</div>'
    el.querySelector('strong').onclick=()=>{$('choose').value=k;showCard(code);$('cardInfo').parentElement.open=true}
    const level=el.querySelector('select')
    for(const next of levelCodes(k)){
      const v=data.variants[next]
      level.add(new Option('Lv.'+v.level,next))
    }
    level.value=code
    function removeOne(){
      if(!--d.stock[code][0])delete d.stock[code]
      if(!Object.keys(d.stock).some(key=>data.variants[key].name===k))d.required=d.required.filter(x=>x!==k)
      stock();changed()
    }
    level.onchange=()=>{
      const to=level.value
      if(d.stock[to]?.[0]>=32){level.value=code;return}
      d.stock[to]??=[0,cap];d.stock[to][0]++
      removeOne()
    }
    const [minus,plus]=el.querySelectorAll('button')
    minus.onclick=removeOne
    plus.disabled=n>=32
    plus.onclick=()=>{d.stock[code][0]++;stock();changed()}
    const [num,req]=el.querySelectorAll('input')
    num.dataset.card=k
    num.oninput=()=>{
      for(const key of levelCodes(k))if(d.stock[key])d.stock[key][1]=Number(num.value)
      for(const other of $('stock').querySelectorAll('input[data-card]')){
        if(other.dataset.card===k&&other!==num)other.value=num.value
      }
      if($('choose').value===k)$('cap').value=num.value
      changed()
    }
    if(req){
      req.checked=d.required.includes(k)
      req.onchange=()=>{d.required=req.checked?[...d.required,k]:d.required.filter(x=>x!==k);stock();changed()}
    }
    $('stock').append(el)
  }
}
function buffText(name,value){
  return name+' +'+value+(name==='协同'||name==='积极'?' 点':'%')
}
function showCard(code){
  const k=$('choose').value,c=data.variants[code]||data.cards[k]
  $('previewLevel').value=c.level
  $('cardInfo').textContent='Lv.'+c.level+' · '+Object.entries(c.bonuses).map(([k,v])=>buffText(k,v/10)).join('，')+'。'+c.rule
  $('logicLabel').hidden=!c.trait
  const logic=Math.max(0,Math.trunc(Number($('previewLogic').value)))
  $('traitInfo').textContent=c.trait?traitText(data.cards[k],logic):''
  const existing=levelCodes(k).find(key=>d.stock[key])
  $('cap').disabled=!!existing
  $('cap').value=existing?d.stock[existing][1]:c.cap
}
// 原表每 50 点采样一次，省略末尾重复值。按 32 位小数还原定点数，避免在取整边界多算一点。
function traitValue(values,logic){
  if(!Array.isArray(values))return values
  const scale=2**32
  const fixed=x=>Math.floor(x*scale)/scale
  const x=Math.min(fixed(Math.max(0,logic)/50),values.length-1)
  const i=Math.floor(x),lo=fixed(values[i]),hi=fixed(values[Math.ceil(x)])
  return lo+fixed((hi-lo)*(x-i))
}
function traitText(c,logic){
  const t=c.trait
  const render=text=>text.replace(/\{(\w+)\|(\w+)\}/g,(_,key,fmt)=>{
    const v=traitValue(t.params[key],logic)
    if(fmt==='int')return Math.trunc(v)
    if(fmt==='points')return Math.round(v*100)
    if(fmt==='fixed2')return v.toFixed(2)
    return Math.round(v*(fmt==='pct'?10:1000))/10+'%'
  })
  const note=Object.values(t.params).some(v=>Array.isArray(v)&&v.length>1)?'芯盒逻辑 '+logic:'固定效果'
  return render(t.effect)+'（'+note+'） · 常态 '+render(t.normal)+' · '+c.kind+'胜出 '+render(t.win)
}
function detail(p){
  const a=r.cards[p], c=data.variants[a.code]
  const sources=Object.entries(a.sources).map(([k,v])=>k+' +'+v).join(' · ')
  const buffs=Object.entries(c.bonuses).map(([k,v])=>buffText(k,v/10)).join('，')
  const effects=a.near.map(i=>{
    const blocked=c.kind==='闪避'&&unitOf(d.people[i])?.noDodge
    const matched=r.parts&&r.people.find(u=>u.index===i).matched.includes(p)
    return '机体 '+(i+1)+' · '+(blocked?'闪避失效':c.kind+' +'+r.total)+'，'+buffs+
      (matched?'（符合配卡偏好）':'')
  })
  $('detail').textContent=coord(p)+' '+a.name+' Lv.'+c.level+'  '+a.star+'★'+(a.lost?'（溢出 '+a.lost+'）':'')+'\n'+sources+'\n'+
    (effects.join('\n')||'未相邻机体，不提供相邻属性加成')+
    '\n'+c.rule+(c.trait?'\n'+(a.active?'已激活':'未激活')+' · '+traitText(data.cards[c.name],r.logic):'')
}
function draw(){
  const show=r&&!editing
  $('title').textContent=show?'推荐摆放  ·  '+r.total+' ★':'编辑芯盒'
  $('toggle').hidden=!r;$('toggle').textContent=show?'编辑格子':'查看推荐'
  $('accept').disabled=!show||!r.unlock.length||!!r.buy?.length
  $('tools').hidden=!!show
  $('board').replaceChildren()
  const active=new Set([...d.grid].flatMap((c,p)=>'OT'.includes(c)?[p]:[]))
  const mechs={}
  if(show){
    r.unlock.forEach(p=>active.add(p))
    for(const a of r.people)for(const gap of [0,1,6,7])mechs[a.pos+gap]=a
  }
  const rows='123456',cols='ABCDEF'
  for(let y=-1;y<6;y++)for(let x=-1;x<6;x++){
    const p=y*6+x
    if(y<0||x<0){
      const lab=document.createElement('small');lab.textContent=y<0?(cols[x]||''):rows[y];$('board').append(lab);continue
    }
    const b=document.createElement('button'),state=d.grid[p],a=show&&r.cards[p],mech=mechs[p]
    const edge=!active.has(p)&&state!=='X'&&[p-6,p+6,x>0?p-1:-1,x<5?p+1:-1].some(q=>active.has(q))
    const special='TS'.includes(state)
    b.className='cell '+(active.has(p)?'open':edge?'edge':state==='X'?'void':'locked')+(special?' special':'')
    b.title=coord(p)+' '+tools[state]
    if(mech){
      if(p!==mech.pos)continue
      b.className='cell mech';b.style.gridArea=(y+2)+' / '+(x+2)+' / span 2 / span 2'
      const unit=unitOf(d.people[mech.index])
      b.innerHTML='<b>0'+(mech.index+1)+'</b><span></span>'
      b.querySelector('span').textContent=(unit?.mech||'机体')+'　3★'
    }else if(a){
      b.className+=' card t'+names.indexOf(data.cards[a.name].kind)
      b.innerHTML='<strong>'+a.name+'</strong><b>'+a.star+'★</b>'
      b.onclick=()=>detail(p)
    }else b.textContent=state==='X'?'×':active.has(p)?'':edge?'+':'·'
    if(show&&r.unlock.includes(p))b.classList.add('new')
    if(!show)b.onclick=()=>{d.grid=d.grid.slice(0,p)+brush+d.grid.slice(p+1);changed()}
    $('board').append(b)
  }
  $('legend').textContent=show?'点击卡牌查看加星明细　·　✦ 特殊格':'选上方笔刷后点格子　·　粉框可解锁　·　✦ 特殊格'
}
function rememberResult(mode,result){
  if(mode!=='star')cache[mode]=result
  const prev=cache.star
  // 全盘最多解锁 36 格，同星优先少解锁。
  const rank=a=>37*a.total-a.unlock.length
  if(prev&&rank(prev)>rank(result))return cache[mode]
  if(prev&&rank(prev)===rank(result)&&(mode!=='star'||prev.optimal))return cache[mode]
  // 其他目标的最优性和综合分不适用于总星。
  cache.star=mode==='star'?result:{...result,parts:null,optimal:false,reused:true}
  return cache[mode]
}
function solveInput(){
  const best=cache.star
  if(d.mode!=='star'||!best)return d
  return {...d,starHint:{
    units:best.people.map(a=>[a.index,a.pos]),
    cards:Object.entries(best.cards).map(([p,c])=>[Number(p),c.code]),
    unlock:best.unlock
  }}
}
function report(){
  editing=false;draw()
  $('boxRule').textContent=boxInfo(r.people.length,r.total)
  const v=r.values[d.mode],b=r.bonus
  $('logic').textContent=r.logic
  status(r.reused?'沿用其他目标找到的高星摆法，点击计算可继续搜索总星。':
    (r.optimal?'已证最优':r.fallback?'候选方案，未证最优':'限时推荐，未证最优')+'  ·  '+r.elapsed+' 秒'+(r.parts?'':'  ·  目标值 '+v)+
    (window.solveInBrowser?(r.timing?.calls?'  ·  CP-SAT '+r.timing.workers+' 线程':r.optimal?'  ·  达到上界':'  ·  启发式试摆'):''))
  const lines=['<section>']
  if(r.parts){
    lines.push('<h2>综合评分 <span>'+v.toFixed(2)+' / 100</span></h2><div class="scores">')
    for(const [k,label] of Object.entries(scoreLabels)){
      const unit=['attack','pressure'].includes(k)?1000:k==='top3'?r.top3Scale:1
      const peak=r.reference[k]/unit
      lines.push('<div title="本次最高 '+peak+'">'+label+'<b>'+r.parts[k].toFixed(2)+'<small> / '+data.weights[k]+'</small></b></div>')
    }
    lines.push('</div>')
    $('title').textContent='推荐摆放 · '+r.total+' ★ · '+v.toFixed(2)+' 分'
  }
  lines.push('<div class="stats">'+names.map((t,i)=>'<div class="t'+i+'">'+t+'<b>'+r.best[i]+'</b></div>').join('')+'</div>')
  for(const a of r.people){
    const person=d.people[a.index],bonus=a.duty,unit=unitOf(person)
    const style=unit?.styles.find(s=>s.styleId===person.styleId)
    const opening=d.opening&&openingText(style,person.will)
    const notes=[]
    if(unit?.noDodge)notes.push('闪避固定为 0')
    if(style?.passiveId===990009031&&person.will>=3000)notes.push('一菲应战仅在闪避策略对抗时借用格挡')
    if(opening)notes.push('已计开局 '+opening)
    if(r.parts&&a.matched.length){
      const cards=a.matched.map(p=>coord(p)+' '+r.cards[p].name).join('、')
      notes.push('符合配卡偏好　'+cards)
    }
    if(style?.teamCheck&&person.will>=style.teamCheck.will){
      const {skill,attr}=style.teamCheck,j=names.indexOf(attr)
      notes.push(skill+' · '+attr+(a.values[j]===r.best[j]?'已达全队最高':'距全队最高差 '+(r.best[j]-a.values[j])))
    }
    const gains=['attack','pressure'].filter(k=>bonus[k]).map(k=>scoreLabels[k]+' +'+bonus[k])
    lines.push('<p><b class="unitTitle">机体 '+(a.index+1)+' · '+coord(a.pos)+'</b>　预计攻击 '+a.attack.toFixed(1)+'　抗压 '+a.pressure.toFixed(1)+'<br>'+a.values.join(' / ')+'　'+(person.highest?person.highest+'最高 ✓':'')+
      (gains.length?'<br><span class="dutyGain">已含担当加成　'+gains.join('　')+'</span>':'')+
      (notes.length?'<br>'+notes.join('　'):'')+'</p>')
  }
  if(r.parts&&r.top3Scale>1){
    const extra=r.metrics.top3/r.top3Scale-r.values.top3
    lines.push('<p>最高三项 '+r.values.top3+'，相邻偏好卡额外计入 '+extra+' 拼点（'+d.styleWeight+'%）。仅用于综合评分，面板数值不变。</p>')
  }
  const unique=[...new Set(r.traits)]
  lines.push('<p><b>特性 '+unique.length+' 种</b>　'+(unique.join('、')||'无')+'</p><details><summary>查看加成与计分说明</summary>')
  if(data.boxes[d.box].attackPerStar)lines.push('<p>'+d.box+'　攻击 +'+b.attack+'　抗压 +'+b.pressure+'　同接 +'+b.live+
    (b.damage?'　驻场增伤 +'+b.damage+'%':'')+(b.assist?'　援助增伤 +'+b.assist+'%':'')+'</p>')
  for(const a of r.people)lines.push('<p>机体 '+(a.index+1)+'　'+Object.entries(a.buffs).map(([k,v])=>buffText(k,v)).join('　')+'</p>')
  if(r.parts)lines.push('<p>各项按本次候选最高值折算，未获得的项目计 0。拼点每项取上阵机体最高值，攻防取平均。先乘相邻卡加成，再加芯盒与担当固定值。特性按激活种类计分。同接减伤和战斗特性的实际效果不计入评分。</p>')
  lines.push('</details></section>')
  $('report').innerHTML=lines.join('')
  $('report').querySelectorAll('.unitTitle').forEach((title,i)=>{
    const a=d.people[r.people[i].index],unit=unitOf(a)
    const style=unit?.styles.find(s=>s.styleId===a.styleId)
    const label=[a.name,unit?.name!==a.name?unit?.name:'',style?.name].filter(Boolean).join(' · ')
    if(label)title.textContent+=' · '+label
  })
  $('legend').textContent+='　·　'+(r.unlock.length?'解锁顺序　'+r.unlock.map(coord).join(' → '):'无需开格')
  if(r.buy?.length)$('title').textContent=$('title').textContent.replace('推荐摆放','买后试摆')
  $('detail').textContent=''
}
async function run(shopping=false){
  if($('solve').disabled)return
  if(d.mode==='mix'){
    const invalid=$('limitFields').querySelector('input:invalid')
    if(invalid){
      $('scoreLimits').open=true
      invalid.reportValidity()
      status(scoreLabels[invalid.name]+'最低分请填 0 到 '+invalid.max+'，最多两位小数。',true)
      return
    }
  }
  if(shopResults)changed(false)
  const ticket=version
  $('buySolve').disabled=true
  if(shopping){
    $('buySolve').textContent='正在比较…'
    $('shopMessage').textContent='正在比较购买组合与不买时的摆法…'
  }
  $('solve').disabled=true;$('solve').textContent='正在计算…'
  status(window.solveInBrowser?'正在准备浏览器计算…':'正在搜索合法摆放，求解预算 '+d.seconds+' 秒')
  try{
    const input=shopping?{...d,shop:{pt:shop.pt,offers:shop.offers}}:solveInput()
    let result
    if(window.solveInBrowser){
      result=await window.solveInBrowser(input,progress=>{
        if(version===ticket)runtimeProgress(progress)
      })
    }else{
      const response=await fetch('/solve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(input)})
      result=await response.json()
      if(!response.ok&&!result.error)throw Error('Solver request failed')
    }
    if(version!==ticket)return
    if(result.error){
      status(result.error,true)
      if(shopping)$('shopMessage').textContent=result.error
      return
    }
    if(shopping){
      if(!result.plans)throw Error('Shop support unavailable')
      shopResults=result;showPlans()
      return
    }
    r=rememberResult(d.mode,result);report()
  }catch(err){
    console.error('Calculation failed',err)
    if(ticket===version){
      status(window.solveInBrowser?'浏览器计算失败，请刷新后重试或使用本机版。':'无法连接计算服务，请确认启动窗口仍在运行。',true)
      if(shopping)$('shopMessage').textContent=$('status').textContent
    }
  }
  finally{
    $('solve').disabled=$('buySolve').disabled=false
    $('solve').textContent='计算推荐摆法';$('buySolve').textContent='计算购买推荐'
  }
}
async function init(){
  const response=await fetch(window.solveInBrowser?'data.json':'/data',{cache:'no-cache'})
  if(!response.ok)throw Error('Data request failed: '+response.status)
  data=await response.json()
  if(!data.boxes||!data.variants?.['钢铁意志@9']||!data.weights||!data.units||!data.duties){
    status(window.solveInBrowser?'页面数据版本过旧，请强制刷新。':'本机服务版本过旧，请关闭原服务窗口，再双击 start.cmd。',true)
    return
  }

  const w=data.weights
  for(const [k,label] of Object.entries(scoreLabels)){
    const field=document.createElement('label')
    field.textContent=label+' / '+w[k]
    const input=document.createElement('input')
    Object.assign(input,{name:k,type:'number',min:0,max:w[k],step:0.01,placeholder:'不限'})
    input.oninput=()=>{
      if(input.value==='')delete d.minScores[k]
      else d.minScores[k]=Number(input.value)
      delete cache.mix
      changed(false)
    }
    field.append(input);$('limitFields').append(field)
  }
  $('clearLimits').onclick=()=>{
    d.minScores={}
    for(const input of $('limitFields').querySelectorAll('input'))input.value=''
    delete cache.mix
    changed(false)
  }
  desc.mix=`拼点共 ${w.top3+w.min} 分（前三项 ${w.top3}，最低项 ${w.min}），攻击 ${w.attack}，抗压 ${w.pressure}，不同特性共 ${w.traits} 分。每项按本次找到的最高值折算。`
  for(const name of Object.keys(data.boxes))$('box').add(new Option(name))
  for(const id of ['pattern','pve','pvp'])$(id).onclick=()=>{
    const box=data.boxes[d.box],pattern=id==='pattern'
    const grid=pattern?CardScan.pattern(d.grid,box.pve):box[id]
    const msg=pattern?'替换特殊格底纹，保留开放、锁定和禁用状态':'用'+$(id).textContent+'盘面覆盖当前格子（含禁用格）'
    if(!confirm(d.box+' · '+msg+'，保留剩余解锁次数、机体和持卡。继续吗？'))return
    d.grid=grid
    changed()
    status('已套用'+d.box+(pattern?'底纹':$(id).textContent+'盘面')+'。请核对剩余解锁次数。')
  }
  for(const t of names)for(const [k,c] of Object.entries(data.cards))if(c.kind===t)$('choose').add(new Option(t+' · '+k,k))
  $('choose').onchange=()=>showCard()
  for(let i=1;i<=9;i++)$('previewLevel').add(new Option('Lv.'+i,i))
  $('previewLevel').onchange=$('previewLogic').oninput=()=>{
    showCard(levelCodes($('choose').value)[Number($('previewLevel').value)-1])
  }
  $('add').onclick=()=>{
    const k=$('choose').value
    const existing=levelCodes(k).find(key=>d.stock[key])
    if(!d.stock[k])d.stock[k]=[0,existing?d.stock[existing][1]:Number($('cap').value)]
    d.stock[k][0]=Math.min(32,d.stock[k][0]+1);stock();changed()
  }
  $('addUnit').onclick=()=>{d.people.push(fresh());form()}
  $('opening').onchange=()=>{d.opening=$('opening').checked;form()}
  for(const [code,text] of Object.entries(tools)){
    const b=document.createElement('button');b.textContent=text
    b.onclick=()=>{brush=code;for(const el of $('tools').children)el.classList.toggle('selected',el===b)}
    $('tools').append(b);if(code===brush)b.click()
  }
  for(const id of keys)$(id).oninput=()=>{
    d[id]=['box','mode'].includes(id)?$(id).value:Number($(id).value)
    const initial=id==='box'&&data.boxes[d.box].pve
    if(id==='box')updateCount()
    if(initial)d.grid=initial
    changed(id!=='mode'&&id!=='seconds')
    if(initial)status('已载入「'+d.box+'」联赛初始盘面。请核对剩余解锁次数。')
    if(cache[d.mode]){r=cache[d.mode];report()}
  }
  $('toggle').onclick=()=>{editing=!editing;$('detail').textContent='';if(editing)draw();else report()}
  $('accept').onclick=()=>{
    if(!confirm('仅将推荐解锁格设为开放，并扣除相应次数。继续吗？'))return
    d.grid=[...d.grid].map((v,i)=>r.unlock.includes(i)?v==='S'?'T':'O':v).join('')
    d.budget-=r.unlock.length;form()
  }
  $('solve').onclick=()=>run()
  $('demo').onclick=()=>{if(confirm('用演示配置替换当前对局？')){d=structuredClone(data.sample);shop=emptyShop();example=true;form()}}
  $('reset').onclick=()=>{if(confirm('清空机体数据、商店和库存，保留芯盒与解锁状态？')){d.people=[fresh()];d.stock={};d.count=1;d.required=[];shop=emptyShop();example=false;form()}}
  try{
    const stored=JSON.parse(localStorage.getItem(key))
    if(stored?.d){
      d=stored.d
      shop=stored.shop
      d.grid=restoreGrid(d.box,d.grid)
      d.seconds=restoreBudget(stored,data.sample.seconds)
      example=stored.example
    }
  }catch{}
  d??=structuredClone(data.sample)
  shop??=emptyShop()
  if(shopDemo)loadShopDemo()
  initShop()
  if(!d.scoringVersion){d.mode='mix';d.scoringVersion=2}
  form()
  if(shopDemo)run(true)
}
init().catch(err=>{
  console.error('Initialization failed',err)
  status('初始化失败，请检查服务并刷新页面。',true)
})
