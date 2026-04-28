# UI Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restyle all five Jinja2 templates to a Linear/Vercel dark aesthetic using Tailwind CSS CDN + Flowbite CDN, add a left sidebar, and switch the job board to a dense table layout.

**Architecture:** Pure frontend change — only `app.py` (one context processor) and five templates change. All Python backend, models, routes, and JS logic is preserved as-is.

**Tech Stack:** Tailwind CSS play CDN, Flowbite 2.3.0 CDN, Inter (Google Fonts), Jinja2, Flask

---

## File Map

| File | Change |
|------|--------|
| `job-market-engine/app.py` | Add `@app.context_processor` inside `create_app`; remove redundant `last_sync=` from jobs route |
| `job-market-engine/templates/base.html` | Full rewrite — Tailwind/Flowbite/Inter deps, sidebar layout |
| `job-market-engine/templates/jobs.html` | Full rewrite — table layout |
| `job-market-engine/templates/ranking.html` | Full rewrite — restyled two-column layout, Tailwind pairwise modal |
| `job-market-engine/templates/cities.html` | Full rewrite — restyled grid |
| `job-market-engine/templates/tracker.html` | Full rewrite — stat cards + restyled table |

---

## Task 1: Add context processor to app.py

Injects `posting_count`, `last_sync`, and `deadline_soon` into every template automatically.

**Files:**
- Modify: `job-market-engine/app.py`

- [ ] **Step 1: Add the context processor inside `create_app`, just after `app.config['DB_PATH'] = db_path`**

Replace this block in `app.py`:
```python
    app = Flask(__name__)
    app.config['DB_PATH'] = db_path

    @app.route('/')
```

With:
```python
    app = Flask(__name__)
    app.config['DB_PATH'] = db_path

    @app.context_processor
    def inject_globals():
        from datetime import date, timedelta
        count = len(models.get_job_postings(db_path, mode='full'))
        soon = (date.today() + timedelta(days=60)).isoformat()
        return dict(
            posting_count=count if count else None,
            last_sync=models.get_last_sync_time(db_path),
            deadline_soon=soon,
        )

    @app.route('/')
```

- [ ] **Step 2: Remove the redundant `last_sync` kwarg from the `jobs` route** (it now comes from the context processor)

Replace:
```python
    @app.route('/jobs')
    def jobs():
        mode = request.args.get('mode', 'soft')
        postings = models.get_job_postings(db_path, mode=mode)
        last_sync = models.get_last_sync_time(db_path)
        return render_template('jobs.html', postings=postings,
                               mode=mode, last_sync=last_sync)
```

With:
```python
    @app.route('/jobs')
    def jobs():
        mode = request.args.get('mode', 'soft')
        postings = models.get_job_postings(db_path, mode=mode)
        return render_template('jobs.html', postings=postings, mode=mode)
```

- [ ] **Step 3: Run all tests to verify they still pass**

```bash
cd "/Users/km-home/University of Michigan Dropbox/Kyle McCullers/Job Market Preparation/Ranking Tool/job-market-engine"
source venv/bin/activate
pytest tests/ -v
```

Expected: 47 passed

- [ ] **Step 4: Commit**

```bash
cd "/Users/km-home/University of Michigan Dropbox/Kyle McCullers/Job Market Preparation/Ranking Tool"
git add job-market-engine/app.py
git commit -m "feat: context processor for posting_count, last_sync, deadline_soon"
```

---

## Task 2: Rewrite base.html

Replaces all handwritten CSS with Tailwind. Sidebar nav replaces top tab bar. All block names preserved.

**Files:**
- Modify: `job-market-engine/templates/base.html`

- [ ] **Step 1: Replace the entire contents of `base.html`**

```html
<!DOCTYPE html>
<html lang="en" class="h-full">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Job Market Engine</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
  <link href="https://cdnjs.cloudflare.com/ajax/libs/flowbite/2.3.0/flowbite.min.css" rel="stylesheet">
  <script src="https://cdn.tailwindcss.com"></script>
  <script>
    tailwind.config = {
      theme: {
        extend: {
          fontFamily: { sans: ['Inter', 'system-ui', 'sans-serif'] }
        }
      }
    }
  </script>
</head>
<body class="h-full font-sans antialiased bg-slate-950 text-slate-100 flex overflow-hidden">

  <!-- Sidebar -->
  <aside class="w-[200px] flex-shrink-0 bg-slate-950 border-r border-slate-800 flex flex-col">
    <div class="px-4 pt-5 pb-4">
      <div class="text-sm font-bold text-slate-100 tracking-tight">Job Market</div>
      <div class="text-[10px] text-slate-600 uppercase tracking-widest mt-0.5 font-medium">Fall 2026</div>
    </div>

    <nav class="flex-1 px-2 space-y-0.5">
      <a href="/jobs" class="flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors
        {{ 'bg-slate-800 text-slate-100 font-medium' if active_tab == 'jobs' else 'text-slate-500 hover:text-slate-300 hover:bg-slate-800/50' }}">
        <span>🎯</span>
        <span>Job Board</span>
        {% if posting_count %}
        <span class="ml-auto text-[10px] bg-indigo-600 text-white px-1.5 py-0.5 rounded-full font-bold leading-none">{{ posting_count }}</span>
        {% endif %}
      </a>
      <a href="/ranking" class="flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors
        {{ 'bg-slate-800 text-slate-100 font-medium' if active_tab == 'ranking' else 'text-slate-500 hover:text-slate-300 hover:bg-slate-800/50' }}">
        <span>🏆</span>
        <span>Ranking</span>
      </a>
      <a href="/cities" class="flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors
        {{ 'bg-slate-800 text-slate-100 font-medium' if active_tab == 'cities' else 'text-slate-500 hover:text-slate-300 hover:bg-slate-800/50' }}">
        <span>🗺️</span>
        <span>Cities</span>
      </a>
      <a href="/tracker" class="flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors
        {{ 'bg-slate-800 text-slate-100 font-medium' if active_tab == 'tracker' else 'text-slate-500 hover:text-slate-300 hover:bg-slate-800/50' }}">
        <span>📝</span>
        <span>Tracker</span>
      </a>
    </nav>

    <div class="px-4 py-4 border-t border-slate-800">
      {% if last_sync %}
      <div class="text-[11px] text-slate-600 leading-relaxed">
        Last sync<br>
        <span class="text-slate-500">{{ last_sync }}</span>
      </div>
      {% else %}
      <div class="text-[11px] text-slate-700">No sync yet</div>
      {% endif %}
    </div>
  </aside>

  <!-- Main -->
  <div class="flex-1 flex flex-col overflow-hidden bg-slate-900">
    <header class="px-6 py-4 border-b border-slate-800 flex items-center justify-between flex-shrink-0">
      <h1 class="text-[15px] font-semibold text-slate-100">{% block page_title %}{% endblock %}</h1>
      <div class="flex items-center gap-2">{% block header_actions %}{% endblock %}</div>
    </header>
    <main class="flex-1 overflow-y-auto">
      {% block content %}{% endblock %}
    </main>
  </div>

  <script src="/static/app.js"></script>
  <script src="https://cdnjs.cloudflare.com/ajax/libs/flowbite/2.3.0/flowbite.min.js"></script>
  {% block scripts %}{% endblock %}
</body>
</html>
```

- [ ] **Step 2: Run route tests**

```bash
pytest tests/test_routes.py -v
```

Expected: all 14 route tests pass

- [ ] **Step 3: Commit**

```bash
git add job-market-engine/templates/base.html
git commit -m "feat: base.html — Tailwind/Flowbite/Inter, sidebar layout"
```

---

## Task 3: Rewrite jobs.html

Replaces card stack with a dense table. All JS functions preserved by name.

**Files:**
- Modify: `job-market-engine/templates/jobs.html`

- [ ] **Step 1: Replace the entire contents of `jobs.html`**

```html
{% extends 'base.html' %}
{% set active_tab = 'jobs' %}

{% block page_title %}Job Board{% endblock %}

{% block header_actions %}
<div class="flex items-center gap-1 bg-slate-800 p-1 rounded-lg">
  <a href="/jobs?mode=soft"
     class="px-3 py-1.5 rounded-md text-xs font-semibold transition-colors {{ 'bg-indigo-600 text-white' if mode=='soft' else 'text-slate-400 hover:text-slate-200' }}">
    Soft Launch
  </a>
  <a href="/jobs?mode=full"
     class="px-3 py-1.5 rounded-md text-xs font-semibold transition-colors {{ 'bg-indigo-600 text-white' if mode=='full' else 'text-slate-400 hover:text-slate-200' }}">
    Full Search
  </a>
</div>
<button onclick="syncNow(event)"
        class="px-3 py-1.5 bg-slate-800 border border-slate-700 text-slate-400 hover:text-slate-200 text-xs font-semibold rounded-md transition-colors">
  ↻ Sync
</button>
<span class="text-slate-600 text-xs">{{ postings|length }} posting{{ 's' if postings|length != 1 }}</span>
{% endblock %}

{% block content %}
{% if not postings %}
<div class="flex items-center justify-center h-64 text-slate-600 text-sm">
  No postings yet — run a sync or wait for the 8am daily sync.
</div>
{% else %}
<table class="w-full border-collapse">
  <thead>
    <tr>
      <th class="px-4 py-3 text-left text-[10px] font-semibold text-slate-600 uppercase tracking-wider border-b border-slate-800 bg-slate-900 sticky top-0 z-10 w-12">Rk</th>
      <th class="px-4 py-3 text-left text-[10px] font-semibold text-slate-600 uppercase tracking-wider border-b border-slate-800 bg-slate-900 sticky top-0 z-10">School</th>
      <th class="px-4 py-3 text-left text-[10px] font-semibold text-slate-600 uppercase tracking-wider border-b border-slate-800 bg-slate-900 sticky top-0 z-10 w-20">Source</th>
      <th class="px-4 py-3 text-left text-[10px] font-semibold text-slate-600 uppercase tracking-wider border-b border-slate-800 bg-slate-900 sticky top-0 z-10 w-28">Deadline</th>
      <th class="px-4 py-3 text-left text-[10px] font-semibold text-slate-600 uppercase tracking-wider border-b border-slate-800 bg-slate-900 sticky top-0 z-10 w-32">Status</th>
      <th class="px-4 py-3 border-b border-slate-800 bg-slate-900 sticky top-0 z-10 w-12"></th>
    </tr>
  </thead>
  <tbody>
    {% for p in postings %}
    <tr class="border-b border-slate-800/50 hover:bg-slate-800/30 transition-colors">
      <td class="px-4 py-3 text-xs font-bold {{ 'text-indigo-400' if p.school_rank and p.school_rank <= 10 else 'text-slate-600' }}">
        {% if p.school_rank %}#{{ p.school_rank }}{% else %}—{% endif %}
      </td>
      <td class="px-4 py-3 text-sm {{ 'text-slate-100 font-medium' if p.school_rank and p.school_rank <= 10 else 'text-slate-400' }}">
        {{ p.school_name }}
      </td>
      <td class="px-4 py-3">
        <span class="inline-block bg-slate-800 text-slate-500 text-[10px] font-semibold uppercase tracking-wide px-2 py-0.5 rounded">{{ p.source }}</span>
      </td>
      <td class="px-4 py-3 text-xs {{ 'text-orange-400' if p.deadline and p.deadline <= deadline_soon else ('text-slate-400' if p.deadline else 'text-slate-700') }}">
        {{ p.deadline or '—' }}
      </td>
      <td class="px-4 py-3">
        <select onchange="updateStatus({{ p.id }}, this.value)"
                class="bg-slate-800 border border-slate-700 text-slate-300 text-xs rounded px-2 py-1 focus:outline-none focus:border-indigo-500 w-full cursor-pointer">
          {% for s in ['watching','applying','submitted','interviewing','offer','rejected'] %}
          <option value="{{ s }}" {{ 'selected' if p.status==s }}>{{ s }}</option>
          {% endfor %}
        </select>
      </td>
      <td class="px-4 py-3 text-center">
        {% if p.url %}<a href="{{ p.url }}" target="_blank" class="text-indigo-400 hover:text-indigo-300 text-sm">↗</a>{% endif %}
      </td>
    </tr>
    {% endfor %}
  </tbody>
</table>
{% endif %}
{% endblock %}

{% block scripts %}
<script>
async function updateStatus(id, status) {
  await apiFetch(`/api/jobs/${id}/status`, 'POST', { status });
}
async function syncNow(event) {
  const btn = event.target;
  btn.textContent = 'Syncing...';
  btn.disabled = true;
  const result = await apiFetch('/api/sync', 'POST');
  alert(`Sync complete: ${JSON.stringify(result)}`);
  location.reload();
}
</script>
{% endblock %}
```

- [ ] **Step 2: Run route tests**

```bash
pytest tests/test_routes.py -v
```

Expected: all 14 route tests pass

- [ ] **Step 3: Commit**

```bash
git add job-market-engine/templates/jobs.html
git commit -m "feat: jobs.html — table layout with Tailwind"
```

---

## Task 4: Rewrite ranking.html

Restyled two-column layout. Pairwise modal restyled with Tailwind — all existing IDs and JS preserved.

**Files:**
- Modify: `job-market-engine/templates/ranking.html`

- [ ] **Step 1: Replace the entire contents of `ranking.html`**

```html
{% extends 'base.html' %}
{% set active_tab = 'ranking' %}

{% block page_title %}Ranking{% endblock %}

{% block header_actions %}
<button onclick="recalculate()"
        class="px-3 py-1.5 bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold rounded-md transition-colors">
  ↻ Recalculate
</button>
{% endblock %}

{% block content %}
<div class="flex gap-6 p-6 h-full">

  <!-- Weight sliders panel -->
  <div class="w-72 flex-shrink-0">
    <div class="bg-slate-800 border border-slate-700/50 rounded-xl p-5">
      <div class="text-[10px] text-slate-500 uppercase tracking-wider font-semibold mb-4">Criteria Weights</div>
      {% set dims = [
        ('research_prestige', 'Research prestige'),
        ('geo_desirability', 'Geographic desirability'),
        ('salary_col', 'Salary / cost of living'),
        ('teaching_load', 'Teaching load'),
        ('phd_quality', 'PhD program quality')
      ] %}
      {% for key, label in dims %}
      <div class="mb-4">
        <div class="flex justify-between items-center mb-1.5">
          <label class="text-xs text-slate-400">{{ label }}</label>
          <span id="w-{{ key }}" class="text-xs text-indigo-400 font-semibold">{{ (weights[key]*100)|int }}%</span>
        </div>
        <input type="range" min="0" max="100" value="{{ (weights[key]*100)|int }}"
               id="slider-{{ key }}" oninput="updateSlider('{{ key }}')"
               class="w-full h-1.5 bg-slate-700 rounded-full appearance-none cursor-pointer accent-indigo-500">
      </div>
      {% endfor %}
      <p id="weight-warning" class="text-orange-400 text-xs mb-2 hidden">Weights must sum to 100%</p>
      <button onclick="saveWeights()"
              class="w-full py-2 bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold rounded-lg transition-colors mt-1">
        Save Weights
      </button>
    </div>
  </div>

  <!-- Ranked school list -->
  <div class="flex-1 overflow-y-auto">
    <div class="text-[10px] text-slate-600 uppercase tracking-wider font-semibold mb-3">
      School Rankings — click a top-20 school to start pairwise tune-up
    </div>
    <div class="space-y-1.5">
      {% for s in schools %}
      <div class="flex items-center gap-3 px-4 py-3 bg-slate-800 rounded-lg border border-slate-700/50
                  {{ 'cursor-pointer hover:border-indigo-500/50 border-l-2 border-l-indigo-500' if s.rank and s.rank <= 20 else 'border-l-2 border-l-slate-700' }}"
           {% if s.rank and s.rank <= 20 %}onclick="startPairwise()"{% endif %}>
        <span class="text-xs font-bold w-7 flex-shrink-0
                     {{ 'text-amber-400' if s.rank == 1 else ('text-indigo-400' if s.rank and s.rank <= 10 else 'text-slate-600') }}">
          {% if s.rank %}#{{ s.rank }}{% else %}—{% endif %}
        </span>
        <span class="flex-1 text-sm {{ 'text-slate-100 font-medium' if s.rank and s.rank <= 10 else 'text-slate-400' }}">{{ s.name }}</span>
        {% if s.carnegie_class and s.carnegie_class != 'N/A' %}
        <span class="text-[10px] bg-slate-700 text-slate-400 px-2 py-0.5 rounded font-semibold">{{ s.carnegie_class }}</span>
        {% endif %}
        <span class="text-xs text-slate-600 font-mono tabular-nums">{{ '%.1f'|format(s.composite_score or 0) }}</span>
        <span class="text-xs text-slate-700 w-32 text-right truncate">{{ s.city }}, {{ s.state }}</span>
      </div>
      {% endfor %}
    </div>
  </div>
</div>

<!-- Pairwise modal (IDs preserved for existing JS) -->
<div id="pairwise-modal" style="display:none"
     class="fixed inset-0 bg-black/70 z-50 flex items-center justify-center">
  <div class="bg-slate-800 border border-slate-700 rounded-2xl p-8 max-w-lg w-full mx-4 text-center shadow-2xl">
    <div class="text-slate-400 text-sm mb-1">Which school do you prefer?</div>
    <div id="pair-progress" class="text-slate-600 text-xs mb-6"></div>
    <div class="flex gap-4">
      <button id="btn-a" onclick="choosePairwise('a')"
              class="flex-1 p-5 bg-slate-900 border-2 border-indigo-500 rounded-xl text-slate-100 text-base font-bold hover:bg-indigo-500/10 transition-colors cursor-pointer">
      </button>
      <button id="btn-b" onclick="choosePairwise('b')"
              class="flex-1 p-5 bg-slate-900 border-2 border-violet-500 rounded-xl text-slate-100 text-base font-bold hover:bg-violet-500/10 transition-colors cursor-pointer">
      </button>
    </div>
    <button onclick="closePairwise()"
            class="mt-4 bg-transparent border-none text-slate-600 hover:text-slate-400 text-xs cursor-pointer transition-colors">
      Save &amp; exit (resume later)
    </button>
  </div>
</div>
{% endblock %}

{% block scripts %}
<script>
let currentSession = null;

function updateSlider(key) {
  document.getElementById('w-' + key).textContent =
    document.getElementById('slider-' + key).value + '%';
}

async function saveWeights() {
  const keys = ['research_prestige','geo_desirability','salary_col','teaching_load','phd_quality'];
  const vals = keys.map(k => parseInt(document.getElementById('slider-' + k).value));
  const total = vals.reduce((a,b) => a+b, 0);
  const warning = document.getElementById('weight-warning');
  if (total !== 100) { warning.classList.remove('hidden'); return; }
  warning.classList.add('hidden');
  const body = {};
  keys.forEach((k, i) => body[k] = vals[i] / 100);
  await apiFetch('/api/criteria-weights', 'POST', body);
  location.reload();
}

async function recalculate() {
  await apiFetch('/api/ranking/recalculate', 'POST');
  location.reload();
}

async function startPairwise() {
  const data = await apiFetch('/api/pairwise/start', 'POST');
  showPairwise(data);
}

function showPairwise(data) {
  if (data.type === 'complete') {
    alert('Pairwise ranking complete! Rankings updated.');
    location.reload();
    return;
  }
  currentSession = data;
  document.getElementById('btn-a').textContent = data.school_a.name;
  document.getElementById('btn-b').textContent = data.school_b.name;
  document.getElementById('pair-progress').textContent =
    `${data.comparisons_done} comparisons done`;
  document.getElementById('pairwise-modal').style.display = 'flex';
}

async function choosePairwise(choice) {
  const winner_id = choice === 'a' ? currentSession.school_a.id : currentSession.school_b.id;
  const data = await apiFetch('/api/pairwise/record', 'POST', {
    session_id: currentSession.session_id,
    a_id: currentSession.school_a.id,
    b_id: currentSession.school_b.id,
    winner_id
  });
  showPairwise(data);
}

function closePairwise() {
  document.getElementById('pairwise-modal').style.display = 'none';
}

apiFetch('/api/pairwise/resume').then(data => {
  if (data.type === 'comparison') showPairwise(data);
});
</script>
{% endblock %}
```

- [ ] **Step 2: Run route tests**

```bash
pytest tests/test_routes.py -v
```

Expected: all 14 route tests pass

- [ ] **Step 3: Commit**

```bash
git add job-market-engine/templates/ranking.html
git commit -m "feat: ranking.html — Tailwind restyled, sidebar layout"
```

---

## Task 5: Rewrite cities.html

**Files:**
- Modify: `job-market-engine/templates/cities.html`

- [ ] **Step 1: Replace the entire contents of `cities.html`**

```html
{% extends 'base.html' %}
{% set active_tab = 'cities' %}

{% block page_title %}Cities{% endblock %}

{% block header_actions %}
<span class="text-slate-600 text-xs">
  {{ cities|selectattr('excluded')|list|length }} excluded ·
  {{ cities|selectattr('excluded')|sum(attribute='school_count') }} schools hidden from Full Search
</span>
{% endblock %}

{% block content %}
<div class="p-6">
  <p class="text-slate-500 text-sm mb-5">Toggle cities off to exclude them from Full Search. Soft Launch (top 10) is unaffected.</p>
  <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-3">
    {% for c in cities %}
    <label class="flex items-center gap-3 p-3 bg-slate-800 border border-slate-700/50 rounded-lg cursor-pointer hover:border-slate-600 transition-colors {{ 'opacity-40' if c.excluded }}">
      <input type="checkbox" {{ 'checked' if not c.excluded }}
             onchange="toggleCity('{{ c.city }}', this.checked)"
             class="w-4 h-4 rounded border-slate-600 bg-slate-700 accent-indigo-500 cursor-pointer flex-shrink-0">
      <div class="min-w-0">
        <div class="text-sm font-medium truncate {{ 'text-slate-400 line-through' if c.excluded else 'text-slate-200' }}">
          {{ c.city }}, {{ c.state }}
        </div>
        <div class="text-xs text-slate-500">{{ c.school_count }} school{{ 's' if c.school_count != 1 }}</div>
      </div>
    </label>
    {% endfor %}
  </div>
</div>
{% endblock %}

{% block scripts %}
<script>
async function toggleCity(city, included) {
  await apiFetch(`/api/cities/${encodeURIComponent(city)}/toggle`, 'POST', { excluded: !included });
}
</script>
{% endblock %}
```

- [ ] **Step 2: Run route tests**

```bash
pytest tests/test_routes.py -v
```

Expected: all 14 route tests pass

- [ ] **Step 3: Commit**

```bash
git add job-market-engine/templates/cities.html
git commit -m "feat: cities.html — Tailwind restyled grid"
```

---

## Task 6: Rewrite tracker.html

Adds stat cards row at top. Table matches jobs.html style.

**Files:**
- Modify: `job-market-engine/templates/tracker.html`

- [ ] **Step 1: Replace the entire contents of `tracker.html`**

```html
{% extends 'base.html' %}
{% set active_tab = 'tracker' %}

{% block page_title %}Tracker{% endblock %}

{% block content %}
<div class="p-6">

  <!-- Stat cards -->
  <div class="flex gap-3 mb-6">
    {% for s, label, color in [
      ('watching',     'Watching',     'text-amber-400'),
      ('applying',     'Applying',     'text-indigo-400'),
      ('submitted',    'Submitted',    'text-violet-400'),
      ('interviewing', 'Interviewing', 'text-orange-400')
    ] %}
    <div class="bg-slate-800 border border-slate-700/50 rounded-xl px-5 py-4 text-center min-w-[90px]">
      <div class="text-2xl font-bold {{ color }}">{{ status_counts.get(s, 0) }}</div>
      <div class="text-xs text-slate-500 mt-1">{{ label }}</div>
    </div>
    {% endfor %}
  </div>

  {% if not postings %}
  <div class="flex items-center justify-center h-48 text-slate-600 text-sm">No postings tracked yet.</div>
  {% else %}
  <table class="w-full border-collapse">
    <thead>
      <tr>
        <th class="px-4 py-3 text-left text-[10px] font-semibold text-slate-600 uppercase tracking-wider border-b border-slate-800 bg-slate-900 sticky top-0 z-10 w-12">Rk</th>
        <th class="px-4 py-3 text-left text-[10px] font-semibold text-slate-600 uppercase tracking-wider border-b border-slate-800 bg-slate-900 sticky top-0 z-10">School</th>
        <th class="px-4 py-3 text-left text-[10px] font-semibold text-slate-600 uppercase tracking-wider border-b border-slate-800 bg-slate-900 sticky top-0 z-10 w-28">Deadline</th>
        <th class="px-4 py-3 text-left text-[10px] font-semibold text-slate-600 uppercase tracking-wider border-b border-slate-800 bg-slate-900 sticky top-0 z-10 w-36">Salary</th>
        <th class="px-4 py-3 text-left text-[10px] font-semibold text-slate-600 uppercase tracking-wider border-b border-slate-800 bg-slate-900 sticky top-0 z-10 w-32">Status</th>
        <th class="px-4 py-3 text-left text-[10px] font-semibold text-slate-600 uppercase tracking-wider border-b border-slate-800 bg-slate-900 sticky top-0 z-10">Notes</th>
        <th class="px-4 py-3 border-b border-slate-800 bg-slate-900 sticky top-0 z-10 w-12"></th>
      </tr>
    </thead>
    <tbody>
      {% for p in postings %}
      <tr class="border-b border-slate-800/50 hover:bg-slate-800/30 transition-colors">
        <td class="px-4 py-3 text-xs font-bold {{ 'text-indigo-400' if p.school_rank and p.school_rank <= 10 else 'text-slate-600' }}">
          {% if p.school_rank %}#{{ p.school_rank }}{% else %}—{% endif %}
        </td>
        <td class="px-4 py-3 text-sm {{ 'text-slate-100 font-medium' if p.school_rank and p.school_rank <= 10 else 'text-slate-400' }}">
          {{ p.school_name }}
        </td>
        <td class="px-4 py-3 text-xs {{ 'text-orange-400' if p.deadline and p.deadline <= deadline_soon else ('text-slate-400' if p.deadline else 'text-slate-700') }}">
          {{ p.deadline or '—' }}
        </td>
        <td class="px-4 py-3 text-xs text-slate-500">{{ p.salary_range or '—' }}</td>
        <td class="px-4 py-3">
          <select onchange="updateStatus({{ p.id }}, this.value)"
                  class="bg-slate-800 border border-slate-700 text-slate-300 text-xs rounded px-2 py-1 focus:outline-none focus:border-indigo-500 w-full cursor-pointer">
            {% for s in ['watching','applying','submitted','interviewing','offer','rejected'] %}
            <option value="{{ s }}" {{ 'selected' if p.status==s }}>{{ s }}</option>
            {% endfor %}
          </select>
        </td>
        <td class="px-4 py-3 text-xs text-slate-500 italic cursor-pointer hover:text-slate-300 transition-colors max-w-[180px] truncate"
            id="notes-{{ p.id }}"
            onclick="editNotes({{ p.id }})"
            title="{{ p.notes or 'Click to add notes' }}">
          {{ p.notes or '—' }}
        </td>
        <td class="px-4 py-3 text-center">
          {% if p.url %}<a href="{{ p.url }}" target="_blank" class="text-indigo-400 hover:text-indigo-300 text-sm">↗</a>{% endif %}
        </td>
      </tr>
      {% endfor %}
    </tbody>
  </table>
  {% endif %}
</div>
{% endblock %}

{% block scripts %}
<script>
async function updateStatus(id, status) {
  await apiFetch(`/api/jobs/${id}/status`, 'POST', { status });
}
function editNotes(id) {
  const cell = document.getElementById('notes-' + id);
  setCellEditable(cell, async (val) => {
    await apiFetch(`/api/jobs/${id}/notes`, 'POST', { notes: val });
    cell.style.fontStyle = val ? 'italic' : 'normal';
  });
}
</script>
{% endblock %}
```

- [ ] **Step 2: Run all tests**

```bash
pytest tests/ -v
```

Expected: 47 passed

- [ ] **Step 3: Commit**

```bash
git add job-market-engine/templates/tracker.html
git commit -m "feat: tracker.html — stat cards + Tailwind table"
```

---

## Task 7: Final verification

- [ ] **Step 1: Run full test suite one last time**

```bash
pytest tests/ -v
```

Expected: 47 passed

- [ ] **Step 2: Reload the live Flask server and check all four views in the browser**

```bash
launchctl stop com.kylemccullers.jobmarket
launchctl start com.kylemccullers.jobmarket
```

Open http://localhost:5050 and verify:
- Sidebar visible, active tab highlighted
- Job Board shows table (or empty state if no postings)
- Ranking page shows two-column layout with sliders
- Cities page shows toggle grid
- Tracker shows stat cards + table

- [ ] **Step 3: Commit CLAUDE.md with updated implementation status**

Edit `CLAUDE.md` to reflect redesign complete, then:

```bash
git add CLAUDE.md
git commit -m "docs: update CLAUDE.md — UI redesign complete"
```
