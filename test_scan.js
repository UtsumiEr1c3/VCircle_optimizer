// 用代号模拟三列卡栏，避免测试依赖真实截图或本地图标。
const {test}=require('node:test')
const assert=require('node:assert/strict')
const {readFileSync}=require('node:fs')
const {runInNewContext}=require('node:vm')
const {pattern,stitch,shopRows,mergeShop,unitStats,matchFace,quality}=runInNewContext(readFileSync('static/scan.js','utf8')+'\nCardScan')

test('商店按白底和价格条找完整行，忽略上下残行和空位',()=>{
  const width=573,height=717
  function scan(tops){
    const data=new Uint8ClampedArray(width*height*4)
    for(const top of tops){
      for(let y=Math.max(0,top);y<Math.min(height,top+232);y++){
        // 只画第三列，前两列留空。
        for(let x=394;x<573;x++)data.set(y-top<148?[255,255,255]:[172,112,255],(y*width+x)*4)
      }
    }
    return [...shopRows({width,height,getContext:()=>({getImageData:()=>({data})})})]
  }
  assert.deepEqual(scan([6,325,644]),[6,325])
  assert.deepEqual(scan([-219,100,419]),[100,419])
  assert.deepEqual(scan([-96,223,542]),[223])
  assert.deepEqual(scan([]),[])
})

test('翻页双向拼接九个货位，重复截图不追加，余额或重叠行有变时不拼接',()=>{
  const offers=[...'ABCDEFAGH'].map(name=>({name,price:60}))
  const top={pt:659,selected:0,offers:offers.slice(0,6)}
  const bottom={...top,offers:offers.slice(3)}
  for(const [a,b] of [[top,bottom],[bottom,top]]){
    const merged=mergeShop(a,b)
    assert.deepEqual(merged,offers)
    assert.deepEqual(mergeShop({...a,offers:merged},b),offers)
    assert.equal(mergeShop(a,a),null)
  }
  assert.equal(mergeShop(top,{...bottom,pt:599}),null)
  assert.equal(mergeShop(top,{...bottom,selected:60}),null)
  for(const item of [null,{name:'D',price:120},{name:'',price:60}]){
    assert.equal(mergeShop(top,{...bottom,offers:[item,...bottom.offers.slice(1)]}),null)
  }
})

test('将浮窗主数值按求解器的破招、格挡、会心、闪避顺序填入',()=>{
  const stats=unitStats([784,655,308,51,879,44,90,128,134])
  assert.deepEqual({...stats,base:[...stats.base]},{
    will:784,logic:655,sense:308,attack:51,pressure:879,base:[128,134,44,90]
  })
})

test('头像仅在匹配结果明确时预选名称',()=>{
  const faces=[['甲','0000'],['乙','8888'],['丙','ffff']]
  assert.equal(matchFace('8887',faces),'乙')
  assert.equal(matchFace('4444',faces),'')
  assert.equal(matchFace('8888',[...faces,['丁','8889']]),'')
  assert.equal(matchFace(null,faces),'')
  assert.equal(matchFace('8888',[]),'')
})

test('套用芯盒底纹时保留锁定、开放和禁用状态',()=>{
  assert.equal(pattern('OOTTLSSLX','STLOOTLTS'),'TTOOLSLSX')
  const sword='LLSLLL'+'LLLSLL'+'TOOOSL'+'LSOOLS'+'LLSLLL'+'LLLSLL'
  assert.equal(pattern(sword.replaceAll('S','L').replaceAll('T','O'),sword),sword)
})

test('两屏重叠三行，正反顺序和重复导入均保留 20 张',()=>{
  const all=[...'ABCDEF'+'GHIJKLMME'+'DJEEB']
  const top=all.slice(0,15),bottom=all.slice(6)
  for(const [a,b] of [[top,bottom],[bottom,top]]){
    const {slots,overlap}=stitch(a,b)
    assert.equal(overlap,9)
    assert.deepEqual(slots,all)
    assert.deepEqual(stitch(slots,a).slots,all)
    assert.deepEqual(stitch(slots,b).slots,all)
  }
})

test('不对齐、无重叠和重复排列不强行拼接',()=>{
  for(const [a,b] of [['ABCDE','CDEFG'],['ABCDEF','GHIJKL'],['ABCDDD','DDDEFG'],['ABCABCDEF','DEFABCABC']]){
    assert.equal(stitch([...a],[...b]),null)
  }
})

test('白底卡面可区分四种品质条，少量黄色星星不会覆盖紫条',()=>{
  for(const [color,cap] of [
    [[100,220,90],15],[[90,180,250],20],[[170,110,255],25],
    [[255,215,5],30],[[255,255,255],0]
  ]){
    const data=new Uint8ClampedArray(134*134*4).fill(255)
    for(let y=104;y<130;y++)for(let x=4;x<130;x++){
      data.set(cap===25&&x<42?[255,220,10]:color,4*(y*134+x))
    }
    const face={width:134,height:134,getContext:()=>({getImageData:()=>({data})})}
    assert.equal(quality(face),cap)
  }
})
