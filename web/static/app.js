'use strict';

const $ = id => document.getElementById(id);

const statusDot   = $('status-dot');
const statusText  = $('status-text');
const uptimeEl    = $('uptime');
const activeCount = $('active-count');
const histCount   = $('history-count');
const clientCount = $('client-count');
const activeList  = $('active-list');
const histList    = $('history-list');

const SEV_CLASS = { critical: 'sev-critical', warning: 'sev-warning', info: 'sev-info' };
const STATE_ICON = { triggered: '🚨', recovered: '✅' };

function fmtUptime(s) {
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  return [h, m, sec].map(n => String(n).padStart(2, '0')).join(':');
}

function fmtTime(iso) {
  return new Date(iso).toLocaleString('zh-TW', { hour12: false });
}

function alarmCard(a) {
  const cls  = SEV_CLASS[a.severity] || '';
  const icon = STATE_ICON[a.state]   || '';
  return `
    <div class="alarm-card ${cls}">
      <div class="alarm-header">
        <span class="alarm-icon">${icon}</span>
        <span class="alarm-id">${a.alarm_id}</span>
        <span class="alarm-sev">${a.severity.toUpperCase()}</span>
      </div>
      <div class="alarm-desc">${a.description}</div>
      <div class="alarm-meta">
        <span>📍 ${a.site_name}</span>
        <span>🔌 ${a.device_tag} = ${a.value}</span>
        <span>🕒 ${fmtTime(a.timestamp)}</span>
      </div>
    </div>`;
}

function histRow(a) {
  const icon = STATE_ICON[a.state] || '';
  const rowCls = a.state === 'recovered' ? 'sev-recovered-row' : (SEV_CLASS[a.severity] || '') + '-row';
  return `
    <tr class="${rowCls}">
      <td>${icon} ${a.state}</td>
      <td>${a.alarm_id}</td>
      <td>${a.description}</td>
      <td>${a.device_tag} = ${a.value}</td>
      <td>${fmtTime(a.timestamp)}</td>
    </tr>`;
}

// ── State ──────────────────────────────────────────────
let active  = {};   // alarm_id → payload
let history = [];   // newest first

function renderActive() {
  const items = Object.values(active);
  activeCount.textContent = items.length;
  activeList.innerHTML = items.length
    ? items.map(alarmCard).join('')
    : '<div class="empty-msg">目前無作用中警報</div>';
}

function renderHistory() {
  histCount.textContent = history.length;
  histList.innerHTML = history.length
    ? history.map(histRow).join('')
    : '<tr><td colspan="5" class="empty-msg">尚無歷史記錄</td></tr>';
}

function setConnected(ok) {
  statusDot.className = 'status-dot ' + (ok ? 'connected' : 'disconnected');
  statusText.textContent = ok ? '已連線' : '連線中斷，重試中…';
}

// ── Status polling (uptime + client count) ─────────────
setInterval(async () => {
  try {
    const d = await fetch('/api/status').then(r => r.json());
    uptimeEl.textContent  = fmtUptime(d.uptime_seconds);
    clientCount.textContent = d.connected_clients;
  } catch { /* ignore */ }
}, 2000);

// ── WebSocket ──────────────────────────────────────────
function connect() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${proto}://${location.host}/ws/alarms`);

  ws.onopen = () => setConnected(true);

  ws.onclose = () => {
    setConnected(false);
    setTimeout(connect, 3000);   // auto-reconnect
  };

  ws.onerror = () => ws.close();

  ws.onmessage = ({ data }) => {
    const msg = JSON.parse(data);

    if (msg.type === 'init') {
      active  = {};
      msg.active.forEach(a => { active[a.alarm_id] = a; });
      history = msg.history;
      renderActive();
      renderHistory();
      return;
    }

    if (msg.type === 'alarm_event') {
      const a = msg.data;
      history.unshift(a);
      if (history.length > 100) history.pop();
      if (a.state === 'triggered') {
        active[a.alarm_id] = a;
      } else {
        delete active[a.alarm_id];
      }
      renderActive();
      renderHistory();
    }
  };
}

connect();
