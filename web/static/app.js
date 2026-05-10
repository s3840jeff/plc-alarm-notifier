'use strict';

const $ = id => document.getElementById(id);

const statusDot = $('status-dot');
const statusText = $('status-text');
const uptimeEl = $('uptime');
const activeCount = $('active-count');
const histCount = $('history-count');
const clientCount = $('client-count');
const activeList = $('active-list');
const histList = $('history-list');
const dashboardTab = $('dashboard-tab');
const errorCodesTab = $('error-codes-tab');
const dashboardView = $('dashboard-view');
const errorCodeView = $('error-code-view');
const errorCodeList = $('error-code-list');
const errorCodeStatus = $('error-code-status');
const reloadErrorCodes = $('reload-error-codes');
const addErrorCode = $('add-error-code');
const saveErrorCodes = $('save-error-codes');

const SEV_CLASS = { critical: 'sev-critical', warning: 'sev-warning', info: 'sev-info' };
const STATE_TEXT = { triggered: '觸發', recovered: '解除' };

let active = {};
let history = [];
let errorCodesLoaded = false;

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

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
  const cls = SEV_CLASS[a.severity] || '';
  return `
    <div class="alarm-card ${cls}">
      <div class="alarm-header">
        <span class="alarm-id">${escapeHtml(a.alarm_id)}</span>
        <span class="alarm-sev">${escapeHtml(String(a.severity).toUpperCase())}</span>
      </div>
      <div class="alarm-desc">${escapeHtml(a.description)}</div>
      <div class="alarm-meta">
        <span>站點 ${escapeHtml(a.site_name)}</span>
        <span>點位 ${escapeHtml(a.device_tag)} = ${escapeHtml(a.value)}</span>
        <span>時間 ${fmtTime(a.timestamp)}</span>
      </div>
    </div>`;
}

function histRow(a) {
  const rowCls = a.state === 'recovered' ? 'sev-recovered-row' : (SEV_CLASS[a.severity] || '') + '-row';
  return `
    <tr class="${rowCls}">
      <td>${escapeHtml(STATE_TEXT[a.state] || a.state)}</td>
      <td>${escapeHtml(a.alarm_id)}</td>
      <td>${escapeHtml(a.description)}</td>
      <td>${escapeHtml(a.device_tag)} = ${escapeHtml(a.value)}</td>
      <td>${fmtTime(a.timestamp)}</td>
    </tr>`;
}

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
  statusText.textContent = ok ? '已連線' : '尚未連線';
}

function showView(name) {
  const showErrorCodes = name === 'error-codes';
  dashboardView.classList.toggle('hidden', showErrorCodes);
  errorCodeView.classList.toggle('hidden', !showErrorCodes);
  dashboardTab.classList.toggle('active', !showErrorCodes);
  errorCodesTab.classList.toggle('active', showErrorCodes);

  if (showErrorCodes && !errorCodesLoaded) {
    loadErrorCodes();
  }
}

function normalizeCode(value) {
  const digits = String(value || '').replace(/\D/g, '').slice(0, 3);
  return digits.padStart(3, '0');
}

function nextErrorCode() {
  const codes = [...errorCodeList.querySelectorAll('[data-field="code"]')]
    .map(input => Number(input.value))
    .filter(Number.isFinite);
  const max = codes.length ? Math.max(...codes) : 0;
  return String(max + 1).padStart(3, '0');
}

function errorCodeRow(row) {
  return `
    <tr class="error-code-row">
      <td>
        <input class="table-input code-input" data-field="code" value="${escapeHtml(row.code)}" maxlength="3" inputmode="numeric" />
      </td>
      <td>
        <input class="table-input" data-field="message" value="${escapeHtml(row.message)}" />
      </td>
      <td>
        <input class="table-input" data-field="note" value="${escapeHtml(row.note)}" />
      </td>
      <td>
        <button class="icon-btn danger" data-action="delete" type="button" title="刪除">刪除</button>
      </td>
    </tr>`;
}

function collectErrorCodes() {
  const rows = [...errorCodeList.querySelectorAll('.error-code-row')].map(tr => {
    const value = field => tr.querySelector(`[data-field="${field}"]`).value.trim();
    return {
      code: normalizeCode(value('code')),
      message: value('message'),
      note: value('note'),
    };
  });

  const seen = new Set();
  for (const row of rows) {
    if (!row.code || row.code === '000') {
      throw new Error('異常碼不可空白或為 000');
    }
    if (seen.has(row.code)) {
      throw new Error(`異常碼重複：${row.code}`);
    }
    seen.add(row.code);
  }
  return rows.sort((a, b) => a.code.localeCompare(b.code));
}

function renderErrorCodes(rows) {
  errorCodeList.innerHTML = rows.length
    ? rows.map(errorCodeRow).join('')
    : '<tr><td colspan="4" class="empty-msg">尚無異常碼</td></tr>';
}

function setErrorCodeStatus(text, kind = '') {
  errorCodeStatus.textContent = text;
  errorCodeStatus.className = kind;
}

async function loadErrorCodes() {
  setErrorCodeStatus('正在載入異常碼...');
  try {
    const rows = await fetch('/api/error-codes').then(r => {
      if (!r.ok) throw new Error('載入失敗');
      return r.json();
    });
    renderErrorCodes(rows);
    errorCodesLoaded = true;
    setErrorCodeStatus('異常碼資料來源：config/error_codes.csv', 'ok');
  } catch (e) {
    setErrorCodeStatus(e.message, 'error');
  }
}

async function saveAllErrorCodes() {
  let rows;
  try {
    rows = collectErrorCodes();
  } catch (e) {
    setErrorCodeStatus(e.message, 'error');
    return;
  }

  setErrorCodeStatus('正在儲存...');
  try {
    const response = await fetch('/api/error-codes', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(rows),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || '儲存失敗');
    }
    renderErrorCodes(await response.json());
    setErrorCodeStatus('已儲存到 config/error_codes.csv', 'ok');
  } catch (e) {
    setErrorCodeStatus(e.message, 'error');
  }
}

dashboardTab.addEventListener('click', () => showView('dashboard'));
errorCodesTab.addEventListener('click', () => showView('error-codes'));
reloadErrorCodes.addEventListener('click', loadErrorCodes);
saveErrorCodes.addEventListener('click', saveAllErrorCodes);
addErrorCode.addEventListener('click', () => {
  const row = { code: nextErrorCode(), message: '', note: '' };
  if (!errorCodeList.querySelector('.error-code-row')) {
    errorCodeList.innerHTML = '';
  }
  errorCodeList.insertAdjacentHTML('beforeend', errorCodeRow(row));
  setErrorCodeStatus('已新增一列，請編輯後按儲存');
});

errorCodeList.addEventListener('click', event => {
  if (event.target.dataset.action === 'delete') {
    event.target.closest('tr').remove();
    if (!errorCodeList.querySelector('.error-code-row')) {
      errorCodeList.innerHTML = '<tr><td colspan="4" class="empty-msg">尚無異常碼</td></tr>';
    }
    setErrorCodeStatus('已刪除一列，請按儲存寫入檔案');
  }
});

errorCodeList.addEventListener('blur', event => {
  if (event.target.dataset.field === 'code') {
    event.target.value = normalizeCode(event.target.value);
  }
}, true);

setInterval(async () => {
  try {
    const d = await fetch('/api/status').then(r => r.json());
    uptimeEl.textContent = fmtUptime(d.uptime_seconds);
    clientCount.textContent = d.connected_clients;
  } catch {
    // Status polling is best effort.
  }
}, 2000);

function connect() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${proto}://${location.host}/ws/alarms`);

  ws.onopen = () => setConnected(true);
  ws.onclose = () => {
    setConnected(false);
    setTimeout(connect, 3000);
  };
  ws.onerror = () => ws.close();

  ws.onmessage = ({ data }) => {
    const msg = JSON.parse(data);

    if (msg.type === 'init') {
      active = {};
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
