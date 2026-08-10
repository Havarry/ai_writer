const PLATFORM_NAMES = {
  wechat: '公众号', xiaohongshu: '小红书', toutiao: '头条',
  zhihu: '知乎', douyin: '抖音',
};

let _todayData = null;

async function loadToday() {
  const r = await fetch('/api/today');
  _todayData = await r.json();
  document.getElementById('date').textContent = _todayData.date;
  const grid = document.getElementById('platforms');
  grid.innerHTML = '';
  for (const [p, info] of Object.entries(_todayData.platforms)) {
    const card = document.createElement('div');
    card.className = 'card ' + (info.status === 'ready' ? 'ready' : 'pending');
    card.dataset.platform = p;
    const statusIcon = info.status === 'ready' ? '✅' : '�';
    const preview = info.preview
      ? `<pre class="preview">${escapeHtml(info.preview)}</pre>`
      : '';
    const copyBtn = info.markdown_path
      ? `<button class="copy" data-path="${escapeHtml(info.markdown_path)}">复制</button>`
      : '';
    card.innerHTML = `<h2>${statusIcon} ${PLATFORM_NAMES[p] || p}</h2>
      <p>${info.status === 'ready' ? '可复制发布' : '尚未生成'}</p>
      ${preview}${copyBtn}`;
    grid.appendChild(card);
  }
  if (_todayData.review && _todayData.review.platforms) {
    renderReview(_todayData.review);
  }
}

function renderReview(review) {
  const grid = document.getElementById('platforms');
  for (const [p, checks] of Object.entries(review.platforms)) {
    const card = [...grid.children].find(c => c.dataset.platform === p);
    if (!card) continue;
    const score = checks.ai_flavor?.score ?? 'N/A';
    const allOk = checks.sensitivity?.pass && checks.ai_flavor?.pass
               && checks.fact_check?.pass && checks.format_check?.pass;
    const badge = document.createElement('div');
    badge.className = 'review-badge ' + (allOk ? 'ok' : 'warn');
    badge.textContent = `AI味 ${score} ${allOk ? '✅' : '⚠️'}`;
    card.appendChild(badge);
  }
}

async function loadHistory() {
  const r = await fetch('/api/history');
  const dates = await r.json();
  document.getElementById('history-list').innerHTML =
    dates.map(d => `<div class="history-item">${escapeHtml(d.date)}</div>`).join('');
}

function showDiagnostics() {
  const out = document.getElementById('diagnostics-output');
  if (_todayData) {
    out.textContent = JSON.stringify(_todayData, null, 2);
  } else {
    out.textContent = '（无今日数据）';
  }
}

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

document.querySelectorAll('.tab').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById(btn.dataset.tab).classList.add('active');
    if (btn.dataset.tab === 'history') loadHistory();
    if (btn.dataset.tab === 'diagnostics') showDiagnostics();
  });
});

document.getElementById('run-now').addEventListener('click', async () => {
  const r = await fetch('/api/run-now', { method: 'POST' });
  if (r.ok) {
    alert('已触发');
  } else {
    let msg = '失败';
    try { const d = await r.json(); msg = d.detail || msg; } catch (_) {}
    alert(msg);
  }
});

document.getElementById('platforms').addEventListener('click', async e => {
  if (!e.target.classList.contains('copy')) return;
  const path = e.target.dataset.path;
  try {
    const r = await fetch('/api/file?path=' + encodeURIComponent(path));
    if (!r.ok) {
      e.target.textContent = '复制失败';
      return;
    }
    const text = await r.text();
    await navigator.clipboard.writeText(text);
    e.target.textContent = '已复制 ✓';
  } catch (err) {
    e.target.textContent = '复制失败：' + err.message;
  }
});

loadToday();
