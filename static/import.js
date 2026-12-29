;(() => {
  const dlg=$('scanDialog'), memoryKey='xuhuan.icons.v1'
  let draft, groups, lastScan, learned=[], pen='T', seq=0, unitOnly=false
  try { learned=JSON.parse(localStorage.getItem(memoryKey)||'[]') } catch {}
  const intro='按 Ctrl + V 粘贴或选择图片。请保留黄色星数栏、完整芯盒和右侧卡栏。识别商店时保留左侧买入页和底部 PT 栏，先重置待交易商品。机体截图请完整显示属性浮窗。图片仅在浏览器内识别。'
  function openDialog(msg) {
    dlg.classList.toggle('unit',unitOnly)
    $('scanTitle').textContent=unitOnly?'识别本回合机体属性':'从截图导入'
    $('scanHint').textContent=msg
    $('preview').hidden=true
    $('unitPreview').hidden=true
    if(!dlg.open)dlg.showModal()
  }
  $('importBtn').onclick=()=>openDialog(intro)
  $('scanUnit').onclick=()=>{
    unitOnly=true
    openDialog('在「更换机体」中打开一台机体的属性浮窗，保留三组属性与左侧彩色图标。按 Ctrl + V 粘贴或选择图片，保留绿色选框还可匹配头像。')
  }
  $('pick').onclick=()=>$('imageFile').click()
  $('closeScan').onclick=()=>dlg.close()
  dlg.onclose=()=>{
    seq++;draft=null;groups=null;unitOnly=false
    $('unitFace').replaceChildren();$('unitRows').replaceChildren()
    $('scanGrid').replaceChildren();$('scanCards').replaceChildren()
    $('scanOffers').replaceChildren()
  }
  $('imageFile').onchange=e=>{
    const file=e.target.files[0]
    if(file)scan(file)
    e.target.value=''
  }
  document.addEventListener('paste',e=>{
    const image=[...e.clipboardData.items].find(item=>item.type.startsWith('image/'))
    if(image){e.preventDefault();scan(image.getAsFile())}
  })

  // 图标样本可选。旧服务缺少接口时，仍能用字形和浏览器记住的图标识别。
  async function loadTemplates(){
    if(window.solveInBrowser)return {}
    try{
      const response=await fetch('/icons',{signal:AbortSignal.timeout(2500)})
      if(response.ok){
        const icons=await response.json()
        return Object.fromEntries(Object.entries(icons).filter(([,v])=>typeof v==='string'))
      }
    }catch{console.warn('Optional icon templates unavailable')}
    return {}
  }

  async function scan(file) {
    const ticket=++seq
    openDialog('正在识别截图…')
    try{
      if(!data?.cards)throw Error('网页还在加载中，请稍后再粘贴一次。')
      const image=await createImageBitmap(file)
      try{
        if(ticket!==seq)return
        const unit=CardScan.unit(image)
        if(unit){previewUnit(unit);return}
        if(unitOnly)throw Error('未找到完整属性浮窗。请保留养成属性到格挡这一段和四个彩色图标，尽量使用原图。')
        const templates=await loadTemplates()
        if(ticket!==seq)return
        const previous=example&&d.grid===data.sample.grid?'':d.grid
        const boxes=Object.keys(data.boxes).filter(k=>data.boxes[k].pve)
        draft=CardScan.analyze(image,Object.keys(data.cards),templates,learned,previous,boxes)
        draft.original=draft.board.map(t=>t.state).join('')
        $('scanBox').replaceChildren(new Option('原底纹 · '+d.box,''))
        for(const k of boxes)$('scanBox').add(new Option(k+(k===draft.preset?' · 待核':''),k))
        $('scanBox').value=draft.preset
      } finally {image.close()}
      $('preview').hidden=false
      previewShop(draft.shop)
      $('scanHint').textContent='盘面 '+draft.onBoard+' 张，右侧 '+(draft.seen.length-draft.onBoard)+' 张。请核对底纹、遮挡格和卡名。未显示的卡牌无法识别。'
      $('scanBudget').value=draft.budget??d.budget
      $('budgetHint').textContent=draft.budget===null?'未识别，已沿用':'已识别'
      $('replaceStock').checked=example||!Object.keys(d.stock).length
      groups=[]
      for(const a of draft.seen){
        const group=groups.find(g=>g.cap===a.cap&&g.name===a.name&&CardScan.diff(g.code,a.code)<.145)
        if(group){group.n++;group.items.push(a)}
        else groups.push({...a,items:[a],n:1})
      }
      applyPattern();drawCards();summary()
    }catch(err){
      if(ticket!==seq)return
      console.error('Screenshot import failed',err)
      openDialog(err.name==='Error'?err.message:err.name==='InvalidStateError'?
        '图片解码失败，请重新截图或选择 PNG、JPEG 文件。':'导入失败，请刷新页面或重启配装服务后再试。')
    }
  }
  function previewShop(shelf){
    $('scanShop').hidden=!shelf
    $('scanOffers').replaceChildren()
    if(!shelf)return
    $('includeShop').checked=true
    $('scanPT').textContent=shelf.pt==null?'余额待填':'余额 '+shelf.pt+' PT'
    $('scanPT').append(shelf.line)
    shelf.merged=CardScan.mergeShop(shop,shelf)
    $('mergeShopOption').hidden=!shelf.merged
    $('mergeShop').checked=!!shelf.merged
    if(shelf.merged)$('mergeShopText').textContent='保留上次截图中未显示的商品，合并后共 '+shelf.merged.length+' 个货位'
    for(const [i,item] of shelf.offers.entries()){
      const el=document.createElement('div')
      if(item)el.append(item.face,(item.name||'待核对')+' · '+(item.price??'?')+' PT')
      else el.textContent='货位 '+(i+1)+' · 未识别'
      $('scanOffers').append(el)
    }
    $('scanShopHint').textContent=shelf.selected?'已有待交易商品，建议重置购买后重新截图。继续导入需手填可用余额并核对货位。':
      '只读取完整商品行。翻页时保留一整行重叠商品，每屏分别导入。点「仅更新商店」可保留盘面和持卡。'
  }
  function importShop(){
    const {pt,selected,offers,merged}=draft.shop
    shop.pt=selected?null:pt
    const slots=merged&&$('mergeShop').checked?merged:offers
    shop.offers=slots.map(item=>item?{name:item.name,price:item.price}:null)
    $('shopPanel').open=true
  }
  $('onlyShop').onclick=()=>{
    importShop()
    dlg.close()
    shopForm();changed(false)
    status('仅更新了商店，请核对余额和货架。'+(example?'持卡和机体仍为演示数据。':''))
    $('shopPanel').scrollIntoView({block:'nearest'})
  }
  const faceKey='xuhuan.faces.v1'
  let faces=[]
  try{faces=JSON.parse(localStorage.getItem(faceKey)||'[]')}catch{}
  function previewUnit(unit){
    unitOnly=true
    draft=unit
    openDialog('仅导入所选机体的本回合主数值。请核对并补齐空项，绿色加成仅供对照。')
    $('unitPreview').hidden=false
    $('unitFace').replaceChildren()
    if(unit.face)$('unitFace').append(unit.face)
    const match=CardScan.matchFace(unit.code,faces)
    $('faceHint').textContent=match?'头像近似「'+match+'」，请核对名称和导入位置。':
      unit.face?'没有可靠匹配。填写机体名后，可在下次识别时匹配头像。':'未检测到绿色头像选框，请手动选择机体。'
    const target=$('unitTarget'),name=$('unitName'),remember=$('rememberFace')
    target.replaceChildren(new Option('请选择机体',''))
    const unitName=a=>a.name||unitOf(a)?.name||''
    d.people.forEach((a,i)=>target.add(new Option('机体 0'+(i+1)+(unitName(a)?' · '+unitName(a):''),i)))
    if(d.people.length<3)target.add(new Option('＋ 新增机体',d.people.length))
    const found=match?d.people.findIndex(a=>unitName(a)===match):-1
    if(found>=0)target.value=found
    else if(d.people.length===1&&!unitName(d.people[0]))target.value='0'
    else if(match&&d.people.length<3)target.value=d.people.length
    name.value=match
    remember.checked=!!unit.code
    remember.disabled=!unit.code
    let edited=false
    name.oninput=()=>{edited=true}
    target.onchange=()=>{if(!match&&!edited)name.value=d.people[target.value]?.name||''}
    const labels=['意志','逻辑','感知','攻击','抗压','会心','闪避','破招','格挡']
    $('unitRows').replaceChildren()
    unit.rows.forEach(({line,value},i)=>{
      const label=document.createElement('label'),input=document.createElement('input')
      input.type='number';input.min=0;input.max=9999;input.required=true;input.value=value??''
      label.append(labels[i],line,input)
      $('unitRows').append(label)
    })
  }
  $('unitPreview').onsubmit=e=>{
    e.preventDefault()
    if($('unitPreview').hidden)return
    const i=Number($('unitTarget').value),name=$('unitName').value.trim()
    const values=Array.from($('unitRows').querySelectorAll('input'),input=>input.valueAsNumber)
    if(i===d.people.length)d.people.push(fresh())
    Object.assign(d.people[i],CardScan.unitStats(values),{name})
    if(name&&draft.code&&$('rememberFace').checked){
      faces=faces.filter(([k,v])=>k!==name&&v!==draft.code)
      faces.unshift([name,draft.code])
      try{localStorage.setItem(faceKey,JSON.stringify(faces))}catch{console.warn('Could not save face features')}
    }
    dlg.close();form()
    status('已更新机体 0'+(i+1)+(name?' · '+name:'')+' 的本回合属性。'+(example?'芯盒和持卡仍沿用当前演示配置。':''))
  }
  function applyPattern(){
    const name=$('scanBox').value
    const current=draft.board.map(t=>t.state).join('')
    const grid=CardScan.pattern(current,name?data.boxes[name].pve:draft.original)
    draft.board.forEach((t,p)=>{t.state=grid[p]})
    drawGrid()
  }
  $('scanBox').onchange=()=>{applyPattern();summary()}
  for(const [code,label] of Object.entries(tools)){
    const b=document.createElement('button');b.textContent=label
    b.onclick=()=>{
      pen=code
      for(const e of $('brushes').children)e.classList.toggle('selected',e===b)
    }
    $('brushes').append(b)
    if(code===pen)b.click()
  }
  function drawGrid(){
    const root=$('scanGrid');root.replaceChildren()
    let open=0,special=0
    for(const [i,t] of draft.board.entries()){
      const b=document.createElement('button'),s=t.state
      const unlocked='TO'.includes(s),isSpecial='TS'.includes(s)
      open+=unlocked;special+=isSpecial
      b.className=(unlocked?'unlocked':'closed')+(s==='X'?' disabledCell':'')
      b.title=coord(i)+' · '+tools[s]
      b.append(t.face)
      const tag=document.createElement('span')
      tag.textContent=coord(i)+(isSpecial?' ✦':'')+(t.covered?' ?':'')+(s==='X'?' ×':'')
      b.append(tag)
      b.onclick=()=>{t.state=pen;t.covered=false;drawGrid();summary()}
      root.append(b)
    }
    $('gridCount').textContent='开放 '+open+' 格　特殊 '+special+' 格'
  }
  function drawCards(){
    const root=$('scanCards');root.replaceChildren()
    for(const g of groups){
      const div=document.createElement('div')
      const name=document.createElement('select')
      name.add(new Option('选择卡名',''))
      for(const t of names)for(const [k,c] of Object.entries(data.cards))if(c.kind===t)name.add(new Option(k,k))
      name.value=g.name;name.title=g.items.map(a=>a.side?a.place:coord(a.place)).join('、')
      const cap=document.createElement('select')
      for(const [n,desc] of [[0,'上限'],[15,'绿 15'],[20,'蓝 20'],[25,'紫 25'],[30,'橙 30']])cap.add(new Option(desc,n))
      cap.value=g.cap
      const count=document.createElement('input')
      count.type='number';count.min=0;count.max=32;count.value=g.n;count.title='可见张数'
      const note=document.createElement('small')
      const refresh=()=>{
        g.name=name.value;g.cap=Number(cap.value);g.n=Number(count.value)
        const pending=g.n&&(!g.name||!g.cap)
        div.classList.toggle('pending',!!pending)
        note.textContent=!g.n?'忽略':pending?'待核对':g.origin
        summary()
      }
      name.onchange=()=>{g.origin='已修正';refresh()}
      cap.onchange=refresh;count.oninput=refresh
      div.append(g.face,name,cap,count,note);root.append(div);refresh()
    }
  }
  function summary(){
    const seen={},pending=groups.some(g=>g.n>0&&(!g.name||!g.cap))
    let invalid=false
    for(const g of groups){
      if(!g.name||!g.n)continue
      seen[g.name]??=[0,g.cap]
      seen[g.name][0]+=g.n
      if(seen[g.name][1]!==g.cap||seen[g.name][0]>32||g.n<0||!Number.isInteger(g.n))invalid=true
    }
    const replace=$('replaceStock').checked
    // 仅在同一局面、同一库存下拼接已确认的卡栏。盘面上的卡只计算一次。
    const side=[],board=[]
    for(const g of groups)for(const item of g.items){
      if(item.side)side[item.slot]=g.name+'@'+g.cap
      else board.push([item.place,g.name,g.cap])
    }
    const grid=draft.board.map(t=>t.state).join('')
    const state=JSON.stringify([$('scanBox').value||d.box,grid,Number($('scanBudget').value),board.sort()])
    const complete=!pending&&!invalid&&groups.every(g=>g.n===g.items.length)
      &&side.length>0&&Object.keys(side).length===side.length
    let merged=null
    if(complete&&!replace&&lastScan?.state===state&&lastScan.stock===d.stock
      &&lastScan.inventory===JSON.stringify(d.stock)){
      merged=CardScan.stitch(lastScan.slots,side)
      if(merged){
        const counts={}
        for(const [,name,cap] of board)counts[name]=[(counts[name]?.[0]||0)+1,cap]
        for(const slot of merged.slots){
          const [name,cap]=slot.split('@')
          if(counts[name]&&counts[name][1]!==Number(cap))invalid=true
          counts[name]=[(counts[name]?.[0]||0)+1,Number(cap)]
          if(counts[name][0]>32)invalid=true
        }
        Object.assign(seen,counts)
      }
    }
    draft.scan=complete?{state,slots:merged?.slots||side}:null
    const stock=replace?{}:structuredClone(d.stock)
    for(const [k,[n,cap]] of Object.entries(seen)){
      // 截图无法判断已购买的升级，优先保留本局手动设置的高等级副本。
      let remaining=n
      for(const code of levelCodes(k).slice(1).reverse()){
        const kept=Math.min(remaining,d.stock[code]?.[0]||0)
        if(kept)stock[code]=[replace?kept:d.stock[code][0],cap]
        remaining-=kept
      }
      if(remaining)stock[k]=[Math.max(remaining,stock[k]?.[0]||0),cap]
    }
    const total=Object.values(stock).reduce((n,a)=>n+a[0],0)
    $('scanCount').textContent='心得卡　'+groups.reduce((n,a)=>n+a.n,0)+' 张'
    $('mergeHint').textContent=invalid?'请核对数量与上限。同名卡请使用同一个星数上限。':pending?'请补全待核对的卡名和上限，或把数量改成 0。':
      (replace?'将替换当前库存。':merged?'两次卡栏重叠 '+merged.overlap+' 张，去重后卡栏共 '+merged.slots.length+' 张。':
        '按卡名保留较大数量。连续截图请保留至少一整行重叠卡牌。')+'导入后共 '+total+' 张。'
    $('applyScan').disabled=!!(invalid||pending)
    return stock
  }
  $('replaceStock').onchange=summary
  $('scanBudget').oninput=summary
  $('applyScan').onclick=()=>{
    const stock=summary()
    if($('applyScan').disabled)return
    const budget=$('scanBudget')
    if(!budget.value||!budget.reportValidity()){budget.focus();return}
    if(!Object.keys(stock).length&&Object.keys(d.stock).length&&!confirm('未选中卡牌，确认清空现有库存？'))return
    if($('remember').checked){
      for(const g of groups)if(g.n&&g.name){
        for(const item of g.items){
          if(item.name===g.name&&item.origin==='图标')continue
          learned=learned.filter(([,v])=>CardScan.diff(item.code,v)>.08)
          learned.unshift([g.name,item.code])
        }
      }
      learned=learned.slice(0,150)
      try {localStorage.setItem(memoryKey,JSON.stringify(learned))} catch {}
    }
    d.box=$('scanBox').value||d.box
    d.grid=draft.board.map(t=>t.state).join('')
    d.stock=stock;d.budget=Number(budget.value)
    const hasShop=draft.shop&&$('includeShop').checked
    if(hasShop)importShop()
    lastScan=draft.scan&&{...draft.scan,stock,inventory:JSON.stringify(stock)}
    d.required=d.required.filter(k=>Object.keys(stock).some(code=>data.variants[code].name===k))
    const fromDemo=example
    if(fromDemo&&JSON.stringify(d.people)===JSON.stringify(data.sample.people))d.people=[fresh()]
    example=false
    dlg.close();form()
    status('已导入。'+(fromDemo?'请核对机体属性，未填写的属性按 0 计算。':'已沿用机体属性。')+(hasShop?'请核对商店货位和 PT。':'还可以在盘面和库存中调整。'))
    if(hasShop)$('shopPanel').scrollIntoView({block:'nearest'})
  }
})()
