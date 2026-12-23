/**
 * Thin wrapper around window.pywebview.api with event dispatch support.
 */

const listeners = new Map();

window.__ergonDispatch = (event, payload) => {
  const cbs = listeners.get(event);
  if (!cbs) return;
  for (const cb of cbs) {
    try {
      cb(payload);
    } catch (err) {
      console.error(`Event listener error for ${event}:`, err);
    }
  }
};

export function onEvent(event, cb) {
  if (!listeners.has(event)) listeners.set(event, new Set());
  listeners.get(event).add(cb);
  return () => listeners.get(event)?.delete(cb);
}

export function waitForApi(timeoutMs = 5000) {
  if (window.pywebview && window.pywebview.api) {
    return Promise.resolve(window.pywebview.api);
  }
  return new Promise((resolve) => {
    let settled = false;
    const finish = (api) => {
      if (settled) return;
      settled = true;
      resolve(api);
    };
    window.addEventListener("pywebviewready", () => finish(window.pywebview.api), { once: true });
    setTimeout(() => {
      finish(window.pywebview?.api || null);
    }, timeoutMs);
  });
}

export function getApi() {
  return window.pywebview?.api || null;
}
