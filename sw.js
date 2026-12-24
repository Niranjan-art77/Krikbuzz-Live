// Cache only the public app shell. Never cache authenticated actions or API responses.
const CACHE='krikbuzz-shell-v5';
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE).then(c=>c.addAll(['/','/icon.svg','/manifest.webmanifest','/icon-192.png','/icon-512.png'])).then(()=>self.skipWaiting())));
self.addEventListener('activate',event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('krikbuzz-shell-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',event=>{
 const u=new URL(event.request.url);
 if(event.request.method!=='GET'||u.origin!==self.location.origin)return;
 if(event.request.mode==='navigate'&&u.pathname==='/'){
  event.respondWith(fetch(event.request).catch(()=>caches.match('/')));
 }else if(['/icon.svg','/manifest.webmanifest','/icon-192.png','/icon-512.png'].includes(u.pathname)){
  event.respondWith(caches.match(event.request).then(res=>res||fetch(event.request)));
 }
});

self.addEventListener('push',event=>{
  let data={title:'Krikbuzz Live',body:'Wicket update',tag:'krikbuzz-wicket'};
  try{data={...data,...event.data.json()}}catch(e){}
  event.waitUntil(self.registration.showNotification(data.title,{body:data.body,tag:data.tag,icon:'/icon-192.png',badge:'/icon-192.png',data:{url:'/'}}));
});
self.addEventListener('notificationclick',event=>{
  event.notification.close();
  event.waitUntil(self.clients.matchAll({type:'window',includeUncontrolled:true}).then(windows=>{
    const existing=windows.find(w=>new URL(w.url).origin===self.location.origin);
    return existing?existing.focus():self.clients.openWindow('/');
  }));
});
