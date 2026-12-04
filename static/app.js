const socket = io();

// ── Tab switching ─────────────────────────────────────────────────────────────
function showTab(name) {
  document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.getElementById('tab-' + name).classList.add('active');
  event.target.classList.add('active');
}

// ── Access flow ───────────────────────────────────────────────────────────────
function startAccess() {
  resetUI();
  hideAlert();
  setStatus('Starting access flow — enter User ID and PIN on keypad');
  socket.emit('start_access', {});
}

function resetLocker() {
  socket.emit('reset', {});
  resetUI();
  hideAlert();
  setStatus('Ready — press Start Access');
}

function stepClass(status) {
  if (status === 'waiting' || status === 'pending') return 'active';
  if (status === 'normal') return 'ok';
  return status;
}

function stepLabel(status, msg) {
  const labels = {
    waiting: 'In progress...',
    pending: 'Next step...',
    ok:      'Verified ✓',
    fail:    msg || 'Failed ✗',
    normal:  'Normal access ✓',
    duress:  'Duress detected ⚠'
  };
  return msg || labels[status] || status;
}

function updateStep(step, status, msg) {
  const el = document.getElementById('step-' + step);
  if (!el) return;
  el.className = 'step-item ' + stepClass(status);
  el.querySelector('.step-status').textContent = stepLabel(status, msg);
}

function showAlert(type, message) {
  const banner = document.getElementById('alert-banner');
  banner.className = 'alert-banner ' + type;
  banner.textContent = message;
  banner.hidden = false;
}

function hideAlert() {
  const banner = document.getElementById('alert-banner');
  banner.hidden = true;
  banner.className = 'alert-banner';
  banner.textContent = '';
}

socket.on('step', (data) => {
  const { step, status, msg } = data;
  updateStep(step, status, msg);

  // PIN verified → open Lock I, queue face scan (mirrors camera_bridge.py)
  if (step === 'pin' && status === 'ok') {
    openDoor(1);
    updateStep('face', 'pending', 'Webcam will open for face scan');
    setStatus('✓ PIN verified — Lock I open. Face recognition starting...');
    return;
  }

  // Face scan starting (webcam opens like camera_bridge.py)
  if (step === 'face' && status === 'waiting') {
    updateStep('face', 'waiting', msg || 'Webcam scanning face...');
    setStatus('📷 Webcam active — look at the camera for face recognition');
    return;
  }

  // Face verified → open Lock II
  if (step === 'face' && status === 'ok') {
    openDoor(2);
    updateStep('fingerprint', 'pending', 'Place fingerprint on sensor');
    setStatus('✓ Face verified — Lock II open. Place fingerprint on sensor.');
    return;
  }

  // Normal fingerprint → open all remaining locks
  if (step === 'fingerprint' && status === 'normal') {
    openDoor(3);
    openDoor(4);
    hideAlert();
    setStatus('✓ Full access granted — all locks open');
    return;
  }

  // Duress fingerprint → partial unlock + emergency SMS message
  if (step === 'fingerprint' && status === 'duress') {
    openDoor(3, true);
    showAlert('duress', '⚠ ' + (msg || 'Emergency alert sent to emergency contact'));
    setStatus('⚠ Duress fingerprint detected — silent SOS sent');
    return;
  }

  if (status === 'fail') {
    if (step === 'pin') {
      showAlert('fail', '✗ Invalid PIN — owner alerted');
      setStatus('✗ Access denied — invalid PIN');
    } else if (step === 'face') {
      showAlert('fail', '✗ Face did not match — owner alerted');
      setStatus('✗ Access denied — face verification failed');
    } else {
      setStatus('✗ Access denied at ' + step + ' step');
    }
  }
});

socket.on('reset_ok', () => {
  closeDoors();
  hideAlert();
  resetUI();
  setStatus('Ready — press Start Access');
});

socket.on('audit_refresh', () => {
  if (document.getElementById('tab-log').classList.contains('active')) {
    loadLog();
  }
});

// ── Door animations ───────────────────────────────────────────────────────────
function openDoor(n, isDuress = false) {
  const door = document.getElementById('door' + n);
  const lock = document.getElementById('lock' + n);
  if (!door) return;
  door.classList.add(isDuress ? 'duress' : 'open');
  lock.textContent = isDuress ? '⚠️' : '🔓';
}

function closeDoors() {
  for (let i = 1; i <= 4; i++) {
    const door = document.getElementById('door' + i);
    const lock = document.getElementById('lock' + i);
    door.classList.remove('open', 'duress');
    lock.textContent = '🔒';
  }
}

function resetUI() {
  closeDoors();
  const defaults = {
    userid: 'Enter on keypad',
    pin: 'Waiting...',
    face: 'Waiting...',
    fingerprint: 'Waiting...'
  };
  Object.entries(defaults).forEach(([step, label]) => {
    const el = document.getElementById('step-' + step);
    el.className = 'step-item';
    el.querySelector('.step-status').textContent = label;
  });
}

function setStatus(msg) {
  document.getElementById('status-bar').textContent = msg;
}

// ── Registration ──────────────────────────────────────────────────────────────
async function registerUser() {
  const statusEl = document.getElementById('reg-status');
  statusEl.textContent = 'Registering... follow instructions on LCD';
  statusEl.style.color = '#c9a84c';

  const payload = {
    user_id:      document.getElementById('reg-userid').value.trim(),
    pin:          document.getElementById('reg-pin').value.trim(),
    mobile:       document.getElementById('reg-mobile').value.trim(),
    emergency:    document.getElementById('reg-emergency').value.trim(),
    normal_slot:  document.getElementById('reg-normal-slot').value,
    duress_slot:  document.getElementById('reg-duress-slot').value
  };

  if (!payload.user_id || !payload.pin) {
    statusEl.textContent = 'User ID and PIN are required.';
    statusEl.style.color = '#e05555';
    return;
  }

  try {
    const res = await fetch('/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (data.ok) {
      statusEl.textContent = '✓ User registered successfully!';
      statusEl.style.color = '#4caf82';
    } else {
      statusEl.textContent = '✗ Error: ' + data.error;
      statusEl.style.color = '#e05555';
    }
  } catch (e) {
    statusEl.textContent = '✗ Server error: ' + e.message;
    statusEl.style.color = '#e05555';
  }
}

// ── Audit Log ─────────────────────────────────────────────────────────────────
async function loadLog() {
  const res = await fetch('/audit_log');
  const data = await res.json();
  const tbody = document.getElementById('log-body');
  tbody.innerHTML = '';
  data.forEach(row => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td>${row.timestamp?.substring(0,19) || '-'}</td>
      <td>${row.user_id || '-'}</td>
      <td>${row.pin_passed ? '<span class="badge-yes">✓</span>' : '<span class="badge-no">✗</span>'}</td>
      <td>${row.face_passed ? '<span class="badge-yes">✓</span>' : '<span class="badge-no">✗</span>'}</td>
      <td>${row.fingerprint_passed ? '<span class="badge-yes">✓</span>' : '<span class="badge-no">✗</span>'}</td>
      <td>${row.duress ? '<span style="color:#e0a020">⚠ YES</span>' : 'No'}</td>
      <td><span class="badge badge-${row.status}">${row.status}</span></td>
    `;
    tbody.appendChild(tr);
  });
}
