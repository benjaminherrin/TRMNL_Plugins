// Made-up answers from the Falcon API, so that the transform can run without an account (scripts/check_layouts.sh).
const now = Date.now(), iso = (s) => new Date(now - s * 1000).toISOString();
const answers = {
  '/devices/queries/devices/v1': { resources: ['d1', 'd2', 'd3'] },
  '/alerts/queries/alerts/v2': { resources: ['a1'], meta: { pagination: { total: 1 } } },
  '/policy/combined/prevention/v1': { resources: [
    { id: 'p1', name: 'Workstations', platform_name: 'Mac', prevention_settings: [{ settings: [{ value: { enabled: true } }, { value: { detection: 'MODERATE' } }, { value: { enabled: false } }] }] },
    { id: 'p2', name: 'platform_default', platform_name: 'Windows', prevention_settings: [{ settings: [{ value: { enabled: true } }] }] }] },
  '/policy/combined/sensor-update/v2': { resources: [{ id: 's1', settings: { sensor_version: '7.20.1' } }] },
  '/policy/combined/sensor-update-builds/v1': { resources: [{ build: '1|n-1', platform: 'Mac', sensor_version: '7.20.1' }, { build: '2|n-1', platform: 'Linux', sensor_version: '7.20.1' }] },
  '/ods/queries/scan-hosts/v1': { resources: ['sc1'] },
  '/devices/entities/devices/v2': { resources: [
    { device_id: 'd1', hostname: 'studio.local', platform_name: 'Mac', os_version: 'Golden Gate (27)', agent_version: '7.20.1.123', last_seen: iso(120),
      device_policies: { prevention: { policy_id: 'p1' }, sensor_update: { policy_id: 's1', uninstall_protection: 'ENABLED' } } },
    { device_id: 'd2', hostname: 'server', platform_name: 'Linux', os_version: 'Ubuntu 26.04', agent_version: '7.20.1.9', last_seen: iso(1100),
      device_policies: { prevention: { policy_id: 'p1' }, sensor_update: { policy_id: 's1' } } },
    { device_id: 'd3', hostname: 'notebook.local', platform_name: 'Mac', os_version: 'Golden Gate (27)', agent_version: '7.19.4.88', last_seen: iso(18000),
      device_policies: { prevention: { policy_id: 'p1' }, sensor_update: { policy_id: 's1', uninstall_protection: 'ENABLED' } } }] },
  '/devices/entities/online-state/v1': { resources: [{ id: 'd1', state: 'online' }, { id: 'd2', state: 'online' }, { id: 'd3', state: 'offline' }] },
  '/alerts/entities/alerts/v2': { resources: [{ status: 'closed', severity_name: 'High', display_name: 'Suspicious script', device: { hostname: 'server', device_id: 'd2' }, created_timestamp: iso(600) }] },
  '/ods/entities/scan-hosts/v1': { resources: [{ host_id: 'd1', status: 'completed', completed_on: iso(86400 * 2), filecount: { malicious: 0 } }] },
};
export const fetch = async (url, init = {}) => {
  const path = new URL(url).pathname;
  if (init.body !== undefined && typeof init.body !== 'string') throw new Error('body must be a string');
  if (path === '/oauth2/token') {
    const known = init.method === 'POST' && new URLSearchParams(init.body).get('client_secret') === 'made-up';
    return { ok: known, status: known ? 201 : 401, json: async () => (known ? { access_token: 'own-token' } : {}) };
  }
  const body = answers[path]; if (!body) return { ok: false, status: 404, json: async () => ({}) };
  return { ok: true, status: 200, json: async () => body };
};
