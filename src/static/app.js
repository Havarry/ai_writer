const PLATFORMS = ['wechat', 'xiaohongshu', 'toutiao', 'zhihu', 'douyin'];
const PLATFORM_NAMES = {
  wechat: '公众号', xiaohongshu: '小红书', toutiao: '头条',
  zhihu: '知乎', douyin: '抖音',
};

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

async function loadToday() {
  const r = await fetch('/api/today');
  const data = await r.json();
  document.getElementById('date').textContent = data.date;
  const grid = document.getElementById('platforms');
  grid.innerHTML = '';
  for (const p of PLATFORMS) {
    const info = data.platforms[p] || { status: 'not_generated' };
    const card = document.createElement('div');
    card.className = 'card ' + (info.status === 'ready' ? 'ready' : 'pending');
    const statusIcon = info.status === 'ready' ? '✅' : '⏳';
    card.innerHTML = `
      <h2>${statusIcon} ${PLATFORM_NAMES[p]}</h2>
      <p>${info.status === 'ready' ? '可复制发布' : '尚未生成'}</p>
      ${info.preview ? `<pre class="preview">${escapeHtml(info.preview)}</pre>` : ''}
      ${info.markdown_path ? `<button class="copy" data-path="${escapeHtml(info.markdown_path)}">复制</button>` : ''}
    `;
    grid.appendChild(card);
  }
  if (data.review && data.review.platforms) {
    renderReview(data.review);
  }
}

function renderReview(review) {
  const grid = document.getElementById('platforms');
  for (const [p, checks] of Object.entries(review.platforms)) {
    const card = [...grid.children].find(c => c.querySelector('h2').textContent.includes(PLATFORM_NAMES[p]));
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

document.querySelectorAll('.tab').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById(btn.dataset.tab).classList.add('active');
    if (btn.dataset.tab === 'history') loadHistory();
  });
});

document.getElementById('run-now').addEventListener('click', async () => {
  const r = await fetch('/api/run-now', { method: 'POST' });
  alert(r.ok ? '已触发' : '失败：' + (await r.text()));
});

document.getElementById('platforms').addEventListener('click', async e => {
  if (e.target.classList.contains('copy')) {
    const path = e.target.dataset.path;
    const r = await fetch('/api/file?path=' + encodeURIComponent(path));
    const text = await r.text();
    await navigator.clipboard.writeText(text);
    e.target.textContent = '已复制 ✓';
  }
});

loadToday();
