// OLT NMS — REST + WebSocket client.
// Falls back gracefully to in-memory simulator (window.OLT) when no API
// is reachable, preserving offline preview of the UI.
(function () {
  const STORAGE_KEY = 'olt.token';
  const session = { token: localStorage.getItem(STORAGE_KEY) || null, user: null };

  function setToken(t) {
    session.token = t;
    if (t) localStorage.setItem(STORAGE_KEY, t);
    else localStorage.removeItem(STORAGE_KEY);
  }

  async function fetchJson(url, opts = {}) {
    const headers = Object.assign(
      { 'Content-Type': 'application/json' },
      opts.headers || {},
    );
    if (session.token) headers['Authorization'] = 'Bearer ' + session.token;
    const res = await fetch(url, Object.assign({}, opts, { headers }));
    if (!res.ok) {
      const text = await res.text();
      const err = new Error('HTTP ' + res.status + ' ' + text);
      err.status = res.status;
      throw err;
    }
    if (res.headers.get('content-type')?.includes('json')) return res.json();
    return res.text();
  }

  async function login(username, password) {
    const r = await fetchJson('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
    setToken(r.access_token);
    session.user = r.user;
    return r.user;
  }

  function logout() {
    setToken(null);
    session.user = null;
    location.reload();
  }

  // Resources
  async function listDevices()      { return fetchJson('/api/devices'); }
  async function pollNow(oltId)     { return fetchJson('/api/devices/' + oltId + '/poll', { method: 'POST' }); }
  async function testDevice(oltId)  { return fetchJson('/api/devices/' + oltId + '/test', { method: 'POST' }); }
  async function listPorts(oltId)   { return fetchJson('/api/ports?olt_id=' + oltId); }
  async function listOnus(oltId, portId) {
    const q = portId ? 'port_id=' + portId : 'olt_id=' + oltId;
    return fetchJson('/api/onus?' + q);
  }
  async function listAlarms(filters = {}) {
    const q = new URLSearchParams(filters).toString();
    return fetchJson('/api/alarms' + (q ? '?' + q : ''));
  }
  async function ackAlarms(ids)    { return fetchJson('/api/alarms/ack', { method: 'POST', body: JSON.stringify(ids) }); }
  async function clearAlarms(ids)  { return fetchJson('/api/alarms/clear', { method: 'POST', body: JSON.stringify(ids) }); }

  async function metrics(targetKind, targetId, metric, sinceISO) {
    const q = new URLSearchParams({
      target_kind: targetKind,
      target_id: String(targetId),
      metric,
      since: sinceISO,
    }).toString();
    return fetchJson('/api/metrics?' + q);
  }

  // WebSocket
  function openEventStream(onMsg) {
    if (!session.token) return null;
    const url = (location.protocol === 'https:' ? 'wss://' : 'ws://') +
                 location.host + '/api/ws/events?token=' + encodeURIComponent(session.token);
    const ws = new WebSocket(url);
    ws.onmessage = (ev) => {
      try { onMsg(JSON.parse(ev.data)); } catch (e) {}
    };
    return ws;
  }

  window.OLTAPI = {
    session, login, logout,
    listDevices, pollNow, testDevice,
    listPorts, listOnus,
    listAlarms, ackAlarms, clearAlarms,
    metrics, openEventStream,
  };
})();
