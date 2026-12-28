// 构建时将本文件和运行库清单放入两个 Worker。缓存只覆盖清单内的发布文件。
const networkFetch=self.fetch.bind(self)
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
    const reader=response.body.getReader(),bytes=new Uint8Array(size)
    let offset=0
    while(true){
      const {done,value}=await reader.read()
      if(done)break
      reset()
      bytes.set(value,offset)
      offset+=value.length
      progress?.(offset,false)
    }
    if(offset!==size)throw Error('Runtime size mismatch: '+name)
    if(self.crypto?.subtle){
      const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))
      if(Array.from(digest,b=>b.toString(16).padStart(2,'0')).join('')!==hash)
        throw Error('Runtime checksum mismatch: '+name)
    }
    const type=name.endsWith('.wasm')?'application/wasm':name.endsWith('js')?'text/javascript':'application/octet-stream'
    const result=new Response(bytes,{headers:{'Content-Type':type,'X-Runtime-Hash':hash}})
    if(cache)try{await cache.put(url,result.clone())}
    catch(err){console.warn('Runtime cache write failed',err)}
    return result
  }finally{clearTimeout(timer)}
}
