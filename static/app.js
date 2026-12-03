'use strict';

const state = {
  dashboard: null,
  domains: [],
  config: null,
  fx: null,
  adapters: [],
  notifications: [],
  checks: [],
  csvB64: '',
  editingId: null,
  authed: false,
  totpEnabled: false,
  passkeyAvailable: false,
  dataError: false,
  settingSection: 'reminder',
  settingsDraft: {},
  activeLog: 'notify',
  changes: [],
  snapshots: [],
  audit: [],
  selectedIds: new Set(),
  groupTones: {},
  views: {},
  changeFilter: 'all',
};

const TABS = ['dashboard', 'domains', 'history', 'import', 'settings', 'logs'];

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => Array.from(document.querySelectorAll(selector));

function escapeHtml(value) {
  return String(value == null ? '' : value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

// WebAuthn 使用 base64url 与 ArrayBuffer，这里做互转
function b64urlToBytes(text) {
  const pad = '='.repeat((4 - (text.length % 4)) % 4);
  const raw = atob(text.replace(/-/g, '+').replace(/_/g, '/') + pad);
  return Uint8Array.from(raw, (ch) => ch.charCodeAt(0));
}
function bytesToB64url(buf) {
  const bytes = new Uint8Array(buf);
  let binary = '';
  bytes.forEach((b) => { binary += String.fromCharCode(b); });
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

// 把服务端返回的 publicKey 选项转成浏览器需要的 ArrayBuffer 形式
function webauthnOptions(publicKey) {
  const pk = { ...publicKey };
  pk.challenge = b64urlToBytes(pk.challenge);
  if (pk.user && pk.user.id) pk.user = { ...pk.user, id: b64urlToBytes(pk.user.id) };
  if (Array.isArray(pk.allowCredentials)) {
    pk.allowCredentials = pk.allowCredentials.map((c) => ({ ...c, id: b64urlToBytes(c.id) }));
  }
  if (pk.excludeCredentials) {
    pk.excludeCredentials = pk.excludeCredentials.map((c) => ({ ...c, id: b64urlToBytes(c.id) }));
  }
  return pk;
}

// 把 navigator.credentials 的响应序列化成可 JSON 传输的对象
function serializeCredential(cred) {
  return {
    id: cred.id,
    rawId: bytesToB64url(cred.rawId),
    type: cred.type,
    clientDataJSON: bytesToB64url(cred.response.clientDataJSON),
    attestationObject: cred.response.attestationObject ? bytesToB64url(cred.response.attestationObject) : undefined,
    authenticatorData: cred.response.authenticatorData ? bytesToB64url(cred.response.authenticatorData) : undefined,
    signature: cred.response.signature ? bytesToB64url(cred.response.signature) : undefined,
    userHandle: cred.response.userHandle ? bytesToB64url(cred.response.userHandle) : undefined,
  };
}

function toast(message, error = false) {
  const el = $('#toast');
  el.textContent = message;
  el.className = 'toast show' + (error ? ' error' : '');
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => { el.className = 'toast'; }, 4200);
}

async function api(path, options = {}) {
  const init = { method: options.method || 'GET', headers: {} };
  if (options.body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(options.body);
  }
  const response = await fetch(path, init);
  const data = await response.json().catch(() => ({}));
  if (response.status === 401 && data.code === 'unauthorized' && state.authed) {
    state.authed = false;
    showAuth('login');
    throw new Error(t('auth.expired'));
  }
  if (!response.ok || data.error) {
    const err = new Error(data.error || `HTTP ${response.status}`);
    err.status = response.status;
    err.data = data;
    throw err;
  }
  return data;
}

// 时区：后端统一以 UTC 存时间，前端按设置里的固定偏移展示
function tzOffsetMinutes() {
  const value = state.config && /^[+-]\d{2}:\d{2}$/.test(state.config.timezone || '')
    ? state.config.timezone : '+08:00';
  const sign = value[0] === '-' ? -1 : 1;
  return sign * (Number(value.slice(1, 3)) * 60 + Number(value.slice(4, 6)));
}

function todayLocal() {
  return new Date(Date.now() + tzOffsetMinutes() * 60000).toISOString().slice(0, 10);
}

function formatLogTime(value) {
  if (value === null || value === undefined || value === '') return '—';
  const text = String(value).trim();
  const simple = text.match(/^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})/);
  const ms = simple ? Date.parse(`${simple[1]}T${simple[2]}Z`) : Date.parse(text);
  if (!Number.isFinite(ms)) return escapeHtml(text);
  const shifted = new Date(ms + tzOffsetMinutes() * 60000).toISOString().slice(0, 19).replace('T', ' ');
  return escapeHtml(shifted);
}

function daysLeft(dateStr) {
  if (!dateStr) return null;
  const target = Date.parse(String(dateStr).slice(0, 10) + 'T00:00:00Z');
  if (!Number.isFinite(target)) return null;
  const today = Date.parse(todayLocal() + 'T00:00:00Z');
  return Math.round((target - today) / 86400000);
}

// 按注册日期计算持有时长（基于配置时区的日历年月，跨闰年准确）
function heldPeriodText(dateStr) {
  if (!dateStr) return '';
  const start = String(dateStr).slice(0, 10).match(/^(\d{4})-(\d{2})-(\d{2})$/);
  const now = todayLocal().match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!start || !now) return '';
  let years = Number(now[1]) - Number(start[1]);
  let months = Number(now[2]) - Number(start[2]);
  if (Number(now[3]) < Number(start[3])) months -= 1;
  if (months < 0) { years -= 1; months += 12; }
  if (years < 0) return ''; // 注册日期在未来，不展示
  if (years > 0) return months > 0
    ? t('held.years', { y: years, m: months })
    : t('held.yearsOnly', { y: years });
  if (months > 0) return t('held.months', { m: months });
  const days = daysLeft(dateStr);
  return t('held.days', { d: days === null ? 0 : Math.max(0, -days) });
}

// 域名级提醒天数完全替代全局节点；留空时为 30 天（与全局默认窗口一致）
function reminderWindow(domain) {
  const raw = String((domain && domain.remind_days) || '');
  const nums = raw.split(/[,，、;；]/).map((s) => Number(String(s).trim()))
    .filter((n) => Number.isFinite(n) && n > 0 && n <= 3650);
  return nums.length ? Math.max(...nums) : 30;
}

function dayBadge(days, warnAt = 30) {
  if (days === null) return `<span class="quiet-value">${t('days.unknown')}</span>`;
  const left = t('days.left', { n: days });
  if (days < 0) return `<span class="badge danger">${t('days.expired', { n: Math.abs(days) })}</span>`;
  if (days <= 7) return `<span class="badge danger">${left}</span>`;
  if (days <= Math.max(7, warnAt)) return `<span class="badge warn">${left}</span>`;
  return `<span class="quiet-value days-ok">${left}</span>`;
}

const CURRENCY_SYMBOLS = {
  CNY: '¥', RMB: '¥', USD: '$', EUR: '€', GBP: '£', HKD: 'HK$', JPY: '¥',
};
const FX_CURRENCIES = ['CNY', 'USD', 'EUR', 'GBP', 'HKD', 'JPY', 'AUD', 'CAD', 'CHF', 'SGD', 'KRW', 'INR'];

function currencySymbol(value) {
  const code = String(value || 'CNY').trim().toUpperCase();
  return CURRENCY_SYMBOLS[code] || code + ' ';
}

function costHtml(domain) {
  if (domain.cost_unknown) return `<span class="quiet-value cost-dash" title="${escapeHtml(t('cost.unknown'))}">—</span>`;
  const value = Number(domain.renewal_cost || 0);
  if (value === 0) return `<span class="quiet-value cost-free">${t('cost.free')}</span>`;
  return `${currencySymbol(domain.currency)}${value.toFixed(2)}`;
}

function fxState() {
  const fx = state.fx || {};
  const cfgFx = (state.config && state.config.fx) || {};
  return {
    enabled: !!fx.enabled,
    base: String(fx.base || cfgFx.base_currency || 'CNY').toUpperCase(),
    effective: fx.effective || {},
    date: fx.date || '',
  };
}

// 列表里并列展示：原币是合同价，估算值只是按汇率换算的参考数。
function costEstimateHtml(domain, inline = false) {
  if (domain.cost_unknown) return '';
  const value = Number(domain.renewal_cost || 0);
  if (!value) return '';
  const fx = fxState();
  if (!fx.enabled) return '';
  const code = String(domain.currency || 'CNY').trim().toUpperCase();
  if (code === fx.base) return '';
  const rate = Number(fx.effective[code]);
  if (!rate || !Number.isFinite(rate)) return '';
  const title = t('cost.estimateTitle', {
    code, base: fx.base, rate: rate.toFixed(4),
    date: fx.date || t('cost.manualRate'),
  });
  return `<span class="cost-estimate${inline ? ' inline' : ''}" title="${escapeHtml(title)}">≈ ${currencySymbol(fx.base)}${(value * rate).toFixed(2)}</span>`;
}

const GROUP_TONE_COUNT = 10;
const isUngrouped = (name) => {
  const text = String(name || '').trim().toLowerCase();
  return !text || text === '未分组' || text === 'ungrouped';
};

// 按当前实际分组列表顺序分配颜色：任意自定义分组都有色，且同批分组互不撞色。
// 排序用码点而非 localeCompare，保证跨浏览器/设备一致。
function buildGroupTones() {
  const names = new Set();
  const add = (raw) => {
    const name = String(raw || '').trim();
    if (name && !isUngrouped(name)) names.add(name);
  };
  ((state.dashboard && state.dashboard.by_group) || []).forEach((x) => add(x.name));
  state.domains.forEach((x) => add(x.group_name));
  state.groupTones = {};
  Array.from(names).sort((a, b) => (a < b ? -1 : a > b ? 1 : 0))
    .forEach((name, i) => { state.groupTones[name] = 'g-tone-' + (i % GROUP_TONE_COUNT); });
}

function groupToneClass(name) {
  const text = String(name || '').trim();
  if (isUngrouped(text)) return 'g-none';
  if (state.groupTones[text]) return state.groupTones[text];
  // 数据尚未加载时的兜底：哈希取模保证任何名字都有稳定颜色
  let hash = 2166136261;
  for (let i = 0; i < text.length; i++) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return 'g-tone-' + ((hash >>> 0) % GROUP_TONE_COUNT);
}

function groupChip(name) {
  if (!name) return `<span class="group-label g-none">${t('filter.ungrouped')}</span>`;
  return `<span class="group-label ${groupToneClass(name)}">${escapeHtml(name)}</span>`;
}

function changeLabel(change) {
  const key = 'change.field.' + change.field;
  const label = t(key);
  return label === key ? (change.field_label || change.field) : label;
}

function displayValue(field, value) {
  const text = value == null ? '' : String(value);
  if (!text) return t('misc.emptyValue');
  if (text.startsWith('[')) {
    try {
      const parsed = JSON.parse(text);
      if (Array.isArray(parsed)) return parsed.join(', ') || t('misc.emptyValue');
    } catch (e) {}
  }
  return text;
}

function domainLinkHTML(domain) {
  const raw = String(domain || '').trim();
  if (!raw) return '';
  // 仅允许 http(s)，其它协议（含 javascript:）一律按域名处理，避免恶意链接
  const url = /^https?:\/\//i.test(raw)
    ? raw
    : `https://${raw.replace(/^[a-z][a-z0-9+.-]*:\/\//i, '').replace(/^\/\//, '')}`;
  // 域名文本点击复制；外链图标才是打开新窗口的链接
  return `<span class="domain-link">
    <button type="button" class="domain-copy" data-copy="${escapeHtml(raw)}" title="${escapeHtml(t('link.copyTitle'))}" aria-label="${escapeHtml(t('link.copyTitle'))}">${escapeHtml(domain)}</button>
    <a class="ext-link" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer" title="${escapeHtml(t('link.openNew', { name: domain }))}" aria-label="${escapeHtml(t('link.openNew', { name: domain }))}"><svg class="ext-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M14 3h7v7M21 3l-9 9M21 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5"/></svg></a>
  </span>`;
}

async function copyDomainText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (_) { /* 回退到 execCommand */ }
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.className = 'visually-hidden';
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (_) { /* 忽略 */ }
  ta.remove();
  return ok;
}

/* ---------- 导出 CSV（纯前端） ---------- */
const EXPORT_COLUMNS = [
  ['域名', 'domain'], ['分组', 'group_name'], ['注册商', 'registrar'],
  ['托管平台', 'hosting_platform'], ['注册日期', 'register_date'],
  ['提醒天数', 'remind_days'],
  ['到期日期', 'expire_date'], ['SSL到期', 'ssl_expire_date'],
  ['监控范围', 'monitor_mode'],
  ['续费价格', 'renewal_cost'], ['币种', 'currency'], ['价格未知', 'cost_unknown'],
  ['状态', 'status'], ['标签', 'tags'], ['续费链接', 'renew_url'], ['备注', 'notes'],
];

function csvCell(value) {
  const text = String(value == null ? '' : value);
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

function exportDomainsCsv(items, label) {
  if (!items || !items.length) { toast(t('export.none'), true); return; }
  const header = EXPORT_COLUMNS.map(([name]) => csvCell(name)).join(',');
  const rows = items.map((d) => EXPORT_COLUMNS.map(([, key]) => {
    let value = d[key];
    if (key === 'cost_unknown') value = value ? '是' : '否';
    if (key === 'monitor_mode') value = value === 'ssl_only' ? '仅SSL' : '完整';
    return csvCell(value);
  }).join(','));
  const csv = '\ufeff' + [header, ...rows].join('\r\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  const stamp = todayLocal();
  link.download = `domains_${stamp}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast(t('export.done', { n: items.length, label: label ? `（${label}）` : '' }));
}

function widthClass(pct) {
  const value = Math.max(5, Math.min(100, Math.round(pct)));
  const bucket = value <= 5 ? 5 : Math.round(value / 10) * 10;
  return `w-${String(bucket).padStart(2, '0')}`;
}

function expiryCell(domain) {
  if (domain.monitor_mode === 'ssl_only') return `<span class="quiet-value muted">${t('mode.notTracked')}</span>`;
  if (!domain.expire_date) return `<span class="badge mute">${t('days.pending')}</span>`;
  const days = daysLeft(domain.expire_date);
  const warnAt = reminderWindow(domain);
  const inactive = domain.status === 'abandoned';
  const cls = inactive || days === null ? '' : days < 0 || days <= 7 ? 'danger' : days <= warnAt ? 'warn' : '';
  const width = days === null ? 4 : Math.max(4, Math.min(100, Math.round(days / 365 * 100)));
  const badge = inactive
    ? `<span class="quiet-value muted">${days === null ? t('days.unknown') : t('days.left', { n: days })}</span>`
    : dayBadge(days, warnAt);
  return `<span class="expiry-line ${inactive ? 'inactive' : ''}"><i class="expiry-dot ${cls}"></i>${escapeHtml(domain.expire_date)}</span>
    <div>${badge}</div>
    <div class="expiry-track ${inactive ? 'inactive' : cls}"><i class="${widthClass(width)}"></i></div>`;
}

const TITLES = {
  dashboard: ['title.dashboard', 'sub.dashboard'],
  domains: ['title.domains', 'sub.domains'],
  history: ['title.history', 'sub.history'],
  import: ['title.import', 'sub.import'],
  settings: ['title.settings', 'sub.settings'],
  logs: ['title.logs', 'sub.logs'],
};

/* ---------- 路由 ---------- */
function currentTab() {
  const match = (location.hash || '').match(/^#\/([a-z]+)$/);
  return match && TABS.includes(match[1]) ? match[1] : 'dashboard';
}

function applyRoute() {
  const tab = currentTab();
  $$('.nav-item').forEach((b) => b.classList.toggle('active', b.dataset.tab === tab));
  $$('.tab').forEach((s) => s.classList.toggle('active', s.id === `tab-${tab}`));
  $('#pageTitle').textContent = t(TITLES[tab][0]);
  $('#pageSubtitle').textContent = t(TITLES[tab][1]);
  if (tab === 'logs') renderLogs();
  if (tab === 'settings') renderSettings();
  if (tab === 'history') renderHistory();
  closeDrawer();
}

function bindRouting() {
  window.addEventListener('hashchange', applyRoute);
  if (!(location.hash || '').match(/^#\/[a-z]+$/)) {
    history.replaceState(null, '', '#/dashboard');
  }
  applyRoute();
}

/* ---------- 侧边栏 ---------- */
function isMobile() { return window.innerWidth <= 720; }
function openDrawer() { $('#app').classList.add('drawer-open'); }
function closeDrawer() { $('#app').classList.remove('drawer-open'); }

function bindSidebar() {
  $('#btnMenu').addEventListener('click', openDrawer);
  $('#sidebarOverlay').addEventListener('click', closeDrawer);
  $('#btnCollapse').addEventListener('click', () => {
    $('#app').classList.toggle('collapsed');
    try { localStorage.setItem('dm_collapsed', $('#app').classList.contains('collapsed') ? '1' : '0'); } catch (e) {}
  });
  try {
    if (localStorage.getItem('dm_collapsed') === '1') $('#app').classList.add('collapsed');
  } catch (e) {}
  window.addEventListener('resize', () => { if (!isMobile()) closeDrawer(); });
}

/* ---------- 认证 ---------- */
function showAuth(mode) {
  const screen = $('#authScreen');
  const setup = mode === 'setup';
  $('#bootScreen').classList.add('hidden');
  $('#app').classList.add('hidden');
  screen.classList.remove('hidden');
  $('#authTitle').textContent = t(setup ? 'auth.setup' : 'auth.login');
  $('#authDesc').textContent = t(state.dataError ? 'auth.dataError' : (setup ? 'auth.descSetup' : 'auth.descLogin'));
  $('#authSubmit').textContent = t(setup ? 'auth.submitSetup' : 'auth.submitLogin');
  $('#authConfirmWrap').classList.toggle('hidden', !setup);
  $('#authConfirm').required = setup;
  $('#authCodeWrap').classList.toggle('hidden', setup || !state.totpEnabled);
  $('#authCode').required = !setup && !!state.totpEnabled;
  // Passkey 登录按钮：仅登录模式、已注册凭据、浏览器支持时显示
  $('#btnPasskeyLogin').classList.toggle('hidden',
    setup || !state.passkeyAvailable || !window.PublicKeyCredential);
  $('#authTokenWrap').classList.toggle('hidden', !setup);
  $('#authToken').required = setup;
  $('#authPassword').value = '';
  $('#authConfirm').value = '';
  $('#authCode').value = '';
  $('#authToken').value = '';
  $('#authError').textContent = '';
  $('#authScreen').dataset.mode = mode;
  setTimeout(() => $('#authPassword').focus(), 50);
}

function hideAuth() {
  $('#bootScreen').classList.add('hidden');
  $('#authScreen').classList.add('hidden');
  $('#app').classList.remove('hidden');
}

function bindAuth() {
  $('#authForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    const mode = $('#authScreen').dataset.mode;
    const password = $('#authPassword').value;
    const errorEl = $('#authError');
    errorEl.textContent = '';
    if (mode === 'setup' && password !== $('#authConfirm').value) {
      errorEl.textContent = t('auth.mismatch'); return;
    }
    try {
      const payload = { password };
      if (mode === 'setup') payload.setup_token = $('#authToken').value.trim();
      else payload.code = $('#authCode').value.trim();
      const result = await api(`/api/auth/${mode}`, { method: 'POST', body: payload });
      state.authed = true;
      hideAuth();
      bindRouting();
      await refreshAll();
    } catch (err) {
      let message = err.message;
      if (err.status === 429 && err.data && err.data.retry_after) {
        message += `（${t('auth.retryMin', { n: Math.ceil(err.data.retry_after / 60) })}）`;
      } else if (err.status === 401 && err.data && err.data.remaining != null) {
        message += `（${t('auth.remaining', { n: err.data.remaining })}）`;
      }
      errorEl.textContent = message;
    }
  });
  $('#btnPasskeyLogin').addEventListener('click', async () => {
    const errorEl = $('#authError');
    errorEl.textContent = '';
    if (!window.PublicKeyCredential) {
      errorEl.textContent = t('passkey.unsupported');
      return;
    }
    try {
      const begin = await api('/api/auth/passkey/login/begin', { method: 'POST', body: {} });
      const cred = await navigator.credentials.get({ publicKey: webauthnOptions(begin.publicKey) });
      if (!cred) { errorEl.textContent = t('passkey.cancelled'); return; }
      const payload = serializeCredential(cred);
      payload.challenge_token = begin.challenge_token;
      await api('/api/auth/passkey/login/finish', { method: 'POST', body: payload });
      state.authed = true;
      hideAuth();
      bindRouting();
      await refreshAll();
    } catch (err) {
      errorEl.textContent = err.message || t('passkey.failed');
    }
  });
  $('#btnLogout').addEventListener('click', async () => {
    try { await api('/api/auth/logout', { method: 'POST', body: {} }); } catch (e) {}
    state.authed = false;
    showAuth('login');
  });
}

async function checkAuth() {
  try {
    const status = await api('/api/auth/status');
    state.totpEnabled = !!status.totp_enabled;
    state.passkeyAvailable = !!(status.passkey && status.passkey.available);
    state.dataError = !!status.data_error;
    if (!status.configured) { showAuth('setup'); return false; }
    if (!status.authenticated) { showAuth('login'); return false; }
    state.authed = true;
    hideAuth();
    return true;
  } catch (err) {
    showAuth('login');
    return false;
  }
}

function bindActions() {
  $('#btnRefresh').addEventListener('click', refreshAll);
  $('#btnCheckAll').addEventListener('click', async () => {
    toast(t('msg.checkingAll'));
    try {
      const result = await api('/api/check', { method: 'POST', body: {} });
      const detail = result.errors.length ? `；${result.errors[0]}` : '';
      const errPart = result.errors.length ? `，${t('msg.errors', { n: result.errors.length })}` : '';
      toast(t('msg.checkAllDone', { n: result.checked }) + errPart + detail, result.errors.length > 0);
      await refreshAll();
    } catch (err) { toast(err.message, true); }
  });
  $('#btnAddDomain').addEventListener('click', () => openDomainDialog(null));
  $('#btnCloseDialog').addEventListener('click', () => $('#domainDialog').close());
  $('#btnCancelDialog').addEventListener('click', () => $('#domainDialog').close());
  $('#domainForm').addEventListener('submit', saveDomain);
  $('#searchInput').addEventListener('input', renderDomains);
  ['#statusFilter', '#groupFilter', '#monitorFilter', '#registrarFilter', '#tagFilter', '#sortFilter'].forEach((sel) => {
    $(sel).addEventListener('change', () => { renderDomains(); updateMoreFilters(); });
  });
  $('#btnMoreFilters').addEventListener('click', () => {
    $('#filterBar').classList.toggle('expanded');
    updateMoreFilters();
  });
  $('#btnClearFilter').addEventListener('click', () => {
    applyFilters({});
    $('#viewFilter').value = 'all';
    updateMoreFilters();
  });
  $('#viewFilter').addEventListener('change', (e) => {
    const view = state.views[e.target.value];
    if (view) applyFilters(view);
    updateMoreFilters();
  });
  $('#btnSaveView').addEventListener('click', () => {
    const name = (prompt(t('filter.viewName'), '') || '').trim();
    if (!name) return;
    state.views[name] = currentFilters();
    saveViews();
    renderViews();
    $('#viewFilter').value = name;
    toast(t('filter.viewSaved', { name }));
  });
  $$('.log-tab').forEach((tab) => tab.addEventListener('click', () => {
    state.activeLog = tab.dataset.log;
    $$('.log-tab').forEach((t) => t.classList.toggle('active', t === tab));
    $$('.log-panel').forEach((p) => p.classList.toggle('active', p.id === `logPanel-${state.activeLog}`));
  }));
  $$('.settings-nav-item').forEach((btn) => btn.addEventListener('click', () => {
    captureSettings();
    state.settingSection = btn.dataset.section;
    renderSettings();
  }));
  $('#btnSaveSettings').addEventListener('click', saveSettings);
  $('#btnTestNotify').addEventListener('click', async () => {
    try {
      const r = await api('/api/notify/test', { method: 'POST', body: {} });
      const resultText = r.results.map((x) => x.channel + (x.ok ? ' ' + t('result.success') : ' ' + t('result.fail'))).join('，') || t('set.noChannel');
      toast(t('set.testResult', { result: resultText }));
    } catch (err) { toast(err.message, true); }
  });
  $('#btnImport').addEventListener('click', importCsv);
  $('#btnClearCsv').addEventListener('click', () => {
    $('#csvText').value = ''; $('#csvFile').value = ''; state.csvB64 = '';
    $('#importResult').textContent = ''; $('#importResult').className = 'result';
  });
  $('#csvFile').addEventListener('change', readCsvFile);
  $('#btnExport').addEventListener('click', () => exportDomainsCsv(state.domains, t('export.all')));
  $('#btnExportFiltered').addEventListener('click', () => {
    const items = filteredDomains();
    exportDomainsCsv(items, t('export.filtered'));
  });
  $('#domainsTable').addEventListener('click', handleDomainAction);
  // 域名文本点击复制（列表与仪表盘通用）
  document.addEventListener('click', async (e) => {
    const btn = e.target.closest('.domain-copy');
    if (!btn) return;
    e.preventDefault();
    const ok = await copyDomainText(btn.dataset.copy || btn.textContent.trim());
    toast(ok ? t('msg.copied', { name: btn.textContent.trim() }) : t('msg.copyFail'), !ok);
  });
  $('#domainsTable').addEventListener('change', (e) => {
    const target = e.target;
    if (target.id === 'checkAll') {
      const items = filteredDomains();
      if (target.checked) items.forEach((x) => state.selectedIds.add(x.id));
      else items.forEach((x) => state.selectedIds.delete(x.id));
      renderDomains();
    } else if (target.classList.contains('row-check')) {
      const id = Number(target.dataset.id);
      if (target.checked) state.selectedIds.add(id);
      else state.selectedIds.delete(id);
      const items = filteredDomains();
      const checkAll = $('#checkAll');
      if (checkAll) checkAll.checked = items.length > 0 && items.every((x) => state.selectedIds.has(x.id));
      updateBatchBar();
    }
  });
  $('#btnBatchEdit').addEventListener('click', openBatchDialog);
  $('#btnBatchDelete').addEventListener('click', batchDelete);
  $('#btnBatchClear').addEventListener('click', () => { state.selectedIds.clear(); renderDomains(); });
  $('#batchForm').addEventListener('submit', saveBatch);
  $('#btnCancelBatch').addEventListener('click', () => $('#batchDialog').close());
  $('#changeDomainFilter').addEventListener('change', () => { state.changeFilter = $('#changeDomainFilter').value; renderHistory(); });
  // 语言切换
  $('#btnLang').addEventListener('click', (e) => {
    e.stopPropagation();
    $('#langMenu').classList.toggle('open');
  });
  $$('#langMenu button').forEach((b) => b.addEventListener('click', (e) => {
    e.stopPropagation();
    I18N.set(b.dataset.lang);
    $('#langMenu').classList.remove('open');
    updateLangTrigger();
  }));
  document.addEventListener('click', () => $('#langMenu').classList.remove('open'));
  // 主题切换
  $('#btnTheme').addEventListener('click', () => Theme.toggle());
  updateLangTrigger();
  Theme.apply();
}

function updateLangTrigger() {
  const btn = $('#btnLang');
  if (!btn) return;
  btn.textContent = I18N.lang === 'en' ? 'EN' : (I18N.lang === 'zh-TW' ? '繁' : '中');
  btn.setAttribute('title', I18N.lang === 'en' ? 'English' : (I18N.lang === 'zh-TW' ? '繁體中文' : '简体中文'));
}

// 语言/主题切换后重渲染所有动态内容
window.rerenderUI = () => {
  if (!state.authed) { showAuth($('#authScreen').dataset.mode || 'login'); return; }
  applyRoute();
  renderDashboard();
  renderDomains();
  renderSettings();
  renderLogs();
  renderHistory();
  renderAudit();
  updateMoreFilters();
  updateLangTrigger();
};

async function refreshAll() {
  // 单个接口异常（例如服务尚未重启、缺少新接口）不应让整个页面空白
  const endpoints = [
    ['dashboard', '/api/dashboard'],
    ['domains', '/api/domains'],
    ['config', '/api/config'],
    ['adapters', '/api/registrars'],
    ['notifications', '/api/notifications'],
    ['checks', '/api/checks'],
    ['changes', '/api/changes'],
    ['snapshots', '/api/snapshots'],
    ['audit', '/api/audit'],
    ['fx', '/api/fx'],
  ];
  const results = await Promise.allSettled(endpoints.map(([, path]) => api(path)));
  const value = (i, fallback) => results[i].status === 'fulfilled' ? results[i].value : fallback;
  const failed = endpoints.filter(([,], i) => results[i].status === 'rejected').map(([key]) => key);

  state.dashboard = value(0, state.dashboard);
  state.domains = value(1, { domains: state.domains }).domains || [];
  state.config = value(2, { config: state.config }).config || state.config || {};
  state.adapters = value(3, { adapters: state.adapters }).adapters || [];
  state.notifications = value(4, { items: state.notifications }).items || [];
  state.checks = value(5, { items: state.checks }).items || [];
  state.changes = value(6, { items: state.changes }).items || [];
  state.snapshots = value(7, { items: state.snapshots }).items || [];
  state.audit = value(8, { items: state.audit }).items || [];
  state.fx = value(9, state.fx);

  buildGroupTones();
  renderDashboard();
  renderDomains();
  renderSettings();
  renderLogs();
  renderHistory();
  renderAudit();
  $('#exportCount').textContent = t('export.count', { n: state.domains.length });
  if (failed.length) toast(t('msg.loadFail', { msg: failed.join(', ') }), true);
}

function costCardValue(d) {
  const fx = fxState();
  if (fx.enabled) {
    return `${currencySymbol(fx.base)}${Number(d.annual_cost || 0).toFixed(2)}`;
  }
  const by = d.cost_by_currency;
  if (by && Object.keys(by).length) {
    return Object.entries(by)
      .map(([code, amount]) => `${currencySymbol(code)}${Number(amount).toFixed(2)}`)
      .join(' · ');
  }
  return `${currencySymbol('CNY')}${Number(d.annual_cost || 0).toFixed(2)}`;
}

function renderDashboard() {
  const d = state.dashboard;
  if (!d) return;
  const cfgDays = ((state.config && state.config.warning_days) || [])
    .map((x) => String(x).trim()).filter((x) => /^\d+$/.test(x));
  const customCount = state.domains.filter((x) => x.remind_days).length;
  const fx = fxState();
  const costHint = (fx.enabled && d.cost_estimated)
    ? (fx.date ? t('cost.estimateHint', { date: fx.date }) : t('cost.estimateHintManual'))
    : t('stat.costHint');
  $('#heroContext').textContent = t('dash.heroContext', {
    days: cfgDays.join(' / ') || '30',
    n: customCount,
  });
  const cards = [
    { label: t('stat.total'), value: d.total, hint: t('stat.totalHint'), cls: '' },
    { label: t('stat.expiring'), value: d.expiring_soon, hint: t('stat.expiringHint'), cls: 'warn' },
    { label: t('stat.expired'), value: d.expired, hint: t('stat.expiredHint'), cls: 'danger' },
    { label: t('stat.ssl'), value: d.ssl_warning, hint: t('stat.sslHint'), cls: 'warn' },
    { label: t('stat.cost'), value: costCardValue(d), hint: costHint, cls: 'ok' },
    { label: t('stat.unknown'), value: d.unknown_dates || 0, hint: t('stat.unknownHint'), cls: 'violet' },
  ];
  $('#statCards').innerHTML = cards.map((c) => `
    <div class="stat ${c.cls}">
      <div class="label">${c.label}</div><div class="value">${c.value}</div><div class="hint">${c.hint}</div>
    </div>`).join('');

  const checked = state.domains.map((x) => x.last_checked).filter(Boolean).sort().pop();
  $('#lastCheckText').textContent = checked
    ? `${t('dash.lastCheck')} ${formatLogTime(checked).slice(0, 16)}`
    : t('dash.notChecked');

  const rows = (d.upcoming || []).filter((x) => x.days_left !== null).slice(0, 10);
  // 按重要性排布：域名 + 分组副标题 → 剩余天数（常驻可见）→ 到期日 → 注册商。
  // 把「剩余」提到第 2 列，中小屏即使表格横向滚动也不会把关键天数藏到最后。
  $('#upcomingTable').innerHTML = rows.length ? `
    <thead><tr><th>${t('th.domain')}</th><th>${t('th.remain')}</th><th>${t('th.expireDate')}</th><th>${t('th.registrar')}</th></tr></thead>
    <tbody>${rows.map((x) => `<tr>
      <td><div class="domain-cell">${domainLinkHTML(x.domain)}</div>
          <div class="sub">${groupChip(x.group_name)}</div></td>
      <td>${dayBadge(x.days_left, reminderWindow(x))}</td>
      <td>${escapeHtml(x.expire_date)}</td>
      <td>${escapeHtml(x.registrar || t('unfilled'))}</td>
    </tr>`).join('')}</tbody>` : `<tbody><tr><td class="table-empty">${t('empty.upcoming')}</td></tr></tbody>`;

  const localName = (name) => {
    if (name === '未分组') return t('filter.ungrouped');
    if (name === '未填写') return t('unfilled');
    return name;
  };
  const renderBars = (items, meta, byGroup = false) => {
    if (!items || !items.length) return `<div class="muted">${t('empty.group')}</div>`;
    const max = Math.max(1, ...items.map((x) => x.count));
    return items.map((x) => {
      const tone = byGroup ? groupToneClass(x.name) : '';
      return `<div class="bar-row ${tone}">
        <div class="bar-name" title="${escapeHtml(localName(x.name))}">${escapeHtml(localName(x.name))}</div>
        <div class="bar-track"><div class="bar-fill ${widthClass(x.count / max * 100)}"></div></div>
        <div class="bar-meta">${meta(x)}</div>
      </div>`;
    }).join('');
  };
  $('#groupBreakdown').innerHTML = renderBars(d.by_group, (x) => t('unit.count', { n: x.count }), true);
  $('#registrarBreakdown').innerHTML = renderBars(d.by_registrar, (x) => {
    const by = x.cost_by_currency || (x.cost ? { CNY: x.cost } : {});
    const cost = Object.entries(by).map(([code, amount]) =>
      `${currencySymbol(code)}${Number(amount).toFixed(0)}`).join(' · ');
    const converted = (fx.enabled && x.cost_converted)
      ? `${cost ? ' ' : ''}≈ ${currencySymbol(fx.base)}${Number(x.cost_converted).toFixed(0)}`
      : '';
    return t('unit.count', { n: x.count }) + (cost ? t('unit.cost', { n: cost + converted }) : '');
  });

  const recent = d.recent_notifications || [];
  $('#recentNotifyTable').innerHTML = recent.length ? `
    <thead><tr><th>${t('th.time')}</th><th>${t('th.channel')}</th><th>${t('th.title')}</th><th>${t('th.result')}</th></tr></thead>
    <tbody>${recent.map((x) => `<tr>
      <td>${formatLogTime(x.created_at)}</td>
      <td><span class="badge blue">${escapeHtml(x.channel)}</span></td>
      <td>${escapeHtml(x.title)}</td>
      <td>${x.status === 'ok' ? `<span class="badge ok">${t('result.success')}</span>` : `<span class="badge danger" title="${escapeHtml(x.error)}">${t('result.fail')}</span>`}</td>
    </tr>`).join('')}</tbody>` : `<tbody><tr><td class="table-empty">${t('empty.notify')}</td></tr></tbody>`;

  const recentChanges = d.recent_changes || [];
  $('#recentChangesTable').innerHTML = recentChanges.length ? `
    <thead><tr><th>${t('th.time')}</th><th>${t('th.domain')}</th><th>${t('th.field')}</th><th>${t('th.old')}</th><th>${t('th.new')}</th></tr></thead>
    <tbody>${recentChanges.map((x) => `<tr>
      <td>${formatLogTime(x.created_at)}</td>
      <td><a href="#/history" class="domain-link">${escapeHtml(x.domain)}</a></td>
      <td><span class="badge blue">${escapeHtml(changeLabel(x))}</span></td>
      <td class="sub">${escapeHtml(displayValue(x.field, x.old_value))}</td>
      <td class="sub">${escapeHtml(displayValue(x.field, x.new_value))}</td>
    </tr>`).join('')}</tbody>` : `<tbody><tr><td class="table-empty">${t('empty.change')}</td></tr></tbody>`;
}

function fillFilterSelect(el, values, allKey) {
  if (!el) return;
  const current = el.value;
  el.innerHTML = `<option value="all">${t(allKey)}</option>` +
    values.map((v) => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`).join('');
  el.value = values.includes(current) ? current : 'all';
}

function populateGroups() {
  const names = (state.dashboard && state.dashboard.by_group || []).map((x) => x.name);
  fillFilterSelect($('#groupFilter'), names, 'filter.allGroups');
  $('#groupOptions').innerHTML = names.map((g) => `<option value="${escapeHtml(g)}"></option>`).join('');
  const registrars = [...new Set(state.domains.map((x) => x.registrar).filter(Boolean))].sort();
  const tags = [...new Set(state.domains.flatMap((x) => String(x.tags || '')
    .split(/[,，]/).map((s) => s.trim()).filter(Boolean)))].sort();
  fillFilterSelect($('#registrarFilter'), registrars, 'filter.allRegistrars');
  fillFilterSelect($('#tagFilter'), tags, 'filter.allTags');
}

function loadViews() {
  try { state.views = JSON.parse(localStorage.getItem('dm_views') || '{}') || {}; }
  catch (e) { state.views = {}; }
}

function saveViews() {
  try { localStorage.setItem('dm_views', JSON.stringify(state.views)); } catch (e) {}
}

function renderViews() {
  const el = $('#viewFilter');
  if (!el) return;
  const current = el.value;
  el.innerHTML = `<option value="all">${t('filter.allViews')}</option>` +
    Object.keys(state.views).map((name) => `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`).join('');
  el.value = state.views[current] ? current : 'all';
  updateMoreFilters();
}

function currentFilters() {
  return {
    search: $('#searchInput').value || '',
    status: $('#statusFilter').value,
    group: $('#groupFilter').value,
    registrar: $('#registrarFilter').value,
    tag: $('#tagFilter').value,
    monitor: $('#monitorFilter') ? $('#monitorFilter').value : 'all',
    sort: $('#sortFilter').value,
  };
}

function applyFilters(f) {
  $('#searchInput').value = f.search || '';
  $('#statusFilter').value = f.status || 'all';
  $('#groupFilter').value = f.group || 'all';
  $('#registrarFilter').value = f.registrar || 'all';
  $('#tagFilter').value = f.tag || 'all';
  if ($('#monitorFilter')) $('#monitorFilter').value = f.monitor || 'all';
  $('#sortFilter').value = f.sort || 'expire_asc';
  renderDomains();
  updateMoreFilters();
}

function updateMoreFilters() {
  const bar = $('#filterBar');
  const btn = $('#btnMoreFilters');
  if (!bar || !btn) return;
  const active = ['#monitorFilter', '#registrarFilter', '#tagFilter', '#sortFilter', '#viewFilter'].filter((sel) => {
    const el = $(sel);
    if (!el) return false;
    return el.value && el.value !== (sel === '#sortFilter' ? 'expire_asc' : 'all');
  }).length;
  const expanded = bar.classList.contains('expanded');
  btn.classList.toggle('has-active', active > 0);
  btn.setAttribute('aria-expanded', expanded ? 'true' : 'false');
  const label = $('#moreFilterLabel');
  if (label) label.textContent = (expanded ? t('filter.less') : t('filter.more')) + (active ? ` · ${active}` : '');
}

function filteredDomains() {
  const keyword = ($('#searchInput').value || '').trim().toLowerCase();
  const filter = $('#statusFilter').value;
  const group = $('#groupFilter').value;
  const registrar = $('#registrarFilter').value;
  const tag = $('#tagFilter').value;
  const monitor = $('#monitorFilter') ? $('#monitorFilter').value : 'all';
  const sort = $('#sortFilter').value;
  let items = state.domains.slice();
  if (keyword) {
    items = items.filter((x) => [x.domain, x.registrar, x.hosting_platform, x.tags, x.notes, x.group_name]
      .some((v) => String(v || '').toLowerCase().includes(keyword)));
  }
  if (group !== 'all') items = items.filter((x) => (x.group_name || t('filter.ungrouped')) === group);
  if (registrar !== 'all') items = items.filter((x) => x.registrar === registrar);
  if (tag !== 'all') items = items.filter((x) => String(x.tags || '').split(/[,，]/).map((s) => s.trim()).includes(tag));
  if (monitor !== 'all') items = items.filter((x) => (x.monitor_mode || 'full') === monitor);
  if (filter === 'expiring') items = items.filter((x) => { const n = daysLeft(x.expire_date); return n !== null && n >= 0 && n <= 30; });
  if (filter === 'expired') items = items.filter((x) => { const n = daysLeft(x.expire_date); return n !== null && n < 0; });
  if (filter === 'missing') items = items.filter((x) => !x.expire_date);
  if (filter === 'active') items = items.filter((x) => x.status === 'active');
  const expireKey = (x) => x.expire_date || '9999-12-31';
  if (sort === 'expire_asc') items.sort((a, b) => expireKey(a).localeCompare(expireKey(b)));
  if (sort === 'expire_desc') items.sort((a, b) => expireKey(b).localeCompare(expireKey(a)));
  // SSL 到期日：无 SSL 数据的域名始终排末尾（升降序皆是），避免空值干扰判断
  const sslKey = (x) => x.ssl_expire_date || '';
  if (sort === 'ssl_expire_asc') items.sort((a, b) => {
    const av = sslKey(a), bv = sslKey(b);
    if (!av && !bv) return 0;
    if (!av) return 1;
    if (!bv) return -1;
    return av.localeCompare(bv);
  });
  if (sort === 'ssl_expire_desc') items.sort((a, b) => {
    const av = sslKey(a), bv = sslKey(b);
    if (!av && !bv) return 0;
    if (!av) return 1;
    if (!bv) return -1;
    return bv.localeCompare(av);
  });
  if (sort === 'cost_desc') items.sort((a, b) => (Number(b.renewal_cost) || 0) - (Number(a.renewal_cost) || 0));
  if (sort === 'domain_asc') items.sort((a, b) => String(a.domain).localeCompare(String(b.domain)));
  return items;
}

function updateBatchBar() {
  const bar = $('#batchBar');
  if (!bar) return;
  const count = state.selectedIds.size;
  bar.hidden = count === 0;
  if (count) $('#batchCount').textContent = t('batch.selected', { n: count });
}

function renderDomains() {
  populateGroups();
  const items = filteredDomains();
  const visible = new Set(items.map((x) => x.id));
  for (const id of Array.from(state.selectedIds)) {
    if (!visible.has(id)) state.selectedIds.delete(id);
  }

  const total = state.domains.length;
  $('#domainCount').innerHTML = items.length === total
    ? t('filter.countAll', { n: total })
    : t('filter.countFiltered', { n: items.length, total });
  $('#domainsTable').innerHTML = items.length ? `
    <thead><tr><th class="check-col"><input type="checkbox" id="checkAll" title="${t('batch.selectAll')}" ${items.every((x) => state.selectedIds.has(x.id)) ? 'checked' : ''}><span class="select-all-label">${t('batch.selectAll')}</span></th><th>${t('th.domain')}</th><th>${t('th.registrarPlatform')}</th><th>${t('th.expire')}</th><th>${t('th.ssl')}</th><th>${t('th.price')}</th><th>${t('th.status')}</th><th>${t('th.action')}</th></tr></thead>
    <tbody>${items.map((x) => {
      const sslDays = daysLeft(x.ssl_expire_date);
      const statusText = t('status.' + x.status);
      const tags = String(x.tags || '').split(/[,，]/).map((s) => s.trim()).filter(Boolean);
      const modeTag = x.monitor_mode === 'ssl_only' ? `<span class="tag-label mode-tag">${t('mode.sslOnly')}</span>` : '';
      const remindTag = x.remind_days ? `<span class="tag-label remind-tag">${t('list.remind', { days: x.remind_days })}</span>` : '';
      const held = heldPeriodText(x.register_date);
      const heldTag = held ? `<span class="tag-label held-tag" title="${escapeHtml(t('held.title', { date: x.register_date }))}">${escapeHtml(held)}</span>` : '';
      // 窄屏折叠注册商/托管、SSL、价格列时，在域名第二行保留这些信息
      const compactRegistrar = [x.registrar, x.hosting_platform].filter(Boolean).map(escapeHtml).join(' · ');
      const compactInfo = `${compactRegistrar ? `<span class="compact-only compact-registrar">${compactRegistrar}</span>` : ''}<span class="compact-only compact-ssl">${escapeHtml(t('th.ssl'))} ${dayBadge(sslDays)}</span><span class="compact-only compact-price">${costHtml(x)}${costEstimateHtml(x, true)}</span>`;
      const expiryDays = daysLeft(x.expire_date);
      const inactive = x.status === 'abandoned';
      const renewDue = expiryDays !== null && expiryDays <= reminderWindow(x);
      const renewBtn = inactive || x.monitor_mode === 'ssl_only' ? '' : `<button class="btn small ${renewDue ? 'primary' : 'soft'}" data-action="renew" data-id="${x.id}" data-i18n-title="action.renewTitle" title="${t('action.renewTitle')}">${t('action.renew')}</button>`;
      const fillBtn = x.expire_date || inactive || x.monitor_mode === 'ssl_only' ? '' : `<button class="btn small soft" data-action="fill" data-id="${x.id}" title="${t('action.fillTitle')}">${t('action.fill')}</button>`;
      return `<tr>
        <td class="check-col"><input type="checkbox" class="row-check" data-id="${x.id}" ${state.selectedIds.has(x.id) ? 'checked' : ''}></td>
        <td data-label="${t('th.domain')}"><div class="domain-cell">${domainLinkHTML(x.domain)}</div>
            <div class="meta-line">${groupChip(x.group_name)}${tags.map((tag) => `<span class="tag-label">${escapeHtml(tag)}</span>`).join('')}${remindTag}${modeTag}${heldTag}${compactInfo}</div></td>
        <td data-label="${t('th.registrarPlatform')}">${escapeHtml(x.registrar || '—')}<div class="sub">${escapeHtml(x.hosting_platform || '—')}</div></td>
        <td data-label="${t('th.expire')}">${expiryCell(x)}</td>
        <td data-label="${t('th.ssl')}">${dayBadge(sslDays)}</td>
        <td class="num" data-label="${t('th.price')}">${costHtml(x)}${costEstimateHtml(x)}</td>
        <td data-label="${t('th.status')}"><span class="status-label"><i class="status-dot ${x.status === 'active' ? 'ok' : ''}"></i>${statusText === 'status.' + x.status ? escapeHtml(x.status) : statusText}</span></td>
        <td data-label="${t('th.action')}"><div class="actions">
          <span class="action-slot">${renewBtn}</span><span class="action-secondary">${fillBtn}<button class="btn small ghost" data-action="edit" data-id="${x.id}">${t('action.edit')}</button>
          <button class="btn small ghost" data-action="check" data-id="${x.id}">${t('action.check')}</button>
          <button class="btn small danger" data-action="delete" data-id="${x.id}">${t('action.delete')}</button></span>
        </div></td>
      </tr>`;
    }).join('')}</tbody>` : `<tbody><tr><td class="table-empty">${t('empty.domains')}</td></tr></tbody>`;
  updateBatchBar();
}

function handleDomainAction(event) {
  const button = event.target.closest('button[data-action]');
  if (!button) return;
  const id = Number(button.dataset.id);
  const domain = state.domains.find((x) => x.id === id);
  if (!domain) return;
  const action = button.dataset.action;
  if (action === 'edit') openDomainDialog(domain);
  if (action === 'fill') {
    openDomainDialog(domain);
    setTimeout(() => $('#domainForm').elements.expire_date.focus(), 60);
  }
  if (action === 'renew') {
    if (domain.renew_url) window.open(domain.renew_url, '_blank', 'noopener,noreferrer');
    else { toast(t('msg.noRenewUrl'), true); openDomainDialog(domain); }
  }
  if (action === 'delete') {
    if (!confirm(t('confirm.delete', { name: domain.domain }))) return;
    api(`/api/domains/${id}`, { method: 'DELETE' })
      .then(() => { toast(t('msg.deleted')); refreshAll(); })
      .catch((err) => toast(err.message, true));
  }
  if (action === 'check') {
    toast(t('msg.checking', { name: domain.domain }));
    api('/api/check', { method: 'POST', body: { id } })
      .then((result) => {
        const detail = result.errors.length ? `；${result.errors[0]}` : '';
        const errPart = result.errors.length ? `，${t('msg.errors', { n: result.errors.length })}` : '';
        toast(t('msg.checkDone', { name: domain.domain }) + errPart + detail, result.errors.length > 0);
        refreshAll();
      })
      .catch((err) => toast(err.message, true));
  }
}

function openDomainDialog(item) {
  const form = $('#domainForm');
  form.reset();
  state.editingId = item ? item.id : null;
  $('#dialogTitle').textContent = t(item ? 'dlg.edit' : 'dlg.add');
  const fields = ['domain', 'group_name', 'registrar', 'hosting_platform', 'register_date',
    'expire_date', 'status', 'tags', 'renew_url', 'notes', 'remind_days'];
  fields.forEach((name) => {
    const input = form.elements[name];
    if (input && item) input.value = item[name] == null ? '' : item[name];
  });
  form.elements.auto_check.checked = item ? Boolean(item.auto_check) : true;
  form.elements.monitor_mode.value = item && item.monitor_mode ? item.monitor_mode : 'full';
  const costState = item
    ? (item.cost_unknown ? 'unknown' : (Number(item.renewal_cost) === 0 ? 'free' : 'known'))
    : 'known';
  form.elements.cost_state.value = costState;
  form.elements.renewal_cost.value = item && !item.cost_unknown ? (item.renewal_cost || 0) : '';
  const curSel = form.elements.currency;
  if (item && item.currency && !Array.from(curSel.options).some((o) => o.value === item.currency)) {
    curSel.add(new Option(item.currency, item.currency));
  }
  curSel.value = item ? (item.currency || 'CNY') : 'CNY';
  $('#domainDialog').showModal();
  form.elements.domain.focus();
}

function openBatchDialog() {
  if (!state.selectedIds.size) return;
  $('#batchHint').textContent = t('batch.hintCount', { n: state.selectedIds.size });
  const form = $('#batchForm');
  form.elements.group_name.value = '';
  form.elements.registrar.value = '';
  form.elements.renewal_cost.value = '';
  form.elements.cost_mode.value = 'keep';
  form.elements.currency.value = '';
  form.elements.monitor_mode.value = 'keep';
  form.elements.remind_days.value = '';
  $('#batchDialog').showModal();
}

async function saveBatch(event) {
  event.preventDefault();
  const form = $('#batchForm');
  const ids = Array.from(state.selectedIds);
  const patch = {};
  const group = form.elements.group_name.value.trim();
  const registrar = form.elements.registrar.value.trim();
  const costRaw = form.elements.renewal_cost.value.trim();
  const mode = form.elements.cost_mode.value;
  if (group) patch.group_name = group;
  if (registrar) patch.registrar = registrar;
  if (mode === 'free') { patch.renewal_cost = 0; patch.cost_unknown = false; }
  else if (mode === 'unknown') { patch.cost_unknown = true; }
  else if (mode === 'known' || costRaw) {
    if (!costRaw || Number.isNaN(Number(costRaw))) { toast(t('batch.badCost'), true); return; }
    patch.renewal_cost = Number(costRaw);
    patch.cost_unknown = false;
  }
  const monitorMode = form.elements.monitor_mode.value;
  if (monitorMode && monitorMode !== 'keep') patch.monitor_mode = monitorMode;
  const currency = form.elements.currency.value.trim();
  if (currency) patch.currency = currency;
  const remindDays = form.elements.remind_days.value.trim();
  if (remindDays) patch.remind_days = remindDays;
  if (!Object.keys(patch).length) { toast(t('batch.nothing'), true); return; }
  try {
    const r = await api('/api/domains/batch', { method: 'POST', body: { ids, patch } });
    $('#batchDialog').close();
    state.selectedIds.clear();
    toast(t('batch.done', { n: r.updated }));
    await refreshAll();
  } catch (err) { toast(err.message, true); }
}

async function batchDelete() {
  const ids = Array.from(state.selectedIds);
  if (!ids.length) return;
  if (!confirm(t('batch.deleteConfirm', { n: ids.length }))) return;
  try {
    const r = await api('/api/domains/batch-delete', { method: 'POST', body: { ids } });
    state.selectedIds.clear();
    toast(t('batch.deleted', { n: r.deleted }));
    await refreshAll();
  } catch (err) { toast(err.message, true); }
}

async function saveDomain(event) {
  event.preventDefault();
  const form = $('#domainForm');
  const data = {};
  ['domain', 'group_name', 'registrar', 'hosting_platform', 'register_date', 'expire_date',
    'status', 'tags', 'renew_url', 'notes', 'monitor_mode', 'remind_days', 'currency'].forEach((name) => {
    const input = form.elements[name];
    data[name] = input ? String(input.value || '').trim() : '';
  });
  const costState = form.elements.cost_state.value;
  data.cost_unknown = costState === 'unknown' ? 1 : 0;
  data.renewal_cost = costState === 'free' ? 0 : Number(form.elements.renewal_cost.value || 0);
  data.expire_manual = data.expire_date ? 1 : 0;
  data.register_manual = data.register_date ? 1 : 0;
  data.auto_check = Boolean(form.elements.auto_check.checked);
  if (!data.domain) { toast(t('dlg.domainRequired'), true); return; }
  try {
    if (state.editingId) {
      await api(`/api/domains/${state.editingId}`, { method: 'PUT', body: data });
      $('#domainDialog').close();
      toast(t('set.savedHint'));
      await refreshAll();
      return;
    }
    const result = await api('/api/domains', { method: 'POST', body: data });
    const id = result.item.id;
    $('#domainDialog').close();
    // 先刷新列表，让新域名立刻可见；检查在后台进行，完成后再刷新一次
    await refreshAll();
    toast(t('dlg.save'));
    if (!data.auto_check) return;
    try {
      const check = await api('/api/check', { method: 'POST', body: { id } });
      await refreshAll();
      toast(check.errors.length
        ? `${t('dlg.add')}；${t('msg.errors', { n: check.errors.length })}：${check.errors[0]}`
        : t('msg.checkDone', { name: data.domain }), check.errors.length > 0);
    } catch (err) {
      await refreshAll();
      toast(t('msg.loadFail', { msg: err.message }), true);
    }
  } catch (err) { toast(err.message, true); }
}

function readCsvFile(event) {
  const file = event.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    const bytes = new Uint8Array(reader.result);
    let binary = '';
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
      binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
    }
    state.csvB64 = btoa(binary);
    $('#importResult').textContent = t('import.selected', { name: file.name });
    $('#importResult').className = 'result';
  };
  reader.readAsArrayBuffer(file);
}

async function importCsv() {
  const text = $('#csvText').value.trim();
  if (!text && !state.csvB64) { toast(t('import.empty'), true); return; }
  try {
    const payload = state.csvB64 && !text ? { content_b64: state.csvB64 } : { content: text };
    const result = await api('/api/domains/import', { method: 'POST', body: payload });
    let message = t('import.parsed', { parsed: result.parsed, n: result.imported });
    if (result.auto_checked) message += ' ' + t('import.autocheck', { n: result.auto_checked });
    if (result.errors.length) message += `\n${t('import.issue')}\n${result.errors.join('\n')}`;
    $('#importResult').textContent = message;
    $('#importResult').className = 'result' + (result.errors.length ? ' error' : '');
    toast(t('import.done', { n: result.imported, checked: result.auto_checked || 0 }));
    refreshAll();
  } catch (err) { toast(err.message, true); }
}

function setPath(obj, path, value) {
  const parts = path.split('.');
  let node = obj;
  for (let i = 0; i < parts.length - 1; i++) {
    if (!node[parts[i]] || typeof node[parts[i]] !== 'object') node[parts[i]] = {};
    node = node[parts[i]];
  }
  node[parts[parts.length - 1]] = value;
}

function field(label, path, value, type = 'text', extra = '') {
  if (type === 'checkbox') {
    return `<label class="check-line"><input type="checkbox" data-path="${path}" data-type="bool" ${value ? 'checked' : ''}> ${label}</label>`;
  }
  if (type === 'select') {
    const options = extra.split(',').map((o) => `<option value="${o}" ${String(value) === o ? 'selected' : ''}>${o}</option>`).join('');
    return `<label class="field"><span>${label}</span><select class="input" data-path="${path}">${options}</select></label>`;
  }
  const ph = extra ? ` placeholder="${escapeHtml(extra)}"` : '';
  return `<label class="field"><span>${label}</span><input class="input" type="${type}" data-path="${path}" value="${escapeHtml(value == null ? '' : value)}"${ph}></label>`;
}

function mergeDeep(base, extra) {
  const out = Array.isArray(base) ? [...base] : { ...(base || {}) };
  for (const [key, value] of Object.entries(extra || {})) {
    if (value && typeof value === 'object' && !Array.isArray(value)) {
      out[key] = mergeDeep(out[key] && typeof out[key] === 'object' ? out[key] : {}, value);
    } else {
      out[key] = value;
    }
  }
  return out;
}

// 切换分区前把当前表单捕获到草稿，避免跨分区编辑丢失
function captureSettings() {
  $$('#settingsForm [data-path]').forEach((input) => {
    const path = input.dataset.path;
    let value;
    if (input.dataset.type === 'bool') value = input.checked;
    else if (input.type === 'number') value = Number(input.value || 0);
    else if (path === 'warning_days') value = input.value.split(',').map((x) => x.trim()).filter(Boolean);
    else value = input.value;
    setPath(state.settingsDraft, path, value);
  });
}

function copyText(value) {
  if (navigator.clipboard && window.isSecureContext) {
    return navigator.clipboard.writeText(value);
  }
  const ta = document.createElement('textarea');
  ta.value = value;
  ta.style.position = 'absolute';
  ta.style.left = '-9999px';
  document.body.appendChild(ta);
  ta.select();
  try { document.execCommand('copy'); } catch (e) {}
  document.body.removeChild(ta);
  return Promise.resolve();
}

function passkeyDate(ts) {
  if (!ts) return t('passkey.never');
  const d = new Date(ts * 1000);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleString();
}

async function renderPasskeyPanel() {
  const panel = $('#passkeyPanel');
  if (!panel) return;
  const supported = !!window.PublicKeyCredential;
  panel.innerHTML = `<p class="muted">${t('set.passkeyLoading')}</p>`;
  let credentials = [];
  try {
    const r = await api('/api/auth/passkey/status', { method: 'POST', body: {} });
    credentials = r.credentials || [];
    state.passkeyAvailable = credentials.length > 0;
  } catch (err) { panel.innerHTML = `<p class="auth-error">${escapeHtml(err.message)}</p>`; return; }

  const list = credentials.length
    ? credentials.map((c) => `<div class="passkey-item">
        <div class="passkey-item-main">
          <strong>${escapeHtml(c.name || t('passkey.unnamed'))}</strong>
          <span class="muted">${t('passkey.created')} ${escapeHtml(passkeyDate(c.created_at))} · ${t('passkey.lastUsed')} ${escapeHtml(passkeyDate(c.last_used_at))}</span>
        </div>
        <button class="btn small ghost passkey-delete" data-id="${escapeHtml(c.id)}">${t('passkey.delete')}</button>
      </div>`).join('')
    : `<p class="muted">${t('passkey.empty')}</p>`;

  panel.innerHTML = `
    ${supported ? '' : `<p class="hint-box warning">${t('passkey.unsupported')}</p>`}
    <div class="passkey-list">${list}</div>
    <div class="passkey-register">
      <label class="field"><span>${t('passkey.name')}</span><input class="input" id="passkeyName" placeholder="${t('passkey.namePh')}" maxlength="60"></label>
      <label class="field"><span>${t('set.pwd')}</span><input class="input" type="password" id="passkeyPwd" autocomplete="current-password"></label>
      <button class="btn primary" id="btnAddPasskey" ${supported ? '' : 'disabled'}>${t('passkey.add')}</button>
    </div>
    <p class="hint-box">${t('passkey.recommend')}</p>
  `;

  $('#btnAddPasskey').addEventListener('click', async () => {
    const password = $('#passkeyPwd').value;
    const name = $('#passkeyName').value.trim();
    if (!password) { toast(t('passkey.needPwd'), true); return; }
    try {
      const begin = await api('/api/auth/passkey/register/begin', { method: 'POST', body: {} });
      const cred = await navigator.credentials.create({ publicKey: webauthnOptions(begin.publicKey) });
      if (!cred) { toast(t('passkey.cancelled'), true); return; }
      const payload = serializeCredential(cred);
      payload.challenge_token = begin.challenge_token;
      payload.password = password;
      payload.name = name;
      await api('/api/auth/passkey/register/finish', { method: 'POST', body: payload });
      toast(t('passkey.added'));
      $('#passkeyPwd').value = '';
      $('#passkeyName').value = '';
      await renderPasskeyPanel();
    } catch (err) { toast(err.message, true); }
  });

  $$('.passkey-delete').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const password = window.prompt(t('passkey.deletePwd'));
      if (!password) return;
      try {
        await api('/api/auth/passkey/delete', {
          method: 'POST', body: { id: btn.dataset.id, password },
        });
        toast(t('passkey.deleted'));
        await renderPasskeyPanel();
      } catch (err) { toast(err.message, true); }
    });
  });
}

async function renderTotpPanel() {
  const panel = $('#totpPanel');
  if (!panel) return;
  panel.innerHTML = `<p class="muted">${t('set.totpLoading')}</p>`;
  let status;
  try {
    status = await api('/api/auth/totp/status');
  } catch (err) {
    if ($('#totpPanel')) $('#totpPanel').innerHTML = `<p class="auth-error">${escapeHtml(err.message)}</p>`;
    return;
  }
  if (!$('#totpPanel')) return;
  state.totpEnabled = !!status.enabled;

  const secretBox = (secret, uri, qr) => `${qr ? `<div class="totp-qr">${qr}</div>` : ''}
    <div class="totp-secret"><code>${escapeHtml(secret)}</code>
    <button type="button" class="btn ghost small" id="btnCopySecret">${t('set.totpCopySecret')}</button></div>
    <div class="totp-uri"><button type="button" class="btn soft small" id="btnCopyUri">${t('set.totpCopyUri')}</button>
    <span class="muted">${t('set.totpUriHint')}</span></div>`;
  const recoveryBox = (codes) => `<div class="recovery-box">
    <p class="muted">${t('set.totpRecoveryDesc')}</p>
    <pre>${escapeHtml(codes.join('\n'))}</pre>
    <button type="button" class="btn ghost small" id="btnCopyRecovery">${t('set.totpCopyRecovery')}</button>
  </div>`;
  const bindCopy = (id, value) => {
    const btn = $(id);
    if (btn) btn.addEventListener('click', async () => {
      try { await copyText(value); toast(t('set.copied')); }
      catch (e) { toast(e.message, true); }
    });
  };

  if (!status.enabled) {
    if (status.has_pending && status.pending_secret) {
      panel.innerHTML = `<div class="totp-status"><span class="badge warn">${t('set.totpPending')}</span></div>
        <p class="muted">${t('set.totpStep1')}</p>
        ${secretBox(status.pending_secret, status.pending_uri, status.pending_qr)}
        <p class="hint-box">${t('set.totpManualHint')}</p>
        <label class="field"><span>${t('set.totpCode')}</span><input class="input" id="totpEnableCode" inputmode="numeric" autocomplete="one-time-code" placeholder="000000" maxlength="6"></label>
        <div class="totp-actions">
          <button type="button" class="btn primary" id="btnTotpEnable">${t('set.totpEnable')}</button>
          <button type="button" class="btn ghost" id="btnTotpCancel">${t('set.totpCancel')}</button>
        </div>`;
      bindCopy('#btnCopySecret', status.pending_secret);
      bindCopy('#btnCopyUri', status.pending_uri);
      $('#btnTotpCancel').addEventListener('click', async () => {
        try { await api('/api/auth/totp/cancel', { method: 'POST', body: {} }); renderTotpPanel(); }
        catch (err) { toast(err.message, true); }
      });
      $('#btnTotpEnable').addEventListener('click', async () => {
        const code = $('#totpEnableCode').value.trim();
        if (!/^\d{6}$/.test(code)) { toast(t('set.totpCodeInvalid'), true); return; }
        try {
          const r = await api('/api/auth/totp/enable', { method: 'POST', body: { code } });
          state.totpEnabled = true;
          panel.innerHTML = `<div class="totp-status"><span class="badge ok">${t('set.totpOn')}</span></div>
            <p class="muted">${t('set.totpRecoveryTitle')}</p>
            ${recoveryBox(r.recovery_codes)}
            <button type="button" class="btn primary" id="btnRecoverySaved">${t('set.totpSaved')}</button>`;
          bindCopy('#btnCopyRecovery', r.recovery_codes.join('\n'));
          $('#btnRecoverySaved').addEventListener('click', renderTotpPanel);
        } catch (err) { toast(err.message, true); }
      });
    } else {
      panel.innerHTML = `<div class="totp-status"><span class="badge mute">${t('set.totpOff')}</span></div>
        <p class="muted">${t('set.totpOffDesc')}</p>
        <button type="button" class="btn primary" id="btnTotpBegin">${t('set.totpStart')}</button>`;
      $('#btnTotpBegin').addEventListener('click', async () => {
        try { await api('/api/auth/totp/setup', { method: 'POST', body: {} }); renderTotpPanel(); }
        catch (err) { toast(err.message, true); }
      });
    }
    return;
  }

  panel.innerHTML = `<div class="totp-status"><span class="badge ok">${t('set.totpOn')}</span>
      <span class="muted">${t('set.totpRecoveryLeft', { n: status.recovery_left })}</span></div>
    <p class="muted">${t('set.totpOnDesc')}</p>
    <div class="totp-action">
      <h3>${t('set.totpRegenerate')}</h3>
      <p class="muted">${t('set.totpRegenerateDesc')}</p>
      <div class="field-row">
        <label class="field"><span>${t('set.pwd')}</span><input class="input" type="password" id="totpRegPwd" autocomplete="current-password"></label>
        <label class="field"><span>${t('set.totpCode')}</span><input class="input" id="totpRegCode" inputmode="numeric" autocomplete="one-time-code" placeholder="000000 / XXXXX-XXXXX"></label>
      </div>
      <button type="button" class="btn ghost" id="btnTotpRegenerate">${t('set.totpRegenerate')}</button>
    </div>
    <div class="totp-action danger-zone">
      <h3>${t('set.totpDisable')}</h3>
      <p class="muted">${t('set.totpDisableDesc')}</p>
      <div class="field-row">
        <label class="field"><span>${t('set.pwd')}</span><input class="input" type="password" id="totpOffPwd" autocomplete="current-password"></label>
        <label class="field"><span>${t('set.totpCode')}</span><input class="input" id="totpOffCode" inputmode="numeric" autocomplete="one-time-code" placeholder="000000 / XXXXX-XXXXX"></label>
      </div>
      <button type="button" class="btn ghost" id="btnTotpDisable">${t('set.totpDisable')}</button>
    </div>`;

  const showNewCodes = (codes) => {
    panel.innerHTML = `<div class="totp-status"><span class="badge ok">${t('set.totpOn')}</span></div>
      <p class="muted">${t('set.totpRecoveryTitle')}</p>
      ${recoveryBox(codes)}
      <button type="button" class="btn primary" id="btnRecoverySaved">${t('set.totpSaved')}</button>`;
    bindCopy('#btnCopyRecovery', codes.join('\n'));
    $('#btnRecoverySaved').addEventListener('click', renderTotpPanel);
  };
  $('#btnTotpRegenerate').addEventListener('click', async () => {
    try {
      const r = await api('/api/auth/totp/recovery', { method: 'POST', body: {
        password: $('#totpRegPwd').value, code: $('#totpRegCode').value.trim(),
      } });
      showNewCodes(r.recovery_codes);
    } catch (err) { toast(err.message, true); }
  });
  $('#btnTotpDisable').addEventListener('click', async () => {
    try {
      await api('/api/auth/totp/disable', { method: 'POST', body: {
        password: $('#totpOffPwd').value, code: $('#totpOffCode').value.trim(),
      } });
      state.totpEnabled = false;
      toast(t('set.totpDisabled'));
      state.authed = false;
      showAuth('login');
    } catch (err) { toast(err.message, true); }
  });
}

function renderSettings() {
  const base = state.config;
  if (!base) return;
  const cfg = mergeDeep(base, state.settingsDraft);
  const email = cfg.email || {};
  const tg = cfg.telegram || {};
  const webhook = cfg.webhook || {};
  const adapters = state.adapters || [];
  const section = state.settingSection;

  $$('.settings-nav-item').forEach((b) => b.classList.toggle('active', b.dataset.section === section));

  // 通用操作栏按分页语义显示：只有可编辑配置的分页需要「保存设置」，
  // 只有通知渠道分页需要「发送测试通知」；其余分页（数据采集/备份/密码/两步验证）
  // 各有自己的操作或为只读说明，整条操作栏隐藏。
  const needsSave = ['reminder', 'email', 'telegram', 'webhook', 'registrars', 'preferences', 'currency'].includes(section);
  const needsTest = ['email', 'telegram', 'webhook'].includes(section);
  $('.settings-actions').classList.toggle('hidden', !needsSave && !needsTest);
  $('#btnSaveSettings').classList.toggle('hidden', !needsSave);
  $('#btnTestNotify').classList.toggle('hidden', !needsTest);

  let body = '';
  if (section === 'reminder') {
    body = `<div class="card"><h2>${t('set.reminderTitle')}</h2>
      <p class="muted">${t('set.reminderDesc')}</p>
      ${field(t('set.warningDays'), 'warning_days', (cfg.warning_days || []).join(','))}
      ${field(t('set.sslDays'), 'ssl_warning_days', cfg.ssl_warning_days, 'number')}
      ${field(t('set.interval'), 'check_interval_hours', cfg.check_interval_hours, 'number')}
      ${field(t('set.notifyOnCheck'), 'notify_on_check', cfg.notify_on_check, 'checkbox')}
      ${field(t('set.changeAlerts'), 'change_alerts_enabled', cfg.change_alerts_enabled, 'checkbox')}
    </div>`;
  } else if (section === 'email') {
    body = `<div class="card"><h2>${t('set.email')}</h2>
      ${field(t('set.emailEnable'), 'email.enabled', email.enabled, 'checkbox')}
      <div class="field-row">${field(t('set.smtpHost'), 'email.smtp_host', email.smtp_host)}${field(t('set.port'), 'email.smtp_port', email.smtp_port, 'number')}</div>
      ${field(t('set.useTls'), 'email.use_tls', email.use_tls, 'checkbox')}
      <div class="field-row">${field(t('set.username'), 'email.username', email.username)}${field(t('set.pwd'), 'email.password', email.password, 'password')}</div>
      ${field(t('set.from'), 'email.from_addr', email.from_addr)}
      ${field(t('set.to'), 'email.to_addrs', email.to_addrs)}
    </div>`;
  } else if (section === 'telegram') {
    body = `<div class="card"><h2>Telegram</h2>
      ${field(t('set.tgEnable'), 'telegram.enabled', tg.enabled, 'checkbox')}
      ${field('Bot Token', 'telegram.bot_token', tg.bot_token, 'password')}
      ${field(t('set.chatId'), 'telegram.chat_id', tg.chat_id)}
    </div>`;
  } else if (section === 'webhook') {
    body = `<div class="card"><h2>Webhook / Server酱</h2>
      ${field(t('set.webhookEnable'), 'webhook.enabled', webhook.enabled, 'checkbox')}
      ${field(t('set.url'), 'webhook.url', webhook.url)}
      ${field(t('set.method'), 'webhook.method', webhook.method || 'POST', 'select', 'POST,PUT')}
    </div>`;
  } else if (section === 'collect') {
    body = `<div class="card"><h2>${t('set.collectTitle')}</h2>
      <p class="muted">${t('set.collectDesc')}</p>
      <label class="check-line"><input type="checkbox" checked disabled> ${t('set.c1')}</label>
      <label class="check-line"><input type="checkbox" checked disabled> ${t('set.c2')}</label>
      <label class="check-line"><input type="checkbox" checked disabled> ${t('set.c3')}</label>
    </div>`;
  } else if (section === 'preferences') {
    const langOptions = [['auto', t('set.langAuto')], ['zh-CN', '简体中文'], ['zh-TW', '繁體中文'], ['en', 'English']];
    const themeOptions = [['auto', t('set.themeAuto')], ['light', t('set.themeLight')], ['dark', t('set.themeDark')]];
    const langSel = langOptions.map(([v, label]) => `<option value="${v}">${label}</option>`).join('');
    const themeSel = themeOptions.map(([v, label]) => `<option value="${v}">${label}</option>`).join('');
    const curTz = cfg.timezone || '+08:00';
    const tzOptions = [
      ['+08:00', t('tz.8')], ['+09:00', t('tz.9')], ['+10:00', t('tz.10')],
      ['+05:30', t('tz.530')], ['+01:00', t('tz.1')], ['+00:00', t('tz.0')],
      ['-05:00', t('tz.m5')], ['-08:00', t('tz.m8')],
    ];
    const tzSel = tzOptions.map(([v, label]) =>
      `<option value="${v}" ${v === curTz ? 'selected' : ''}>${label}</option>`).join('');
    body = `<div class="card"><h2>${t('set.prefTitle')}</h2>
      <p class="muted">${t('set.prefDesc')}</p>
      <label class="field"><span>${t('set.language')}</span><select class="input" id="prefLang">${langSel}</select></label>
      <label class="field"><span>${t('set.theme')}</span><select class="input" id="prefTheme">${themeSel}</select></label>
      <label class="field"><span>${t('set.timezone')}</span><select class="input" id="prefTz" data-path="timezone">${tzSel}</select></label>
      <p class="hint-box">${t('set.timezoneHint')}</p>
    </div>`;
  } else if (section === 'currency') {
    const fxCfg = cfg.fx || {};
    const base = String(fxCfg.base_currency || 'CNY').toUpperCase();
    const manual = fxCfg.manual_rates || {};
    const fx = state.fx || {};
    const effective = fx.effective || {};
    const rateFields = FX_CURRENCIES.filter((code) => code !== base).map((code) => {
      const pair = `${code}_${base}`;
      const autoRate = Number(effective[code]);
      const ph = autoRate && Number.isFinite(autoRate)
        ? t('set.fxRatePlaceholder', { rate: autoRate.toFixed(4) }) : '';
      return field(t('set.fxRate', { code, base }), `fx.manual_rates.${pair}`, manual[pair] || '', 'number', ph);
    }).join('');
    const chips = Object.entries(effective)
      .filter(([code, rate]) => code !== base && Number(rate) > 0 && Number.isFinite(Number(rate)))
      .map(([code, rate]) => `<span class="fx-chip"><b>${escapeHtml(code)}</b> ${Number(rate).toFixed(4)}</span>`)
      .join('');
    const currentRates = chips
      ? `<h3 class="fx-subtitle">${t('set.fxCurrentTitle')}</h3>
         <div class="fx-chips">${chips}</div>` : '';
    const statusLine = fx.date
      ? t('set.fxStatus', { date: fx.date, source: fx.source || '—' })
      : (fx.enabled ? t('set.fxManualOnly') : t('set.fxNoCache'));
    const staleLine = fx.stale ? `<p class="hint-box warning">${t('set.fxStale')}</p>` : '';
    body = `<div class="card"><h2>${t('set.fxTitle')}</h2>
      <p class="muted">${t('set.fxDesc')}</p>
      ${field(t('set.fxBase'), 'fx.base_currency', base, 'select', FX_CURRENCIES.join(','))}
      ${field(t('set.fxAuto'), 'fx.auto_convert', fxCfg.auto_convert, 'checkbox')}
      <p class="hint-box">${t('set.fxAutoHint')}</p>
      <div class="fx-status">${escapeHtml(statusLine)}</div>
      ${staleLine}
      <button class="btn ghost" id="btnRefreshFx" type="button">${t('set.fxRefresh')}</button>
      ${currentRates}
      <h3 class="fx-subtitle">${t('set.fxManualTitle')}</h3>
      <p class="muted">${t('set.fxManualDesc')}</p>
      <div class="fx-rate-grid">${rateFields}</div>
      <p class="hint-box">${t('set.fxManualHint')}</p>
    </div>`;
  } else if (section === 'backup') {
    body = `<div class="card"><h2>${t('set.backupTitle')}</h2>
      <p class="muted">${t('set.backupDesc')}</p>
      <div class="backup-actions">
        <button class="btn primary" id="btnDownloadBackup">${t('set.downloadBackup')}</button>
        <label class="btn soft file-btn">${t('set.restoreBackup')}<input type="file" id="backupFile" accept="application/json,.json" hidden></label>
      </div>
      <p class="hint-box">${t('set.backupHint')}</p>
    </div>`;
  } else if (section === 'registrars') {
    const fieldLabels = { api_token: 'API Token', api_key: 'API Key', api_secret: 'API Secret' };
    const adapterHtml = adapters.length ? adapters.map((a) => {
      const settings = (cfg.registrars || {})[a.name] || {};
      const extras = (a.fields || []).filter((f) => f !== 'enabled').map((f) =>
        field(fieldLabels[f] || f, `registrars.${a.name}.${f}`, settings[f] || '', 'password')
      ).join('');
      return `<div class="adapter">
        <div class="adapter-head"><strong>${escapeHtml(a.label)}</strong>
          ${field(t('set.enable'), `registrars.${a.name}.enabled`, settings.enabled, 'checkbox')}
        </div>${extras}</div>`;
    }).join('') : `<div class="muted">${t('set.noAdapter')}</div>`;
    body = `<div class="card"><h2>${t('set.regTitle')}</h2>
      <p class="muted">${t('set.regDesc')}</p>
      ${adapterHtml}
      <button class="btn ghost" id="btnSyncRegistrars">${t('set.syncNow')}</button>
    </div>`;
  } else if (section === 'password') {
    body = `<div class="card"><h2>${t('set.pwdTitle')}</h2>
      <p class="muted">${t('set.pwdDesc')}</p>
      <label class="field"><span>${t('set.pwdOld')}</span><input class="input" type="password" id="pwdOld" autocomplete="current-password"></label>
      <label class="field"><span>${t('set.pwdNew')}</span><input class="input" type="password" id="pwdNew" autocomplete="new-password"></label>
      <label class="field"><span>${t('set.pwdConfirm')}</span><input class="input" type="password" id="pwdConfirm" autocomplete="new-password"></label>
      <button class="btn primary" id="btnChangePwd">${t('set.pwdChange')}</button>
    </div>`;
  } else if (section === 'totp') {
    body = `<div class="card"><h2>${t('set.totpTitle')}</h2>
      <p class="muted">${t('set.totpDesc')}</p>
      <div id="totpPanel"></div>
    </div>`;
  } else if (section === 'passkey') {
    body = `<div class="card"><h2>${t('set.passkeyTitle')}</h2>
      <p class="muted">${t('set.passkeyDesc')}</p>
      <p class="hint-box">${t('set.passkeyHint')}</p>
      <div id="passkeyPanel"></div>
    </div>`;
  }
  $('#settingsForm').innerHTML = body;

  if (section === 'totp') renderTotpPanel();
  if (section === 'passkey') renderPasskeyPanel();

  if (section === 'registrars') {
    $('#btnSyncRegistrars').addEventListener('click', async () => {
      try {
        captureSettings();
        // 先保存当前表单，否则刚填的凭证还没落盘，同步接口读到的仍是旧配置
        const saved = await api('/api/config', { method: 'POST', body: state.settingsDraft });
        state.config = saved.config;
        state.settingsDraft = {};
        const r = await api('/api/registrars/sync', { method: 'POST', body: {} });
        const detail = r.errors.length
          ? `，${t('msg.errors', { n: r.errors.length })}：${r.errors.map((e) => `${e.adapter}: ${e.error}`).join('；')}`
          : '';
        toast(t('set.syncDone', { n: r.imported }) + detail, r.errors.length > 0);
        refreshAll();
      } catch (err) { toast(err.message, true); }
    });
  }
  if (section === 'currency') {
    $('#btnRefreshFx').addEventListener('click', async () => {
      try {
        captureSettings();
        const saved = await api('/api/config', { method: 'POST', body: state.settingsDraft });
        state.config = saved.config;
        state.settingsDraft = {};
        const result = await api('/api/fx/refresh', { method: 'POST', body: {} });
        toast(result.ok ? t('msg.fxRefreshed') : t('msg.fxRefreshFail'), !result.ok);
        await refreshAll();
        renderSettings();
      } catch (err) { toast(t('msg.fxRefreshFail'), true); }
    });
  }
  if (section === 'preferences') {
    let curLang = 'auto';
    let curTheme = Theme.mode;
    try { curLang = localStorage.getItem(I18N.LANG_KEY) || 'auto'; } catch (e) {}
    $('#prefLang').value = curLang;
    $('#prefTheme').value = curTheme;
    $('#prefLang').addEventListener('change', (e) => {
      const v = e.target.value;
      try {
        if (v === 'auto') localStorage.removeItem(I18N.LANG_KEY);
        else localStorage.setItem(I18N.LANG_KEY, v);
      } catch (err) {}
      if (v === 'auto') I18N.lang = I18N.detect();
      else I18N.lang = v;
      document.documentElement.lang = I18N.lang === 'zh-TW' ? 'zh-Hant' : (I18N.lang === 'zh-CN' ? 'zh-Hans' : 'en');
      I18N.applyStatic();
      updateLangTrigger();
      if (typeof window.rerenderUI === 'function') window.rerenderUI();
    });
    $('#prefTheme').addEventListener('change', (e) => Theme.set(e.target.value));
    $('#prefTz').addEventListener('change', (e) => {
      captureSettings();
      state.config.timezone = e.target.value;
      if (typeof window.rerenderUI === 'function') window.rerenderUI();
    });
  }
  if (section === 'backup') {
    $('#btnDownloadBackup').addEventListener('click', downloadBackup);
    $('#backupFile').addEventListener('change', async (e) => {
      await restoreBackup(e.target.files && e.target.files[0]);
      e.target.value = '';
    });
  }
  if (section === 'password') {
    $('#btnChangePwd').addEventListener('click', async () => {
      const old_password = $('#pwdOld').value;
      const new_password = $('#pwdNew').value;
      if (new_password !== $('#pwdConfirm').value) { toast(t('set.pwdMismatch'), true); return; }
      try {
        await api('/api/auth/change-password', { method: 'POST', body: { old_password, new_password } });
        toast(t('set.pwdChanged'));
        state.authed = false;
        showAuth('login');
      } catch (err) { toast(err.message, true); }
    });
  }
}

async function saveSettings() {
  captureSettings();
  try {
    const result = await api('/api/config', { method: 'POST', body: state.settingsDraft });
    state.config = result.config;
    state.settingsDraft = {};
    toast(t('set.saved'));
    const hint = $('#savedHint');
    if (hint) { hint.textContent = t('set.savedHint'); setTimeout(() => { if (hint) hint.textContent = ''; }, 2500); }
    // 汇率/基准币种会影响列表与 dashboard，保存后立即重取一次数据
    await refreshAll();
  } catch (err) { toast(err.message, true); }
}

function renderLogs() {
  const notifications = state.notifications;
  if ($('#notifyCount')) $('#notifyCount').textContent = notifications.length;
  if ($('#checkCount')) $('#checkCount').textContent = state.checks.length;
  $('#notifyTable').innerHTML = notifications.length ? `
    <thead><tr><th>${t('th.time')}</th><th>${t('th.domain')}</th><th>${t('th.channel')}</th><th>${t('th.result')}</th></tr></thead>
    <tbody>${notifications.map((x) => `<tr>
      <td>${formatLogTime(x.created_at)}</td>
      <td>${escapeHtml(x.domain || '—')}<div class="sub">${escapeHtml(x.title)}</div></td>
      <td><span class="badge blue">${escapeHtml(x.channel)}</span></td>
      <td>${x.status === 'ok' ? `<span class="badge ok">${t('result.success')}</span>` : `<span class="badge danger" title="${escapeHtml(x.error)}">${t('result.fail')}</span>`}</td>
    </tr>`).join('')}</tbody>` : `<tbody><tr><td class="table-empty">${t('empty.notify')}</td></tr></tbody>`;

  const checks = state.checks;
  $('#checkTable').innerHTML = checks.length ? `
    <thead><tr><th>${t('th.time')}</th><th>${t('th.domain')}</th><th>${t('th.kind')}</th><th>${t('th.detail')}</th></tr></thead>
    <tbody>${checks.slice(0, 60).map((x) => `<tr>
      <td>${formatLogTime(x.created_at)}</td>
      <td>${escapeHtml(x.domain)}</td>
      <td><span class="badge blue">${escapeHtml(x.kind)}</span></td>
      <td class="sub">${escapeHtml(String(x.detail || '').slice(0, 90))}</td>
    </tr>`).join('')}</tbody>` : `<tbody><tr><td class="table-empty">${t('empty.check')}</td></tr></tbody>`;
}

function populateChangeDomains() {
  const select = $('#changeDomainFilter');
  if (!select) return;
  const current = state.changeFilter;
  const names = Array.from(new Set((state.changes || []).map((x) => x.domain))).sort();
  select.innerHTML = `<option value="all">${t('change.all')}</option>` +
    names.map((n) => `<option value="${escapeHtml(n)}">${escapeHtml(n)}</option>`).join('');
  select.value = names.includes(current) ? current : 'all';
  state.changeFilter = select.value;
}

function renderHistory() {
  populateChangeDomains();
  const changes = (state.changes || []).filter((x) => state.changeFilter === 'all' || x.domain === state.changeFilter);
  $('#changeTable').innerHTML = changes.length ? `
    <thead><tr><th>${t('th.time')}</th><th>${t('th.domain')}</th><th>${t('th.field')}</th><th>${t('th.old')}</th><th>${t('th.new')}</th></tr></thead>
    <tbody>${changes.map((x) => `<tr>
      <td>${formatLogTime(x.created_at)}</td>
      <td><button class="domain-link-btn" data-snap-domain="${escapeHtml(x.domain)}">${escapeHtml(x.domain)}</button></td>
      <td><span class="badge blue">${escapeHtml(changeLabel(x))}</span></td>
      <td class="sub">${escapeHtml(displayValue(x.field, x.old_value))}</td>
      <td class="sub">${escapeHtml(displayValue(x.field, x.new_value))}</td>
    </tr>`).join('')}</tbody>` : `<tbody><tr><td class="table-empty">${t('empty.change')}</td></tr></tbody>`;
  $$('#changeTable [data-snap-domain]').forEach((btn) => btn.addEventListener('click', () => {
    $('#changeDomainFilter').value = btn.dataset.snapDomain;
    state.changeFilter = btn.dataset.snapDomain;
    renderHistory();
  }));

  // 快照时间线：跟随当前筛选的域名
  const snaps = (state.snapshots || []).filter((x) => state.changeFilter === 'all' || x.domain === state.changeFilter);
  $('#snapshotCount').textContent = snaps.length;
  const SNAP_FIELDS = ['registrar', 'whois_owner', 'nameservers', 'ips', 'ssl_issuer', 'ssl_expire_date', 'expire_date', 'register_date', 'health_status'];
  $('#snapshotTable').innerHTML = snaps.length ? `
    <thead><tr><th>${t('th.time')}</th>${SNAP_FIELDS.map((f) => `<th>${escapeHtml(changeLabel({ field: f }))}</th>`).join('')}</tr></thead>
    <tbody>${snaps.slice(0, 40).map((s) => `<tr>
      <td class="sub">${formatLogTime(s.created_at)}</td>
      ${SNAP_FIELDS.map((f) => `<td class="sub">${escapeHtml(displayValue(f, s[f]))}</td>`).join('')}
    </tr>`).join('')}</tbody>` : `<tbody><tr><td class="table-empty">${t('empty.snapshots')}</td></tr></tbody>`;
}

function auditLabel(action) {
  const key = 'audit.' + action;
  const label = t(key);
  return label === key ? action : label;
}

function formatAuditDetail(item) {
  let data;
  try { data = JSON.parse(item.detail || '{}'); } catch (e) { return item.detail || ''; }
  if (!data || typeof data !== 'object') return '';
  return Object.entries(data).map(([key, value]) =>
    `${key}: ${value && typeof value === 'object' ? JSON.stringify(value) : value}`
  ).join('；').slice(0, 300);
}

function renderAudit() {
  const items = state.audit || [];
  if ($('#auditCount')) $('#auditCount').textContent = items.length;
  $('#auditTable').innerHTML = items.length ? `
    <thead><tr><th>${t('th.time')}</th><th>${t('audit.action')}</th><th>${t('th.domain')}</th><th>${t('audit.detail')}</th></tr></thead>
    <tbody>${items.slice(0, 80).map((x) => `<tr>
      <td>${formatLogTime(x.created_at)}</td>
      <td><span class="badge blue">${escapeHtml(auditLabel(x.action))}</span></td>
      <td>${escapeHtml(x.target_name || '—')}</td>
      <td class="sub">${escapeHtml(formatAuditDetail(x))}</td>
    </tr>`).join('')}</tbody>` : `<tbody><tr><td class="table-empty">${t('empty.audit')}</td></tr></tbody>`;
}

async function downloadBackup() {
  try {
    const data = await api('/api/backup');
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `domains-backup-${todayLocal()}.json`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast(t('set.backupDone'));
  } catch (err) { toast(err.message, true); }
}

async function restoreBackup(file) {
  if (!file) return;
  let data;
  try { data = JSON.parse(await file.text()); } catch (e) { toast(t('set.backupInvalid'), true); return; }
  if (!data || !data.data || !data.config) { toast(t('set.backupInvalid'), true); return; }
  if (!confirm(t('set.restoreConfirm'))) return;
  try {
    const result = await api('/api/backup/restore', { method: 'POST', body: data });
    const total = Object.values(result.counts || {}).reduce((sum, n) => sum + Number(n || 0), 0);
    toast(t('set.restored', { n: total }));
    await refreshAll();
  } catch (err) { toast(err.message, true); }
}

// 兜底：若脚本出错导致启动流程中断，5 秒后移除启动过渡，避免永久卡在加载层
setTimeout(() => {
  const boot = document.getElementById('bootScreen');
  if (boot && !boot.classList.contains('hidden')) showAuth('login');
}, 5000);

document.addEventListener('DOMContentLoaded', async () => {
  I18N.init();
  Theme.init();
  loadViews();
  renderViews();
  bindAuth();
  bindSidebar();
  bindRouting();
  bindActions();
  try {
    if (await checkAuth()) await refreshAll();
  } catch (err) {
    showAuth('login');
  }
});
