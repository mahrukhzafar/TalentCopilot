/* ===================================================================
   TalentCopilot – Frontend Application Logic
   =================================================================== */

const TC = (() => {
  // ─── State ───────────────────────────────────────────────────────
  const API = window.location.origin;

  const IDENTITIES = {
    alice: { tenant_id: 'tenant-a-0001', user_id: 'user-a-0001', name: 'Alice' },
    bob:   { tenant_id: 'tenant-b-0002', user_id: 'user-b-0002', name: 'Bob' },
  };

  let state = {
    identity: 'alice',
    sessionId: null,
    messages: [],
    pendingConfirmation: null,
    pendingJobs: [],        // [{id, type, status}]
    workspace: null,
    isLoading: false,
  };

  // ─── Helpers ─────────────────────────────────────────────────────
  function headers() {
    const id = IDENTITIES[state.identity];
    return { 'x-tenant-id': id.tenant_id, 'x-user-id': id.user_id };
  }

  function jsonHeaders() {
    return { ...headers(), 'Content-Type': 'application/json' };
  }

  function $(sel) { return document.querySelector(sel); }
  function $$(sel) { return document.querySelectorAll(sel); }

  function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }

  // ─── Toast Notifications ─────────────────────────────────────────
  function toast(message, type = 'info') {
    const container = $('#toastContainer');
    const el = document.createElement('div');
    el.className = `toast toast-${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => el.remove(), 4000);
  }

  // ─── Identity Switch ─────────────────────────────────────────────
  function switchIdentity() {
    state.identity = $('#identitySelect').value;
    state.sessionId = null;
    state.messages = [];
    state.pendingConfirmation = null;
    state.pendingJobs = [];
    state.workspace = null;

    renderMessages();
    renderHITL();
    renderWorkspace();
    showWelcome(true);
    toast(`Switched to ${IDENTITIES[state.identity].name}`, 'info');
    refreshWorkspace();
  }

  // ─── Welcome Screen ──────────────────────────────────────────────
  function showWelcome(visible) {
    const el = $('#welcomeState');
    const msgs = $('#chatMessages');
    if (visible) {
      el.classList.remove('hidden');
      msgs.style.display = 'none';
    } else {
      el.classList.add('hidden');
      msgs.style.display = 'flex';
    }
  }

  // ─── Chat Rendering ──────────────────────────────────────────────
  function renderMessages() {
    const container = $('#chatMessages');
    container.innerHTML = '';

    if (state.messages.length === 0) {
      showWelcome(true);
      return;
    }
    showWelcome(false);

    state.messages.forEach((msg, i) => {
      const group = document.createElement('div');
      group.className = `message-group ${msg.role}`;

      // Label (show on first msg or role change)
      if (i === 0 || state.messages[i - 1].role !== msg.role) {
        const label = document.createElement('div');
        label.className = 'message-label';
        label.textContent = msg.role === 'user'
          ? IDENTITIES[state.identity].name
          : 'TalentCopilot';
        group.appendChild(label);
      }

      const bubble = document.createElement('div');
      bubble.className = 'message-bubble';
      bubble.innerHTML = formatMessage(msg.content);
      group.appendChild(bubble);

      container.appendChild(group);
    });

    scrollToBottom();
  }

  function formatMessage(text) {
    // Simple markdown-like formatting
    let html = escapeHtml(text);
    // Bold
    html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    // Inline code
    html = html.replace(/`([^`]+)`/g, '<code style="background:var(--bg-hover);padding:2px 5px;border-radius:3px;font-size:.85em;">$1</code>');
    // Line breaks
    html = html.replace(/\n/g, '<br/>');
    return html;
  }

  function addMessage(role, content) {
    state.messages.push({ role, content });
    renderMessages();
  }

  function showTyping() {
    const container = $('#chatMessages');
    const group = document.createElement('div');
    group.className = 'message-group assistant';
    group.id = 'typingIndicator';

    const label = document.createElement('div');
    label.className = 'message-label';
    label.textContent = 'TalentCopilot';
    group.appendChild(label);

    const indicator = document.createElement('div');
    indicator.className = 'typing-indicator';
    indicator.innerHTML = '<span></span><span></span><span></span>';
    group.appendChild(indicator);

    container.appendChild(group);
    scrollToBottom();
  }

  function hideTyping() {
    const el = $('#typingIndicator');
    if (el) el.remove();
  }

  function scrollToBottom() {
    const container = $('#chatMessages');
    requestAnimationFrame(() => {
      container.scrollTop = container.scrollHeight;
    });
  }

  // ─── Send Message ────────────────────────────────────────────────
  async function sendMessage() {
    const input = $('#chatInput');
    const text = input.value.trim();
    if (!text || state.isLoading) return;

    input.value = '';
    autoResize(input);
    state.isLoading = true;
    $('#sendBtn').disabled = true;

    addMessage('user', text);
    showTyping();

    try {
      const payload = { message: text };
      if (state.sessionId) payload.session_id = state.sessionId;

      const resp = await fetch(`${API}/chat`, {
        method: 'POST',
        headers: jsonHeaders(),
        body: JSON.stringify(payload),
      });

      hideTyping();

      if (!resp.ok) {
        const err = await resp.text();
        addMessage('assistant', `⚠️ Error: ${err}`);
        toast('Chat request failed', 'error');
        return;
      }

      const data = await resp.json();
      state.sessionId = data.session_id;
      addMessage('assistant', data.reply);

      // Check for HITL confirmation
      if (data.confirmation_pending) {
        state.pendingConfirmation = data.confirmation_pending;
        renderHITL();
      }

      // Auto-refresh workspace after chat
      refreshWorkspace();

    } catch (err) {
      hideTyping();
      addMessage('assistant', `⚠️ Connection error: ${err.message}`);
      toast('Failed to connect to server', 'error');
    } finally {
      state.isLoading = false;
      $('#sendBtn').disabled = false;
      input.focus();
    }
  }

  function sendQuickPrompt(text) {
    $('#chatInput').value = text;
    sendMessage();
  }

  function handleInputKey(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  }

  function autoResize(textarea) {
    textarea.style.height = 'auto';
    textarea.style.height = Math.min(textarea.scrollHeight, 120) + 'px';
  }

  // ─── CV Upload ───────────────────────────────────────────────────
  async function handleCVUpload(input) {
    const file = input.files[0];
    if (!file) return;

    const status = $('#uploadStatus');
    status.classList.remove('hidden');
    status.innerHTML = '<span class="spinner-inline"></span> Parsing CV…';

    try {
      const formData = new FormData();
      formData.append('file', file);
      if (state.sessionId) formData.append('session_id', state.sessionId);

      const resp = await fetch(`${API}/upload/cv`, {
        method: 'POST',
        headers: headers(),
        body: formData,
      });

      if (!resp.ok) {
        const err = await resp.text();
        status.innerHTML = `<span style="color:var(--danger)">❌ ${escapeHtml(err)}</span>`;
        toast('CV upload failed', 'error');
        return;
      }

      const data = await resp.json();
      state.sessionId = data.session_id || state.sessionId;

      status.innerHTML = `<span style="color:var(--success)">✅ CV parsed successfully</span>`;

      // Show confirmation in chat area
      const parsed = data.parsed || data.parsed_summary || {};
      const name = parsed.name || 'Unknown';
      const skills = Array.isArray(parsed.skills) ? parsed.skills.join(', ') : (parsed.skills || 'N/A');

      addMessage('assistant', `📄 **CV Parsed:** ${name}\n\n**Skills:** ${skills}\n\nPlease approve or deny saving this candidate to your workspace.`);
      
      state.pendingConfirmation = {
        id: data.confirmation_id,
        tool_name: 'cv_save',
        prompt: `Save candidate "${name}" to your workspace?`,
        detail: parsed,
      };
      renderHITL();
      toast('CV parsed! Please approve or deny.', 'info');

    } catch (err) {
      status.innerHTML = `<span style="color:var(--danger)">❌ ${err.message}</span>`;
      toast('CV upload error', 'error');
    }

    // Reset file input
    input.value = '';
  }

  // Set up drag-and-drop
  function initUploadZone() {
    const zone = $('#uploadZone');
    ['dragenter', 'dragover'].forEach(e => {
      zone.addEventListener(e, ev => { ev.preventDefault(); zone.classList.add('drag-over'); });
    });
    ['dragleave', 'drop'].forEach(e => {
      zone.addEventListener(e, ev => { ev.preventDefault(); zone.classList.remove('drag-over'); });
    });
    zone.addEventListener('drop', ev => {
      const file = ev.dataTransfer.files[0];
      if (file) {
        const input = $('#cvFileInput');
        const dt = new DataTransfer();
        dt.items.add(file);
        input.files = dt.files;
        handleCVUpload(input);
      }
    });
  }

  // ─── GitHub Ingestion ────────────────────────────────────────────
  async function handleGitHubIngest() {
    const input = $('#repoUrlInput');
    const url = input.value.trim();
    if (!url) { toast('Please enter a GitHub URL', 'error'); return; }

    const btn = $('#ingestBtn');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner-inline"></span>';

    try {
      const payload = { repo_url: url };
      if (state.sessionId) payload.session_id = state.sessionId;

      const resp = await fetch(`${API}/ingest/github`, {
        method: 'POST',
        headers: jsonHeaders(),
        body: JSON.stringify(payload),
      });

      if (!resp.ok) {
        const err = await resp.text();
        toast(`Ingestion failed: ${err}`, 'error');
        return;
      }

      const data = await resp.json();
      state.sessionId = data.session_id || state.sessionId;

      addMessage('assistant', `🐙 **GitHub Repository:** ${escapeHtml(url)}\n\nI'd like to ingest this repository into your workspace. Please approve or deny.`);

      state.pendingConfirmation = {
        id: data.confirmation_id,
        tool_name: 'github_ingest',
        prompt: `Ingest repository "${url}" into your workspace?`,
      };
      renderHITL();
      toast('Ingestion requested! Please approve.', 'info');
      input.value = '';

    } catch (err) {
      toast(`Error: ${err.message}`, 'error');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Ingest';
    }
  }

  // ─── HITL Confirmation ───────────────────────────────────────────
  function renderHITL() {
    const banner = $('#hitlBanner');
    const pending = state.pendingConfirmation;

    if (!pending) {
      banner.classList.add('hidden');
      return;
    }

    banner.classList.remove('hidden');
    $('#hitlPrompt').textContent = pending.prompt || 'Confirm this action?';

    const detail = $('#hitlDetail');
    if (pending.detail) {
      detail.classList.remove('hidden');
      detail.textContent = JSON.stringify(pending.detail, null, 2);
    } else {
      detail.classList.add('hidden');
    }
  }

  async function resolveConfirmation(approved) {
    const pending = state.pendingConfirmation;
    if (!pending) return;

    // Disable buttons while processing
    $$('.hitl-actions .btn').forEach(b => b.disabled = true);

    try {
      const resp = await fetch(`${API}/confirm`, {
        method: 'POST',
        headers: jsonHeaders(),
        body: JSON.stringify({
          confirmation_id: pending.id,
          approved: approved,
          session_id: state.sessionId,
        }),
      });

      if (!resp.ok) {
        const err = await resp.text();
        toast(`Confirmation failed: ${err}`, 'error');
        return;
      }

      const data = await resp.json();

      if (approved) {
        addMessage('assistant', `✅ **Approved:** ${data.message}`);
        toast(data.message, 'success');

        // Track job if created
        if (data.job_id) {
          state.pendingJobs.push({
            id: data.job_id,
            type: pending.tool_name,
            status: 'queued',
          });
          renderJobs();
          startJobPolling(data.job_id);
        }
      } else {
        addMessage('assistant', `❌ **Denied:** ${data.message}`);
        toast(data.message, 'info');
      }

      state.pendingConfirmation = null;
      renderHITL();
      refreshWorkspace();

    } catch (err) {
      toast(`Error: ${err.message}`, 'error');
    } finally {
      $$('.hitl-actions .btn').forEach(b => b.disabled = false);
    }
  }

  // ─── Job Polling ─────────────────────────────────────────────────
  function renderJobs() {
    const section = $('#jobsSection');
    const list = $('#jobsList');

    if (state.pendingJobs.length === 0) {
      section.style.display = 'none';
      return;
    }

    section.style.display = 'block';
    list.innerHTML = '';

    state.pendingJobs.forEach(job => {
      const card = document.createElement('div');
      card.className = 'job-card';

      if (job.status === 'queued' || job.status === 'running') {
        card.innerHTML = `
          <div class="job-spinner"></div>
          <div class="job-info">
            <div class="job-info-type">${escapeHtml(job.type)}</div>
            <div class="job-info-status">${job.status}…</div>
          </div>`;
      } else if (job.status === 'succeeded') {
        card.innerHTML = `
          <span style="font-size:1.2rem;">✅</span>
          <div class="job-info">
            <div class="job-info-type">${escapeHtml(job.type)}</div>
            <div class="job-info-status" style="color:var(--success)">Completed</div>
          </div>`;
      } else {
        card.innerHTML = `
          <span style="font-size:1.2rem;">❌</span>
          <div class="job-info">
            <div class="job-info-type">${escapeHtml(job.type)}</div>
            <div class="job-info-status" style="color:var(--danger)">Failed</div>
          </div>`;
      }

      list.appendChild(card);
    });
  }

  async function startJobPolling(jobId) {
    const poll = async () => {
      try {
        const resp = await fetch(`${API}/jobs/${jobId}`, { headers: headers() });
        if (!resp.ok) return;
        const data = await resp.json();

        const job = state.pendingJobs.find(j => j.id === jobId);
        if (job) {
          job.status = data.status;
          renderJobs();
        }

        if (data.status === 'succeeded') {
          toast('Repository ingestion completed!', 'success');
          addMessage('assistant', '✅ **Repository ingestion completed!** The repo data is now in your workspace.');
          refreshWorkspace();
          // Remove from pending after a delay
          setTimeout(() => {
            state.pendingJobs = state.pendingJobs.filter(j => j.id !== jobId);
            renderJobs();
          }, 5000);
          return;
        }

        if (data.status === 'failed') {
          toast('Repository ingestion failed', 'error');
          addMessage('assistant', `❌ **Ingestion failed:** ${data.error || 'Unknown error'}`);
          setTimeout(() => {
            state.pendingJobs = state.pendingJobs.filter(j => j.id !== jobId);
            renderJobs();
          }, 5000);
          return;
        }

        // Still running, poll again
        setTimeout(poll, 3000);
      } catch {
        setTimeout(poll, 5000);
      }
    };

    setTimeout(poll, 2000);
  }

  // ─── Workspace ───────────────────────────────────────────────────
  async function refreshWorkspace() {
    try {
      const resp = await fetch(`${API}/workspace`, { headers: headers() });
      if (!resp.ok) return;
      state.workspace = await resp.json();
      renderWorkspace();
    } catch {
      // Silent fail – workspace refresh is non-critical
    }
  }

  function renderWorkspace() {
    const container = $('#workspaceContent');
    const ws = state.workspace;

    if (!ws || (ws.candidates.length === 0 && ws.repositories.length === 0 && ws.session_summaries.length === 0)) {
      container.innerHTML = `
        <div class="ws-empty">
          <div class="ws-empty-icon">📭</div>
          <div>No workspace data yet.<br/>Upload a CV or ingest a repo to get started.</div>
        </div>`;
      return;
    }

    let html = '';

    // Candidates
    if (ws.candidates.length > 0) {
      html += `<div class="ws-section">
        <div class="ws-section-title">
          <span>👤 Candidates</span>
          <span class="ws-count">${ws.candidates.length}</span>
        </div>`;
      ws.candidates.forEach(c => {
        const skills = c.skills || '';
        const skillTags = typeof skills === 'string'
          ? skills.split(',').map(s => s.trim()).filter(Boolean).slice(0, 6)
          : (Array.isArray(skills) ? skills.slice(0, 6) : []);

        html += `<div class="ws-card">
          <div class="ws-card-name">👤 ${escapeHtml(c.name || 'Unknown')}</div>
          <div class="ws-card-tags">
            ${skillTags.map(s => `<span class="ws-tag">${escapeHtml(s)}</span>`).join('')}
          </div>
        </div>`;
      });
      html += '</div>';
    }

    // Repositories
    if (ws.repositories.length > 0) {
      html += `<div class="ws-section">
        <div class="ws-section-title">
          <span>🐙 Repositories</span>
          <span class="ws-count">${ws.repositories.length}</span>
        </div>`;
      ws.repositories.forEach(r => {
        const url = r.repo_url || '';
        const shortUrl = url.replace('https://github.com/', '');
        const langs = r.language_signals || {};
        const langNames = typeof langs === 'object' ? Object.keys(langs).slice(0, 4) : [];

        html += `<div class="ws-card">
          <div class="ws-card-name">📦 ${escapeHtml(shortUrl || url)}</div>
          <div class="ws-card-tags">
            ${langNames.map(l => `<span class="ws-tag purple">${escapeHtml(l)}</span>`).join('')}
          </div>
        </div>`;
      });
      html += '</div>';
    }

    // Session Summaries
    if (ws.session_summaries.length > 0) {
      html += `<div class="ws-section">
        <div class="ws-section-title">
          <span>📝 Conversation Summaries</span>
          <span class="ws-count">${ws.session_summaries.length}</span>
        </div>`;
      // Show only latest 3
      ws.session_summaries.slice(0, 3).forEach(s => {
        const summary = s.summary || '';
        const short = summary.length > 120 ? summary.substring(0, 120) + '…' : summary;
        html += `<div class="ws-card">
          <div class="ws-card-detail">${escapeHtml(short)}</div>
        </div>`;
      });
      html += '</div>';
    }

    container.innerHTML = html;
  }

  // ─── Health Check ────────────────────────────────────────────────
  async function checkHealth() {
    try {
      const resp = await fetch(`${API}/health`);
      if (resp.ok) {
        $('#statusDot').style.background = 'var(--success)';
        $('#statusText').textContent = 'Connected';
      } else {
        throw new Error();
      }
    } catch {
      $('#statusDot').style.background = 'var(--danger)';
      $('#statusText').textContent = 'Disconnected';
    }
  }

  // ─── Initialization ──────────────────────────────────────────────
  function init() {
    initUploadZone();
    checkHealth();
    refreshWorkspace();
    setInterval(checkHealth, 15000);

    // Focus chat input
    $('#chatInput').focus();
  }

  document.addEventListener('DOMContentLoaded', init);

  // ─── Public API ──────────────────────────────────────────────────
  return {
    switchIdentity,
    sendMessage,
    sendQuickPrompt,
    handleInputKey,
    autoResize,
    handleCVUpload,
    handleGitHubIngest,
    resolveConfirmation,
    refreshWorkspace,
  };
})();
