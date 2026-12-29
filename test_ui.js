const {test}=require('node:test')
const assert=require('node:assert/strict')
const {readFileSync}=require('node:fs')
const {runInNewContext}=require('node:vm')
const cards=require('./cards.json')
const {choosePlan}=runInNewContext(readFileSync('static/shop.js','utf8')+'\n;({choosePlan})')

test('商店按留存估值、预留金额与本轮目标选方案，同分少花',()=>{
  const plans=[0,60,120,180].map((cost,i)=>({cost,values:{mix:[50,60,70,76][i],star:20+i}}))
  const shop={pt:193,reserve:0,rate:7}
  assert.equal(choosePlan(plans,'mix',shop).cost,120)
  assert.equal(choosePlan(plans,'mix',{...shop,rate:10}).cost,0)
  assert.equal(choosePlan(plans,'mix',{...shop,rate:0}).cost,180)
  assert.equal(choosePlan(plans,'star',shop).cost,180)
  assert.equal(choosePlan(plans,'mix',{...shop,reserve:133}).cost,60)
  assert.equal(choosePlan(plans,'mix',{...shop,reserve:193}).cost,0)
  assert.equal(choosePlan(plans.slice(1),'mix',{...shop,reserve:193}),null)
})
const fields={choose:{},cap:{},cardInfo:{},count:{},previewLevel:{},previewLogic:{value:'0'},traitInfo:{},logicLabel:{}}
// 暂停初始化的数据请求，单独检查界面逻辑。
const {traitText,rememberResult,solveInput,cache,showCard,buffText,restoreBudget,restoreGrid,updateCount,boxInfo,d,data}=runInNewContext(readFileSync('static/ui.js','utf8')+`
d={mode:'star',stock:{}}
data={cards,variants:{}}
;({traitText,rememberResult,solveInput,cache,showCard,buffText,restoreBudget,restoreGrid,updateCount,boxInfo,d,data})`,{
  window:{},fetch:()=>new Promise(()=>{}),cards,document:{getElementById:id=>fields[id]}
})

test('聚光灯只允许上阵一台，保留候选，切换芯盒后恢复人数选项',()=>{
  data.boxes={'聚光灯++':{fixedCount:1},村好剑:{note:''}}
  Object.assign(d,{box:'聚光灯++',count:3,people:[{},{},{}]})
  updateCount()
  assert.equal(d.count,1)
  assert.equal(d.people.length,3)
  assert.equal(fields.count.disabled,true)
  assert.doesNotMatch(fields.count.innerHTML,/自动选择|2 台|3 台/)
  d.box='村好剑'
  updateCount()
  assert.equal(fields.count.disabled,false)
  assert.match(fields.count.innerHTML,/自动选择.*2 台.*3 台/)
  assert.match(boxInfo(1,49),/还差 1★.*25%.*当前未满足.*15%/)
  assert.match(boxInfo(2,50),/已达 50★.*2 号位首次登场/)
})

test('按上阵人数和总星提示额外加成',()=>{
  data.boxes={
    区域骑士:{units:2,stars:4,note:'特殊格上的心得卡',growth:{name:'骑士直觉',attr:'sense',step:300,kinds:['破招','格挡']}},
    三角进攻:{units:3,stars:10,note:'双邻接卡',growth:{name:'三段论',attr:'logic',step:240,kinds:['会心','闪避']}},
    合锋破阵:{units:3,stars:5,note:'角落相邻卡',growth:{name:'破阵推演',attr:'sense',step:300,kinds:['破招','会心']}}
  }
  d.box='区域骑士'
  assert.match(boxInfo(2),/恰好上阵 2 台.*各 \+4★（人数符合）/)
  assert.match(boxInfo(3),/人数不符/)
  d.box='三角进攻'
  assert.match(boxInfo(3),/芯盒逻辑.*240.*会心、闪避.*10★.*援助增伤 \+20%/)
  d.box='合锋破阵'
  assert.match(boxInfo(2,99),/上阵总感知.*300.*破招、会心.*人数不符.*还差 1★/)
  assert.match(boxInfo(3,100),/至少上阵 3 台.*各 \+5★（人数符合）.*已达 100★.*3 抗压.*0.1% 驻场增伤/)
})

test('只迁移聚光灯和合锋破阵的原始盘面，保留已开格对局',()=>{
  data.boxes={'聚光灯++':{pve:'spotlight'},合锋破阵:{pve:'breakthrough'}}
  for(const [box,old] of [
    ['聚光灯++','LLSLLL'+'LLSSLL'+'LSOOSS'+'SSOOSL'+'LLSSLL'+'LLLSLL'],
    ['合锋破阵','LLSSLL'+'LLLSLL'+'SSOOSL'+'LSOOSS'+'LLSLLL'+'LLSSLL']
  ]){
    assert.equal(restoreGrid(box,old),data.boxes[box].pve)
    const edited=old.slice(0,8)+'O'+old.slice(9)
    assert.equal(restoreGrid(box,edited),edited)
    assert.equal(restoreGrid('通用',old),old)
  }
})

test('搜索预算只迁移旧默认值，保留自定义时长和升级后重新选择的 4 秒',()=>{
  assert.equal(restoreBudget({d:{}},15),15)
  assert.equal(restoreBudget({d:{seconds:4}},15),15)
  assert.equal(restoreBudget({d:{seconds:20}},15),20)
  assert.equal(restoreBudget({d:{seconds:4},defaultSeconds:15},15),4)
})

test('按卡表给出品质上限，区分点数、百分比和行动值',()=>{
  for(const [name,cap,normal,win] of [
    ['同社情',25,'6.4%','25.6%'],
    ['放手一搏',20,'+2%','+8%'],
    ['先手必胜',25,'每次最多0.30点（累计上限0.24点）','每次最多0.60点（累计上限0.64点）'],
    ['绝对专注',25,'+2%（上限12%）','+7%（上限42%）'],
    ['受击反馈',30,'0.10点（累计上限0.40点）','0.20点（累计上限1.60点）'],
    ['热血组合技',30,'+16%','+60%'],
    ['战歌起',30,'−4%','−17%'],
    ['高能时刻',25,'+6点','+27点'],
    ['小巧思',25,'−0.08点','−0.32点'],
    ['讨口子王',25,'3%','15%'],
    ['闪闪发光',30,'0.20点（累计上限0.40点）','0.53点（累计上限1.60点）']
  ]){
    fields.choose.value=name
    showCard()
    assert.equal(fields.cap.value,cap)
    const c=cards[name]
    assert.ok(fields.traitInfo.textContent.endsWith('（芯盒逻辑 0） · 常态 '+normal+' · '+c.kind+'胜出 '+win))
  }
  assert.equal(buffText('协同',5),'协同 +5 点')
  assert.equal(buffText('积极',2),'积极 +2 点')
  assert.equal(buffText('攻击',2.8),'攻击 +2.8%')
})

test('每种特性都能渲染两档数值，逻辑超出表格后取末值',()=>{
  let dynamic=0
  for(const c of Object.values(cards)){
    if(!c.trait)continue
    for(const logic of [0,1,49,50,235,1199,1200,2800,2999,3000]){
      const text=traitText(c,logic)
      assert.doesNotMatch(text,/NaN|undefined|[{}]/)
      assert.match(text,/常态 .*\d.*胜出 .*\d/)
    }
    assert.equal(traitText(c,9000).replace('9000','3000'),traitText(c,3000))
    if(traitText(c,0)!==traitText(c,3000))dynamic++
  }
  assert.equal(dynamic,43)
})
test('切换目标和重算保留本局最高星，不沿用综合评分的最优标记',()=>{
  const mix={total:89,unlock:[2],people:[{index:0,pos:0}],cards:{2:{code:'钢铁意志@3'}},
    parts:{traits:15},optimal:true}
  const low={total:80,unlock:[]}
  rememberResult('mix',mix)
  assert.equal(cache.star.optimal,false)
  assert.equal(cache.star.parts,null)
  assert.deepEqual(JSON.parse(JSON.stringify(solveInput().starHint)),{
    units:[[0,0]],cards:[[2,'钢铁意志@3']],unlock:[2]
  })
  assert.equal(rememberResult('star',low).total,89)
  assert.equal(cache.mix,mix)
  assert.equal(mix.parts.traits,15)
  const better={total:94,unlock:[2]}
  assert.equal(rememberResult('star',better),better)
  rememberResult('mix',{...mix,total:95})
  assert.equal(cache.star.total,95)
  rememberResult('star',{total:95,unlock:[]})
  assert.equal(cache.star.unlock.length,0)
})

test('逐一复核已记录逻辑的样本，覆盖档间插值、整数截断和独立封顶',()=>{
  const show=(name,logic)=>traitText(cards[name],logic)
  assert.match(show('讨口子王',500),/前3回合.*常态 3\.7% · 闪避胜出 17\.5%/)
  assert.match(show('不内耗',0),/格挡胜出 \+28%.*53\.3%.*再补满/)
  for(const [logic,a,b] of [[0,6,26.7],[157,7.2,28],[173,7.3,28.1],[235,7.8,28.6],[415,9.1,30.1],[3000,15,50]]){
    assert.ok(show('限流',logic).endsWith('常态 −'+a+'% · 破招胜出 −'+b+'%'))
  }
  assert.match(show('正面压制',200),/常态 −1.5%（最多7.5%） · 会心胜出 −5.1%（最多25.5%）/)
  assert.match(show('奖池叠加',200),/常态 \+25，会心后重置 · 会心胜出 \+28，永久有效/)
  assert.match(show('掌控节奏',200),/常态 \+18点 · 闪避胜出 \+47点/)
  assert.match(show('逃跑路线',0),/常态 \+400，闪避1次后消失 · 闪避胜出 \+1500，闪避1次后消失/)
  assert.match(show('逃跑路线',199),/闪避1次/)
  assert.match(show('逃跑路线',200),/闪避2次/)
  assert.match(show('逃跑路线',900),/闪避3次/)
  assert.match(show('意念合一',235),/常态 \+154 · 会心胜出 \+528$/)
  assert.match(show('心之壁',0),/常态 120% · 格挡胜出 533\.3%$/)
  assert.match(show('心之壁',235),/常态 155\.2% · 格挡胜出 572\.5%$/)
  assert.match(show('心之壁',200),/常态 150% · 格挡胜出 566\.7%$/)
  assert.match(show('提前待机',450),/1\.6%.*15\.6%.*4%.*36\.7%/)
  assert.match(show('年功序列',450),/每200点\+1%（上限8%）/)
  assert.match(show('连吃带拿',450),/0\.10点.*0\.38点.*0\.20点.*0\.77点/)
  assert.match(show('灵活走位',450),/常态 \+3\.1% · 闪避胜出 \+9\.6%/)
  assert.match(show('钓鱼',569),/常态 −6\.8% · 格挡胜出 −18\.8%/)
  assert.match(show('限流',1200),/常态 −15% · 破招胜出 −36\.7%/)
})
