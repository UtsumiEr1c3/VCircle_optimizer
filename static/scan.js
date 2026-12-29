// 在浏览器里读取像素。截图仅用于预览，匹配卡牌和机体时只保存图标或头像特征。
const CardScan = (() => {
  function canvas(w,h) {
    const c=document.createElement('canvas')
    c.width=w;c.height=h
    c.getContext('2d',{willReadFrequently:true})
    return c
  }

  // 先找顶部星数所在的黄色矩形，再用六列和六行的边缘微调格距，避开黑边和窗口偏移。
  function locate(src) {
    const factor=Math.min(1,1900/src.width)
    const c=canvas(Math.round(src.width*factor),Math.round(src.height*factor))
    const w=c.width,h=c.height,ctx=c.getContext('2d')
    ctx.drawImage(src,0,0,w,h)
    const rgba=ctx.getImageData(0,0,w,h).data
    const rows=new Uint32Array(h)
    const yellow=i=>rgba[i]>208 && rgba[i+1]>208 && rgba[i+2]<148 && Math.abs(rgba[i]-rgba[i+1])<28
    for(let i=0;i<rgba.length;i+=4) if(yellow(i)) rows[Math.floor(i/(w*4))]++
    const max=rows.reduce((a,b)=>Math.max(a,b),0)
    let top=0,bottom=0
    for(let y=0;y<h;y++){
      if(rows[y]<max*.42)continue
      let a=y
      while(y<h&&rows[y]>=max*.42)y++
      if(y-a>bottom-top){top=a;bottom=y}
    }
    const columns=[]
    for(let x=0;x<w;x++){
      let n=0
      for(let y=top;y<bottom;y++)if(yellow((y*w+x)*4))n++
      if(n>(bottom-top)*.32)columns.push(x)
    }
    const left=columns[0], width=columns.at(-1)+1-left
    let pitch=width*151/194
    const fail=()=>{throw Error('定位失败。请保留顶部黄色星数栏和完整的 6×6 盘面，关闭卡牌详情后再截一张。')}
    if(left===undefined||!Number.isFinite(pitch)||pitch<35||Math.abs((bottom-top)/pitch-.435)>.06)fail()
    const ox=left+.18*pitch,oy=top+.845*pitch
    if(ox+5.9*pitch>w||oy+5.9*pitch>h)fail()
    const xs=new Float32Array(w),ys=new Float32Array(h)
    for(let y=Math.max(1,Math.floor(oy));y<Math.min(h,oy+6*pitch);y++){
      for(let x=Math.max(1,Math.floor(ox));x<Math.min(w,ox+6*pitch);x++){
        const i=(y*w+x)*4+1
        xs[x]+=Math.min(40,Math.abs(rgba[i]-rgba[i-4]))
        ys[y]+=Math.min(40,Math.abs(rgba[i]-rgba[i-4*w]))
      }
    }
    function fit(v,start){
      let best=-1,first,step
      for(let j=-25;j<=25;j++){
        const s=pitch*(1+j/1000)
        for(let a=start-pitch*.045;a<=start+pitch*.045;a+=.5){
          let score=0
          for(let k=0;k<6;k++)for(const off of [.058,.942]){
            const i=Math.round(a+(k+off)*s)
            score+=(v[i]||0)+.45*((v[i-1]||0)+(v[i+1]||0))
          }
          if(score>best){best=score;first=a;step=s}
        }
      }
      if(best<pitch*320)fail()
      return [first,step]
    }
    const [x,sx]=fit(xs,ox),[y,sy]=fit(ys,oy)
    return {x:x*src.width/w,y:y*src.height/h,sx:sx*src.width/w,sy:sy*src.height/h}
  }

  // 所有识别区域转换为统一的网格坐标，便于比较不同分辨率的图标。
  function normalize(src,box){
    const c=canvas(1580,1070),ctx=c.getContext('2d',{willReadFrequently:true})
    ctx.drawImage(src,-151*box.x/box.sx,150-151*box.y/box.sy,151*src.width/box.sx,151*src.height/box.sy)
    return c
  }

  function crop(src,x,y,w,h){
    const c=canvas(w,h)
    c.getContext('2d').drawImage(src,-Math.round(x),-Math.round(y))
    return c
  }
  function pixels(c){
    return c.getContext('2d',{willReadFrequently:true}).getImageData(0,0,c.width,c.height).data
  }

  // 忽略左上特殊格角标、右上属性图标和底部文字。灰度分块允许少量缩放和动画高光。
  function icon(c){
    const a=pixels(c)
    let code=''
    for(let y=6;y<102;y+=6)for(let x=7;x<127;x+=6){
      if((x<43&&y<42-x*.75)||(x>=85&&y<48))continue
      let n=0
      for(let i=0;i<6;i++)for(let j=0;j<6;j++){
        const p=4*((y+j)*c.width+x+i)
        n+=Math.min(1,Math.max(0,(233-Math.min(a[p],a[p+1],a[p+2]))/164))
      }
      code+=Math.round(n*15/36).toString(16)
    }
    return code
  }

  function diff(a,b){
    if(a.length!==b.length)return 1
    let e=0
    for(let i=0;i<a.length;i++)e+=Math.abs(parseInt(a[i],16)-parseInt(b[i],16))
    return e/(a.length*15)
  }

  function quality(c){
    const a=pixels(c)
    const counts=[0,0,0,0]
    let white=0
    for(let y=3;y<130;y+=2)for(let x=4;x<130;x+=2){
      const p=4*(y*134+x),r=a[p],g=a[p+1],b=a[p+2]
      if(y<100&&Math.min(r,g,b)>216)white++
      if(y<103)continue
      if(g>r+48&&g>b+42&&g>135)counts[0]++
      else if(b>g+21&&g>r+23&&b>165)counts[1]++
      else if(b>r+29&&r>g+13&&b>160)counts[2]++
      else if(r>200&&g>130&&r>=g&&g>b+80)counts[3]++
    }
    const peak=Math.max(...counts)
    if(white<850)return null
    if(peak<125)return white>1600?0:null
    return 15+5*counts.indexOf(peak)
  }

  // 将文字前景收紧并归一化，匹配本机字体渲染的候选。缺乏把握时交给用户选择。
  function glyph(c,test,width=64,height=20){
    const a=pixels(c),ctx=c.getContext('2d')
    let l=c.width,r=-1,t=c.height,b=-1
    const mask=ctx.createImageData(c.width,c.height)
    for(let y=0;y<c.height;y++)for(let x=0;x<c.width;x++){
      const p=4*(y*c.width+x)
      if(!test(a[p],a[p+1],a[p+2]))continue
      mask.data[p+3]=255
      l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y)
    }
    if(r-l<2||b-t<4)return null
    ctx.putImageData(mask,0,0)
    const out=canvas(width,height),dst=out.getContext('2d')
    dst.imageSmoothingQuality='high'
    dst.drawImage(c,l,t,r-l+1,b-t+1,0,0,width,height)
    return pixels(out).filter((_,i)=>i%4===3)
  }
  const fonts=new Map()
  function printed(text,font,width){
    const k=width+':'+text+':'+font
    if(!fonts.has(k)){
      const c=canvas(190,50),ctx=c.getContext('2d')
      ctx.fillRect(0,0,c.width,c.height)
      ctx.fillStyle='white';ctx.font=font;ctx.fillText(text,3,38)
      fonts.set(k,glyph(c,r=>r>115,width))
    }
    return fonts.get(k)
  }
  function readText(mask,options,styles,width){
    if(!mask)return {}
    const scores=options.map(name=>{
      const loss=Math.min(...styles.map(font=>{
        const other=printed(name,font,width)
        if(!other)return 1
        let e=0,u=0,v=0
        for(let i=0;i<mask.length;i++){
          e+=mask[i]*other[i];u+=mask[i]**2;v+=other[i]**2
        }
        return 1-e/Math.sqrt(u*v||1)
      }))
      return {name,loss}
    }).sort((a,b)=>a.loss-b.loss)
    return {...scores[0],gap:scores[1].loss-scores[0].loss}
  }
  function label(c,names){
    const mask=glyph(crop(c,7,103,120,26),(r,g,b)=>r<133&&g<159&&b<183)
    return readText(mask,names,['24px "Microsoft YaHei"','24px SimHei','24px SimSun'],64)
  }
  function budget(c){
    const white=(r,g,b)=>Math.min(r,g,b)>188
    const styles=['900 30px Arial','bold 28px "Microsoft YaHei"','900 32px "Arial Black"']
    const numbers=Array.from({length:37},(_,i)=>String(i))
    const hit=readText(glyph(crop(c,828,34,44,41),white,36),numbers,styles,36)
    if(hit.loss<.26&&hit.gap>.018)return Number(hit.name)
    // 两位数整体字形相近时，分别复核十位和个位。
    if(hit.loss<.2&&hit.name.length===2){
      for(let i=0;i<2;i++){
        const digit=readText(glyph(crop(c,828+i*22,34,22,41),white,18),numbers.slice(0,10),styles,18)
        if(digit.name!==hit.name[i]||digit.loss>.2||digit.gap<.018)return null
      }
      return Number(hit.name)
    }
    return null
  }

  // 用格挡盾牌的顶边定位，再按会心、闪避和破招图标复核间距，不依赖窗口或盘面位置。
  function locateStats(a,w,h){
    const purple=i=>Math.abs(a[i]-184)<32&&Math.abs(a[i+1]-166)<32&&a[i+2]>195
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      if(!purple(4*(y*w+x)))continue
      const left=x
      while(x<w&&purple(4*(y*w+x)))x++
      const width=x-left,cx=(x+left)/2
      if(width<9||width>100||purple(4*((y-1)*w+Math.floor(cx))))continue
      let pink=0,top,bottom
      for(let j=Math.max(0,y-7*width);j<y-3*width;j++){
        for(let k=left;k<x;k++){
          const i=4*(j*w+k)
          if(a[i]>193&&a[i+1]<130&&a[i+2]>93&&a[i+2]<186){
            top??=j;bottom=j;pink++
          }
        }
      }
      if(pink<width*width*.12)continue
      const cy=(top+bottom+1)/2,s=(y-cy)/124
      if(Math.abs(width/s-26)>7||cy<455*s||cy+154*s>h||cx+194*s>w)continue
      let blue=0,yellow=0
      for(let j=Math.round(cy+30*s);j<cy+108*s;j++)for(let k=left;k<x;k++){
        const i=4*(j*w+k)
        if(j<cy+64*s&&a[i]<155&&a[i+1]>143&&a[i+2]>194)blue++
        if(j>cy+73*s&&a[i]>175&&a[i+1]>175&&a[i+2]<115)yellow++
      }
      if(blue>75*s*s&&yellow>70*s*s)return {cx,cy,s}
    }
    return null
  }

  // 只取绿色选框内头像的颜色分布，避开下方战力数字。
  function selectedFace(src,a,w,h,s){
    const green=(x,y)=>{
      const i=4*(y*w+x)
      return Math.abs(a[i]-160)<46&&a[i+1]>218&&Math.abs(a[i+2]-127)<49
    }
    const inset=Math.max(1,Math.round(2*s))
    for(let y=0;y<h-275*s;y+=Math.max(1,Math.floor(3*s)))for(let x=0;x<w;x++){
      if(!green(x,y))continue
      const left=x
      while(x<w&&green(x,y))x++
      const size=x-left
      if(Math.abs(size/s-297)>15||!green(left+inset,Math.round(y+size*.7))||!green(x-1-inset,Math.round(y+size*.7)))continue
      const face=canvas(150,150),ctx=face.getContext('2d')
      ctx.drawImage(src,left+size*.04,y+size*.03,size*.92,size*.92,0,0,150,150)
      const thumb=canvas(12,12),dst=thumb.getContext('2d')
      dst.imageSmoothingQuality='high'
      dst.drawImage(face,0,0,150,112,0,0,12,12)
      const code=Array.from(pixels(thumb).filter((_,i)=>i%4!==3),n=>(n>>4).toString(16)).join('')
      return {face,code}
    }
    return {}
  }

  // 养成数值位于白色括号内，其他主数值为黄色，绿色加成只保留在预览中。
  function statNumber(line,training){
    const a=pixels(line),columns=new Uint8Array(line.width)
    const ink=training?(r,g,b)=>Math.min(r,g,b)>147&&Math.max(r,g,b)-Math.min(r,g,b)<45:
      (r,g,b)=>r>148&&g>148&&r-b>20&&g-b>20
    for(let y=0;y<line.height;y++)for(let x=0;x<line.width;x++){
      const i=4*(y*line.width+x)
      if(ink(a[i],a[i+1],a[i+2]))columns[x]++
    }
    const parts=[]
    for(let x=0;x<columns.length;x++){
      if(!columns[x])continue
      const start=x
      while(columns[x])x++
      if(x-start>=3)parts.push([start,x-start])
    }
    if(training){parts.shift();parts.pop()}
    if(!parts.length||parts.length>4)return null
    let value=''
    for(const [x,w] of parts){
      if(w<5||w>18)return null
      const mask=glyph(crop(line,x,0,w,line.height),ink,16)
      const hit=readText(mask,[...'0123456789'],['30px Arial','30px "Microsoft YaHei"','30px sans-serif'],16)
      if(!(hit.loss<.29&&hit.gap>.012))return null
      value+=hit.name
    }
    return Number(value)
  }

  function unit(src){
    const w=src.width,h=src.height,c=canvas(w,h)
    c.getContext('2d').drawImage(src,0,0)
    const a=pixels(c),pos=locateStats(a,w,h)
    if(!pos)return null
    const {cx,cy,s}=pos
    const rows=[-421,-383,-345,-231,-193,-1,45,91,137].map((dy,i)=>{
      const line=canvas(310,36)
      line.getContext('2d').drawImage(src,cx-24*s,cy+(dy-18)*s,310*s,36*s,0,0,310,36)
      const start=i<3?128:i<5?94:137
      return {line,value:statNumber(crop(line,start,0,i<3?145:108,36),i<3)}
    })
    return {rows,...selectedFace(src,a,w,h,s)}
  }

  // 机体头像的一角也可能具有白底和蓝色色条。以跨两格的绿色外框识别整个遮挡区。
  function mechCells(c){
    const a=pixels(c),cells=new Set()
    function green(x,y){
      const p=4*(y*c.width+x)
      return a[p+1]>215&&a[p+1]-a[p]>38&&a[p+1]-a[p+2]>55
    }
    for(let p=0;p<30;p++){
      if(p%6===5)continue
      const x=p%6*151,y=150+Math.floor(p/6)*151
      const hits=[0,0,0,0]
      for(let j=12;j<290;j+=6)for(let i=0;i<12;i++){
        hits[0]+=green(x+i,y+j)
        hits[1]+=green(x+301-i,y+j)
        hits[2]+=green(x+j,y+i)
        hits[3]+=green(x+j,y+301-i)
      }
      if(hits.every(n=>n>100))for(const offset of [0,1,6,7])cells.add(p+offset)
    }
    return cells
  }

  // 价格和交易栏按字符切分，要求识别到 PT 后缀，不按品质猜测售价。
  function readPT(line,light){
    const ink=light?(r,g,b)=>Math.min(r,g,b)>145:(r,g,b)=>r<120&&g<135&&b<164
    const a=pixels(line),columns=new Uint8Array(line.width)
    for(let i=0;i<a.length;i+=4)if(ink(a[i],a[i+1],a[i+2]))columns[i/4%line.width]=1
    let text=''
    for(let x=0;x<columns.length;x++){
      if(!columns[x])continue
      const l=x
      while(columns[x])x++
      if(x-l<2)continue
      const part=glyph(crop(line,l,0,x-l,line.height),ink,18)
      const hit=readText(part,[...'0123456789/PT'],['bold 28px Arial','bold 28px "Microsoft YaHei"','28px Arial'],18)
      if(!(hit.loss<.29&&hit.gap>.012))return ''
      text+=hit.name
    }
    return text
  }

  // 商店三列一起滚动。任意一列有完整白底和底部价格条即可定位这一行。
  function shopRows(area){
    const a=pixels(area),w=area.width,h=area.height
    const rows=[]
    for(let y=0;y+230<=h;y++){
      for(let col=0;col<3;col++){
        const start=(y*w+col*197)*4
        let white=0,color=0
        for(let x=6;x<173;x+=3){
          const p=start+x*4
          if(Math.min(a[p],a[p+1],a[p+2])>215)white++
          const q=p+220*w*4,r=a[q],g=a[q+1],b=a[q+2]
          if(Math.max(r,g,b)-Math.min(r,g,b)>55)color++
        }
        if(white<42||color<25)continue
        // 白底到名称条约 148 像素，略去上沿被截掉的残行。
        let end=0
        for(let x=6;x<173;x+=3){
          const p=start+(143*w+x)*4
          if(Math.min(a[p],a[p+1],a[p+2])>215)end++
        }
        if(end<20)continue
        rows.push(y)
        y+=229
        break
      }
    }
    return rows
  }

  function scanShop(src,box,identify){
    const {x,y,sx,sy}=box
    if(x<741*sx/151)return null
    function patch(dx,dy,w,h,width=w,height=h){
      const c=canvas(width,height)
      c.getContext('2d').drawImage(src,x+dx*sx/151,y+dy*sy/151,w*sx/151,h*sy/151,0,0,width,height)
      return c
    }
    // 买入页的绿色下划线，排除回收页。
    const tab=pixels(patch(-735,-8,270,24))
    let green=0
    for(let p=0;p<tab.length;p+=4)if(tab[p+1]>210&&tab[p+1]-tab[p]>35&&tab[p+1]-tab[p+2]>50)green++
    if(green<350)return null
    const offers=[]
    const rows=shopRows(patch(-741,90,573,717))
    for(const top of rows)for(let col=0;col<3;col++){
      const dx=-741+col*197,dy=90+top
      const face=patch(dx,dy,179,188,134,134),cap=quality(face)
      if(!cap){offers.push(null);continue}
      const text=readPT(patch(dx+8,dy+191,163,34),false)
      const price=/^[1-9]\d{0,5}PT$/.test(text)?parseInt(text,10):null
      offers.push({face,cap,name:identify(face,true).name,price})
    }
    if(!offers.some(Boolean))return null
    const line=patch(-522,836,341,39)
    const hit=/^(\d{1,6})\/(\d{1,6})PT$/.exec(readPT(line,true))
    return {offers,line,pt:hit?Number(hit[2]):null,selected:hit?Number(hit[1]):null}
  }

  function analyze(src,names,templates,learned,previous='',boxes=[]){
    const box=locate(src),c=normalize(src,box)
    const title=glyph(crop(c,205,32,170,43),(r,g,b)=>Math.min(r,g,b)>188)
    // Arial 的窄加号更接近「聚光灯++」标题，中文沿用系统回退字体。
    const hit=boxes.length>1?readText(title,boxes,['bold 30px "Microsoft YaHei"','bold 30px SimHei','bold 30px SimSun','bold 30px Arial'],64):{}
    const preset=hit.loss<.22&&hit.gap>.06?hit.name:''
    const seen=[],board=[],occupied=mechCells(c)
    function identify(face,side){
      const code=icon(face)
      let name='',best=.148,origin=''
      for(const [k,code2] of [...learned,...Object.entries(templates)]){
        if(!names.includes(k))continue
        const distance=diff(code,code2)
        if(distance<best){best=distance;name=k;origin='图标'}
        if(distance<.075)break
      }
      if(!name&&side){
        const text=label(face,names)
        if(text.loss<.26&&text.gap>.04){name=text.name;origin='字形待核'}
      }
      return {code,name,origin}
    }
    function card(face,cap,place,side,slot){
      seen.push({face,cap,place,...identify(face,side),side,slot})
    }
    for(let p=0;p<36;p++){
      const x=151*(p%6)+75.5,y=150+151*Math.floor(p/6)+75.5
      const face=crop(c,x-67,y-67,134,134),cap=quality(face),a=pixels(face)
      if(occupied.has(p)){
        board.push({state:['S','T'].includes(previous[p])?'T':'O',covered:true,face})
        continue
      }
      let tint=0,neutral=0,mid=0,edge=0,pink=0
      for(let j=0;j<134;j++)for(let i=0;i<134;i++){
        const z=(j*134+i)*4,r=a[z],g=a[z+1],b=a[z+2]
        if(i+j<50&&r>202&&r-g>24&&b-g>15)tint++
        if(i>8&&i<125&&j>9&&j<125&&Math.max(r,g,b)-Math.min(r,g,b)<19)neutral++
        if(j>=96&&j<106){
          if(i>=48&&i<86)mid+=g/380
          if((i>=10&&i<21)||(i>=113&&i<124))edge+=g/220
        }
        if(i<5&&b>160&&r>156&&b-g>16)pink++
      }
      const covered=cap===null&&(neutral<7000||(neutral<9400&&pink<25))
      const open=cap!==null||covered||edge>139
      const special=cap!==null?tint>190:covered?['S','T'].includes(previous[p]):edge-mid>8
      const state=open?(special?'T':'O'):(special?'S':'L')
      board.push({state,covered,face})
      if(cap!==null)card(face,cap,p,false)
    }
    // 右侧卡槽横向固定，纵向跟随滚动条。检测白底横带，再核验下方品质条。
    for(let col=0;col<3;col++){
      const x=Math.round((1065+157.6*col))
      const a=pixels(crop(c,x,202,134,771))
      let begin=-1,miss=0
      for(let y=0;y<778;y++){
        let count=0
        for(let i=0;i<134;i++){
          const z=4*(y*134+i)
          if(Math.min(a[z],a[z+1],a[z+2])>215)count++
        }
        if(count>=24){if(begin<0)begin=y;miss=0}
        else if(begin>=0&&++miss>5){
          if(y-begin>=94&&begin+131<=771){
            const face=crop(c,x,202+begin,134,134),cap=quality(face)
            const row=Math.floor(begin/153)
            if(cap!==null)card(face,cap,'右'+(col+1)+'列 · '+(row+1),true,row*3+col)
          }
          begin=-1
        }
      }
    }
    for(const a of seen.filter(q=>!q.name)){
      const similar=seen.find(q=>q.name&&diff(q.code,a.code)<.135)
      if(similar){a.name=similar.name;a.origin='同图标'}
    }
    const onBoard=seen.filter(a=>!a.side).length
    if(board.filter(a=>a.covered).length>15||board.every(a=>a.state==='L'))throw Error('画面不完整，请使用芯盒全屏截图。')
    return {board,seen,onBoard,budget:budget(c),box,preset,shop:scanShop(src,box,identify)}
  }
  // 版型仅决定底纹，解锁进度以截图或当前对局为准。
  function pattern(grid,layout){
    return [...grid].map((v,p)=>{
      if(v==='X')return v
      const special='ST'.includes(layout[p])
      return 'OT'.includes(v)?(special?'T':'O'):(special?'S':'L')
    }).join('')
  }
  // 只沿三列卡栏的整行滚动。重叠区必须完全一致，排列有歧义时不累加。
  function stitch(previous,current,key=v=>v){
    if(!previous.length||!current.length)return null
    let match=null
    for(let offset=3-Math.floor(current.length/3)*3;offset<=previous.length-3;offset+=3){
      const start=Math.max(0,offset),end=Math.min(previous.length,offset+current.length)
      const shared=previous.slice(start,end)
      if(!shared.every((item,i)=>key(item)===key(current[start-offset+i])))continue
      if(shared.length===current.length)return {slots:previous,overlap:shared.length}
      if(shared.length===previous.length)return {slots:current,overlap:shared.length}
      if(new Set(shared.map(key)).size<2)continue
      if(match)return null
      const slots=offset<0?current.slice(0,-offset).concat(previous):previous.concat(current.slice(shared.length))
      match={slots,overlap:shared.length}
    }
    return match
  }

  // 只拼接同一余额、未勾选商品且有整行重叠的货架。缺失的名称或价格不能作为匹配依据。
  function mergeShop(previous,current){
    if(current.pt==null||current.pt!==previous.pt||current.selected!==0)return null
    const key=item=>item?.name&&item.price?item.name+'@'+item.price:Symbol()
    const match=stitch(previous.offers,current.offers,key)
    return match&&match.slots.length>current.offers.length&&match.slots.length<=9?match.slots:null
  }
  // 机体属性浮窗与求解器使用的四项顺序不同。
  function unitStats([will,logic,sense,attack,pressure,critical,dodge,breakthrough,block]){
    return {will,logic,sense,attack,pressure,base:[breakthrough,block,critical,dodge]}
  }
  function matchFace(code,faces){
    if(!code)return ''
    const hits=faces.map(([name,saved])=>({name,d:diff(code,saved)})).sort((a,b)=>a.d-b.d)
    if(!hits.length||hits[0].d>.065||hits[1]&&hits[1].d-hits[0].d<.025)return ''
    return hits[0].name
  }
  return {analyze,quality,diff,label,stitch,shopRows,mergeShop,pattern,unit,unitStats,matchFace}
})()
