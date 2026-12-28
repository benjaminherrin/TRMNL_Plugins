// CrowdStrike Status: Falcon's hosts, sensors and alerts, as the layouts show them (listed at the top of shared.liquid).
//
// LaraPaper polls Falcon's sign-in with the API client in the plugin's settings (settings.yml), and run(input) reads the rest
// with the token it brought; without one (LaraPaper's Polling Verb switched to GET, for example) it signs in itself. It only
// reads: no request changes anything. The token is never in what is returned. The scopes the API client needs are in
// settings.yml.

const CLOUDS = {
  'us-1': 'https://api.crowdstrike.com', 'us-2': 'https://api.us-2.crowdstrike.com',
  'eu-1': 'https://api.eu-1.crowdstrike.com', 'us-gov-1': 'https://api.laggar.gcw.crowdstrike.com',
};
const OPEN = ['new', 'in_progress', 'reopened'], CHANNELS = ['n', 'n-1', 'n-2'];
const MAX_COLUMNS = 4, MAX_HOSTS = 100, MAX_ALERTS = 50, MAX_SCANS = 40, LOOKBACK_DAYS = 30;
// LaraPaper stops a transform after 5 seconds and keeps the polled answer (the token) instead. It answers requests one after
// another, so the hosts come first, and what has not been read by this time is left out and named on the screen.
const TIME_LIMIT = 4000;

async function request(url, init) {
  const response = await fetch(url, init);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

async function signIn(base, id, secret, signal) {
  try {
    return (await request(`${base}/oauth2/token`, {
      method: 'POST', headers: { Accept: 'application/json', 'Content-Type': 'application/x-www-form-urlencoded' }, signal,
      body: new URLSearchParams({ client_id: id, client_secret: secret }).toString(),
    })).access_token;
  } catch { return undefined; }
}

// How long before now (both in milliseconds): 5m ago, 3h ago, 2d ago.
function ago(time, now) {
  const seconds = Math.floor((now - time) / 1000);
  for (const [unit, size] of [['d', 86400], ['h', 3600], ['m', 60]]) {
    if (seconds >= size) return `${Math.floor(seconds / size)}${unit} ago`;
  }
  return 'just now';
}

const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const canScan = (device) => ['Windows', 'Mac'].includes(device.platform_name); // Falcon scans no Linux host on demand
const byId = (items) => Object.fromEntries(items.map((item) => [item.id, item]));

// A prevention policy's settings turned on, of all it has: 31/31.
function prevention(policy) {
  const settings = (policy?.prevention_settings ?? []).flatMap((category) => category.settings ?? []);
  const on = settings.filter(({ value }) => (value && 'enabled' in value ? value.enabled === true : (value?.detection ?? 'DISABLED') !== 'DISABLED'));
  return settings.length ? `${on.length}/${settings.length}` : '--';
}

// The channel (n, n-1 or n-2) of a sensor version, among the builds Falcon offers for its platform. A build is
// "21602|n|tagged|18", and its version may have a note after it: "8.13.21602 (LTS)".
function channelOf(builds, platform, version) {
  return builds.filter((item) => item.platform === platform && String(item.sensor_version).split(' ')[0] === version)
    .map((item) => String(item.build).split('|')[1]).find((channel) => CHANNELS.includes(channel)) ?? '';
}

// A host's last on-demand scan that ended (! when it found malware), or the state of one that has not; the newest scans first.
function scanText(scans, id, now) {
  const own = scans.filter((scan) => scan.host_id === id), done = own.find((scan) => scan.status === 'completed' && scan.completed_on);
  if (done) return `${done.filecount?.malicious ? '! ' : ''}${ago(Date.parse(done.completed_on), now)}`;
  return capital(own.find((scan) => ['running', 'pending', 'scheduled'].includes(scan.status))?.status ?? 'none');
}

async function run(input) {
  const { plugin_settings: settings, user } = input.trmnl, values = settings.custom_fields_values;
  const base = CLOUDS[values.cloud] ?? CLOUDS['us-1'], end = Date.now() + TIME_LIMIT;
  const id = String(values.client_id ?? '').trim(), secret = String(values.client_secret ?? '').trim();
  if (!id || !secret) return { needs_setup: true };
  const token = input.access_token || await signIn(base, id, secret, AbortSignal.timeout(TIME_LIMIT));
  if (!token) return { sign_in_failed: true };

  const now = Date.now(), failed = new Set();
  // Falcon's answer: a GET, or a POST of `body` when there is one. A part that fails is empty, and named on the screen.
  const read = async (part, path, body) => {
    try {
      const left = end - Date.now();
      if (left <= 0) throw new Error('Out of time');
      return await request(base + path, { signal: AbortSignal.timeout(left), ...(body && { method: 'POST', body: JSON.stringify(body) }),
        headers: { Accept: 'application/json', Authorization: `Bearer ${token}`, ...(body && { 'Content-Type': 'application/json' }) } });
    } catch { failed.add(part); return {}; }
  };
  const list = async (...what) => (await read(...what)).resources ?? [];
  const details = (part, path, ids) => (ids.length ? list(part, `${path}?${new URLSearchParams(ids.map((item) => ['ids', item]))}`) : []);

  const nameOf = (device) => String(device.hostname || device.device_id).replace(/\.local$/, '');
  const devices = (await list('hosts', `/devices/combined/devices/v1?limit=${MAX_HOSTS}`))
    .sort((a, b) => nameOf(a).toLowerCase().localeCompare(nameOf(b).toLowerCase()));
  const online = byId(await details('online state', '/devices/entities/online-state/v1', devices.map((device) => device.device_id)));
  const since = new Date(now - LOOKBACK_DAYS * 864e5).toISOString().replace(/\.\d+Z$/, 'Z');
  const alertAnswer = await read('alerts', '/alerts/combined/alerts/v1',
    { filter: `created_timestamp:>='${since}'`, sort: 'created_timestamp|desc', limit: MAX_ALERTS });
  // Only what the screen shows: the policies in use, and the scans of the hosts that get a column.
  const shown = devices.slice(0, MAX_COLUMNS), scanned = shown.filter(canScan).map((device) => device.device_id);
  const inUse = (hosts, kind) => [...new Set(hosts.map((device) => device.device_policies?.[kind]?.policy_id).filter(Boolean))];
  const updatePolicies = byId(await details('sensor update', '/policy/entities/sensor-update/v2', inUse(devices, 'sensor_update')));
  const preventionPolicies = byId(await details('prevention', '/policy/entities/prevention/v1', inUse(shown, 'prevention')));
  const builds = shown.length ? await list('builds', '/policy/combined/sensor-update-builds/v1') : [];
  const scans = await details('scans', '/ods/entities/scan-hosts/v1', scanned.length ? await list('scans', `/ods/queries/scan-hosts/v1?${
    new URLSearchParams({ filter: `host_id:['${scanned.join("','")}']`, sort: 'last_updated|desc', limit: MAX_SCANS })}`) : []);
  scans.sort((a, b) => String(b.completed_on || b.last_updated || '').localeCompare(String(a.completed_on || a.last_updated || '')));

  const alerts = alertAnswer.resources ?? [], open = alerts.filter((alert) => OPEN.includes(alert.status)), problems = [];
  const hosts = devices.map((device) => {
    const name = nameOf(device), platform = device.platform_name || '--';
    const { sensor_update: update, prevention: prevented } = device.device_policies ?? {};
    const sensor = String(device.agent_version || '').split('.').slice(0, 3).join('.');
    const target = updatePolicies[update?.policy_id]?.settings?.sensor_version;
    const state = failed.has('sensor update') ? 'Unknown' : !target ? 'No target' : sensor === target ? 'On target' : 'Update pending';
    const own = alerts.filter((alert) => (alert.device?.device_id ?? alert.agent_id) === device.device_id);
    const ownOpen = own.filter((alert) => open.includes(alert)).length;
    let status = online[device.device_id]?.state || 'unknown';
    if (device.reduced_functionality_mode === 'yes') { status = 'reduced'; problems.push(`Sensor on ${name} in reduced functionality mode`); }
    if (device.status && device.status !== 'normal') { status = device.status.replaceAll('_', ' '); problems.push(`${name} is ${status}`); }
    return {
      name: name.slice(0, 22), platform, os: String(device.os_version || '--').slice(0, 22), status: capital(status),
      seen: device.last_seen ? ago(Date.parse(device.last_seen), now) : 'never',
      sensor: sensor || '--', channel: channelOf(builds, platform, sensor), sensor_state: state,
      prevention: prevention(preventionPolicies[prevented?.policy_id]), uninstall: update?.uninstall_protection === 'ENABLED' ? 'On' : 'Off',
      scan: canScan(device) ? scanText(scans, device.device_id, now) : '',
      alerts: own.length, open: ownOpen, attention: status !== 'online' || ownOpen > 0 || state === 'Update pending',
    };
  });

  const troubles = [...open.map((alert) => `${String(alert.severity_name || 'Alert').toUpperCase()} · ${alert.device?.hostname || 'host'} · ${
    alert.display_name || alert.name || 'see the Falcon console'}`.slice(0, 70)), ...problems];
  return {
    updated_at: new Intl.DateTimeFormat('en-US', { timeZone: user?.time_zone_iana || 'UTC', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(now),
    hosts: hosts.slice(0, MAX_COLUMNS), hosts_total: hosts.length, hosts_online: Object.values(online).filter(({ state }) => state === 'online').length,
    sensors_on_target: hosts.filter((host) => ['On target', 'No target'].includes(host.sensor_state)).length,
    alerts_open: open.length, alerts_30d: alertAnswer.meta?.pagination?.total ?? alerts.length,
    api_errors: [...failed].sort().join(', '),
    alert_title: open.length ? `${open.length} OPEN CROWDSTRIKE ALERT${open.length > 1 ? 'S' : ''}` : problems.length ? 'CROWDSTRIKE SENSOR PROBLEM' : '',
    alert_lines: troubles.slice(0, 3), alert_more: Math.max(0, troubles.length - 3),
  };
}
