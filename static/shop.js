// 货架与库存分开保存。只有「已在游戏中购买」会把试摆用的新卡计入库存。
const shopDemo=typeof location!=='undefined'&&new URLSearchParams(location.search).has('shop-demo')
let shop,shopResults
function emptyShop(){
  return {pt:null,offers:Array(6).fill(null),reserve:0,rate:7}
}

function loadShopDemo(){
  d=structuredClone(data.sample)
  d.grid='LLSLLL'+'LLSSLL'+'OTOOTS'+'TTOOSL'+'LLSSLL'+'LLLSLL'
  d.budget=6
  d.stock=Object.fromEntries(['感知防线','正面压制','掌控节奏','放手一搏','意念合一','摸头闪避'].map(k=>[k,[1,data.cards[k].cap]]))
  shop={pt:313,reserve:156,rate:7,offers:['绝对专注','全防住了','洞察要害','逻辑瞄准','钢铁意志','洞察破绽']
    .map((name,i)=>({name,price:[360,120,60,60,60,60][i]}))}
  example=true
}

function updateShelf(){
  const usable=Math.max(0,shop.pt-(shop.reserve||0))
  $('shopSummary').textContent=shop.pt==null?'购买推荐':'可花 '+usable+' PT'
  for(const [i,row] of [...$('offers').children].entries()){
    const item=shop.offers[i]
    row.classList.toggle('expensive',!!item&&item.price>usable)
    row.classList.toggle('selected',!!shopResults&&!!r?.buy?.includes(i))
  }
  for(const b of $('strategies').children)b.setAttribute('aria-pressed',Number(b.dataset.rate)===shop.rate)
}

function shopForm(){
  $('shopPT').value=shop.pt??''
  $('reservePT').value=shop.reserve??''
  $('ptValue').value=shop.rate??''
  $('addShopRow').hidden=shop.offers.length>=9
  $('offers').replaceChildren()
  for(const [i,item] of shop.offers.entries()){
    const row=document.createElement('div')
    row.innerHTML='<span>'+(i+1)+'</span><select aria-label="货位 '+(i+1)+' 商品"></select><input aria-label="货位 '+(i+1)+' 价格" type="number" min="1" max="999999" placeholder="PT">'
    const select=row.querySelector('select'),price=row.querySelector('input')
    if(item&&!item.name)select.add(new Option('待核对','?'))
    select.add(new Option('空位',''))
    for(const option of $('choose').options)select.add(option.cloneNode(true))
    select.value=item?item.name||'?':''
    price.value=item?.price??''
    function sync(){
      price.required=!!select.value
      price.disabled=!select.value
      if(!select.value)price.value=''
      select.setCustomValidity(select.value==='?'?'请核对商品，或选择空位跳过。':'')
      row.className=data.cards[select.value]?'t'+names.indexOf(data.cards[select.value].kind):''
    }
    sync()
    select.onchange=price.oninput=()=>{
      sync()
      shop.offers[i]=select.value?{name:select.value==='?'?'':select.value,price:price.value===''?null:Number(price.value)}:null
      changed(false)
    }
    $('offers').append(row)
  }
  updateShelf()
}

function resetShopResults(){
  shopResults=null
  $('shopResult').hidden=true
  $('shopMessage').textContent=''
  $('shopPolicy').hidden=d.mode!=='mix'
  $('ptValue').disabled=d.mode!=='mix'
  $('shopHint').textContent=d.mode==='mix'?'折分越高越倾向留钱。冲分时仍会保留你指定的 PT。':
    '按「'+$('mode').selectedOptions[0].textContent+'」比较，仅限制预留 PT。切换到综合评分可设置留钱偏好。'
  updateShelf()
}

function validShop(){
  const invalid=$('shopPanel').querySelector(':invalid')
  if(invalid){invalid.reportValidity();return false}
  if(!shop.offers.some(Boolean)){
    $('shopMessage').textContent='请先选择商品或粘贴商店截图。'
    return false
  }
  return true
}

// 综合分精确到万分之一。预留额是硬限制，折分只影响当前候选的排序。
function choosePlan(plans,mode,settings){
  const limit=Math.max(0,settings.pt-settings.reserve)
  const value=p=>mode==='mix'?Math.round(p.values.mix*10000)*60-p.cost*Math.round(settings.rate*10000):p.values[mode]
  let best=null
  for(const plan of plans){
    if(plan.cost>limit)continue
    if(!best||value(plan)>value(best)||value(plan)===value(best)&&plan.cost<best.cost)best=plan
  }
  return best
}

function showPlans(selected){
  if(!shopResults)return
  const {plans,elapsed}=shopResults
  const best=choosePlan(plans,d.mode,shop)
  const valid=!$('shopPanel').querySelector(':invalid')
  const current=valid?(selected||best):null
  const baseline=plans.find(p=>!p.cost)
  const value=p=>p.values[d.mode]
  const unit=d.mode==='mix'?' 分':d.mode==='star'?' ★':' 拼点'
  const format=v=>v.toFixed(d.mode==='mix'?2:0)
  const label=p=>p.buy.length?p.buy.map(i=>shop.offers[i].name).join('、'):'先不买'
  $('shopResult').hidden=false
  $('shopPlans').replaceChildren()
  $('shopChoice').replaceChildren()
  $('buyApply').hidden=!current?.cost
  $('shopMessage').textContent=!valid?'请核对预留和折分。':!best?'预留后未找到达标方案，可降低预留或调整要求。':
    !baseline?'不买时未找到达标摆法，仅列出可行方案。':''
  if(current){
    r=current
    r.elapsed=elapsed
    report()
    const title=document.createElement('strong')
    title.textContent=(r===best?'建议 · ':'预览 · ')+label(r)
    const info=document.createElement('div')
    info.textContent='花 '+r.cost+' PT　余 '+(shop.pt-r.cost)+' PT'+
      (baseline&&r.cost?'　比不买 +'+format(value(r)-value(baseline))+unit:'')
    $('shopChoice').append(title,info)
    const next=plans.find(p=>p.cost>r.cost)
    if(next){
      const more=document.createElement('div')
      more.textContent='下一档多花 '+(next.cost-r.cost)+' PT，多得 '+format(value(next)-value(r))+unit+
        (shop.pt-next.cost<shop.reserve?'，余款低于预留':'')
      $('shopChoice').append(more)
    }
    $('buyApply').textContent='已买 '+r.buy.length+' 张，记入库存'
    status('商店试摆 · '+elapsed+' 秒 · '+(r.cost?'买后预览，未改库存':'使用当前持卡')+' · 未证最优')
  }else{
    r=null;editing=true
    $('report').replaceChildren();$('detail').textContent=''
    draw();status($('shopMessage').textContent,true)
  }
  for(const plan of plans){
    const b=document.createElement('button')
    b.type='button'
    b.disabled=!valid||plan.cost>Math.max(0,shop.pt-shop.reserve)
    b.setAttribute('aria-pressed',plan===current)
    const cost=document.createElement('b'),score=document.createElement('span'),cards=document.createElement('span')
    cost.textContent=plan.cost+' PT'
    score.textContent=format(value(plan))+unit
    cards.textContent=(b.disabled?'预留不足 · ':plan===best?'推荐 · ':'')+label(plan)
    b.append(cost,score,cards)
    b.onclick=()=>showPlans(plan)
    $('shopPlans').append(b)
  }
  updateShelf()
}

function initShop(){
  $('shopPanel').open=shop.offers.some(Boolean)
  $('jumpShop').onclick=()=>{
    $('shopPanel').open=true
    $('shopPanel').scrollIntoView()
  }
  $('shopPT').oninput=()=>{
    shop.pt=$('shopPT').value===''?null:Number($('shopPT').value)
    changed(false)
  }
  $('reservePT').oninput=$('ptValue').oninput=()=>{
    shop.reserve=Number($('reservePT').value)
    shop.rate=Number($('ptValue').value)
    updateShelf();save();showPlans()
  }
  for(const button of $('strategies').children)button.onclick=()=>{
    $('ptValue').value=button.dataset.rate
    $('ptValue').oninput()
  }
  $('clearShop').onclick=()=>{
    shop.offers=Array(6).fill(null)
    shopForm();changed(false)
  }
  $('buySolve').onclick=()=>{if(validShop())run(true)}
  $('addShopRow').onclick=()=>{
    shop.offers.push(null,null,null)
    shopForm();changed(false)
  }
  $('buyApply').onclick=()=>{
    if(!shopResults||!r?.buy?.length)return
    const bought=r.buy.map(i=>shop.offers[i].name)
    if(!confirm('确认已在游戏中花费 '+r.cost+' PT 购买「'+bought.join('、')+'」？只更新本机库存、余额和货架。'))return
    const plan=r
    for(const i of plan.buy){
      const k=shop.offers[i].name
      const existing=levelCodes(k).find(code=>d.stock[code])
      d.stock[k]??=[0,existing?d.stock[existing][1]:data.cards[k].cap]
      d.stock[k][0]++
      shop.offers[i]=null
    }
    shop.pt-=plan.cost
    form()
    r=plan
    delete r.buy
    report()
    status('已记入库存，剩余 '+shop.pt+' PT。保留购买时的试摆结果，可重新计算推荐摆法。')
  }
}
