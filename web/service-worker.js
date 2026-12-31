"use strict";

importScripts("/local-cases.js");

const CACHE_NAME = "vetsense-shell-v4";
const OFFLINE_ASSETS = ["/app.js", "/local-cases.js", "/offline.html"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(OFFLINE_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys
        .filter((key) => key.startsWith("vetsense-shell-") && key !== CACHE_NAME)
        .map((key) => caches.delete(key))
    ))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) {
    return;
  }

  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match("/offline.html")));
    return;
  }

  if (OFFLINE_ASSETS.includes(url.pathname)) {
    event.respondWith(
      caches.match(request).then((cached) => cached || fetch(request))
    );
  }
});

self.addEventListener("sync", (event) => {
  if (event.tag !== "vetsense-case-sync") return;
  event.waitUntil(
    self.VetSenseLocalCases.syncPendingCases({ ignoreSchedule: true }).then((result) => {
      if (result.retryable) throw new Error("Case synchronization will be retried by the browser.");
    })
  );
});
