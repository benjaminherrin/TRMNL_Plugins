// CrowdStrike Status: Falcon hosts, sensors and alerts, read straight from the Falcon API on every refresh.
//
// A static plugin with a transform: LaraPaper runs run(input) on each refresh (TRANSFORM_PROVIDER set, Node.js 24+).
// It signs in with the API client in the plugin's settings (client ID and secret, read-only scopes), reads the hosts,
// their online state, prevention and sensor update policies, the offered sensor builds, on-demand scans and the last
// 30 days of alerts, and returns the layouts' variables (shared.liquid). It only reads: no request changes anything.
// Requests: one for the token, then six at once, then up to four at once (11 of the 20 a run may make).
//
// API client scopes (Falcon console, Support and resources, API clients and keys), all Read: Hosts, Alerts,
// Prevention policies, Sensor update policies, On-demand scans (ODS).

const CLOUDS = {
  'us-1': 'https://api.crowdstrike.com', 'us-2': 'https://api.us-2.crowdstrike.com',
  'eu-1': 'https://api.eu-1.crowdstrike.com', 'us-gov-1': 'https://api.laggar.gcw.crowdstrike.com',
};
const OPEN = ['new', 'in_progress', 'reopened'];
const PLATFORMS = ['Windows', 'Mac', 'Linux'];
const MAX_ALERTS = 50, MAX_SCANS = 100, LOOKBACK_DAYS = 30;

function query(pairs) {
  return pairs.map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(value)}`).join('&');
}

async function call(base, token, method, path, body) {
  const headers = { Accept: 'application/json', Authorization: `Bearer ${token}` };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch(base + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  if (!response.ok) throw new Error(`${path.split('?')[0]}: HTTP ${response.status}`);
  return response.json();
}

function ago(seconds) {
  for (const [unit, size] of [['d', 86400], ['h', 3600], ['m', 60]]) {
    if (seconds >= size) return `${Math.floor(seconds / size)}${unit} ago`;
  }
  return 'just now';
}

function settingOn(value) {
  if (!value || typeof value !== 'object') return false;
  if ('enabled' in value) return value.enabled === true;
  return (value.detection || 'DISABLED') !== 'DISABLED';
}

function prevention(policy) {
  let on = 0, total = 0;
  for (const category of policy.prevention_settings || []) {
    for (const setting of category.settings || []) { total += 1; if (settingOn(setting.value)) on += 1; }
  }
  return { id: policy.id, name: policy.name, platform: policy.platform_name, on, total };
}

function builds(found) {
  const out = {};
  for (const build of found) {
    const parts = String(build.build || '').split('|');
    if (parts.length >= 2 && ['n', 'n-1', 'n-2'].includes(parts[1]) && PLATFORMS.includes(build.platform)) {
      (out[build.platform] = out[build.platform] || {})[parts[1]] = build.sensor_version;
    }
  }
  return out;
}

function scans(found) {
  const hosts = {};
  for (const item of found) {
    if (!item.host_id) continue;
    const host = hosts[item.host_id] = hosts[item.host_id] || { last: '', malicious: 0, current: null, since: '' };
    if (item.status === 'completed') {
      if ((item.completed_on || '') > host.last) {
        host.last = item.completed_on; host.malicious = (item.filecount || {}).malicious || 0;
      }
    } else if (['running', 'pending', 'scheduled'].includes(item.status)) {
      const since = item.started_on || item.last_updated || '';
      if (since > host.since) { host.current = item.status; host.since = since; }
    }
  }
  return hosts;
}

function scanText(scan, now) {
  if (!scan) return 'None';
  if (scan.last) return `${scan.malicious ? '! ' : ''}${ago(Math.max(0, Math.floor(now - Date.parse(scan.last) / 1000)))}`;
  const state = scan.current || 'none';
  return state.charAt(0).toUpperCase() + state.slice(1);
}

function clockParts(date, zone) {
  const out = {};
  const format = new Intl.DateTimeFormat('en-US', { timeZone: zone, month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  for (const p of format.formatToParts(date)) out[p.type] = p.value;
  return { clock: `${out.hour}:${out.minute}`, stamp: `${out.month} ${out.day} ${out.hour}:${out.minute}` };
}

async function run(input) {
  const trmnl = input.trmnl || {};
  const values = (trmnl.plugin_settings || {}).custom_fields_values || {};
  const zone = (trmnl.user || {}).time_zone_iana || 'UTC';
  const base = CLOUDS[values.cloud] || CLOUDS['us-1'];
  const id = String(values.client_id || '').trim(), secret = String(values.client_secret || '').trim();
  if (!id || !secret) return { host_name: 'CrowdStrike', updated_at: '--', needs_setup: true };

  const tokenResponse = await fetch(`${base}/oauth2/token`, {
    method: 'POST', headers: { Accept: 'application/json', 'Content-Type': 'application/x-www-form-urlencoded' },
    body: query([['client_id', id], ['client_secret', secret]]),
  });
  if (!tokenResponse.ok) throw new Error(`Falcon sign-in: HTTP ${tokenResponse.status}`);
  const token = (await tokenResponse.json()).access_token;

  const nowDate = new Date(), now = Math.floor(nowDate.getTime() / 1000), errors = [];
  const since = new Date(nowDate.getTime() - LOOKBACK_DAYS * 86400000).toISOString().replace(/\.\d{3}Z$/, 'Z');
  const section = (name, promise, fallback) => promise.catch(() => { errors.push(name); return fallback; });
  const empty = { resources: [] };
  const [deviceIds, alertIds, preventions, sensorUpdates, offered, scanIds] = await Promise.all([
    section('hosts', call(base, token, 'GET', '/devices/queries/devices/v1?limit=100'), empty),
    section('alerts', call(base, token, 'GET', '/alerts/queries/alerts/v2?' + query([
      ['filter', `created_timestamp:>='${since}'`], ['sort', 'created_timestamp.desc'], ['limit', MAX_ALERTS]])), empty),
    section('prevention', call(base, token, 'GET', '/policy/combined/prevention/v1?limit=100'), empty),
    section('sensor update', call(base, token, 'GET', '/policy/combined/sensor-update/v2?limit=100'), empty),
    section('builds', call(base, token, 'GET', '/policy/combined/sensor-update-builds/v1'), empty),
    section('scans', call(base, token, 'GET', `/ods/queries/scan-hosts/v1?limit=${MAX_SCANS}`), empty),
  ]);
  const ids = deviceIds.resources || [], foundAlerts = alertIds.resources || [], foundScans = scanIds.resources || [];
  const byIds = (key, list) => query(list.map((value) => [key, value]));
  const [devices, onlineState, alertItems, scanItems] = await Promise.all([
    ids.length ? section('hosts', call(base, token, 'GET', '/devices/entities/devices/v2?' + byIds('ids', ids)), empty) : empty,
    ids.length ? section('online state', call(base, token, 'GET', '/devices/entities/online-state/v1?' + byIds('ids', ids)), empty) : empty,
    foundAlerts.length ? section('alerts', call(base, token, 'POST', '/alerts/entities/alerts/v2', { composite_ids: foundAlerts }), empty) : empty,
    foundScans.length ? section('scans', call(base, token, 'GET', '/ods/entities/scan-hosts/v1?' + byIds('ids', foundScans)), empty) : empty,
  ]);

  const online = {};
  for (const item of onlineState.resources || []) online[item.id] = item.state;
  const policies = (preventions.resources || []).map(prevention);
  const preventionById = Object.fromEntries(policies.map((policy) => [policy.id, policy]));
  const sensorById = Object.fromEntries((sensorUpdates.resources || []).map((policy) => [policy.id, policy]));
  const channels = builds(offered.resources || []);
  const scanByHost = scans(scanItems.resources || []);
  const alerts = (alertItems.resources || []).map((alert) => ({
    status: alert.status, severity: alert.severity_name, name: alert.display_name || alert.name,
    host: (alert.device || {}).hostname, device: (alert.device || {}).device_id || alert.agent_id, created: alert.created_timestamp || '',
  })).sort((a, b) => (a.created < b.created ? 1 : -1));
  const openAlerts = alerts.filter((alert) => OPEN.includes(alert.status));
  const sorted = (devices.resources || []).slice().sort((a, b) => String(a.hostname || '').toLowerCase().localeCompare(String(b.hostname || '').toLowerCase()));

  const hosts = [], problems = [];
  for (const device of sorted) {
    const name = String(device.hostname || device.device_id || '?').replace(/\.local$/, '');
    const assigned = device.device_policies || {};
    const updatePolicy = assigned.sensor_update || {};
    const target = ((sensorById[updatePolicy.policy_id] || {}).settings || {}).sensor_version;
    const short = String(device.agent_version || '').split('.').slice(0, 3).join('.');
    const channel = Object.entries(channels[device.platform_name] || {}).find(([, version]) => version === short);
    const state = !target ? 'No target' : short === target ? 'On target' : 'Update pending';
    const policy = preventionById[(assigned.prevention || {}).policy_id] || {};
    const hostAlerts = alerts.filter((alert) => alert.device === device.device_id);
    const hostOpen = hostAlerts.filter((alert) => OPEN.includes(alert.status)).length;
    let status = online[device.device_id] || 'unknown';
    if (device.reduced_functionality_mode === 'yes') { status = 'reduced'; problems.push(`Sensor on ${name} in reduced functionality mode`); }
    if (device.status && device.status !== 'normal') { status = String(device.status).replace(/_/g, ' '); problems.push(`${name} is ${status}`); }
    hosts.push({
      name: name.slice(0, 22), platform: device.platform_name || '--', os: String(device.os_version || '--').slice(0, 22),
      status: status.charAt(0).toUpperCase() + status.slice(1),
      seen: device.last_seen ? ago(Math.max(0, Math.floor(now - Date.parse(device.last_seen) / 1000))) : 'never',
      scan: ['Windows', 'Mac'].includes(device.platform_name) ? scanText(scanByHost[device.device_id], now) : '',
      sensor: short || '--', channel: channel ? channel[0] : '', sensor_state: state,
      prevention: policy.total ? `${policy.on}/${policy.total}` : '--',
      uninstall: updatePolicy.uninstall_protection === 'ENABLED' ? 'On' : 'Off',
      alerts: hostAlerts.length, open: hostOpen,
      attention: status.toLowerCase() !== 'online' || hostOpen > 0 || state === 'Update pending',
    });
  }
  for (const platform of PLATFORMS) {
    if (sorted.some((device) => device.platform_name === platform)) continue;
    const policy = policies.find((item) => item.platform === platform && item.name === 'platform_default');
    if (policy) hosts.push({ name: `${platform} host`, platform, os: 'Not enrolled yet', status: 'Waiting', waiting: true, prevention: `${policy.on}/${policy.total}` });
  }
  const alertLines = openAlerts.slice(0, 3).map((alert) =>
    `${String(alert.severity || 'Alert').toUpperCase()} · ${alert.host || 'host'} · ${alert.name || 'see the Falcon console'}`.slice(0, 70));
  alertLines.push(...problems.slice(0, Math.max(0, 3 - alertLines.length)));
  const count = openAlerts.length + problems.length;
  const when = clockParts(nowDate, zone);
  return {
    host_name: 'CrowdStrike', updated_at: when.clock, updated_epoch: now, updated_stamp: when.stamp,
    cs_ready: true, hosts_total: sorted.length,
    hosts_online: sorted.filter((device) => online[device.device_id] === 'online').length,
    alerts_open: openAlerts.length, alerts_30d: (alertIds.meta && alertIds.meta.pagination && alertIds.meta.pagination.total) ?? alerts.length,
    sensors_on_target: hosts.filter((host) => !host.waiting && ['On target', 'No target'].includes(host.sensor_state)).length,
    api_errors: [...new Set(errors)].sort().join(', ').slice(0, 60),
    hosts: hosts.slice(0, 4),
    alert_active: count > 0,
    alert_title: count ? (openAlerts.length ? `${openAlerts.length} OPEN CROWDSTRIKE ALERT${openAlerts.length !== 1 ? 'S' : ''}` : 'CROWDSTRIKE SENSOR PROBLEM') : '',
    alert_lines: alertLines, alert_more: Math.max(0, count - alertLines.length),
  };
}
