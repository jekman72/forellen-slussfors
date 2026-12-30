// Keeps the welcome page on the iPad when the internet is down.
const C="k167-v1",QR="https://cdnjs.cloudflare.com/ajax/libs/qrcode-generator/1.4.4/qrcode.min.js";
self.addEventListener("install",e=>{self.skipWaiting();e.waitUntil(caches.open(C).then(c=>c.addAll(["./","manifest.webmanifest","icon.png",new Request(QR,{mode:"cors",credentials:"omit"})])))});
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x.startsWith("k167-")&&x!==C).map(x=>caches.delete(x)))).then(()=>self.clients.claim())));
async function page(req){
  const c=await caches.open(C),a=new AbortController(),t=setTimeout(()=>a.abort(),5000);
  try{const r=await fetch(req.url,{signal:a.signal,cache:"no-store"});const b=await r.clone().text();
    if(!r.ok||r.redirected||!b.includes("Kåbdalis 167</title>"))throw 0;  // e.g. a Wi-Fi login page
    c.put("./",r.clone());return r}
  catch(e){return (await c.match("./"))||Response.error()}
  finally{clearTimeout(t)}}
self.addEventListener("fetch",e=>{const u=e.request.url;
  if(e.request.mode==="navigate")e.respondWith(page(e.request));
  else if(u===QR||/\/(icon\.png|manifest\.webmanifest)$/.test(u))e.respondWith(caches.match(u).then(r=>r||fetch(e.request)))});
