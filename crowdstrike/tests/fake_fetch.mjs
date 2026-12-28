// Made-up answers from the Falcon API, so that the transform can run without an account (scripts/check_layouts.sh).
const now = Date.now(), iso = (s) => new Date(now - s * 1000).toISOString();
const answers = {
  '/policy/entities/prevention/v1': { resources: [
    { id: 'p1', name: 'Workstations', platform_name: 'Mac', prevention_settings: [{ settings: [{ value: { enabled: true } }, { value: { detection: 'MODERATE' } }, { value: { enabled: false } }] }] },
    { id: 'p2', name: 'platform_default', platform_name: 'Windows', prevention_settings: [{ settings: [{ value: { enabled: true } }] }] }] },
  '/policy/entities/sensor-update/v2': { resources: [{ id: 's1', settings: { sensor_version: '7.20.1' } }] },
  '/policy/combined/sensor-update-builds/v1': { resources: [
    { build: '3', platform: 'Mac', sensor_version: '7.20.1' }, { build: '1|n|tagged|5', platform: 'Mac', sensor_version: '7.20.1 (LTS)' },
    { build: '2|n-1|tagged|6', platform: 'Linux', sensor_version: '7.20.1' }, { build: '4|n-2|tagged|7', platform: 'Mac', sensor_version: '7.19.4' }] },
  '/ods/queries/scan-hosts/v1': { resources: ['sc1'] },
  '/devices/combined/devices/v1': { resources: [
    { device_id: 'd1', hostname: 'studio.local', platform_name: 'Mac', os_version: 'Golden Gate (27)', agent_version: '7.20.1.123', last_seen: iso(120),
      device_policies: { prevention: { policy_id: 'p1' }, sensor_update: { policy_id: 's1', uninstall_protection: 'ENABLED' } } },
    { device_id: 'd2', hostname: 'server', platform_name: 'Linux', os_version: 'Ubuntu 26.04', agent_version: '7.20.1.9', last_seen: iso(1100),
      device_policies: { prevention: { policy_id: 'p1' }, sensor_update: { policy_id: 's1' } } },
    { device_id: 'd3', hostname: 'notebook.local', platform_name: 'Mac', os_version: 'Golden Gate (27)', agent_version: '7.19.4.88', last_seen: iso(18000),
      device_policies: { prevention: { policy_id: 'p1' }, sensor_update: { policy_id: 's1', uninstall_protection: 'ENABLED' } } }] },
  '/devices/entities/online-state/v1': { resources: [{ id: 'd1', state: 'online' }, { id: 'd2', state: 'online' }, { id: 'd3', state: 'offline' }] },
  '/alerts/combined/alerts/v1': { meta: { pagination: { total: 1 } }, resources: [{ status: 'closed', severity_name: 'High', display_name: 'Suspicious script', device: { hostname: 'server', device_id: 'd2' }, created_timestamp: iso(600) }] },
  '/ods/entities/scan-hosts/v1': { resources: [{ host_id: 'd1', status: 'completed', completed_on: iso(86400 * 2), filecount: { malicious: 0 } }] },
};
export const fetch = async (url, init) => {
  const path = new URL(url).pathname;
  if (init.body !== undefined && typeof init.body !== 'string') throw new Error('body must be a string');
  if (path === '/oauth2/token') {
    const known = init.method === 'POST' && new URLSearchParams(init.body).get('client_secret') === 'made-up';
    return { ok: known, status: known ? 201 : 401, json: async () => (known ? { access_token: 'own-token' } : {}) };
  }
  const known = path in answers && (init.method ?? 'GET') === (path === '/alerts/combined/alerts/v1' ? 'POST' : 'GET');
  return { ok: known, status: known ? 200 : 404, json: async () => (known ? answers[path] : {}) };
};
