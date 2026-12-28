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
let threads=window.crossOriginIsolated&&typeof SharedArrayBuffer==='function'
  ?Math.min(mobile?4:6,Math.max(1,cores-1)):1
let worker
window.solveInBrowser=(input,onProgress=()=>{})=>new Promise((resolve,reject)=>{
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
        resolve({error:'基础库'+(timeout?'加载超时':'加载失败')+'，试摆也需要它。请换网络后重新计算，或使用本机版。'})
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
        onProgress({threads,label:threads?'正在加载 CP-SAT 求解器…':fallback||'正在准备试摆…'})
      }else if(data==='search'){
        stage='search'
        watch(input.seconds*1000+60000)
        const label=threads?'浏览器 CP-SAT · '+threads+' 线程':fallback||'正在试摆'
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
})
