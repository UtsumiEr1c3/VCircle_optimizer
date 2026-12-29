import {loadPyodide} from '../runtime/pyodide.mjs'

// 只接管运行库通过 fetch 读取的数据文件。禁用 Service Worker 时仍能缓存大文件。
const runtimeRoot=new URL('../runtime/',self.location.href).href
const pythonFiles=['pyodide.asm.wasm','stdlib.bin','pyodide-lock.json']
const loaded={}
let lastUpdate=0
self.fetch=(input,options)=>{
  const url=new URL(input instanceof Request?input.url:input,self.location.href).href
  const name=url.slice(runtimeRoot.length)
  if(!url.startsWith(runtimeRoot)||!Object.hasOwn(runtimeFiles,name)||name.endsWith('js'))
    return networkFetch(input,options)
  const files=pythonFiles.includes(name)?pythonFiles:[name]
  const total=files.reduce((sum,file)=>sum+runtimeFiles[file][0],0)
  return runtimeResponse(runtimeRoot,name,(bytes,fromCache)=>{
    loaded[name]={bytes,fromCache}
    const now=performance.now()
    if(bytes&&bytes<runtimeFiles[name][0]&&now-lastUpdate<120)return
    lastUpdate=now
    const done=files.reduce((sum,file)=>sum+(loaded[file]?.bytes||0),0)
    const cached=files.every(file=>loaded[file]?.fromCache)
    self.postMessage({progress:true,label:files===pythonFiles?'Python 基础库':'CP-SAT 求解器',
      done,total,cached})
  }).catch(err=>{
    if(err.name==='AbortError')self.postMessage({timeout:true})
    throw err
  })
}

let python,cp
async function init(){
  const py=await loadPyodide({indexURL:runtimeRoot,stdLibURL:runtimeRoot+'stdlib.bin'})
  self.postMessage({progress:true,label:'正在加载规则和卡表…'})
  await Promise.all(['rules.py','placement_search.py','solver.py','shop.py','cards.json','units.json'].map(async name=>{
    const response=await fetch('../'+name)
    if(!response.ok)throw Error('Cannot load '+name)
    py.FS.writeFile(name,await response.text())
  }))
  py.runPython(`
import json
from solver import solve_shared, solve_browser
from shop import recommend_shop
from pyodide.ffi import JsException

async def calculate(payload, threads):
    d = json.loads(payload)
    try:
        if "shop" in d:
            result = recommend_shop(d)
        elif threads:
            import cp_model_wasm
            result = await solve_shared(d, cp_model_wasm, threads)
        else:
            result = solve_browser(d)
        return json.dumps(result)
    except JsException as exc:
        return json.dumps({"runtimeError": str(exc)})
    except ValueError as exc:
        return json.dumps({"error": str(exc)})
`)
  return py
}

async function initCp(numWorkers){
  const response=await fetch('../cp_model_wasm.py')
  if(!response.ok)throw Error('Cannot load cp_model_wasm.py')
  python.FS.writeFile('cp_model_wasm.py',await response.text())
  const {CpSat}=await import('../runtime/ortools/browser/cp-sat.js')
  // 提前加载 WASM，避免首次下载占用综合模式的六段搜索预算。
  await CpSat.solveProto(new Uint8Array(),{executor:'direct',numWorkers,maxTimeInSeconds:0.05})
  return CpSat
}

self.solveCp=async(model,numWorkers,maxTimeInSeconds,cpModelPresolve)=>{
  const bytes=await cp.createModel(model)
  const {response:r}=await cp.solveProto(bytes,{executor:'direct',numWorkers,maxTimeInSeconds,cpModelPresolve})
  if(!r)throw Error('No CP-SAT response')
  return {status:r.status??'UNKNOWN',solution:r.solution??[],bound:r.bestObjectiveBound??0,
    wall:r.wallTime??0,info:r.solutionInfo??''}
}

self.onmessage=async({data:{input,threads}})=>{
  try{
    python??=await init()
    self.postMessage('ready')
    if(threads&&!input.shop){
      try{cp??=await initCp(threads)}
      catch(err){self.postMessage({runtimeError:String(err)});return}
    }
    self.postMessage('search')
    python.globals.set('payload',JSON.stringify(input))
    python.globals.set('threads',threads)
    const result=await python.runPythonAsync('await calculate(payload, threads)')
    self.postMessage(JSON.parse(result))
  }catch(err){
    console.error('Browser solver failed',err)
    self.postMessage({error:python?'计算出错，请检查输入或使用本机版。':'运行库加载失败，请检查网络后重试。'})
  }
}
