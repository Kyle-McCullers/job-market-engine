# Job Market Engine — UI Redesign Spec

**Date:** 2026-04-27  
**Scope:** Visual redesign of all Jinja2 templates. No changes to Python backend, models, routes, or JS logic.

---

## Design Decisions

| Decision | Choice |
|----------|--------|
| CSS framework | Tailwind CSS play CDN + Flowbite CDN (no build step) |
| Typography | Inter (Google Fonts) |
| Theme | Dark — Linear/Vercel aesthetic |
| Navigation | Left sidebar (200px) replacing top tab bar |
| Job Board layout | Dense table rows replacing card stack |
| Tracker layout | Table (already was; restyled to match) |

---

## Dependencies

Add to `base.html` `<head>`:

```html
<!-- Inter font -->
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">

<!-- Flowbite CSS -->
<link href="https://cdnjs.cloudflare.com/ajax/libs/flowbite/2.3.0/flowbite.min.css" rel="stylesheet">

<!-- Tailwind play CDN with custom config -->
<script src="https://cdn.tailwindcss.com"></script>
<script>
  tailwind.config = {
    theme: {
      extend: {
        fontFamily: { sans: ['Inter', 'system-ui', 'sans-serif'] },
      }
    }
  }
</script>
```

Add before `</body>`:
```html
<script src="https://cdnjs.cloudflare.com/ajax/libs/flowbite/2.3.0/flowbite.min.js"></script>
```

Remove all handwritten CSS from `base.html`.

---

## Color Palette (Tailwind classes)

| Role | Class | Hex |
|------|-------|-----|
| App background | `bg-slate-950` | `#020617` |
| Surface (sidebar) | `bg-slate-950` | `#020617` |
| Card / row bg | `bg-slate-900` | `#0f172a` |
| Row hover | `hover:bg-slate-800/50` | — |
| Border | `border-slate-800` | `#1e293b` |
| Primary text | `text-slate-100` | `#f1f5f9` |
| Secondary text | `text-slate-400` | `#94a3b8` |
| Muted text | `text-slate-600` | `#475569` |
| Accent | `text-indigo-400` / `bg-indigo-600` | `#818cf8` / `#4f46e5` |
| Urgent (deadline) | `text-orange-400` | `#fb923c` |

---

## Layout Shell (`base.html`)

Full-page flex layout: sidebar fixed-width left, main content fills remainder.

```
┌─────────────────────────────────────────────┐
│  sidebar (200px)  │  main content           │
│                   │  ┌─ page header ───────┐│
│  App title        │  │ title  +  actions   ││
│  "Fall 2026"      │  └─────────────────────┘│
│                   │  ┌─ page content ──────┐│
│  🎯 Job Board     │  │                     ││
│  🏆 Ranking       │  │  {% block content %}││
│  🗺️  Cities        │  │                     ││
│  📝 Tracker       │  └─────────────────────┘│
│                   │                         │
│  ─────────────── │                         │
│  Last sync: ...   │                         │
└─────────────────────────────────────────────┘
```

**Sidebar details:**
- `bg-slate-950 border-r border-slate-800 w-[200px]`
- "Job Market" title (`text-slate-100 font-bold text-sm`) + "Fall 2026" label (`text-slate-600 text-xs uppercase tracking-widest`)
- Nav items: `flex items-center gap-2 px-3 py-2 rounded-md text-sm text-slate-500`. Active: `bg-slate-800 text-slate-100 font-medium`
- Active state driven by `active_tab` Jinja2 variable (same pattern as current code)
- Badge on Job Board: indigo pill showing total posting count from `posting_count` context var
- Bottom section: last sync time from `last_sync` context var

Both `posting_count` and `last_sync` are injected via a Flask `@app.context_processor` in `app.py` so they're available on every page without modifying each route.

**Main area:**
- `flex-1 flex flex-col overflow-hidden bg-slate-900`
- Page header: `px-6 py-4 border-b border-slate-800 flex items-center justify-between flex-shrink-0`
- Page content: `flex-1 overflow-y-auto`

**Template block structure (unchanged):**
```html
{% block page_title %}Page{% endblock %}
{% block header_actions %}{% endblock %}
{% block content %}{% endblock %}
{% block scripts %}{% endblock %}
```

---

## Job Board (`jobs.html`)

**Header actions block:** Soft Launch / Full Search toggle group + Sync Now button + posting count + last sync.

Toggle group: two buttons in a `bg-slate-800 p-1 rounded-lg` wrapper. Active = `bg-indigo-600 text-white`. Inactive = `text-slate-400`.

**Table structure:**

| Col | Width | Content |
|-----|-------|---------|
| Rank | 48px | `#N` — indigo for top 10, slate-600 beyond |
| School | auto | School name — `text-slate-100` for top 10, `text-slate-400` beyond |
| Source | 72px | `AOM` / `Sheet` / `Web` — small uppercase tag, `bg-slate-800 text-slate-500` |
| Deadline | 100px | Formatted date — `text-orange-400` if within 60 days, else `text-slate-500`. `—` if null. |
| Status | 120px | Inline `<select>` styled to match pill look; triggers existing `updateStatus()` JS |
| Link | 48px | `↗` link in `text-indigo-400` if URL exists, blank otherwise |

Table chrome: `border-collapse` table. `thead th`: `text-slate-600 text-xs uppercase tracking-wider px-4 py-3 border-b border-slate-800 bg-slate-900 sticky top-0`. `tbody tr`: `border-b border-slate-800/50 hover:bg-slate-800/30 transition-colors`.

Empty state: centered message in `text-slate-600` when no postings.

---

## Ranking (`ranking.html`)

Two-column layout (unchanged structure, restyled):

- **Left panel** (`w-72 flex-shrink-0`): "Criteria Weights" card in `bg-slate-800 rounded-xl p-5`. Sliders use `accent-indigo-500`. Weight percentage in `text-indigo-400`. Save button: `bg-indigo-600 hover:bg-indigo-500`.

- **Right panel** (`flex-1`): Ranked school list. Each row: `flex items-center gap-3 px-4 py-3 bg-slate-800 rounded-lg`. Rank in indigo for #1, `text-slate-400` for #2–10, `text-slate-600` beyond. Top-10 rows get `cursor-pointer border-l-2 border-indigo-500`; clicking opens pairwise modal.

- **Pairwise modal**: The existing custom modal div is restyled with Tailwind classes (not replaced with a Flowbite modal). The JS in `ranking.html` references specific IDs (`pairwise-modal`, `btn-a`, `btn-b`) — those IDs are preserved, only the CSS changes. Fixed overlay: `fixed inset-0 bg-black/70 z-50 flex items-center justify-content`. Inner panel: `bg-slate-800 rounded-2xl p-8 max-w-lg w-full text-center`.

---

## Cities (`cities.html`)

Header: "City Filter" title + subtitle in `text-slate-500`.

Grid: `grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3`. Each city: `bg-slate-800 rounded-lg p-3 flex items-center gap-3 cursor-pointer`. Excluded cities: `opacity-40`. Checkbox: `accent-indigo-500`. City name + state in `text-slate-200 font-medium text-sm`. School count in `text-slate-500 text-xs`.

Footer: excluded count summary in `text-slate-600 text-xs`.

---

## Tracker (`tracker.html`)

**Stat row** (top): Four cards in a flex row — Watching, Applying, Submitted, Interviewing. Each: `bg-slate-800 rounded-xl px-5 py-4 text-center`. Count in large bold colored number; label in `text-slate-500 text-xs`.

**Table**: Same chrome as job board table. Columns: Rank | School | Deadline | Salary | Status | Notes | Link. Notes cell: `cursor-pointer italic text-slate-500`; click triggers existing `editNotes()` JS (contentEditable). Status: same inline `<select>` pattern.

---

## `static/app.js`

No changes. All existing JS functions (`apiFetch`, `setCellEditable`, `updateStatus`, pairwise modal logic, etc.) remain as-is. The restyled templates call the same function names.

---

## What Does Not Change

- `app.py` — no route or logic changes, except adding `posting_count` and `last_sync` to all route render calls (minor)
- `models.py`, `ranking.py`, `database.py`, `sync.py`, `ingest/` — untouched
- All tests — untouched (they test routes/models, not HTML)

---

## Files Changed

| File | Change |
|------|--------|
| `templates/base.html` | Full rewrite — sidebar layout, Tailwind/Flowbite/Inter deps |
| `templates/jobs.html` | Full rewrite — table layout |
| `templates/ranking.html` | Full rewrite — restyled, Flowbite modal |
| `templates/cities.html` | Full rewrite — restyled grid |
| `templates/tracker.html` | Full rewrite — stat row + restyled table |
| `app.py` | Minor — add `@app.context_processor` for `posting_count` + `last_sync` |

---

## Known Limitations

- Native `<select>` elements for status updates have limited CSS styling across browsers. They will be visibly consistent but won't perfectly match the pill aesthetic. A future enhancement could replace these with JS-driven dropdowns, but that's out of scope here.

---

## Out of Scope

- No pagination (list is bounded: 60 schools max)
- No search/filter UI (not in original spec)
- No mobile responsive layout (desktop-only tool)
- No dark/light toggle
