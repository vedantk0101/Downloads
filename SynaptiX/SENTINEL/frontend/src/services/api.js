/**
 * Centralized API client for SENTINEL backend.
 * Keeps authentication headers consistent and surfaces real server errors.
 */

const TOKEN_STORAGE_KEY = 'sentinel_api_token';

export function getApiToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY) || '';
}

export function setApiToken(token) {
  if (token) localStorage.setItem(TOKEN_STORAGE_KEY, token.trim());
  else localStorage.removeItem(TOKEN_STORAGE_KEY);
}

async function request(path, options = {}) {
  const token = getApiToken();
  const headers = { ...(options.headers || {}) };
  if (!(options.body instanceof FormData)) {
    headers['Content-Type'] = headers['Content-Type'] || 'application/json';
  }
  if (token) {
    headers['X-Sentinel-Token'] = token;
  }

  const resp = await fetch(path, { ...options, headers });
  let data = null;
  try {
    data = await resp.json();
  } catch {
    data = null;
  }

  if (!resp.ok) {
    const errMsg = data?.detail || data?.error || data?.result || `Request failed (HTTP ${resp.status})`;
    throw new Error(errMsg);
  }
  return data;
}

export const api = {
  // Health & Config
  health: () => request('/api/health'),
  getGroqConfig: () => request('/api/config/groq'),
  updateGroqConfig: (payload) => request('/api/config/groq', { method: 'POST', body: JSON.stringify(payload) }),
  testGroq: () => request('/api/config/groq/test', { method: 'POST' }),

  // Centralized NL Command Engine & Voice (NO TTS)
  sendCommand: (instruction, conversation_id = null, source = 'typed') =>
    request('/api/command', {
      method: 'POST',
      body: JSON.stringify({ instruction, conversation_id, source, auto_execute: true }),
    }),
  sendVoiceCommand: (transcript, conversation_id = null, utterance_id = null) =>
    request('/api/voice/command', {
      method: 'POST',
      body: JSON.stringify({ transcript, conversation_id, utterance_id }),
    }),
  voiceStatus: () => request('/api/voice/status'),

  // Conversations & AI Workspace
  listConversations: () => request('/api/conversations'),
  createConversation: (title = 'New conversation') =>
    request('/api/conversations', { method: 'POST', body: JSON.stringify({ title }) }),
  getConversation: (id) => request(`/api/conversations/${id}`),
  deleteConversation: (id) => request(`/api/conversations/${id}`, { method: 'DELETE' }),
  clearConversationContext: (id) => request(`/api/conversations/${id}/clear-context`, { method: 'POST' }),
  chat: (payload) => request('/api/ai/chat', { method: 'POST', body: JSON.stringify(payload) }),

  async streamChat(payload, onEvent) {
    const token = getApiToken();
    const headers = { 'Content-Type': 'application/json' };
    if (token) headers['X-Sentinel-Token'] = token;
    const resp = await fetch('/api/ai/chat', {
      method: 'POST',
      headers,
      body: JSON.stringify({ ...payload, stream: true }),
    });
    if (!resp.ok) {
      throw new Error(`Streaming failed (HTTP ${resp.status})`);
    }
    const contentType = resp.headers.get('content-type') || '';
    if (!contentType.includes('text/event-stream')) {
      const json = await resp.json();
      onEvent({ type: 'single', payload: json });
      return;
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';
      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed.startsWith('data:')) continue;
        try {
          onEvent(JSON.parse(trimmed.slice(5).trim()));
        } catch {
          // ignore malformed event chunk
        }
      }
    }
  },

  // System Monitoring
  systemSummary: () => request('/api/system/summary'),
  systemProcesses: (sort_by = 'memory', limit = 25) =>
    request(`/api/system/processes?sort_by=${encodeURIComponent(sort_by)}&limit=${limit}`),
  killProcess: (pid, name, confirmed = false) =>
    request('/api/system/kill', { method: 'POST', body: JSON.stringify({ pid, name, confirmed }) }),

  // Windows Apps, Settings, Window Control
  listApps: (query = '', refresh = false) =>
    request(`/api/apps?query=${encodeURIComponent(query)}&refresh=${refresh}`),
  launchApp: (query, args = []) =>
    request('/api/apps/launch', { method: 'POST', body: JSON.stringify({ query, args }) }),
  settingsCatalog: () => request('/api/windows-settings/catalog'),
  openWindowsSetting: (destination) =>
    request('/api/windows-settings/open', { method: 'POST', body: JSON.stringify({ destination }) }),
  windowControl: (payload) =>
    request('/api/windows/control', { method: 'POST', body: JSON.stringify(payload) }),

  // Browser Automation
  browserStatus: () => request('/api/browser/status'),
  browserAction: (payload) =>
    request('/api/browser/action', { method: 'POST', body: JSON.stringify(payload) }),

  // Files & Documents
  fileLocations: () => request('/api/files/locations'),
  fileList: (path) => request(`/api/files/list?path=${encodeURIComponent(path)}`),
  fileSearch: (payload) => request('/api/files/search', { method: 'POST', body: JSON.stringify(payload) }),
  fileOpen: (path) => request('/api/files/open', { method: 'POST', body: JSON.stringify({ path }) }),
  fileCopy: (path, destination) =>
    request('/api/files/copy', { method: 'POST', body: JSON.stringify({ path, destination }) }),
  fileMove: (path, destination) =>
    request('/api/files/move', { method: 'POST', body: JSON.stringify({ path, destination }) }),
  fileRename: (path, new_name) =>
    request('/api/files/rename', { method: 'POST', body: JSON.stringify({ path, new_name }) }),
  fileMkdir: (path) => request('/api/files/mkdir', { method: 'POST', body: JSON.stringify({ path }) }),
  fileDelete: (path, confirmed = false) =>
    request('/api/files/delete', { method: 'POST', body: JSON.stringify({ path, confirmed }) }),
  docRead: (path) => request('/api/documents/read', { method: 'POST', body: JSON.stringify({ path }) }),
  docSearch: (path, query) =>
    request('/api/documents/search', { method: 'POST', body: JSON.stringify({ path, query }) }),
  docCompare: (path_a, path_b) =>
    request('/api/documents/compare', { method: 'POST', body: JSON.stringify({ path_a, path_b }) }),
  docConvert: (path, target_format) =>
    request('/api/documents/convert', { method: 'POST', body: JSON.stringify({ path, target_format }) }),
  async docUpload(file) {
    const buffer = await file.arrayBuffer();
    const bytes = new Uint8Array(buffer);
    let binary = '';
    for (let i = 0; i < bytes.byteLength; i++) {
      binary += String.fromCharCode(bytes[i]);
    }
    const content_base64 = btoa(binary);
    return request('/api/documents/upload', {
      method: 'POST',
      body: JSON.stringify({ filename: file.name, content_base64 }),
    });
  },

  // Developer Tools
  devTools: () => request('/api/developer/tools'),
  devInspect: (project_path) =>
    request('/api/developer/inspect', { method: 'POST', body: JSON.stringify({ project_path }) }),
  devRun: (payload) => request('/api/developer/run', { method: 'POST', body: JSON.stringify(payload) }),

  // Brain — conversations and operational activity
  brainOverview: (limit = 150, query = '') => request(`/api/brain/overview?limit=${limit}&query=${encodeURIComponent(query)}`),
  logBrainEvent: (payload) => request('/api/brain/events', { method: 'POST', body: JSON.stringify(payload) }),

  // Memory Center
  listMemories: (query = '', category = '') =>
    request(`/api/memory?query=${encodeURIComponent(query)}&category=${encodeURIComponent(category)}`),
  saveMemory: (payload) => request('/api/memory', { method: 'POST', body: JSON.stringify(payload) }),
  updateMemory: (id, payload) => request(`/api/memory/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteMemory: (id) => request(`/api/memory/${id}`, { method: 'DELETE' }),

  // Permissions & Emergency Stop
  listPermissions: () => request('/api/permissions'),
  updatePermission: (category, payload) =>
    request(`/api/permissions/${category}`, { method: 'PUT', body: JSON.stringify(payload) }),
  confirmAction: (confirmation_id, approved) =>
    request('/api/permissions/confirm', { method: 'POST', body: JSON.stringify({ confirmation_id, approved }) }),
  emergencyStop: () => request('/api/permissions/emergency-stop', { method: 'POST' }),
  emergencyReset: () => request('/api/permissions/emergency-reset', { method: 'POST' }),

  // Activity & Benchmarks
  listActivity: (limit = 100, status = '') =>
    request(`/api/activity?limit=${limit}&status=${encodeURIComponent(status)}`),
  listBenchmarks: () => request('/api/benchmarks'),
  runBenchmark: (include_groq = false) =>
    request('/api/benchmarks/run', { method: 'POST', body: JSON.stringify({ include_groq }) }),
  compareExecutionHarness: () => request('/api/harness/compare', { method: 'POST' }),
};
