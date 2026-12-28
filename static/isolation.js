// 只给此项目同源的页面与 Worker 增加隔离头。模块导入由浏览器发起，单独缓存运行库脚本。
const runtimeRoot=new URL('runtime/',self.registration.scope).href
self.addEventListener('install',event=>event.waitUntil(self.skipWaiting()))
self.addEventListener('activate',event=>event.waitUntil(self.clients.claim()))
self.addEventListener('fetch',event=>{
  const request=event.request
  if(!request.url.startsWith(self.registration.scope))return
  const name=request.url.slice(runtimeRoot.length)
  const script=request.url.startsWith(runtimeRoot)&&name.endsWith('js')&&Object.hasOwn(runtimeFiles,name)
  const isolate=['document','worker','sharedworker'].includes(request.destination)
  if(!script&&!isolate)return
  event.respondWith((async()=>{
    const response=script?await runtimeResponse(runtimeRoot,name):await fetch(request)
    if(!isolate||!response.ok)return response
    const headers=new Headers(response.headers)
    headers.set('Cross-Origin-Opener-Policy','same-origin')
    headers.set('Cross-Origin-Embedder-Policy','require-corp')
    return new Response(response.body,{status:response.status,statusText:response.statusText,headers})
  })())
})
