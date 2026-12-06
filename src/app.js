// ---------------------------------------------------------------------------
// OLT monitoring console - view logic.
// Reads from window.OLT (data.js) and renders into index.html.
// Optional live mode: if window.OLTAPI.session.token is set, fetches from
// the backend REST API and falls back to the simulator only on network errors.
// ---------------------------------------------------------------------------
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

// Live mode flag — set once auth succeeds and /api/devices is reachable.
let LIVE = false;

async function apiOk() {
  if (LIVE) return true;
  try {
    await window.OLTAPI.listDevices();
    LIVE = true;
    $('#conn').textContent = 'API';
    return true;
  } catch (e) {
    LIVE = false;
    return false;
  }
}

function fmtTime(t) {
  const d = new Date(t);
  return d.toLocaleTimeString([], { hour12: false }) + ' ' +
         d.toLocaleDateString([], { month: 'short', day: 'numeric' });
}
function fmtDuration(ms) {
  const s = Math.floor(ms / 1000);
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s/60)}m`;
  if (s < 86400) return `${Math.floor(s/3600)}h`;
  return `${Math.floor(s/86400)}d`;
}

// ---------------------------------------------------------------------------
// Tabs
// ---------------------------------------------------------------------------
function setView(name) {
  $$('.tab').forEach(t => t.classList.toggle('active', t.dataset.view === name));
  $$('.page').forEach(p => p.classList.toggle('hidden', p.dataset.page !== name));
  if (name === 'overview') renderOverview();
  if (name === 'devices')  renderDevices();
  if (name === 'ports')    renderPorts();
  if (name === 'onus')     renderOnus();
  if (name === 'alarms')   renderAlarms();
  if (name === 'topology') renderTopology();
}
$$('.tab').forEach(t => t.addEventListener('click', () => setView(t.dataset.view)));

// ---------------------------------------------------------------------------
// Clock & status
// ---------------------------------------------------------------------------
function updateClock() { $('#clock').textContent = new Date().toLocaleString([], { hour12: false }); }
updateClock(); setInterval(updateClock, 1000);

// ---------------------------------------------------------------------------
// Overview
// ---------------------------------------------------------------------------
function renderOverview() {
  const olts = OLT.fleet;
  const portTot = OLT.totalPorts();
  const portUp  = OLT.activePorts();
  const onuTot  = OLT.totalOnus();
  const onuOn   = OLT.onlineOnus();
  const alAct   = OLT.activeAlarms();

  $('#kpi-olts').textContent  = olts.length;
  $('#kpi-olts-sub').textContent  = `${olts.filter(o => o.uplink.state === 'up').length} uplink up`;
  $('#kpi-ports').textContent = portUp;
  $('#kpi-ports-sub').textContent = `${portTot} total`;
  $('#kpi-onus').textContent  = onuOn;
  $('#kpi-onus-sub').textContent  = `${onuTot} registered`;
  const onPct = onuTot ? Math.round(100 * onuOn / onuTot) : 0;
  $('#kpi-online').textContent = onPct + '%';
  $('#kpi-online-sub').textContent = `${onuOn}/${onuTot}`;
  $('#kpi-alarms').textContent = alAct.length;
  const crit = alAct.filter(a => a.severity === 'critical').length;
  $('#kpi-alarms-sub').textContent = crit ? `${crit} critical` : 'no critical';
  const gh = OLT.trafficHistory;
  const cur = gh.samples.at(-1)?.gbps || 0;
  $('#kpi-uplink').textContent = cur.toFixed(2) + ' Gbps';
  $('#kpi-uplink-sub').textContent = `cap ${gh.capacityGbps} Gbps`;

  renderHeatmap();
  renderThroughputChart();
  renderTopAlarms();
}

function renderHeatmap() {
  const el = $('#heatmap');
  el.innerHTML = '';
  // Limit to first 3 OLTs and first 6 service slots to keep DOM manageable.
  const olts = OLT.fleet.slice(0, 3);
  for (const olt of olts) {
    const row = document.createElement('div');
    row.className = 'hm-row';
    row.innerHTML = `<div class="hm-label">${olt.id}</div>`;
    const cells = document.createElement('div');
    cells.className = 'hm-cells';
    // Aggregate per slot top 16 ports average RX
    const slots = olt.slots.slice(0, 6);
    for (const slot of slots) {
      const bucket = document.createElement('div');
      bucket.className = 'cell ' + rxClass(slotAverageRx(slot));
      bucket.title = slotLabel(slot);
      bucket.style.cursor = 'default';
      bucket.textContent = '·';
      cells.appendChild(bucket);
    }
    // Pad to 16 cells per row visually
    while (cells.children.length < 16) {
      const pad = document.createElement('div');
      pad.className = 'cell down';
      pad.textContent = '';
      pad.style.background = 'transparent';
      pad.style.border = '1px dashed var(--line)';
      cells.appendChild(pad);
    }
    row.appendChild(cells);
    el.appendChild(row);
  }
}
function slotAverageRx(slot) {
  let sum = 0, n = 0;
  for (const p of slot.ports) {
    if (p.state === 'up') { sum += p.rx; n++; }
  }
  return n ? sum / n : -40;
}
function slotLabel(slot) { return `Slot ${slot.index} ${slot.label}`; }
function rxClass(rx) {
  if (rx === -40) return 'down';
  if (rx <= -30)  return 'bad';
  if (rx <= -27)  return 'warn';
  return 'good';
}

function renderThroughputChart() {
  const cv = $('#thrChart');
  const ctx = cv.getContext('2d');
  const dpr = window.devicePixelRatio || 1;
  const cssW = cv.clientWidth || 600;
  const cssH = 180;
  cv.width = cssW * dpr; cv.height = cssH * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, cssW, cssH);

  const samples = OLT.trafficHistory.samples;
  const cap = OLT.trafficHistory.capacityGbps || 1;
  // Axes
  ctx.strokeStyle = '#1f2a48'; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(40, 10); ctx.lineTo(40, cssH - 30); ctx.lineTo(cssW - 10, cssH - 30); ctx.stroke();

  ctx.fillStyle = '#8aa0c7'; ctx.font = '11px -apple-system, Segoe UI';
  // Y labels
  for (let i = 0; i <= 4; i++) {
    const y = 10 + (cssH - 40) * (i / 4);
    const v = cap - (cap * i / 4);
    ctx.fillText(v.toFixed(0) + 'G', 4, y + 4);
    ctx.strokeStyle = 'rgba(255,255,255,0.04)';
    ctx.beginPath(); ctx.moveTo(40, y); ctx.lineTo(cssW - 10, y); ctx.stroke();
  }
  // X labels (0..60s window)
  ctx.fillText('-60s', 40, cssH - 12);
  ctx.fillText('now', cssW - 30, cssH - 12);

  if (samples.length < 2) return;
  // Line
  const x0 = 40, x1 = cssW - 10;
  const yBase = cssH - 30;
  const plotH = cssH - 40;

  // Area
  const grad = ctx.createLinearGradient(0, 10, 0, yBase);
  grad.addColorStop(0, 'rgba(78,163,255,0.45)');
  grad.addColorStop(1, 'rgba(78,163,255,0.02)');
  ctx.fillStyle = grad;
  ctx.beginPath();
  samples.forEach((s, i) => {
    const x = x0 + (x1 - x0) * (i / (samples.length - 1));
    const y = yBase - plotH * (s.gbps / cap);
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.lineTo(x1, yBase); ctx.lineTo(x0, yBase); ctx.closePath(); ctx.fill();

  // Line stroke
  ctx.strokeStyle = '#4ea3ff'; ctx.lineWidth = 1.6;
  ctx.beginPath();
  samples.forEach((s, i) => {
    const x = x0 + (x1 - x0) * (i / (samples.length - 1));
    const y = yBase - plotH * (s.gbps / cap);
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.stroke();
}

function renderTopAlarms() {
  const tb = $('#topAlarmsTable tbody');
  tb.innerHTML = '';
  OLT.activeAlarms().slice(0, 8).forEach(a => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td>${fmtTime(a.time)}</td>
      <td>${a.olt}</td><td>${a.object}</td>
      <td><span class="sev ${a.severity}">${a.severity}</span></td>
      <td>${a.type} &middot; ${a.message}</td>`;
    tb.appendChild(tr);
  });
}

// ---------------------------------------------------------------------------
// Devices (chassis view)
// ---------------------------------------------------------------------------
function renderDevices() {
  const sel = $('#oltSelect');
  if (!sel.dataset.populated) {
    sel.innerHTML = OLT.fleet.map(o => `<option value="${o.id}">${o.id} (${o.site})</option>`).join('');
    sel.dataset.populated = '1';
    sel.addEventListener('change', renderDevices);
    $('#onlyOffline').addEventListener('change', renderDevices);
  }
  const olt = OLT.fleet.find(o => o.id === sel.value) || OLT.fleet[0];
  const onlyBad = $('#onlyOffline').checked;

  const host = $('#chassis');
  host.innerHTML = '';
  const frame = document.createElement('div');
  frame.className = 'frame';
  frame.innerHTML = `
    <div class="frame-head">
      <h2>${olt.id}</h2>
      <span class="meta">${olt.model} &middot; ${olt.vendor} &middot; SW ${olt.sw}</span>
      <span class="meta">IP ${olt.ip} &middot; Uplink ${olt.uplinkGbps} G (${olt.uplink.state})</span>
    </div>`;
  const slotRow = document.createElement('div'); slotRow.className = 'slot-row';
  frame.appendChild(slotRow);

  olt.slots.forEach(slot => {
    const anyIssue = slot.ports.some(p => p.state === 'down' || (p.state === 'up' && p.rx <= -27));
    if (onlyBad && !anyIssue) return;
    const div = document.createElement('div'); div.className = 'slot';
    const avgRx = slotAverageRx(slot).toFixed(1);
    div.innerHTML = `
      <div>
        <div class="slot-id">Slot ${slot.index}</div>
        <div class="slot-name">${slot.label}</div>
        <div class="muted">${slot.ports.length} ports &middot; avg RX ${avgRx} dBm</div>
      </div>
      <div class="slot-ports"></div>`;
    const portsEl = div.querySelector('.slot-ports');
    slot.ports.forEach(p => {
      const pill = document.createElement('div');
      let cls = 'port-pill ';
      if (p.state === 'down') cls += 'down';
      else if (p.state === 'empty') cls += 'up empty';
      else cls += 'up ' + rxClass(p.rx);
      pill.className = cls;
      pill.textContent = p.idx;
      pill.title = `${p.label}\nState ${p.state}\nTX ${p.tx} dBm\nRX ${p.rx} dBm\nONUs ${p.onus.length}`;
      portsEl.appendChild(pill);
    });
    slotRow.appendChild(div);
  });
  host.appendChild(frame);
}

// ---------------------------------------------------------------------------
// Ports table
// ---------------------------------------------------------------------------
function renderPorts() {
  const selO = $('#portOltSelect');
  const selS = $('#portSlotSelect');
  if (!selO.dataset.populated) {
    selO.innerHTML = OLT.fleet.map(o => `<option value="${o.id}">${o.id}</option>`).join('');
    selS.innerHTML = '';
    selO.addEventListener('change', () => { rebuildPortSlots(); renderPorts(); });
    selS.addEventListener('change', renderPorts);
    $('#onlyWarnPorts').addEventListener('change', renderPorts);
    selO.dataset.populated = '1';
  }
  rebuildPortSlots();
  const olt = OLT.fleet.find(o => o.id === selO.value) || OLT.fleet[0];
  const slotIdx = parseInt(selS.value, 10);
  const slot = olt.slots.find(s => s.index === slotIdx) || olt.slots[0];
  const warnOnly = $('#onlyWarnPorts').checked;

  const tb = $('#portsTable tbody'); tb.innerHTML = '';
  const ports = slot.ports.filter(p => !warnOnly || p.state !== 'up' || p.rx <= -27);
  ports.forEach(p => {
    const tr = document.createElement('tr');
    const status = p.state === 'up' ? rxClass(p.rx) : 'down';
    tr.innerHTML = `
      <td>${slot.index}</td>
      <td>${p.label}</td>
      <td><span class="state ${p.state === 'up' ? 'online' : p.state === 'down' ? 'offline' : 'degraded'}">${p.state}</span></td>
      <td>${p.onus.length}</td>
      <td>${p.tx}</td>
      <td>${p.rx}</td>
      <td>${p.distanceKm ?? '-'}</td>
      <td>
        <div class="bar"><div style="width:${Math.round((p.util||0)*100)}%"></div></div>
        <span class="muted">${Math.round((p.util||0)*100)}%</span>
      </td>
      <td><span class="sev ${status === 'bad' ? 'major' : status === 'warn' ? 'minor' : status === 'good' ? 'online' : 'offline'}">${status}</span></td>`;
    tb.appendChild(tr);
  });
}
function rebuildPortSlots() {
  const olt = OLT.fleet.find(o => o.id === $('#portOltSelect').value) || OLT.fleet[0];
  $('#portSlotSelect').innerHTML = olt.slots.map(s => `<option value="${s.index}">Slot ${s.index} (${s.label})</option>`).join('');
}

// ---------------------------------------------------------------------------
// ONUs
// ---------------------------------------------------------------------------
const ONU_PAGE_SIZE = 20;
let onuPage = 1;

function renderOnus() {
  const selO = $('#onuOltSelect');
  const selP = $('#onuPortSelect');
  if (!selO.dataset.populated) {
    selO.innerHTML = OLT.fleet.map(o => `<option value="${o.id}">${o.id}</option>`).join('');
    selP.innerHTML = '';
    selO.addEventListener('change', () => { rebuildOnuPorts(); onuPage = 1; renderOnus(); });
    selP.addEventListener('change', () => { onuPage = 1; renderOnus(); });
    $('#onuStatusSelect').addEventListener('change', () => { onuPage = 1; renderOnus(); });
    $('#onuSearch').addEventListener('input', () => { onuPage = 1; renderOnus(); });
    $('#onuPrev').addEventListener('click', () => { onuPage = Math.max(1, onuPage - 1); renderOnus(); });
    $('#onuNext').addEventListener('click', () => { onuPage = onuPage + 1; renderOnus(); });
    selO.dataset.populated = '1';
  }
  rebuildOnuPorts();
  const olt = OLT.fleet.find(o => o.id === selO.value) || OLT.fleet[0];
  const portKey = selP.value;
  let pool = [];
  if (portKey === '__all__') {
    for (const s of olt.slots) for (const p of s.ports) for (const o of p.onus) pool.push({ ...o, port: p.label });
  } else {
    // portKey is "slot|idx"
    const [slotIdx, portIdx] = portKey.split('|').map(Number);
    const slot = olt.slots.find(s => s.index === slotIdx);
    const port = slot && slot.ports.find(p => p.idx === portIdx);
    pool = port ? port.onus.map(o => ({ ...o, port: port.label })) : [];
  }
  const status = $('#onuStatusSelect').value;
  if (status) pool = pool.filter(o => o.status === status);
  const q = ($('#onuSearch').value || '').toLowerCase().trim();
  if (q) pool = pool.filter(o => (o.id + o.serial + o.name).toLowerCase().includes(q));

  const total = pool.length;
  const pages = Math.max(1, Math.ceil(total / ONU_PAGE_SIZE));
  if (onuPage > pages) onuPage = pages;
  const start = (onuPage - 1) * ONU_PAGE_SIZE;
  const view = pool.slice(start, start + ONU_PAGE_SIZE);

  const tb = $('#onusTable tbody'); tb.innerHTML = '';
  view.forEach(o => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td>${o.id}</td><td>${o.serial}</td><td>${o.name}</td><td>${o.port}</td>
      <td>${o.rx.toFixed(2)}</td>
      <td><span class="state ${o.status}">${o.status}</span></td>
      <td>${o.upMbps.toFixed(1)}</td>
      <td>${o.downMbps.toFixed(1)}</td>
      <td>${OLT.formatUptime(o.onlineAt)}</td>`;
    tb.appendChild(tr);
  });
  $('#onuPagerInfo').textContent = `${total} ONUs &middot; page ${onuPage}/${pages}`;
}
function rebuildOnuPorts() {
  const olt = OLT.fleet.find(o => o.id === $('#onuOltSelect').value) || OLT.fleet[0];
  const opts = ['<option value="__all__">All ports</option>'];
  for (const s of olt.slots) for (const p of s.ports) {
    opts.push(`<option value="${s.index}|${p.idx}">${p.label}</option>`);
  }
  $('#onuPortSelect').innerHTML = opts.join('');
}

// ---------------------------------------------------------------------------
// Alarms
// ---------------------------------------------------------------------------
function renderAlarms() {
  const sev = $('#almSev').value;
  const state = $('#almState').value;
  if (!$('#almSev').dataset.bound) {
    $('#almSev').dataset.bound = '1';
    $('#almSev').addEventListener('change', renderAlarms);
    $('#almState').addEventListener('change', renderAlarms);
    $('#almExport').addEventListener('click', exportAlarmsCsv);
  }
  let list = OLT.alarms.slice();
  if (sev)              list = list.filter(a => a.severity === sev);
  if (state)            list = list.filter(a => a.state === state);
  else if (state === '') list = list.filter(a => a.state === 'active');

  list.sort((a, b) => OLT.severityRank(b.severity) - OLT.severityRank(a.severity));

  const tb = $('#alarmsTable tbody'); tb.innerHTML = '';
  list.slice(0, 200).forEach(a => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td>${fmtTime(a.time)}</td>
      <td><span class="sev ${a.severity}">${a.severity}</span></td>
      <td><span class="state ${a.state}">${a.state}</span></td>
      <td>${a.olt}</td><td>${a.object}</td>
      <td>${a.type}</td><td>${a.message}</td>
      <td>
        ${a.state === 'active'
          ? `<button data-ack="${a.id}">Ack</button> <button data-clr="${a.id}">Clear</button>`
          : `<span class="muted">cleared</span>`}</td>`;
    tb.appendChild(tr);
  });
  $$('#alarmsTable [data-ack]').forEach(b => b.addEventListener('click', e => {
    const id = +e.target.dataset.ack; OLT.clearAlarm(id); renderAlarms();
  }));
  $$('#alarmsTable [data-clr]').forEach(b => b.addEventListener('click', e => {
    const id = +e.target.dataset.clr; OLT.clearAlarm(id); renderAlarms();
  }));
}
function exportAlarmsCsv() {
  // Current filtered list
  const sev = $('#almSev').value;
  const state = $('#almState').value;
  let list = OLT.alarms.slice();
  if (sev) list = list.filter(a => a.severity === sev);
  if (state === 'active') list = list.filter(a => a.state === 'active');
  if (state === 'cleared') list = list.filter(a => a.state === 'cleared');
  const header = ['time','severity','state','olt','object','type','message'];
  const rows = list.map(a => [new Date(a.time).toISOString(), a.severity, a.state, a.olt, a.object, a.type, a.message]);
  const csv = [header, ...rows].map(r => r.map(v => '"' + String(v).replace(/"/g, '""') + '"').join(',')).join('\n');
  const blob = new Blob([csv], { type: 'text/csv' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = `alarms-${Date.now()}.csv`; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

// ---------------------------------------------------------------------------
// Topology (tree: OLT -> slot -> port -> splitter -> ONUs)
// ---------------------------------------------------------------------------
function renderTopology() {
  const selO = $('#topOltSelect');
  const selP = $('#topPortSelect');
  if (!selO.dataset.populated) {
    selO.innerHTML = OLT.fleet.map(o => `<option value="${o.id}">${o.id}</option>`).join('');
    selO.addEventListener('change', () => { rebuildTopPorts(); renderTopology(); });
    selP.addEventListener('change', renderTopology);
    selO.dataset.populated = '1';
  }
  rebuildTopPorts();
  const olt = OLT.fleet.find(o => o.id === selO.value) || OLT.fleet[0];
  const pk = selP.value;
  let port = null, slot;
  if (pk !== '__all__') {
    const [slotIdx, portIdx] = pk.split('|').map(Number);
    slot = olt.slots.find(s => s.index === slotIdx);
    port = slot && slot.ports.find(p => p.idx === portIdx);
  }

  const svg = $('#topoSvg');
  while (svg.firstChild) svg.removeChild(svg.firstChild);
  // Set viewBox to match client size; the CSS sizes the svg.
  const cw = svg.clientWidth || 1100, ch = 540;
  svg.setAttribute('viewBox', `0 0 ${cw} ${ch}`);

  // Root OLT box at left center
  const root = svgEl('g', { class: 'node root', transform: `translate(20, ${ch/2 - 70})` });
  root.appendChild(svgEl('rect', { x: 0, y: 0, width: 160, height: 140, rx: 10 }));
  root.appendChild(svgEl('text', { x: 80, y: 24, 'text-anchor': 'middle' })).textContent = olt.id;
  root.appendChild(svgEl('text', { x: 80, y: 44, 'text-anchor': 'middle', fill: '#8aa0c7' })).textContent = olt.model;
  root.appendChild(svgEl('text', { x: 80, y: 62, 'text-anchor': 'middle', fill: '#8aa0c7' })).textContent = olt.site;
  const upTxt = svgEl('text', { x: 80, y: 86, 'text-anchor': 'middle' });
  upTxt.textContent = `Uplink: ${olt.uplink.state}`;
  upTxt.setAttribute('fill', olt.uplink.state === 'up' ? '#2ecc71' : '#ff4d4f');
  root.appendChild(upTxt);
  root.appendChild(svgEl('text', { x: 80, y: 104, 'text-anchor': 'middle', fill: '#8aa0c7' })).textContent = `${olt.uplinkGbps} Gbps`;
  root.appendChild(svgEl('text', { x: 80, y: 124, 'text-anchor': 'middle', fill: '#8aa0c7' })).textContent = `${olt.slots.length} service slots`;
  svg.appendChild(root);

  // Tree layout: splitter column at x ~ 280, ONUs at x ~ 460+
  const xSplit = 280;
  const xOnu   = 480;

  // Choose a port set: either selected single port (with ONUs) or up to 8 ports (no ONUs)
  let portsToShow = [];
  if (port) portsToShow = [port];
  else {
    // Pick up to 8 representative ports across slots
    let added = 0;
    for (const s of olt.slots) {
      for (const p of s.ports) {
        if (p.state === 'down') continue;
        portsToShow.push(p);
        if (++added >= 8) break;
      }
      if (added >= 8) break;
    }
  }

  const yStep = Math.min(72, (ch - 100) / Math.max(portsToShow.length, 1));
  let y = 30;
  portsToShow.forEach((p, idx) => {
    const yMid = y + 30;
    // Link from root to splitter
    const link = svgEl('line', { class: 'link' + (rxClass(p.rx) === 'bad' || p.state === 'down' ? ' bad' : ''),
      x1: 180, y1: ch/2, x2: xSplit - 16, y2: yMid });
    svg.appendChild(link);
    // Splitter
    const sp = svgEl('g', { class: 'node', transform: `translate(${xSplit}, ${yMid - 18})` });
    sp.appendChild(svgEl('rect', { x: 0, y: 0, width: 130, height: 36, rx: 6 }));
    const spText = svgEl('text', { x: 65, y: 16, 'text-anchor': 'middle' });
    spText.textContent = 'Splitter 1:8';
    sp.appendChild(spText);
    const spText2 = svgEl('text', { x: 65, y: 30, 'text-anchor': 'middle', fill: '#8aa0c7' });
    spText2.textContent = `${p.label} (${p.onus.length} ONUs)`;
    sp.appendChild(spText2);
    svg.appendChild(sp);

    if (port) {
      // Draw ONUs in a compact grid
      p.onus.slice(0, 64).forEach((onu, i) => {
        const col = i % 8, row = Math.floor(i / 8);
        const ox = xOnu + col * 72;
        const oy = yMid - 60 + row * 30;
        const link2 = svgEl('line', { class: 'link' + (onu.status === 'online' ? '' : ' bad'),
          x1: xSplit + 130, y1: yMid, x2: ox, y2: oy });
        svg.appendChild(link2);
        const node = svgEl('g', { class: 'node', transform: `translate(${ox - 6}, ${oy - 6})` });
        node.appendChild(svgEl('circle', { cx: 6, cy: 6, r: 5, class:
          onu.status === 'online' ? (onu.rx < -27 ? 'warn' : 'good') : (onu.status === 'degraded' ? 'warn' : 'off') }));
        const t = svgEl('text', { x: 14, y: 9 }); t.textContent = onu.id.split('-').pop();
        node.appendChild(t);
        svg.appendChild(node);
      });
    }
    y += yStep;
  });

  // Legend
  const legend = svgEl('g', { transform: `translate(${cw - 200}, 20)` });
  legend.appendChild(svgEl('rect', { x: 0, y: 0, width: 190, height: 90, rx: 8, fill: '#16203a', stroke: '#1f2a48' }));
  const items = [
    ['good', 'Online (RX OK)'],
    ['warn', 'Degraded / RX warn'],
    ['bad',  'Critical / offline'],
    ['off',  'Down'],
  ];
  items.forEach(([k, lbl], i) => {
    const yL = 20 + i * 18;
    legend.appendChild(svgEl('circle', { cx: 14, cy: yL, r: 6, class: k }));
    const t = svgEl('text', { x: 32, y: yL + 4 }); t.textContent = lbl; legend.appendChild(t);
  });
  svg.appendChild(legend);
}

function rebuildTopPorts() {
  const olt = OLT.fleet.find(o => o.id === $('#topOltSelect').value) || OLT.fleet[0];
  const opts = ['<option value="__all__">All populated ports</option>'];
  for (const s of olt.slots) for (const p of s.ports) {
    if (p.state === 'up') opts.push(`<option value="${s.index}|${p.idx}">${p.label} (${p.onus.length} ONUs)</option>`);
  }
  $('#topPortSelect').innerHTML = opts.join('');
}

function svgEl(name, attrs = {}) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', name);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}

// ---------------------------------------------------------------------------
// Live auto-refresh (lightweight): refresh KPIs and any active view
// ---------------------------------------------------------------------------
function periodicRefresh() {
  // Live stamp on connection badge
  const delta = Date.now() - (window._lastTick || 0);
  $('#conn').textContent = 'LIVE';
  if (document.querySelector('.page[data-page="overview"]:not(.hidden)') ) renderOverview();
  if (document.querySelector('.page[data-page="alarms"]:not(.hidden))')   renderAlarms();
}
setInterval(periodicRefresh, 2000);

// ---------------------------------------------------------------------------
// Boot
// ---------------------------------------------------------------------------
async function boot() {
  await window.OLTApp.requireAuth();
  await apiOk();
  // Header user info
  const u = window.OLTAPI.session.user;
  if (u) {
    $('#user-badge').textContent = (u.full_name || u.username) +
      (u.roles?.length ? ' · ' + u.roles.join(',') : '');
    $('#logout-btn').style.display = '';
    $('#logout-btn').addEventListener('click', () => window.OLTAPI.logout());
  }
  setView('overview');
  // Subscribe to live alarm pushes
  const ws = window.OLTAPI.openEventStream((msg) => {
    if (msg.topic === 'alarms' || msg.topic.startsWith('alarms')) {
      if (document.querySelector('.page[data-page="alarms"]:not(.hidden))')) renderAlarms();
      if (document.querySelector('.page[data-page="overview"]:not(.hidden))')) renderOverview();
    }
  });
  if (ws) ws.onclose = () => {};
}
boot();
