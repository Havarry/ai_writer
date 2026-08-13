# HTML Preview Panel — Design Spec

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this design task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Read-only 5-platform comparison HTML view at `/preview/<date>` for human review of generated content. Reuses existing FastAPI app + markdown files + Kimi review JSON.

**Architecture:** Three new GET routes in `src/app.py` (`/preview`, `/preview/<date_str>`, plus existing `/output` static mount). One new helper module (`src/utils/preview_helpers.py`) for date listing / review loading / image discovery. Two new Jinja2 templates (`preview.html`, `preview_index.html`). One CSS file (`static/preview.css`).

**Tech Stack:** FastAPI (existing), Jinja2 (FastAPI default), Python 3 stdlib (json, re, pathlib). No new deps.

---

## Context

Daily pipeline (`src/pipeline.py`) writes 5 platform `.md` files + 13 images + a Kimi review JSON per date to `output/<date>/`. Currently the only way to inspect a run is to `cat` the markdown files manually or look at `data/incidents.log`. There's no visual comparison.

User-confirmed decisions:
- **Feature**: HTML preview panel (read-only)
- **Scope**: 5 platforms side-by-side at `/preview/<date>`
- **Content**: title + body + images + Kimi review scores + reasons
- **Missing data**: friendly "no content" page listing recent 7 days
- **Images**: served via FastAPI StaticFiles mount on `/output/*`
- **Navigation**: button on dashboard homepage + date picker at `/preview`
- **Approach**: A — FastAPI sub-routes in existing app

---

## Components

### New files

```
src/utils/preview_helpers.py                # _list_recent_dates, _load_review_for_date, _build_platform_card, _extract_title, _strip_title, _find_images
src/templates/preview_index.html            # date picker
src/templates/preview.html                  # 5-platform grid
src/templates/preview_missing.html          # friendly 404
src/static/preview.css                       # grid + card styling
tests/test_preview_helpers.py               # 8 unit tests
tests/test_app.py                            # +5 tests (preview routes)
```

### Modified files

```
src/app.py                            # +1 import (preview_helpers), +2 routes, +1 static mount
src/templates/index.html              # +1 button "📰 今日预览"
```

---

## Data flow

```
GET /preview/<date_str>
  ↓
1. Validate date_str matches DATE_RE (400 if bad format)
2. out_dir = OUTPUT_ROOT / date_str
3. If out_dir missing → render preview_missing.html with recent dates
4. Else: for each platform in [wechat, xiaohongshu, toutiao, zhihu, douyin]:
   - md_path = out_dir / "<plat>.md"
   - If missing: card.status = "not_generated"
   - Else: build card via _build_platform_card
       a. md_content = md_path.read_text()
       b. title = _extract_title(md_content)
       c. body = _strip_title(md_content)
       d. images = sorted glob of out_dir/images/<plat>_*.png → URL paths
       e. audio_available = out_dir/images/<plat>_audio.mp3 exists
       f. review = _load_review_for_date(date_str).platforms.<plat>
5. Render preview.html with {date_str, platforms}
6. Return HTMLResponse
```

### Static file serving

```
GET /output/<date_str>/images/<file>
  ↓ FastAPI StaticFiles mount on OUTPUT_ROOT
  ↓ returns actual file bytes
```

### Helper signatures (preview_helpers.py)

```python
from pathlib import Path
from typing import Optional
import json
import re
from src.utils.config import data_dir, project_root


OUTPUT_ROOT = project_root() / "output"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _list_recent_dates(days: int = 14) -> list[str]:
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
    """Load Kimi review JSON from data/review_reports/<date>.json; {} if missing."""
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


def _find_images(images_dir: Path, platform: str, date_str: str, limit: int = 20) -> list[str]:
    """Return URL paths to <platform>_*.png images."""
    if not images_dir.exists():
        return []
    paths = sorted(images_dir.glob(f"{platform}_*.png"))[:limit]
    return [f"/output/{date_str}/images/{p.name}" for p in paths]
```

---

## App routes (src/app.py additions)

```python
# Add to top imports
from src.utils.preview_helpers import (
    _list_recent_dates, _build_platform_card,
)

# After existing app.mount("/static", ...):
app.mount("/output", StaticFiles(directory=OUTPUT_ROOT), name="output")

# New routes (after existing routes, before __main__ guard)

@app.get("/preview", response_class=HTMLResponse)
def preview_index():
    """Date picker: recent 14 days with content."""
    today = datetime.date.today().isoformat()
    dates = _list_recent_dates(days=14)
    html = (TEMPLATES_DIR / "preview_index.html").read_text(encoding="utf-8")
    html = html.replace("{{ dates }}", json.dumps(dates))
    html = html.replace("{{ today }}", today)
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
        html = html.replace("{{ date_str }}", date_str)
        html = html.replace("{{ recent }}", json.dumps(recent))
        return html

    platforms = {}
    for p in ["wechat", "xiaohongshu", "toutiao", "zhihu", "douyin"]:
        md_path = out_dir / f"{p}.md"
        if md_path.exists():
            platforms[p] = _build_platform_card(out_dir, p, date_str)
        else:
            platforms[p] = {"status": "not_generated", "title": "—", "body": "", "images": []}

    html = (TEMPLATES_DIR / "preview.html").read_text(encoding="utf-8")
    html = html.replace("{{ date_str }}", date_str)
    html = html.replace("{{ platforms }}", json.dumps(platforms, ensure_ascii=False))
    return html
```

---

## Templates

### preview_index.html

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
      <li><a href="/preview/{{ today }}"><strong>今天 ({{ today }})</strong></a></li>
    </ul>
    <h2>最近 14 天</h2>
    <ul class="date-list">
      <script>
        // populate from {{ dates }} via JS
        const dates = {{ dates }};
        document.write(dates.map(d => `<li><a href="/preview/${d}">${d}</a></li>`).join(''));
      </script>
    </ul>
  </main>
</body>
</html>
```

### preview.html

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>{{ date_str }} 预览</title>
  <link rel="stylesheet" href="/static/style.css">
  <link rel="stylesheet" href="/static/preview.css">
</head>
<body>
  <header>
    <h1>📰 {{ date_str }} 5 平台预览</h1>
    <form method="get" action="/preview" class="date-picker">
      <input type="date" name="date_str" value="{{ date_str }}">
      <button>跳转</button>
    </form>
    <a href="/preview">← 返回日期选择器</a>
  </header>
  <main class="grid-5">
    <script>
      const platforms = {{ platforms }};
      const platformNames = {wechat: "公众号", xiaohongshu: "小红书", toutiao: "头条", zhihu: "知乎", douyin: "抖音"};
      Object.entries(platforms).forEach(([p, data]) => {
        const card = document.createElement('section');
        card.className = 'platform';
        card.innerHTML = `
          <h2>${platformNames[p] || p}</h2>
          <div class="status status-${data.status}">${data.status}</div>
          <h3>${escape(data.title)}</h3>
          <div class="images">
            ${(data.images || []).map(img => `<img src="${img}" loading="lazy" alt="">`).join('')}
          </div>
          <article class="body">${escape(data.body)}</article>
          ${data.audio_available ? `<audio controls src="/output/{{ date_str }}/images/${p}_audio.mp3"></audio>` : ''}
          ${data.review ? `
            <details>
              <summary>Kimi 评分</summary>
              <ul>${Object.entries(data.review).map(([k, v]) =>
                `<li><strong>${k}</strong>: ${v.pass ? '✓' : '✗'} — ${escape(v.reason || '')}</li>`
              ).join('')}</ul>
            </details>
          ` : ''}
        `;
        document.querySelector('.grid-5').appendChild(card);
      });
      function escape(s) { return String(s || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
    </script>
  </main>
</body>
</html>
```

### preview_missing.html

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>{{ date_str }} 未生成</title>
  <link rel="stylesheet" href="/static/style.css">
  <link rel="stylesheet" href="/static/preview.css">
</head>
<body>
  <main class="preview-missing">
    <h1>📭 {{ date_str }} 还没有内容</h1>
    <p>该日期没有生成任何 markdown 文件。</p>
    <p>运行 <code>python scripts/daily_pipeline.py --date {{ date_str }}</code> 重新生成。</p>
    <h2>最近 7 天</h2>
    <ul class="date-list">
      <script>
        const recent = {{ recent }};
        if (recent.length === 0) document.write('<li>(还没有任何日期)</li>');
        else document.write(recent.map(d => `<li><a href="/preview/${d}">${d}</a></li>`).join(''));
      </script>
    </ul>
    <a href="/preview">← 返回</a>
  </main>
</body>
</html>
```

### CSS (static/preview.css)

```css
.grid-5 {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 12px;
  padding: 12px;
}
.platform {
  border: 1px solid #ddd;
  border-radius: 8px;
  padding: 12px;
  background: #fafafa;
  overflow: hidden;
}
.platform h2 { margin: 0 0 8px; font-size: 16px; }
.platform h3 { margin: 4px 0; font-size: 14px; }
.platform .images img { max-width: 100%; margin: 4px 0; border-radius: 4px; }
.platform .body { font-size: 12px; line-height: 1.4; white-space: pre-wrap; max-height: 400px; overflow-y: auto; }
.status-ready { color: green; }
.status-not_generated { color: #999; }
.preview-index, .preview-missing { max-width: 600px; margin: 24px auto; padding: 16px; }
.date-list { list-style: none; padding: 0; }
.date-list li { padding: 4px 0; border-bottom: 1px solid #eee; }
.date-list a { text-decoration: none; color: #1976d2; }
@media (max-width: 1200px) { .grid-5 { grid-template-columns: repeat(2, 1fr); } }
```

---

## Error handling

| 情形 | 行为 |
|---|---|
| `date_str` 不匹配 `^\d{4}-\d{2}-\d{2}$` | 400 简单错误页 |
| `output/<date_str>/` 不存在 | 200 render `preview_missing.html` 列出最近 7 天 |
| 单平台 `.md` 缺失 | 该卡片 `status: not_generated`，其他正常 |
| 单平台 images 缺失 | 卡片图片区显示 "图片未生成" 占位 |
| `data/review_reports/<date_str>.json` 缺失 | 卡片 Kimi 详情不渲染 |
| 单平台 review 缺失 | 该平台卡片跳过 Kimi 详情 |
| 模板渲染异常 | 500 + log_incident |
| 路径遍历（恶意 URL） | StaticFiles 自动 404 |

---

## Testing

### Unit tests (`tests/test_preview_helpers.py` — 8 tests)

- `test_extract_title_and_strip_title`
- `test_find_images_returns_sorted_paths`
- `test_find_images_caps_at_limit`
- `test_find_images_empty_when_dir_missing`
- `test_list_recent_dates_filters_invalid_dirs`
- `test_list_recent_dates_returns_empty_when_no_output`
- `test_load_review_returns_empty_when_file_missing`
- `test_load_review_handles_invalid_json`

### App tests (`tests/test_app.py` — add 5)

- `test_preview_index_lists_dates`
- `test_preview_date_returns_5_platform_grid`
- `test_preview_date_invalid_format_returns_400`
- `test_preview_date_missing_returns_friendly_page`
- `test_preview_image_url_served_via_static`

### Visual smoke test (manual)

1. `python run.py &`
2. Browser `http://localhost:5055/preview` → date picker
3. Click today → 5 platform grid with images + Kimi scores
4. F12 Network `/output/*` → 200

---

## Out of scope

| Item | Reason |
|---|---|
| Edit/approve workflow | Read-only per user choice |
| Multi-account | Excluded per CLAUDE.md |
| Pipeline re-run trigger | Already in pipeline --seed-id |
| 视频/音频播放器优化 | Future |
| Mobile responsive | Future (basic media query only) |
| Kimi 评分历史趋势图 | Future |
| 编辑保存 | Read-only per user choice |

---

## Open questions

### Q1: Recent dates 排序
**Decision**: 字典序倒序（最新在前）。无需 stat。

### Q2: `OUTPUT_ROOT` 完全缺失时
**Decision**: `/preview` 渲染空状态页 "还没有任何生成内容"。

### Q3: 单平台卡片宽度
**Decision**: CSS Grid `repeat(5, 1fr)`，< 1200px 降到 `repeat(2, 1fr)`。

### Q4: Kimi 评分 `<details>` 默认状态
**Decision**: 默认折叠（避免首屏噪音）。

### Q5: 图片懒加载
**Decision**: 是，`loading="lazy"`。

---

## Migration checklist (user runs once)

None — code-only change, no new env vars, no API key changes. Just `python run.py` and visit `/preview`.

---

## Success criteria

- 13+ tests passing
- `/preview` shows date picker with recent 14 days
- `/preview/<date>` shows 5 platform grid
- Missing date → friendly page
- Missing platform within date → that card shows `not_generated`
- Missing image → SVG placeholder or "图片未生成" text
- Kimi review scores visible in `<details>` per card
- Audio player shows when MP3 exists
- Date picker in header allows jumping to any date
- Dashboard homepage has "📰 今日预览" button

---

## Risk register

| Risk | Mitigation |
|---|---|
| Templates using `{{ var }}` string replace instead of Jinja2 (security) | Use string replace but HTML-escape user content via JS `escape()` function in templates; Jinja2 autoescape would be better but requires template loader change |
| Static mount exposes entire `output/` (incl. sensitive logs) | `output/` only contains `.md`, `.png`, `.mp3`, `.svg` — no secrets. Acceptable. |
| Date picker allows arbitrary date string (bypass DATE_RE) | Form submit goes through `@app.get("/preview/{date_str}")` which re-validates with DATE_RE. Safe. |
| 13 images per page slow loading | `loading="lazy"` defers off-screen images. |
