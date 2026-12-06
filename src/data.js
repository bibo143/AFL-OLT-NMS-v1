// ---------------------------------------------------------------------------
// OLT data simulator. Models a small fleet of MA5800-style GPON OLTs.
//
// Chassis: 1 control slot + up to 14 service slots, two uplinks.
// Service cards: 16 PON ports, each GPON, up to 128 ONUs (split 1:64 typical).
// Optical thresholds:
//   RX warn <= -27 dBm, RX fail <= -30 dBm.
//   TX nominal +2.5 dBm, may drift or be muted if port down.
// ---------------------------------------------------------------------------

const SLOT_LABELS = [
  'CTRL', // 0 control
  'H801EPBA', 'H802EPBA', 'H805GPBD', 'H806GPBD', 'H805GPBD-01',
  'H802GPBD', 'H805GPBA', 'H806GPBA', 'H801EPBC', 'H805GPBD-02',
  'H806GPBD-02', 'H807EPBA', 'H808GPBA', 'H805GPBD-03', 'H806GPBD-03',
];

const OLT_SITES = [
  { name: 'OLT-CORE-01',  site: 'Central Office A', uplinkGbps: 100 },
  { name: 'OLT-NORTH-02', site: 'Northern Hub',     uplinkGbps: 40  },
  { name: 'OLT-EAST-03',  site: 'Eastern POP',      uplinkGbps: 40  },
  { name: 'OLT-SOUTH-04', site: 'Southern Cabinet', uplinkGbps: 10  },
];

const ALARM_TYPES = [
  { id: 'LOS',     sev: 'critical', msg: 'Loss of Signal on PON port' },
  { id: 'LOP',     sev: 'major',    msg: 'Loss of Pattern on PON port' },
  { id: 'RX_LOW',  sev: 'major',    msg: 'Optical RX below threshold' },
  { id: 'TX_HIGH', sev: 'minor',    msg: 'Optical TX above nominal' },
  { id: 'AUTH',    sev: 'warning',  msg: 'Unauthorized ONU detected' },
  { id: 'ONU_DG',  sev: 'warning',  msg: 'ONU degraded (high BER)' },
  { id: 'LINK_DN', sev: 'critical', msg: 'Uplink port link down' },
  { id: 'FAN',     sev: 'major',    msg: 'Fan module abnormal' },
];

// Deterministic PRNG so reloads feel stable.
function mulberry32(seed) {
  return function() {
    seed |= 0; seed = seed + 0x6D2B79F5 | 0;
    let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}

const rand = mulberry32(20261206);

function pick(arr) { return arr[Math.floor(rand() * arr.length)]; }
function between(a, b) { return a + rand() * (b - a); }
function intBetween(a, b) { return Math.floor(between(a, b + 1)); }

// Generate the fleet.
function buildFleet() {
  const t0 = Date.now();
  const olts = [];

  OLT_SITES.forEach((site, oi) => {
    const oltsh = {
      ...site,
      id: site.name,
      bootAt: t0 - intBetween(30, 600) * 86400 * 1000,
      ip: `10.20.${oi + 10}.1`,
      sw: 'V100R022C10',
      vendor: 'Huawei',
      model: 'MA5800-X7',
      // Service slots count varies; at least 4, up to 12 to show realistic mix.
      slotCount: intBetween(5, 11),
      slots: [],
      uplink: {
        rxDbm: 0, // populated below
        state: rand() < 0.97 ? 'up' : 'degraded',
      },
    };

    if (oltsh.uplink.state !== 'up') oltsh.uplink.rxDbm = between(-28, -22);

    for (let s = 0; s < oltsh.slotCount; s++) {
      const slotLabel = SLOT_LABELS[(s + 1) % SLOT_LABELS.length];
      const ports = [];
      const portCount = (slotLabel.startsWith('H80') && slotLabel.endsWith('BA')) ? 16 :
                        (slotLabel.startsWith('H80') && slotLabel.endsWith('BD')) ? 16 : 8;

      for (let p = 0; p < portCount; p++) {
        // Port mix:
        //  ~5% down/admin-disabled
        //  ~10% empty (no splitter connected)
        //  rest up with some fiber loss variance
        const r = rand();
        let state, tx, rx, onus = [];
        if (r < 0.05) { state = 'down'; tx = -40; rx = -40; }
        else if (r < 0.15) { state = 'empty'; tx = 2.5; rx = -40; }
        else {
          state = 'up';
          tx = between(1.8, 3.5);
          // Base RX healthy around -24, with skew toward warn/fail for variety.
          const skew = rand();
          if (skew < 0.10) rx = between(-30.1, -27.1); // bad
          else if (skew < 0.25) rx = between(-27.0, -24.6); // warn
          else rx = between(-24.5, -19.0); // good

          const numOnus = intBetween(8, 96); // populated sparsely out of 128
          for (let i = 0; i < numOnus; i++) {
            // ONU optical RX is a bit worse than the port aggregate.
            const onuRx = rx + between(-3.0, 1.5);
            let st = 'online';
            if (onuRx < -30) st = 'offline';
            else if (onuRx < -27 || rand() < 0.04) st = 'degraded';
            onus.push({
              id: `${slotLabel}-P${p}-ONU${String(i + 1).padStart(3, '0')}`,
              serial: 'HWTC' + Math.floor(rand() * 1e10).toString(16).toUpperCase().padStart(8, '0'),
              name: pick(['Living Room', 'Bedroom 1', 'Bedroom 2', 'Office', 'Kitchen', 'Garage', 'IoT-Bridge', 'Camera', 'POS-Terminal', 'WiFi-AP']),
              rx: onuRx,
              status: st,
              upMbps: st === 'online' ? between(0.3, 95) : 0,
              downMbps: st === 'online' ? between(0.5, 240) : 0,
              onlineAt: t0 - intBetween(1, 60 * 24 * 30) * 60 * 1000,
            });
          }
        }
        // Distance only meaningful for up & non-empty ports
        let distanceKm = null;
        if (state === 'up') distanceKm = +(between(0.3, 9.8)).toFixed(2);
        // Per-port utilization (used bandwidth as fraction)
        let util = state === 'up' ? +(between(0.05, 0.95)).toFixed(2) : 0;
        ports.push({
          slot: s, slotLabel, idx: p,
          label: `${slotLabel}/0/${p}`,
          state, tx: +tx.toFixed(2), rx: +rx.toFixed(2),
          distanceKm, util,
          onus,
        });
      }
      oltsh.slots.push({
        index: s,
        label: slotLabel,
        type: slotLabel.includes('EPB') ? 'EPBA-card' : 'GPON-card',
        ports,
      });
    }
    olts.push(oltsh);
  });
  return olts;
}

const FLEET = buildFleet();

// ---------------------------------------------------------------------------
// Alarms: derived from current fleet state plus a small drift process.
// ---------------------------------------------------------------------------
const alarms = []; // {id, time, severity, state, olt, object, type, message}
let nextAlarmId = 1;

function severityRank(s) {
  return { critical: 4, major: 3, minor: 2, warning: 1 }[s] || 0;
}

function pushAlarm(olt, object, type, sev, msg, time) {
  const a = { id: nextAlarmId++, time: time || Date.now(), severity: sev, state: 'active',
              olt: olt.id, object, type, message: msg };
  alarms.unshift(a);
  // cap history
  if (alarms.length > 500) alarms.length = 500;
  return a;
}

function clearAlarm(id) {
  const a = alarms.find(x => x.id === id);
  if (a && a.state === 'active') { a.state = 'cleared'; a.clearedAt = Date.now(); }
}

function deriveAlarms() {
  // Wipe active ones; we don't want to accumulate duplicates per refresh.
  for (const a of alarms) if (a.state === 'active') a.state = 'cleared';
  for (const olt of FLEET) {
    if (olt.uplink.state !== 'up') {
      pushAlarm(olt, 'Uplink-1', 'LINK_DN', 'major',
        `Uplink down (RX ${olt.uplink.rxDbm.toFixed(1)} dBm) at ${olt.name}`);
    }
    for (const slot of olt.slots) {
      for (const p of slot.ports) {
        const obj = `${olt.name} ${p.label}`;
        if (p.state === 'down') {
          pushAlarm(olt, p.label, 'LOS', 'critical', `${obj}: Loss of Signal`);
        } else if (p.state === 'up') {
          if (p.rx <= -30) pushAlarm(olt, p.label, 'RX_LOW', 'major', `${obj}: RX ${p.rx} dBm below fail threshold`);
          else if (p.rx <= -27) pushAlarm(olt, p.label, 'RX_LOW', 'minor', `${obj}: RX ${p.rx} dBm degraded`);
          if (p.tx > 3.0) pushAlarm(olt, p.label, 'TX_HIGH', 'warning', `${obj}: TX ${p.tx} dBm elevated`);
          // Sample a few degraded ONUs
          let badCount = 0;
          for (const onu of p.onus) {
            if (onu.status === 'degraded') badCount++;
          }
          if (badCount >= 4) {
            pushAlarm(olt, p.label, 'ONU_DG', 'minor', `${obj}: ${badCount} ONUs reporting degraded`);
          }
        }
      }
    }
  }
}
deriveAlarms();

// ---------------------------------------------------------------------------
// Realtime tick: gentle random walk on TX/RX, occasional events.
// ---------------------------------------------------------------------------
function tick() {
  for (const olt of FLEET) {
    for (const slot of olt.slots) {
      for (const p of slot.ports) {
        if (p.state !== 'up') continue;
        const dRx = between(-0.05, 0.05);
        p.rx = +Math.min(-17, Math.max(-33, p.rx + dRx)).toFixed(2);
        const dTx = between(-0.03, 0.03);
        p.tx = +(p.tx + dTx).toFixed(2);
        p.util = +(Math.min(0.98, Math.max(0.02, p.util + between(-0.03, 0.03)))).toFixed(2);
        // Occasional flap: 0.3% chance to flip state
        if (rand() < 0.003) {
          if (p.state === 'down' || p.state === 'empty') p.state = 'up';
          else p.state = 'down';
          pushAlarm(olt, p.label, p.state === 'up' ? 'LOP' : 'LOS',
                    p.state === 'up' ? 'minor' : 'critical',
                    `${p.label} state changed to ${p.state}`);
        }
      }
    }
  }
}
setInterval(tick, 4000);
setInterval(deriveAlarms, 8000);

// ---------------------------------------------------------------------------
// Throughput samples (downsampled history) for the chart.
// ---------------------------------------------------------------------------
const trafficHistory = {
  capacityGbps: FLEET.reduce((s, o) => s + o.uplinkGbps, 0),
  samples: [], // {t, gbps}
};
function sampleTraffic() {
  // Sum throughput across all PON ports: 2.5 Gbps line rate, modulated by util.
  let used = 0;
  for (const olt of FLEET) for (const slot of olt.slots) for (const p of slot.ports)
    if (p.state === 'up') used += 2.5 * p.util;
  const gbps = Math.min(trafficHistory.capacityGbps, used / 1000);
  trafficHistory.samples.push({ t: Date.now(), gbps });
  if (trafficHistory.samples.length > 60) trafficHistory.samples.shift();
}
sampleTraffic();
setInterval(sampleTraffic, 1000);

// ---------------------------------------------------------------------------
// Utility helpers
// ---------------------------------------------------------------------------
function totalPorts() {
  let n = 0;
  for (const olt of FLEET) for (const s of olt.slots) n += s.ports.length;
  return n;
}
function activePorts() {
  let n = 0;
  for (const olt of FLEET) for (const s of olt.slots) n += s.ports.filter(p => p.state === 'up').length;
  return n;
}
function totalOnus() {
  let n = 0;
  for (const olt of FLEET) for (const s of olt.slots) for (const p of s.ports) n += p.onus.length;
  return n;
}
function onlineOnus() {
  let n = 0;
  for (const olt of FLEET) for (const s of olt.slots) for (const p of s.ports)
    for (const o of p.onus) if (o.status === 'online') n++;
  return n;
}
function activeAlarms() { return alarms.filter(a => a.state === 'active'); }
function formatUptime(onlineAt) {
  const s = Math.max(0, Math.floor((Date.now() - onlineAt) / 1000));
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

// Expose globally for app.js
window.OLT = {
  fleet: FLEET,
  alarms,
  pushAlarm, clearAlarm,
  trafficHistory,
  totalPorts, activePorts, totalOnus, onlineOnus,
  activeAlarms, severityRank,
  formatUptime,
  deriveAlarms,
};
