const CACHE='the-daily-cloud-v3.0.1';
const SHELL=['./','./index.html','./manifest.webmanifest','./icon-192.png','./icon-512.png'];
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith('the-daily-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(e.request.method!=='GET'||u.origin!==self.location.origin)return;
if(u.pathname.endsWith('/news.json'))return; // app handles prior news in local storage
if(e.request.mode==='navigate'||u.pathname.endsWith('/dictionary.json')){const key=e.request.mode==='navigate'?'./index.html':'./dictionary.json';e.respondWith(fetch(e.request).then(async r=>{if(r.ok){const c=await caches.open(CACHE);await c.put(key,r.clone())}return r}).catch(async()=>await caches.match(key)||new Response('Offline',{status:503})));return}
e.respondWith(caches.match(e.request).then(r=>r||fetch(e.request)))});
