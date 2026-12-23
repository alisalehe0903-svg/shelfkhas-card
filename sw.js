// minimal service worker: lets the catalog be installed; always uses the network (no caching, so updates show immediately)
self.addEventListener('install',function(){self.skipWaiting();});
self.addEventListener('activate',function(e){e.waitUntil(self.clients.claim());});
self.addEventListener('fetch',function(e){});
