# HTML Preview Panel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a read-only 5-platform comparison HTML view at `/preview/<date>` for human review of generated content. Reuses existing FastAPI app + markdown files + Kimi review JSON.

**Architecture:** Three new GET routes in `src/app.py` (`/preview`, `/preview/<date_str>`, plus `/output` static mount). One new helper module (`src/utils/preview_helpers.py`) for date listing / review loading / image discovery. Two new Jinja-style templates (`preview.html`, `preview_index.html`, `preview_missing.html`). One CSS file (`static/preview.css`).

**Tech Stack:** FastAPI (existing), Python 3 stdlib (json, re, pathlib). No new deps. Templates use plain string replace (not Jinja2) for simplicity per spec Risk Register.

---

## File Structure

```
NEW:
src/utils/preview_helpers.py                # 8 helpers (~80 lines)
src/templates/preview_index.html            # date picker (~20 lines)
src/templates/preview.html                  # 5-platform grid (~60 lines)
src/templates/preview_missing.html          # friendly 404 (~20 lines)
src/static/preview.css                       # grid + card styling (~30 lines)
tests/test_preview_helpers.py               # 8 unit tests

MODIFIED:
src/app.py                            # +3 routes, +1 static mount, +1 import
src/templates/index.html              # +1 button "今日预览"
tests/test_app.py                     # +5 tests for new routes
```

---

## Global Constraints

- Working dir: `/Users/wz/Documents/iFun/github/ai_writer`
- Run tests: `.venv/bin/python -m pytest ...`
- Branch: main (linear commits, no merge)
- Test baseline: 245 passed / 0 failed. Target after plan: 258+ passed / 0 failed

---

### Task 1: preview_helpers.py + unit tests

**Files:**
- Create: `src/utils/preview_helpers.py`
- Test: `tests/test_preview_helpers.py`

- [ ] **Step 1: Write the failing tests**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_preview_helpers.py`:

```python
"""Tests for preview_helpers functions."""
from pathlib import Path
import json
import pytest
from src.utils.preview_helpers import (
    _list_recent_dates, _load_review_for_date, _build_platform_card,
    _extract_title, _strip_title, _find_images, OUTPUT_ROOT, DATE_RE,
)


# ---- DATE_RE ----

def test_date_re_accepts_valid_format():
    assert DATE_RE.match("2026-08-12")


def test_date_re_rejects_invalid_format():
    assert not DATE_RE.match("2026-8-12")
    assert not DATE_RE.match("2026-13-01")
    assert not DATE_RE.match("not-a-date")


# ---- _list_recent_dates ----

def test_list_recent_dates_returns_empty_when_no_output(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    assert _list_recent_dates() == []


def test_list_recent_dates_filters_invalid_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    (tmp_path / "2026-08-12").mkdir()
    (tmp_path / "2026-08-12" / "wechat.md").write_text("x")
    (tmp_path / "not-a-date").mkdir()
    (tmp_path / "not-a-date" / "wechat.md").write_text("x")
    dates = _list_recent_dates()
    assert "2026-08-12" in dates
    assert "not-a-date" not in dates


def test_list_recent_dates_caps_at_limit(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    for i in range(20):
        d = f"2026-08-{i+1:02d}"
        (tmp_path / d).mkdir()
        (tmp_path / d / "wechat.md").write_text("x")
    dates = _list_recent_dates(days=5)
    assert len(dates) == 5


def test_list_recent_dates_only_dirs_with_md(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    (tmp_path / "2026-08-12").mkdir()  # no .md
    (tmp_path / "2026-08-13").mkdir()
    (tmp_path / "2026-08-13" / "wechat.md").write_text("x")
    dates = _list_recent_dates()
    assert "2026-08-13" in dates
    assert "2026-08-12" not in dates


# ---- _load_review_for_date ----

def test_load_review_returns_empty_when_file_missing(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.data_dir", lambda: tmp_path)
    assert _load_review_for_date("2026-08-12") == {}


def test_load_review_handles_invalid_json(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.data_dir", lambda: tmp_path)
    review_dir = tmp_path / "review_reports"
    review_dir.mkdir()
    (review_dir / "2026-08-12.json").write_text("not json")
    assert _load_review_for_date("2026-08-12") == {}


def test_load_review_parses_valid_json(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.data_dir", lambda: tmp_path)
    review_dir = tmp_path / "review_reports"
    review_dir.mkdir()
    payload = {"date": "2026-08-12", "platforms": {"wechat": {"sensitivity": {"pass": True}}}}
    (review_dir / "2026-08-12.json").write_text(json.dumps(payload))
    result = _load_review_for_date("2026-08-12")
    assert result["platforms"]["wechat"]["sensitivity"]["pass"] is True


# ---- _extract_title / _strip_title ----

def test_extract_title():
    md = "# 静夜思\n\nbody content"
    assert _extract_title(md) == "静夜思"


def test_extract_title_returns_none_without_hash():
    assert _extract_title("no title here") is None


def test_strip_title_removes_first_line():
    md = "# Title\n\nbody\n\nmore body"
    assert _strip_title(md) == "body\n\nmore body"


def test_strip_title_returns_full_when_no_title():
    md = "no title here\n\nbody"
    assert _strip_title(md) == md


# ---- _find_images ----

def test_find_images_returns_sorted_paths(tmp_path):
    (tmp_path / "xiaohongshu_2.png").write_bytes(b"x")
    (tmp_path / "xiaohongshu_1.png").write_bytes(b"x")
    (tmp_path / "wechat_1.png").write_bytes(b"x")
    paths = _find_images(tmp_path, "xiaohongshu", "2026-08-12")
    assert paths == [
        "/output/2026-08-12/images/xiaohongshu_1.png",
        "/output/2026-08-12/images/xiaohongshu_2.png",
    ]


def test_find_images_empty_when_dir_missing(tmp_path):
    assert _find_images(tmp_path, "wechat", "2026-08-12") == []


def test_find_images_caps_at_limit(tmp_path):
    for i in range(30):
        (tmp_path / f"wechat_{i+1}.png").write_bytes(b"x")
    paths = _find_images(tmp_path, "wechat", "2026-08-12", limit=5)
    assert len(paths) == 5


# ---- _build_platform_card ----

def test_build_platform_card_returns_ready(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.data_dir", lambda: tmp_path)
    out_dir = tmp_path
    (out_dir / "wechat.md").write_text("# 静夜思\n\n李白写了静夜思。", encoding="utf-8")
    images = out_dir / "images"
    images.mkdir()
    (images / "wechat_1.png").write_bytes(b"\x89PNG_FAKE")
    (images / "wechat_audio.mp3").write_bytes(b"FAKE_MP3")

    card = _build_platform_card(out_dir, "wechat", "2026-08-12")
    assert card["status"] == "ready"
    assert card["title"] == "静夜思"
    assert "李白写了静夜思" in card["body"]
    assert card["images"] == ["/output/2026-08-12/images/wechat_1.png"]
    assert card["audio_available"] is True
    assert card["review"] is None  # no review JSON
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_preview_helpers.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.utils.preview_helpers'`

- [ ] **Step 3: Implement preview_helpers.py**

Create `/Users/wz/Documents/iFun/github/ai_writer/src/utils/preview_helpers.py`:

```python
"""Helpers for HTML preview panel.

Functions:
- _list_recent_dates(days): list YYYY-MM-DD dirs in OUTPUT_ROOT that have >= 1 .md
- _load_review_for_date(date_str): load Kimi review JSON from data/review_reports/
- _build_platform_card(out_dir, platform, date_str): construct preview card dict
- _extract_title(md): get first "# xxx" line
- _strip_title(md): remove first title line
- _find_images(images_dir, platform, date_str, limit=20): sorted list of URL paths
"""
from pathlib import Path
from typing import Optional
import json
import re
from src.utils.config import data_dir, project_root


OUTPUT_ROOT = project_root() / "output"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _list_recent_dates(days: int = 14) -> list:
    """List dates in OUTPUT_ROOT that contain >= 1 .md file, newest first."""
    if not OUTPUT_ROOT.exists():
        return []
    result = []
    for p in sorted(OUTPUT_ROOT.iterdir(), reverse=True):
        if p.is_dir() and DATE_RE.match(p.name) and any(p.glob("*.md")):
            result.append(p.name)
        if len(result) >= days:
            break
    return result


def _load_review_for_date(date_str: str) -> dict:
    """Load Kimi review JSON from data/review_reports/<date_str>.json; {} if missing/invalid."""
    path = data_dir() / "review_reports" / f"{date_str}.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def _build_platform_card(out_dir: Path, platform: str, date_str: str) -> dict:
    """Construct one platform's preview card data."""
    md_path = out_dir / f"{platform}.md"
    md_content = md_path.read_text(encoding="utf-8")
    title = _extract_title(md_content) or "（无标题）"
    body = _strip_title(md_content)
    images = _find_images(out_dir / "images", platform, date_str)
    audio_available = (out_dir / "images" / f"{platform}_audio.mp3").exists()
    review = _load_review_for_date(date_str).get("platforms", {}).get(platform)
    return {
        "status": "ready",
        "title": title,
        "body": body,
        "images": images,
        "audio_available": audio_available,
        "review": review,
    }


def _extract_title(md: str) -> Optional[str]:
    """Extract title from first '# xxx' line."""
    for line in md.split("\n"):
        if line.startswith("# "):
            return line[2:].strip()
    return None


def _strip_title(md: str) -> str:
    """Remove first title line, return rest of body."""
    lines = md.split("\n")
    if lines and lines[0].startswith("# "):
        return "\n".join(lines[1:]).strip()
    return md


def _find_images(images_dir: Path, platform: str, date_str: str, limit: int = 20) -> list:
    """Return URL paths to <platform>_*.png images."""
    if not images_dir.exists():
        return []
    paths = sorted(images_dir.glob(f"{platform}_*.png"))[:limit]
    return [f"/output/{date_str}/images/{p.name}" for p in paths]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_preview_helpers.py -v`
Expected: 18 passed

- [ ] **Step 5: Commit**

```bash
git add src/utils/preview_helpers.py tests/test_preview_helpers.py
git commit -m "feat(preview): helper functions for date listing / review loading / image discovery"
```

---

### Task 2: Templates (preview.html + preview_index.html + preview_missing.html + preview.css)

**Files:**
- Create: `src/templates/preview_index.html`
- Create: `src/templates/preview.html`
- Create: `src/templates/preview_missing.html`
- Create: `src/static/preview.css`
- Modify: `src/templates/index.html` (add 今日预览 button)

- [ ] **Step 1: Read existing index.html to know what button to add**

Run: `head -30 src/templates/index.html`

Note existing CSS link tags and button patterns.

- [ ] **Step 2: Create preview_index.html**

Create `/Users/wz/Documents/iFun/github/ai_writer/src/templates/preview_index.html`:

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>预览面板</title>
  <link rel="stylesheet" href="/static/style.css">
  <link rel="stylesheet" href="/static/preview.css">
</head>
<body>
  <main class="preview-index">
    <h1>📰 文章预览</h1>
    <p>选择日期查看 5 平台同屏对比。</p>
    <ul class="date-list">
      <li><a href="/preview/__TODAY__"><strong>今天 (__TODAY__)</strong></a></li>
    </ul>
    <h2>最近 14 天</h2>
    <ul class="date-list" id="recent-list"></ul>
    <p id="empty-msg" style="display:none">(还没有任何日期)</p>
  </main>
  <script>
    const dates = __DATES__;
    const list = document.getElementById('recent-list');
    const empty = document.getElementById('empty-msg');
    if (dates.length === 0) {
      empty.style.display = 'block';
    } else {
      list.innerHTML = dates.map(d => `<li><a href="/preview/${d}">${d}</a></li>`).join('');
    }
  </script>
</body>
</html>
```

- [ ] **Step 3: Create preview.html**

Create `/Users/wz/Documents/iFun/github/ai_writer/src/templates/preview.html`:

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>__DATE_STR__ 预览</title>
  <link rel="stylesheet" href="/static/style.css">
  <link rel="stylesheet" href="/static/preview.css">
</head>
<body>
  <header>
    <h1>📰 __DATE_STR__ 5 平台预览</h1>
    <form method="get" action="/preview" class="date-picker">
      <input type="date" name="date_str" value="__DATE_STR__">
      <button>跳转</button>
    </form>
    <a href="/preview">← 返回日期选择器</a>
  </header>
  <main class="grid-5" id="grid"></main>
  <script>
    const platforms = __PLATFORMS__;
    const platformNames = {wechat: "公众号", xiaohongshu: "小红书", toutiao: "头条", zhihu: "知乎", douyin: "抖音"};
    function escape(s) { return String(s || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
    Object.entries(platforms).forEach(([p, data]) => {
      const card = document.createElement('section');
      card.className = 'platform';
      card.innerHTML = `
        <h2>${escape(platformNames[p] || p)}</h2>
        <div class="status status-${data.status}">${escape(data.status)}</div>
        <h3>${escape(data.title)}</h3>
        <div class="images">
          ${(data.images || []).map(img => `<img src="${img}" loading="lazy" alt="">`).join('')}
        </div>
        <article class="body">${escape(data.body)}</article>
        ${data.audio_available ? `<audio controls src="/output/__DATE_STR__/images/${p}_audio.mp3"></audio>` : ''}
        ${data.review ? `
          <details>
            <summary>Kimi 评分</summary>
            <ul>${Object.entries(data.review).map(([k, v]) =>
              `<li><strong>${escape(k)}</strong>: ${v.pass ? '✓' : '�'} — ${escape(v.reason || '')}</li>`
            ).join('')}</ul>
          </details>
        ` : ''}
      `;
      document.getElementById('grid').appendChild(card);
    });
  </script>
</body>
</html>
```

- [ ] **Step 4: Create preview_missing.html**

Create `/Users/wz/Documents/iFun/github/ai_writer/src/templates/preview_missing.html`:

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>__DATE_STR__ 未生成</title>
  <link rel="stylesheet" href="/static/style.css">
  <link rel="stylesheet" href="/static/preview.css">
</head>
<body>
  <main class="preview-missing">
    <h1>📭 __DATE_STR__ 还没有内容</h1>
    <p>该日期没有生成任何 markdown 文件。</p>
    <p>运行 <code>python scripts/daily_pipeline.py --date __DATE_STR__</code> 重新生成。</p>
    <h2>最近 7 天</h2>
    <ul class="date-list" id="recent-list"></ul>
    <p id="empty-msg" style="display:none">(还没有任何日期)</p>
    <a href="/preview">← 返回</a>
  </main>
  <script>
    const recent = __RECENT__;
    const list = document.getElementById('recent-list');
    const empty = document.getElementById('empty-msg');
    if (recent.length === 0) {
      empty.style.display = 'block';
    } else {
      list.innerHTML = recent.map(d => `<li><a href="/preview/${d}">${d}</a></li>`).join('');
    }
  </script>
</body>
</html>
```

- [ ] **Step 5: Create preview.css**

Create `/Users/wz/Documents/iFun/github/ai_writer/src/static/preview.css`:

```css
.preview-index, .preview-missing {
  max-width: 600px;
  margin: 24px auto;
  padding: 16px;
}
.preview-index h1, .preview-missing h1 {
  margin: 0 0 12px;
}
.date-list {
  list-style: none;
  padding: 0;
  margin: 8px 0;
}
.date-list li {
  padding: 6px 0;
  border-bottom: 1px solid #eee;
}
.date-list a {
  text-decoration: none;
  color: #1976d2;
}
.date-picker {
  display: inline-block;
  margin-left: 12px;
}
.date-picker input {
  padding: 4px 8px;
  margin-right: 6px;
}
.date-picker button {
  padding: 4px 12px;
  cursor: pointer;
}
.grid-5 {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 12px;
  padding: 12px;
}
@media (max-width: 1200px) {
  .grid-5 { grid-template-columns: repeat(2, 1fr); }
}
.platform {
  border: 1px solid #ddd;
  border-radius: 8px;
  padding: 12px;
  background: #fafafa;
  overflow: hidden;
}
.platform h2 {
  margin: 0 0 8px;
  font-size: 16px;
  color: #555;
}
.platform h3 {
  margin: 4px 0;
  font-size: 14px;
}
.platform .images img {
  max-width: 100%;
  margin: 4px 0;
  border-radius: 4px;
}
.platform .body {
  font-size: 12px;
  line-height: 1.4;
  white-space: pre-wrap;
  max-height: 400px;
  overflow-y: auto;
  background: white;
  padding: 8px;
  border-radius: 4px;
}
.status-ready { color: green; font-size: 12px; }
.status-not_generated { color: #999; font-size: 12px; }
.platform audio {
  width: 100%;
  margin-top: 8px;
}
.platform details {
  margin-top: 8px;
  font-size: 12px;
}
.platform details summary {
  cursor: pointer;
  font-weight: bold;
}
.platform details ul {
  margin: 4px 0;
  padding-left: 16px;
}
```

- [ ] **Step 6: Add 今日预览 button to index.html**

Read `/Users/wz/Documents/iFun/github/ai_writer/src/templates/index.html`. Find the navigation/header area (look for `<nav>` or `<a href="/...">`). Add a button next to existing nav links:

```html
<a href="/preview" class="nav-btn">📰 今日预览</a>
```

(Adjust placement to match existing nav structure — append after existing nav links.)

- [ ] **Step 7: Commit**

```bash
git add src/templates/preview_index.html src/templates/preview.html src/templates/preview_missing.html src/static/preview.css src/templates/index.html
git commit -m "feat(preview): 4 templates (index + grid + missing) + preview.css + nav button"
```

---

### Task 3: App routes + /output static mount + tests

**Files:**
- Modify: `src/app.py`
- Test: `tests/test_app.py` (add 5 tests)

- [ ] **Step 1: Write the failing tests**

Read `/Users/wz/Documents/iFun/github/ai_writer/tests/test_app.py` to see existing patterns. Append 5 new tests:

```python
# ---- preview routes ----

import datetime
from src.utils.preview_helpers import OUTPUT_ROOT as _PREVIEW_OUTPUT_ROOT


def test_preview_index_lists_dates(client, tmp_path, monkeypatch):
    """GET /preview returns 200 HTML with date picker."""
    # Set up fake output with 2 dates
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    (tmp_path / "2026-08-12").mkdir()
    (tmp_path / "2026-08-12" / "wechat.md").write_text("# t\n\nb")
    (tmp_path / "2026-08-13").mkdir()
    (tmp_path / "2026-08-13" / "wechat.md").write_text("# t\n\nb")
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    resp = client.get("/preview")
    assert resp.status_code == 200
    assert "今日预览" in resp.text or "预览" in resp.text


def test_preview_date_returns_5_platform_grid(client, tmp_path, monkeypatch):
    """GET /preview/<date> returns 200 HTML with grid."""
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    out_dir = tmp_path / "2026-08-12"
    out_dir.mkdir()
    for p in ["wechat", "xiaohongshu", "toutiao", "zhihu", "douyin"]:
        (out_dir / f"{p}.md").write_text(f"# {p} t\n\nbody")
        img_dir = out_dir / "images"
        img_dir.mkdir(exist_ok=True)
        (img_dir / f"{p}_1.png").write_bytes(b"\x89PNG_FAKE")
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    resp = client.get("/preview/2026-08-12")
    assert resp.status_code == 200
    assert "5 平台预览" in resp.text
    assert "wechat" in resp.text


def test_preview_date_invalid_format_returns_400(client):
    resp = client.get("/preview/not-a-date")
    assert resp.status_code == 400


def test_preview_date_missing_returns_friendly_page(client, tmp_path, monkeypatch):
    """Date with no output dir → 200 friendly page."""
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    # No 2026-08-12 dir
    resp = client.get("/preview/2026-08-12")
    assert resp.status_code == 200
    assert "还没有内容" in resp.text


def test_preview_image_url_served_via_static(client, tmp_path, monkeypatch):
    """GET /output/<date>/images/<file> returns 200."""
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    out_dir = tmp_path / "2026-08-12"
    out_dir.mkdir()
    img_dir = out_dir / "images"
    img_dir.mkdir()
    (img_dir / "wechat_1.png").write_bytes(b"\x89PNG_FAKE")
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    resp = client.get("/output/2026-08-12/images/wechat_1.png")
    assert resp.status_code == 200
    assert resp.content == b"\x89PNG_FAKE"
```

Note: the `client` fixture is from existing tests/test_app.py conftest.

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_app.py -v -k "preview"`
Expected: FAIL (routes don't exist yet, ImportError on preview_helpers)

- [ ] **Step 3: Modify src/app.py**

Read `/Users/wz/Documents/iFun/github/ai_writer/src/app.py` first.

Add to imports at top (after existing imports):
```python
from src.utils.preview_helpers import (
    _list_recent_dates, _build_platform_card,
)
import datetime
```

Add after existing `app.mount("/static", StaticFiles(...))`:
```python
app.mount("/output", StaticFiles(directory=OUTPUT_ROOT), name="output")
```

Add new routes (after existing routes, before any `if __name__ == "__main__":` guard):

```python
@app.get("/preview", response_class=HTMLResponse)
def preview_index():
    """Date picker: recent 14 days with content."""
    today = datetime.date.today().isoformat()
    dates = _list_recent_dates(days=14)
    html = (TEMPLATES_DIR / "preview_index.html").read_text(encoding="utf-8")
    html = html.replace("__TODAY__", today)
    html = html.replace("__DATES__", json.dumps(dates))
    return html


@app.get("/preview/{date_str}", response_class=HTMLResponse)
def preview_date(date_str: str):
    """5-platform comparison for date_str."""
    if not DATE_RE.match(date_str):
        raise HTTPException(400, "日期格式必须 YYYY-MM-DD")
    out_dir = OUTPUT_ROOT / date_str
    if not out_dir.exists():
        recent = _list_recent_dates(days=7)
        html = (TEMPLATES_DIR / "preview_missing.html").read_text(encoding="utf-8")
        html = html.replace("__DATE_STR__", date_str)
        html = html.replace("__RECENT__", json.dumps(recent))
        return html

    platforms = {}
    for p in ["wechat", "xiaohongshu", "toutiao", "zhihu", "douyin"]:
        md_path = out_dir / f"{p}.md"
        if md_path.exists():
            platforms[p] = _build_platform_card(out_dir, p, date_str)
        else:
            platforms[p] = {"status": "not_generated", "title": "—", "body": "", "images": []}

    html = (TEMPLATES_DIR / "preview.html").read_text(encoding="utf-8")
    html = html.replace("__DATE_STR__", date_str)
    html = html.replace("__PLATFORMS__", json.dumps(platforms, ensure_ascii=False))
    return html
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_app.py -v -k "preview"`
Expected: 5 passed

- [ ] **Step 5: Run full suite**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: 263+ passed, 0 failed

- [ ] **Step 6: Commit**

```bash
git add src/app.py tests/test_app.py
git commit -m "feat(app): /preview + /preview/<date> + /output static mount for image serving"
```

---

### Task 4: Final verification

**Files:** No edits.

- [ ] **Step 1: Full test suite**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: 263+ passed, 0 failed

- [ ] **Step 2: Visual smoke test (user runs)**

```bash
python run.py &
# Wait 3s for server
curl http://localhost:5055/preview | head -20
# Should see HTML with date picker
curl http://localhost:5055/preview/2026-08-12 | head -20
# Should see HTML with grid (if 2026-08-12 exists)
```

If date doesn't exist, should get friendly page.

- [ ] **Step 3: Commit (if any final tweaks needed)**

If user requests final adjustments, do them in a single commit:
```bash
git add -A
git commit -m "fix(preview): <description>"
```

---

## Final verification

After all tasks:

```bash
.venv/bin/python -m pytest tests/ -q
```
Expected: 263+ passed, 0 failed

```bash
.venv/bin/python -c "
import os
os.environ.setdefault('MINIMAX_API_KEY', 'dryrun-placeholder')
from src.knowledge_base.models import load_seeds
from src.pipeline import run_pipeline
from pathlib import Path
seeds = load_seeds(Path('data/seeds.json'))
verified = [s for s in seeds if s.verified]
r = run_pipeline(dry_run=True, no_images=True, seed_id=verified[0].id)
print('platforms:', sorted(r.get('platforms') or []))
"
```
Expected: 5 platforms

---

## Success criteria

- 263+ tests passing (was 245)
- 4 commits on main (helper, templates, routes, final tweaks)
- `/preview` shows date picker
- `/preview/<date>` shows 5-platform grid (or friendly page if missing)
- `/output/<date>/images/<file>` serves images
- Dashboard homepage has "📰 今日预览" button
- Visual smoke test confirms end-to-end flow

---

## Risk register

| Risk | Mitigation |
|---|---|
| Template string-replace (no Jinja2) might fail on edge cases | Test with realistic data; user content escaped via JS `escape()` function |
| Static mount exposes entire `output/` (incl. logs) | `output/` only contains `.md`, `.png`, `.mp3`, `.svg` — no secrets |
| 13 images per page slow | `loading="lazy"` defers off-screen images |
| Date picker allows arbitrary date | Form goes through `@app.get("/preview/{date_str}")` which re-validates with DATE_RE |
