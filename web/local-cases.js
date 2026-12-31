"use strict";

(() => {
  const DATABASE_NAME = "vetsense-local-cases";
  const STORE_NAME = "cases";
  const DATABASE_VERSION = 1;
  const SYNC_TAG = "vetsense-case-sync";
  const BASE_RETRY_MS = 5000;
  const MAX_RETRY_MS = 60 * 60 * 1000;
  const objectUrls = new Set();
  const inFlight = new Set();
  let retryTimer = null;

  function openDatabase() {
    return new Promise((resolve, reject) => {
      if (!("indexedDB" in globalThis)) {
        reject(new Error("This browser does not support local case storage."));
        return;
      }
      const request = globalThis.indexedDB.open(DATABASE_NAME, DATABASE_VERSION);
      request.onupgradeneeded = () => {
        const database = request.result;
        if (!database.objectStoreNames.contains(STORE_NAME)) {
          const store = database.createObjectStore(STORE_NAME, { keyPath: "id" });
          store.createIndex("createdAt", "createdAt", { unique: false });
        }
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error || new Error("Could not open local case storage."));
      request.onblocked = () => reject(new Error("Close another VetSense tab and try again."));
    });
  }

  function transact(mode, action) {
    return openDatabase().then((database) => new Promise((resolve, reject) => {
      let result;
      let failed = false;
      const transaction = database.transaction(STORE_NAME, mode);
      const store = transaction.objectStore(STORE_NAME);
      transaction.oncomplete = () => {
        database.close();
        if (!failed) resolve(result);
      };
      transaction.onerror = () => {
        failed = true;
        database.close();
        reject(transaction.error || new Error("Local case storage failed."));
      };
      transaction.onabort = () => {
        failed = true;
        database.close();
        reject(transaction.error || new Error("Local case storage was interrupted."));
      };
      try {
        result = action(store);
      } catch (error) {
        failed = true;
        database.close();
        reject(error);
      }
    }));
  }

  async function save(record) {
    await transact("readwrite", (store) => store.put(record));
  }

  async function update(id, changes) {
    await transact("readwrite", (store) => new Promise((resolve, reject) => {
      const request = store.get(id);
      request.onsuccess = () => {
        if (!request.result) {
          resolve(null);
          return;
        }
        const putRequest = store.put({ ...request.result, ...changes });
        putRequest.onsuccess = () => resolve(putRequest.result);
        putRequest.onerror = () => reject(putRequest.error);
      };
      request.onerror = () => reject(request.error || new Error("Could not update the saved case."));
    }));
  }

  async function list() {
    return transact("readonly", (store) => new Promise((resolve, reject) => {
      const request = store.getAll();
      request.onsuccess = () => resolve(request.result.sort((a, b) => b.createdAt - a.createdAt));
      request.onerror = () => reject(request.error || new Error("Could not read saved cases."));
    }));
  }

  async function remove(id) {
    await transact("readwrite", (store) => store.delete(id));
  }

  function createId() {
    if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
    const bytes = new Uint8Array(16);
    globalThis.crypto.getRandomValues(bytes);
    return [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
  }

  function retryDelay(attemptCount) {
    const exponential = Math.min(MAX_RETRY_MS, BASE_RETRY_MS * (2 ** Math.min(attemptCount - 1, 10)));
    return Math.min(MAX_RETRY_MS, Math.round(exponential * (0.8 + Math.random() * 0.4)));
  }

  async function requestBackgroundSync() {
    const registrationPromise = globalThis.navigator?.serviceWorker?.ready;
    if (!registrationPromise) return;
    try {
      const registration = await registrationPromise;
      if (registration.sync) await registration.sync.register(SYNC_TAG);
    } catch (error) {
      console.info("Background case sync is unavailable; foreground retries remain enabled.", error);
    }
  }

  async function syncCase(record) {
    if (inFlight.has(record.id)) return { status: "already_syncing" };
    if (!(record.image instanceof Blob) || record.image.size === 0) {
      const message = "This case's saved photo is missing or empty. Its details remain saved; add the photo in a new case to send it.";
      await update(record.id, { status: "failed", lastError: message, nextAttemptAt: null });
      await render();
      return { status: "failed", acknowledgement: { error: message } };
    }
    inFlight.add(record.id);
    const attemptCount = (record.attemptCount || 0) + 1;
    const started = {
      status: "syncing",
      attemptCount,
      lastAttemptAt: Date.now(),
      lastError: null,
    };
    try {
      await update(record.id, started);
      await render();
      const payload = new FormData();
      payload.set("client_case_id", record.id);
      payload.set("animal_type", record.animalType);
      payload.set("visible_symptoms", record.visibleSymptoms);
      payload.set("affected_duration", record.affectedDuration);
      payload.set("consent_to_process", "yes");
      payload.set("consent_to_retain", "yes");
      payload.set("image", record.image, `case-${record.id}.image`);
      const response = await fetch(new URL("/api/sync", globalThis.location.origin), {
        method: "POST",
        body: payload,
        credentials: "same-origin",
      });
      let acknowledgement;
      try {
        acknowledgement = await response.json();
      } catch {
        acknowledgement = {};
      }
      if (response.status === 409) {
        await update(record.id, {
          status: "conflict",
          lastError: acknowledgement.error || "The server reported a case conflict.",
          nextAttemptAt: null,
        });
        return { status: "conflict", acknowledgement };
      }
      if (response.status >= 400 && response.status < 500 && ![408, 429].includes(response.status)) {
        await update(record.id, {
          status: "failed",
          lastError: acknowledgement.error || `The server rejected the case (${response.status}).`,
          nextAttemptAt: null,
        });
        return { status: "failed", acknowledgement };
      }
      if (!response.ok || acknowledgement.status !== "acknowledged") {
        throw new Error(acknowledgement.error || `The server returned ${response.status}.`);
      }
      await update(record.id, {
        status: "submitted_to_server",
        serverCaseReference: acknowledgement.case_reference,
        serverObservationId: acknowledgement.observation_id,
        lastError: null,
        nextAttemptAt: null,
      });
      return { status: "submitted_to_server", acknowledgement };
    } catch (error) {
      const delay = retryDelay(attemptCount);
      await update(record.id, {
        status: "waiting",
        lastError: error.message || "Network request failed.",
        nextAttemptAt: Date.now() + delay,
      });
      requestBackgroundSync();
      return { status: "waiting", error, nextAttemptAt: Date.now() + delay };
    } finally {
      inFlight.delete(record.id);
      await render();
      scheduleRetry();
    }
  }

  async function syncPendingCases({ ignoreSchedule = false } = {}) {
    const now = Date.now();
    const records = await list();
    let retryable = false;
    for (const record of records) {
      if (!["saved_locally", "waiting", "syncing"].includes(record.status)) continue;
      if (!ignoreSchedule && record.nextAttemptAt && record.nextAttemptAt > now) continue;
      const result = await syncCase(record);
      if (result.status === "waiting") retryable = true;
    }
    scheduleRetry();
    return { retryable };
  }

  async function scheduleRetry() {
    if (typeof window === "undefined") return;
    if (retryTimer !== null) window.clearTimeout(retryTimer);
    retryTimer = null;
    const records = await list().catch(() => []);
    const nextTime = records
      .filter((record) => record.status === "waiting" && record.nextAttemptAt)
      .reduce((earliest, record) => Math.min(earliest, record.nextAttemptAt), Infinity);
    if (Number.isFinite(nextTime)) {
      retryTimer = window.setTimeout(() => syncPendingCases(), Math.max(0, nextTime - Date.now()));
    }
  }

  function makeText(tag, value) {
    const node = document.createElement(tag);
    node.textContent = value;
    return node;
  }

  async function render() {
    if (typeof document === "undefined") return;
    const listNode = document.getElementById("local-case-list");
    const statusNode = document.getElementById("local-case-status");
    if (!listNode) return;
    for (const url of objectUrls) URL.revokeObjectURL(url);
    objectUrls.clear();
    listNode.replaceChildren();

    try {
      const records = await list();
      if (!records.length) {
        if (statusNode) statusNode.textContent = "No cases are saved in this browser.";
        return;
      }
      const statusLabels = {
        saved_locally: "Saved on this device; waiting to send.",
        syncing: "Sending to server…",
        waiting: "Saved on this device; automatic retry is scheduled.",
        submitted_to_server: "Server acknowledged this case; local copy retained.",
        failed: "Saved on this device; it needs attention before it can be sent.",
        conflict: "Saved on this device; server reported a conflict that needs attention.",
      };
      for (const record of records) {
        const article = document.createElement("article");
        article.className = "local-case";
        article.append(makeText("h3", `${record.animalType} · ${new Date(record.createdAt).toLocaleString()}`));
        article.append(makeText("p", statusLabels[record.status] || "Saved on this device."));
        if (record.serverCaseReference) article.append(makeText("p", `Server case reference: ${record.serverCaseReference}`));
        if (record.lastError) article.append(makeText("p", `Last sync message: ${record.lastError}`));
        article.append(makeText("p", `Observed changes: ${record.visibleSymptoms}`));
        article.append(makeText("p", `Duration: ${record.affectedDuration}`));
        if (record.image instanceof Blob) {
          const image = document.createElement("img");
          image.alt = "Photo saved with this local case";
          image.width = 180;
          image.src = URL.createObjectURL(record.image);
          objectUrls.add(image.src);
          article.append(image);
        }
        const deleteButton = document.createElement("button");
        deleteButton.type = "button";
        deleteButton.textContent = "Delete local copy";
        deleteButton.disabled = record.status === "syncing";
        deleteButton.addEventListener("click", async () => {
          if (!globalThis.confirm("Delete this case and photo from this browser? A copy already sent to the server will not be deleted.")) return;
          try {
            await remove(record.id);
            await render();
          } catch (error) {
            if (statusNode) statusNode.textContent = `Could not delete the local copy: ${error.message}`;
          }
        });
        article.append(deleteButton);
        listNode.append(article);
      }
      if (statusNode) statusNode.textContent = `${records.length} case${records.length === 1 ? "" : "s"} saved in this browser.`;
    } catch (error) {
      if (statusNode) statusNode.textContent = `Local case storage is unavailable: ${error.message}`;
    }
  }

  globalThis.VetSenseLocalCases = { createId, save, list, render, syncCase, syncPendingCases };
  if (typeof document !== "undefined") {
    document.addEventListener("DOMContentLoaded", () => {
      render().then(() => syncPendingCases());
      globalThis.addEventListener("online", () => syncPendingCases({ ignoreSchedule: true }));
    });
  }
})();
