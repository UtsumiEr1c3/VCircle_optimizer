// 构建时把运行库清单和本文件放入网页版及两个 Worker。
const networkFetch=self.fetch.bind(self)
async function readRuntime(name,stream,progress){
  const [size,hash]=runtimeFiles[name]
  const reader=stream.getReader(),bytes=new Uint8Array(size)
  let offset=0
  while(true){
    const {done,value}=await reader.read()
    if(done)break
    if(value.length>size-offset){
      await reader.cancel()
      throw Error('Runtime size exceeded: '+name)
    }
    bytes.set(value,offset)
    offset+=value.length
    progress?.(offset)
  }
  if(offset!==size)throw Error('Runtime size mismatch: '+name)
  if(self.crypto?.subtle){
    const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))
    if(Array.from(digest,b=>b.toString(16).padStart(2,'0')).join('')!==hash)
      throw Error('Runtime checksum mismatch: '+name)
  }
  const type=name.endsWith('.wasm')?'application/wasm':name.endsWith('js')?'text/javascript':'application/octet-stream'
  return new Response(bytes,{headers:{'Content-Type':type,'X-Runtime-Hash':hash}})
}

async function runtimeResponse(root,name,progress){
  const [size,hash]=runtimeFiles[name],url=root+name
  let cache
  try{
    cache=await caches.open('vcircle:'+root)
    const hit=await cache.match(url)
    if(hit?.headers.get('X-Runtime-Hash')===hash){
      progress?.(size,true)
      return hit
    }
  }catch(err){console.warn('Runtime cache unavailable',err)}

  const controller=new AbortController()
  let timer
  function reset(){
    clearTimeout(timer)
    timer=setTimeout(()=>controller.abort(),45000)
  }
  try{
    reset()
    progress?.(0,false)
    const response=await networkFetch(url,{credentials:'omit',signal:controller.signal})
    if(!response.ok)throw Error('Runtime HTTP '+response.status+' for '+name)
    const result=await readRuntime(name,response.body,offset=>{
      reset()
      progress?.(offset,false)
    })
    if(cache)try{await cache.put(url,result.clone())}
    catch(err){console.warn('Runtime cache write failed',err)}
    return result
  }finally{clearTimeout(timer)}
}
