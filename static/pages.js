// Pages 无法直接配置 COOP/COEP。首次接管后只刷新一次，避免输入后再刷新。
async function isolate(){
  if(!isSecureContext||!navigator.serviceWorker||window!==top)return
  const key='isolation:'+new URL('./',location.href).pathname
  const active=navigator.serviceWorker.controller
  if(active||sessionStorage.getItem(key))return
  if(crossOriginIsolated){
    await navigator.serviceWorker.register('./isolation.js')
    return
  }
  document.body.inert=true
  const timer=setTimeout(()=>{document.body.inert=false},3000)
  try{
    await navigator.serviceWorker.register('./isolation.js')
    await navigator.serviceWorker.ready
    if(document.body.inert){
      sessionStorage.setItem(key,'1')
      location.reload()
    }
  }finally{
    clearTimeout(timer)
    document.body.inert=false
  }
}
isolate().catch(err=>console.warn('Cross-origin isolation unavailable, using one thread',err))

// Pyodide 与 CP-SAT 留在后台线程，故障时丢弃可能损坏的 WASM 实例。
const cores=navigator.hardwareConcurrency||2
const mobile=navigator.userAgentData?.mobile||/Android|iPhone|iPad/.test(navigator.userAgent)
const preferredThreads=window.crossOriginIsolated&&typeof SharedArrayBuffer==='function'
  ?Math.min(mobile?4:6,Math.max(1,cores-1)):1
let worker,threads=preferredThreads
const importRuntime=document.getElementById('importRuntime')
const runtimeZip=document.getElementById('runtimeZip')
const runtimeNote=document.getElementById('runtimeNote')
const runtimeRoot=new URL('runtime/',location.href).href

// 只读取构建脚本生成的普通 ZIP。按站点清单取文件，包内路径不能决定写入地址。
async function runtimeEntries(file){
  if(file.size<22||file.size>20*1024*1024)throw Error('Unexpected archive size')
  const end=new DataView(await file.slice(-22).arrayBuffer())
  const count=end.getUint16(10,true),directory=end.getUint32(16,true)
  if(end.getUint32(0,true)!==0x06054b50||directory+end.getUint32(12,true)!==file.size-22||
     count!==Object.keys(runtimeFiles).length+2)throw Error('Unexpected ZIP directory')
  const entries=new Map()
  let pos=0
  for(let i=0;i<count;i++){
    const header=new DataView(await file.slice(pos,pos+30).arrayBuffer())
    if(header.getUint32(0,true)!==0x04034b50||header.getUint16(6,true)!==0||header.getUint16(8,true)!==8)
      throw Error('Unsupported ZIP entry')
    const length=header.getUint16(26,true)
    const path=await file.slice(pos+30,pos+30+length).text()
    const start=pos+30+length+header.getUint16(28,true)
    pos=start+header.getUint32(18,true)
    if(pos>directory)throw Error('Truncated ZIP entry')
    if(path==='runtime/ortools/LICENSE'||path==='runtime/SOURCES.txt')continue
    const name=path.slice('runtime/'.length)
    if(!path.startsWith('runtime/')||!Object.hasOwn(runtimeFiles,name)||entries.has(name)||
       header.getUint32(22,true)!==runtimeFiles[name][0])throw Error('Unexpected runtime entry')
    entries.set(name,file.slice(start,pos))
  }
  if(pos!==directory||entries.size!==Object.keys(runtimeFiles).length)throw Error('Incomplete runtime')
  return entries
}

function runtimeReady(){
  runtimeNote.textContent=navigator.serviceWorker?.controller
    ?'离线依赖已就绪，可直接计算。'
    :'已缓存运行库。当前浏览器仍需联网加载部分脚本。'
}

// 刷新后核对现有缓存。浏览器可能已回收文件，不能只看上次的导入记录。
async function checkRuntimeCache(){
  const cacheName='vcircle:'+runtimeRoot
  if(!self.caches||!await caches.has(cacheName))return
  const cache=await caches.open(cacheName)
  for(const [name,[,hash]] of Object.entries(runtimeFiles)){
    const hit=await cache.match(runtimeRoot+name)
    if(hit?.headers.get('X-Runtime-Hash')!==hash)return
  }
  if(!importRuntime.disabled)runtimeReady()
}

// 发布时浏览器可能仍在使用没有导入按钮的旧版 HTML，保留在线计算。
if(importRuntime){
  importRuntime.disabled=false
  checkRuntimeCache().catch(err=>console.warn('Runtime cache check failed',err))
  importRuntime.onclick=()=>runtimeZip.click()
  runtimeZip.onchange=importRuntimeZip
}
async function importRuntimeZip(){
  const file=runtimeZip.files[0],solve=document.getElementById('solve')
  runtimeZip.value=''
  if(!file||solve.disabled||importRuntime.disabled)return
  importRuntime.disabled=solve.disabled=true
  let failure='浏览器不支持离线导入，请用新版 Chrome 或 Safari 打开网页。'
  try{
    if(!isSecureContext||!self.caches||!crypto.subtle)throw Error('Secure storage unavailable')
    new DecompressionStream('deflate-raw')
    runtimeNote.textContent='正在检查依赖包…'
    failure='依赖包不完整或版本不匹配，请选择原始运行库 ZIP，无需解压。'
    const entries=await runtimeEntries(file)
    const storageError='缓存写入失败，请检查剩余空间和浏览器存储权限。'
    failure=storageError
    const cache=await caches.open('vcircle:'+runtimeRoot)
    let i=0
    for(const [name,part] of entries){
      runtimeNote.textContent='正在校验并保存依赖（'+(++i)+' / '+entries.size+'）…'
      failure='依赖文件校验失败，请重新下载与当前版本匹配的 ZIP。'
      const response=await readRuntime(name,part.stream().pipeThrough(new DecompressionStream('deflate-raw')))
      failure=storageError
      await cache.put(runtimeRoot+name,response)
    }
    // 上次下载失败可能已降级为试摆，导入成功后重新启动完整求解器。
    worker?.terminate()
    worker=null
    threads=preferredThreads
    const status=document.getElementById('status')
    if(status.classList.contains('error'))status.textContent=''
    runtimeReady()
  }catch(err){
    console.warn('Runtime import failed',err)
    runtimeNote.textContent=failure
  }finally{importRuntime.disabled=solve.disabled=false}
}

window.solveInBrowser=(input,onProgress=()=>{})=>new Promise((resolve,reject)=>{
  if(importRuntime)importRuntime.disabled=true
  let timer,fallback=''
  function attempt(){
    try{worker??=new Worker('static/worker.js',{type:'module'})}
    catch(err){reject(err);return}
    const current=worker
    let stage='python'
    function failed(err,timeout=false){
      if(worker!==current)return
      clearTimeout(timer)
      current.terminate()
      worker=null
      console.warn('Solver failed',stage,err)
      if(stage==='python'){
        resolve({error:'基础库'+(timeout?'加载超时':'加载失败')+'，试摆也需要它。请导入离线依赖包或换网络重试。'})
        return
      }
      if(!threads){resolve({error:'试摆超时或运行失败，请重试或使用本机版。'});return}
      threads=threads>1&&!(stage==='cp'&&timeout)?1:0
      fallback=threads?'多线程不可用，正在重试单线程':'CP-SAT '+(timeout?'超时':'不可用')+'，自动切换到试摆'
      attempt()
    }
    function watch(ms=75000){
      clearTimeout(timer)
      timer=setTimeout(()=>failed(Error('Solver timeout'),true),ms)
    }
    watch()
    onProgress({label:fallback||'正在准备 Python 基础库…'})
    current.onerror=err=>failed(err)
    current.onmessage=({data})=>{
      if(worker!==current)return
      if(data.timeout)failed(Error('Runtime download stalled'),true)
      else if(data.progress){
        watch()
        onProgress(data)
      }else if(data==='ready'){
        stage='cp'
        watch()
        onProgress({threads,label:input.shop?'正在准备商店试摆…':threads?'正在加载 CP-SAT 求解器…':fallback||'正在准备试摆…'})
      }else if(data==='search'){
        stage='search'
        watch(input.seconds*1000+60000)
        const label=input.shop?'正在比较购买组合':threads?'浏览器 CP-SAT · '+threads+' 线程':fallback||'正在试摆'
        onProgress({label:label+' · 搜索预算 '+input.seconds+' 秒'})
      }else if(data.runtimeError)failed(data.runtimeError)
      else{
        clearTimeout(timer)
        current.onerror=current.onmessage=null
        if(stage==='python'){current.terminate();worker=null}
        resolve(data)
      }
    }
    current.postMessage({input,threads})
  }
  attempt()
}).finally(()=>{if(importRuntime)importRuntime.disabled=false})
