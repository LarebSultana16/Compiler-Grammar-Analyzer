"""Presentation-only styling for the Streamlit interface (dark navy theme)."""

THEME_CSS = """
:root {
    --bg: #0a0f1e;
    --panel: #111a35;
    --panel-2: #16214a;
    --border: #2a3a6e;
    --text: #e8edff;
    --muted: #a3b0da;
    --blue: #3b82f6;
    --purple: #8b5cf6;
    --green: #22c55e;
    --red: #f87171;
    --amber: #fbbf24;
}

[data-testid="stHeader"] { background: transparent; }

.block-container,
[data-testid="stMainBlockContainer"] {
    padding-top: 1.6rem;
    padding-bottom: 2.5rem;
    max-width: 1500px;
}

/* ---------- sidebar (narrow navigation) ---------- */

[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0e1530 0%, #0a1026 100%);
    border-right: 1px solid var(--border);
    min-width: 255px;
    max-width: 255px;
}

[data-testid="stSidebar"] .block-container,
[data-testid="stSidebarUserContent"] { padding-top: 1rem; }

.brand { text-align: center; padding: 6px 4px 14px 4px; }
.brand .logo { font-size: 1.7rem; font-weight: 800; color: var(--blue); letter-spacing: -0.04em; }
.brand .name { font-size: 1.15rem; font-weight: 700; color: var(--text); line-height: 1.25; }
.brand .tag  { font-size: 0.78rem; color: var(--muted); margin-top: 2px; }

[data-testid="stSidebar"] .stButton > button {
    justify-content: flex-start;
    text-align: left;
    border: none;
    border-left: 3px solid transparent;
    border-radius: 8px;
    background: transparent;
    color: var(--text);
    font-size: 0.93rem;
    padding: 0.5rem 0.75rem;
    box-shadow: none;
}

[data-testid="stSidebar"] .stButton > button:hover {
    background: rgba(59, 130, 246, 0.12);
    color: #ffffff;
}

[data-testid="stSidebar"] .stButton > button[kind="primary"] {
    background: linear-gradient(90deg, rgba(59,130,246,0.40), rgba(139,92,246,0.22));
    border-left: 3px solid var(--blue);
    color: #ffffff;
    font-weight: 700;
}

.sidebar-foot {
    margin-top: 18px;
    padding: 12px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--panel);
    text-align: center;
    font-size: 0.78rem;
    color: var(--muted);
}

/* ---------- page headers and cards ---------- */

.page-head { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; }
.page-head .badge {
    width: 46px; height: 46px; border-radius: 12px;
    display: flex; align-items: center; justify-content: center;
    font-size: 1.4rem; background: var(--panel-2); border: 1px solid var(--border);
}
.page-head .title { font-size: 1.7rem; font-weight: 700; color: var(--text); line-height: 1.15; }
.page-head .sub { color: var(--muted); font-size: 0.95rem; }

.card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 16px 18px;
    height: 100%;
}
.card .card-title { font-weight: 700; font-size: 1.02rem; color: var(--text); margin-bottom: 4px; }
.card .card-text  { color: var(--muted); font-size: 0.9rem; line-height: 1.45; }

.status-strip {
    display: flex; flex-wrap: wrap;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 14px;
    margin-bottom: 14px;
}
.status-cell { flex: 1 1 180px; padding: 12px 18px; border-right: 1px solid var(--border); }
.status-cell:last-child { border-right: none; }
.status-cell .label { color: var(--muted); font-size: 0.82rem; }
.status-cell .value { font-size: 1.15rem; font-weight: 700; color: var(--text); word-break: break-word; }
.value.ok { color: var(--green); }
.value.bad { color: var(--red); }
.value.warn { color: var(--amber); }

.section-label {
    text-transform: uppercase; letter-spacing: 0.07em;
    font-size: 0.74rem; font-weight: 700; color: var(--muted);
    margin: 18px 0 8px 0;
}

.chip {
    display: inline-block; padding: 4px 12px; margin: 0 6px 6px 0;
    border-radius: 999px; font-size: 0.85rem; font-weight: 600;
    background: rgba(34,197,94,0.14); color: #86efac; border: 1px solid rgba(34,197,94,0.5);
}
.chip.off { background: rgba(248,113,113,0.10); color: #fca5a5; border-color: rgba(248,113,113,0.45); }

.badge { display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: 0.82rem; font-weight: 700; white-space: nowrap; border: 1px solid; }
.badge.ok { background: rgba(34,197,94,0.14); color: #86efac; border-color: rgba(34,197,94,0.5); }
.badge.bad { background: rgba(248,113,113,0.12); color: #fca5a5; border-color: rgba(248,113,113,0.5); }
.badge.err { background: rgba(251,191,36,0.14); color: #fcd34d; border-color: rgba(251,191,36,0.5); }
.badge.na { background: rgba(147,197,253,0.12); color: #93c5fd; border-color: rgba(147,197,253,0.5); }
.status-badges { margin: 6px 0 10px; }
table.dt.multiline td { white-space: pre-line; vertical-align: top; }
table.dt th.grp { text-align: center; border-right: 1px solid var(--border); }
table.dt ul.issues { margin: 0; padding-left: 16px; }
table.dt .note { margin-top: 6px; font-size: 0.85rem; color: var(--muted); }

.empty-state {
    text-align: center; padding: 44px 16px;
    border: 1.5px dashed var(--border); border-radius: 14px; margin-top: 8px;
}
.empty-state .icon { font-size: 2.2rem; }
.empty-state .title { font-weight: 700; margin-top: 6px; color: var(--text); }
.empty-state .text { color: var(--muted); font-size: 0.92rem; margin-top: 4px; }

.coming {
    border: 1px dashed var(--purple); background: rgba(139,92,246,0.08);
    border-radius: 12px; padding: 12px 16px; color: #c4b5fd; font-size: 0.92rem;
}

/* ---------- tables ---------- */

.table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: 12px; margin-bottom: 14px; }
table.dt { border-collapse: collapse; width: 100%; font-size: 0.98rem; }
table.dt th {
    background: var(--panel-2); color: #ffffff; text-align: left;
    padding: 10px 14px; border-bottom: 2px solid var(--blue); border-right: 1px solid var(--border);
}
table.dt td { padding: 9px 14px; border-bottom: 1px solid var(--border); border-right: 1px solid var(--border); color: var(--text); }
table.dt tr:nth-child(even) td { background: rgba(59,130,246,0.06); }
table.dt th:last-child, table.dt td:last-child { border-right: none; }
table.dt td.nt { font-weight: 700; color: #93c5fd; }

.sym { display: inline-block; padding: 1px 9px; margin: 2px 4px 2px 0; border-radius: 8px; font-family: monospace; font-weight: 700; }
.sym.t  { background: rgba(34,197,94,0.15);  color: #86efac; border: 1px solid rgba(34,197,94,0.5); }
.sym.e  { background: rgba(251,191,36,0.14); color: #fde68a; border: 1px solid rgba(251,191,36,0.5); }
.sym.d  { background: rgba(139,92,246,0.16); color: #c4b5fd; border: 1px solid rgba(139,92,246,0.5); }

.guide { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 12px 16px; color: var(--muted); font-size: 0.9rem; }
.guide code { color: #93c5fd; }

.steps { display: flex; flex-wrap: wrap; gap: 10px; }
.step { flex: 1 1 150px; background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px; }
.step .n { color: var(--blue); font-weight: 800; }
.step .t { color: var(--text); font-weight: 600; }
.step .d { color: var(--muted); font-size: 0.85rem; }

[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 14px; }
"""

THEME_CSS += """
.brace { color: var(--muted); font-weight: 700; margin: 0 3px; }
"""
