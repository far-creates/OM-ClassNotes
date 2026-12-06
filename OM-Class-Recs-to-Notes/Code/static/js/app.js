(() => {
'use strict';
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const ACTIVE = ['splitting', 'transcribing', 'detecting_language', 'segmenting', 'making_notes', 'stopping'];
const STAGE_OF = { splitting: 1, transcribing: 2, detecting_language: 3, segmenting: 3, making_notes: 4 };
const S = { current: null, meta: null, st: null, stage: 0, models: [], defaults: {}, languages: [], projects: [], folders: [], importFolder: '', activeFolder: '',
  poll: null, seenLog: 0, exportFmt: 'docx', range: null, progSeek: false, keys: {}, lastActiveStage: 1, saveTimer: null, collapsed: {}, lastStatus: '' };
try { S.collapsed = JSON.parse(localStorage.getItem('om-collapsed') || '{}'); } catch { }

/* ───────── icons ───────── */
const ICONS = {
  plus: 'M12 5v14M5 12h14', 'folder-plus': 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM12 11v5M9.5 13.5h5',
  folder: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  'folder-open': 'M5 19a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v1M5 19h13a2 2 0 0 0 2-1.5l1.5-6A1.5 1.5 0 0 0 20 9.5H8a2 2 0 0 0-2 1.5L4 19',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM21 21l-4.3-4.3', gear: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1',
  sun: 'M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4',
  moon: 'M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z', upload: 'M12 16V4M7 9l5-5 5 5M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3',
  download: 'M12 4v12M7 11l5 5 5-5M4 20h16', audio: 'M9 18V6l10-2v12M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0zM19 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0z',
  play: 'M7 4.5v15l12-7.5z', scissors: 'M6 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM8.1 7.9L20 20M8.1 16.1L20 4',
  text: 'M4 6h16M4 12h16M4 18h10', list: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01',
  notes: 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5M9 13h6M9 17h6', check: 'M5 12.5l4.5 4.5L19 7.5',
  sparkles: 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z',
  refresh: 'M20 11a8 8 0 0 0-14.9-3M4 4v4h4M4 13a8 8 0 0 0 14.9 3M20 20v-4h-4', pencil: 'M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4',
  x: 'M6 6l12 12M18 6L6 18', 'arrow-left': 'M19 12H5M11 6l-6 6 6 6', 'arrow-right': 'M5 12h14M13 6l6 6-6 6',
  lock: 'M6 11h12v9H6zM8 11V8a4 4 0 0 1 8 0v3', key: 'M15 7a4 4 0 1 1-3.5 5.9L4 20.4V17h3v-2h2l1.6-1.6',
  sliders: 'M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M14 4v4M8 10v4M16 16v4', pulse: 'M3 12h4l3-8 4 16 3-8h4',
  chevron: 'M6 9l6 6 6-6', trash: 'M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3', more: 'M5 12h.01M12 12h.01M19 12h.01'
};
const icon = n => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[n] || ''}"/></svg>`;
const hydrate = (root = document) => root.querySelectorAll('i[data-i]').forEach(i => { if (!i.firstChild) i.innerHTML = icon(i.dataset.i); });

/* ───────── helpers ───────── */
const api = async (url, opts = {}) => { const r = await fetch(url, opts); let d = {}; try { d = await r.json(); } catch { } if (!r.ok) throw Error(d.error || r.statusText); return d; };
const send = (m) => (url, data = {}) => api(url, { method: m, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
const post = send('POST'), put = send('PUT'), del = url => api(url, { method: 'DELETE' });
let toastTimer; const toast = msg => { const t = $('#toast'); t.textContent = msg; t.classList.add('show'); clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('show'), 4200); };
const fmt = s => { s = Math.max(0, Math.floor(s || 0)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60; return (h ? h + ':' + String(m).padStart(2, '0') : String(m).padStart(2, '0')) + ':' + String(x).padStart(2, '0'); };
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const same = (k, v) => { const j = typeof v === 'string' ? v : JSON.stringify(v); if (S.keys[k] === j) return true; S.keys[k] = j; return false; };
const isBusy = d => d && ACTIVE.includes(d.status);

function askConfirm(title, text, ok = 'Continue', danger = false) {
  return new Promise(res => { const d = $('#confirmDialog'); $('#confirmTitle').textContent = title; $('#confirmText').textContent = text;
    const b = $('#confirmOk'); b.textContent = ok; b.classList.toggle('danger', danger); b.classList.toggle('primary', !danger); d.returnValue = 'cancel';
    d.addEventListener('close', () => res(d.returnValue === 'ok'), { once: true }); d.showModal(); });
}
function askName(title, label, value = '') {
  return new Promise(res => { const d = $('#nameDialog'), i = $('#nameDialogInput'); $('#nameDialogTitle').textContent = title; $('#nameDialogLabel').textContent = label; i.value = value; d.returnValue = 'cancel';
    d.addEventListener('close', () => res(d.returnValue === 'save' ? i.value.trim() : null), { once: true }); d.showModal(); i.focus(); i.select(); });
}

/* ───────── context menu ───────── */
function menu(x, y, items, title) {
  $('.ctx')?.remove(); const m = el('div', 'ctx'); m.setAttribute('role', 'menu');
  if (title) m.append(el('div', 'ctx-title', title));
  items.forEach(it => { if (it === '-') return m.append(document.createElement('hr'));
    const b = el('button', it.danger ? 'danger' : ''); b.innerHTML = it.icon ? icon(it.icon) : ''; b.firstChild && (b.firstChild.style.cssText = 'width:16px;height:16px;flex:none'); b.append(it.label);
    b.onclick = async () => { m.remove(); try { await it.run(x, y); } catch (e) { toast(e.message); } }; m.append(b); });
  document.body.append(m); const r = m.getBoundingClientRect();
  m.style.left = Math.max(8, Math.min(x, innerWidth - r.width - 8)) + 'px'; m.style.top = Math.max(8, Math.min(y, innerHeight - r.height - 8)) + 'px';
  const close = e => { if (!m.contains(e.target)) { m.remove(); removeEventListener('pointerdown', close, true); } };
  setTimeout(() => addEventListener('pointerdown', close, true), 0);
  addEventListener('keydown', e => e.key === 'Escape' && m.remove(), { once: true });
}
const folderMenu = (x, y, f) => menu(x, y, [
  { label: 'Add recording here', icon: 'plus', run: () => openImport(f.id) },
  { label: 'Rename folder', icon: 'pencil', run: async () => { const n = await askName('Rename folder', 'Folder name', f.name); if (n) { await put(`/api/folder/${f.id}/name`, { name: n }); await loadTree(); } } },
  { label: 'Show in file explorer', icon: 'folder-open', run: () => post(`/api/folder/${f.id}/open-location`) }, '-',
  { label: 'Delete folder', icon: 'trash', danger: true, run: async () => { if (await askConfirm('Delete this folder?', 'Recordings inside are kept and moved to Unfiled.', 'Delete folder', true)) { await del(`/api/folder/${f.id}`); await loadTree(); toast('Folder deleted.'); } } }
], f.name);
const projectMenu = (x, y, p) => menu(x, y, [
  { label: 'Open', icon: 'play', run: () => showWorkspace(p) },
  { label: 'Rename', icon: 'pencil', run: () => renameProject(p) },
  { label: 'Move to…', icon: 'folder', run: (mx, my) => menu(mx, my, [...S.folders.map(f => ({ label: f.name, icon: 'folder', run: () => moveProject(p, f.id) })), '-', { label: 'Unfiled', icon: 'x', run: () => moveProject(p, '') }], 'Move to') },
  { label: 'Show files', icon: 'folder-open', run: () => post(`/api/project/${p.id}/open-location`) }, '-',
  { label: 'Delete recording', icon: 'trash', danger: true, run: async () => { if (!await askConfirm('Delete this recording?', `“${p.name}” and all its transcripts and notes will be permanently removed.`, 'Delete', true)) return;
    await del(`/api/project/${p.id}`); if (S.current === p.id) goHome(); await loadTree(); toast('Recording deleted.'); } }
], p.name);
async function moveProject(p, fid) { await put(`/api/project/${p.id}/folder`, { folder_id: fid }); await loadTree(); toast(fid ? 'Moved to folder.' : 'Moved to Unfiled.'); }
async function renameProject(p) { const n = await askName('Rename recording', 'Name', p.name); if (!n) return; await put(`/api/project/${p.id}/name`, { name: n }); if (S.current === p.id) { S.meta.name = n; $('#sessionName').textContent = n; } await loadTree(); }

/* ───────── sidebar tree ───────── */
async function loadTree() {
  const [pd, fd] = await Promise.all([api('/api/projects'), api('/api/folders')]);
  S.projects = pd.projects || []; S.folders = fd.folders || []; renderTree();
}
function renderTree() {
  const root = $('#tree'), q = $('#search').value.trim().toLowerCase(); root.replaceChildren();
  const match = p => !q || p.name.toLowerCase().includes(q);
  const item = p => { const b = el('button', 'proj' + (p.id === S.current ? ' active' : '')); b.draggable = true; b.title = p.name;
    b.append(el('span', 'sdot s-' + p.stage + (p.busy ? ' busy' : '')), el('span', 'pname', p.name));
    b.onclick = () => showWorkspace(p); b.oncontextmenu = e => { e.preventDefault(); e.stopPropagation(); projectMenu(e.clientX, e.clientY, p); };
    b.ondragstart = e => { e.dataTransfer.setData('text/project-id', p.id); e.dataTransfer.effectAllowed = 'move'; b.classList.add('dragging'); }; b.ondragend = () => b.classList.remove('dragging'); return b; };
  const group = (key, name, ic, list, folder) => {
    const open = q ? true : !S.collapsed[key]; const head = el('div', 'group-head'); head.setAttribute('aria-expanded', open);
    const btn = el('button', 'gbtn'); btn.innerHTML = `<i data-i="chevron" class="chev"></i><i data-i="${ic}"></i>`; btn.append(el('span', 'name', name)); head.append(btn, el('span', 'count', String(list.length)));
    const items = el('div', 'group-items'); items.hidden = !open; list.forEach(p => items.append(item(p)));
    btn.onclick = () => { S.collapsed[key] = open; localStorage.setItem('om-collapsed', JSON.stringify(S.collapsed)); if (folder) S.activeFolder = folder.id; else S.activeFolder = ''; renderTree(); };
    if (folder) { const add = el('button', 'icon-btn add'); add.title = 'Add recording to this folder'; add.innerHTML = icon('plus'); add.firstChild.style.cssText = 'width:15px;height:15px'; add.onclick = e => { e.stopPropagation(); openImport(folder.id); }; head.append(add);
      head.oncontextmenu = e => { e.preventDefault(); e.stopPropagation(); folderMenu(e.clientX, e.clientY, folder); }; }
    const fid = folder ? folder.id : '';
    head.ondragover = e => { if (e.dataTransfer.types.includes('text/project-id')) { e.preventDefault(); head.classList.add('drop-target'); } }; head.ondragleave = () => head.classList.remove('drop-target');
    head.ondrop = async e => { e.preventDefault(); head.classList.remove('drop-target'); const id = e.dataTransfer.getData('text/project-id'); if (id) { try { await put(`/api/project/${id}/folder`, { folder_id: fid }); await loadTree(); } catch (er) { toast(er.message); } } };
    root.append(head, items); };
  S.folders.forEach(f => { const l = S.projects.filter(p => p.folder_id === f.id && match(p)); if (!q || l.length) group('f:' + f.id, f.name, 'folder', l, f); });
  const unfiled = S.projects.filter(p => !S.folders.some(f => f.id === p.folder_id) && match(p));
  if (S.folders.length) { if (!q || unfiled.length) group('unfiled', 'Unfiled', 'audio', unfiled, null); } else unfiled.forEach(p => root.append(item(p)));
  if (!S.projects.length) root.append(el('div', 'empty', 'No recordings yet. Choose “New recording” to start.'));
  else if (q && !root.children.length) root.append(el('div', 'empty', 'Nothing matches your search.'));
  hydrate(root);
}
$('#search').oninput = renderTree;
$('#tree').oncontextmenu = e => { e.preventDefault(); menu(e.clientX, e.clientY, [{ label: 'New recording', icon: 'plus', run: () => openImport(S.activeFolder) }, { label: 'New folder', icon: 'folder-plus', run: newFolder }]); };
async function newFolder() { const n = await askName('New folder', 'Folder name (e.g. a course)'); if (!n) return; try { const d = await post('/api/folders', { name: n }); S.activeFolder = d.folder.id; await loadTree(); toast('Folder created.'); } catch (e) { toast(e.message); } }
$('#newFolderBtn').onclick = newFolder;
$('#newBtn').onclick = () => openImport(S.activeFolder);

/* ───────── import ───────── */
function goHome() { S.current = null; S.meta = null; clearInterval(S.poll); $('#workspace').hidden = true; $('#welcome').hidden = false; $('#busyPill').hidden = true; renderTree(); }
function fillImportFolders(sel) { const s = $('#importFolder'); s.replaceChildren(new Option('No folder (Unfiled)', ''), ...S.folders.map(f => new Option(f.name, f.id))); s.value = S.folders.some(f => f.id === sel) ? sel : ''; updateDropTarget(); }
function updateDropTarget() { const f = S.folders.find(x => x.id === $('#importFolder').value); $('#dropOverlayTarget').textContent = f ? `Will be added to “${f.name}”` : 'MP3 · M4A · WAV · AAC · OGG'; }
$('#importFolder').onchange = () => { S.importFolder = $('#importFolder').value; updateDropTarget(); };
async function openImport(folderId = '') { await loadTree(); S.importFolder = folderId || ''; fillImportFolders(S.importFolder); clearInterval(S.poll); S.current = null; $('#workspace').hidden = true; $('#welcome').hidden = false; $('#uploadProgress').hidden = true; renderTree(); $('#main').scrollTop = 0; }
const AUDIO_RE = /\.(mp3|m4a|wav|aac|ogg|flac|wma|opus|mp4|webm)$/i;
function importFiles(files) {
  files = files.filter(f => f.type.startsWith('audio/') || AUDIO_RE.test(f.name)); if (!files.length) return toast('No supported audio file found.');
  const fd = new FormData(); files.forEach(f => fd.append('files', f)); fd.append('folder_id', $('#importFolder').value || '');
  const xhr = new XMLHttpRequest(); xhr.open('POST', '/api/project'); const box = $('#uploadProgress'); box.hidden = false; $('#uploadBar').style.width = '0'; $('#uploadText').textContent = 'Uploading…'; $('#dropZone').style.pointerEvents = 'none';
  xhr.upload.onprogress = e => { if (e.lengthComputable) { const p = Math.round(e.loaded / e.total * 100); $('#uploadBar').style.width = p + '%'; $('#uploadText').textContent = p < 100 ? `Uploading… ${p}%` : 'Preparing audio…'; } };
  xhr.onload = async () => { $('#dropZone').style.pointerEvents = ''; let d = {}; try { d = JSON.parse(xhr.responseText); } catch { }
    if (xhr.status !== 200) { box.hidden = true; return toast(d.error || 'Import failed.'); }
    await loadTree(); const p = S.projects.find(x => x.id === d.id) || d; box.hidden = true; await showWorkspace(p, 1); toast('Recording imported.'); };
  xhr.onerror = () => { $('#dropZone').style.pointerEvents = ''; box.hidden = true; toast('Import failed.'); }; xhr.send(fd);
}
$('#audioFile').onchange = e => { importFiles([...e.target.files]); e.target.value = ''; };
let depth = 0; const hasFiles = e => [...(e.dataTransfer?.types || [])].includes('Files');
document.addEventListener('dragenter', e => { if (!hasFiles(e)) return; depth++; updateDropTarget(); $('#dropOverlay').hidden = false; });
document.addEventListener('dragover', e => { if (hasFiles(e)) { e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; } });
document.addEventListener('dragleave', e => { if (!hasFiles(e)) return; depth = Math.max(0, depth - 1); if (!depth) $('#dropOverlay').hidden = true; });
document.addEventListener('drop', e => { if (!hasFiles(e)) return; e.preventDefault(); depth = 0; $('#dropOverlay').hidden = true;
  if ($('#welcome').hidden) { S.importFolder = S.meta?.folder_id || ''; fillImportFolders(S.importFolder); } importFiles([...e.dataTransfer.files]); });

/* ───────── workspace ───────── */
async function showWorkspace(meta, forceStage) {
  S.current = meta.id; S.meta = meta; S.seenLog = 0; S.keys = {}; S.st = null; S.lastStatus = ''; S.activeFolder = meta.folder_id || '';
  $('#welcome').hidden = true; $('#workspace').hidden = false; $('#jobLog').replaceChildren(el('div', 'empty', 'No activity yet.'));
  $('#sessionName').textContent = meta.name; $('#dock').hidden = true; $('#player').removeAttribute('src'); S.range = null; $('#exportResult').hidden = true;
  const folder = S.folders.find(f => f.id === meta.folder_id); $('#crumb').textContent = folder ? folder.name : 'Unfiled';
  const chips = $('#sessionMeta'); chips.replaceChildren(); [[icon('audio'), fmt(meta.duration)], [icon('folder'), folder ? folder.name : 'Unfiled']].forEach(([i, t]) => { const c = el('span', 'chip'); c.innerHTML = i; c.firstChild.style.cssText = 'width:13px;height:13px'; c.append(t); chips.append(c); });
  $('#main').scrollTop = 0; clearInterval(S.poll);
  if (!S.models.length) await loadModels(); await loadProjectSettings(); await refresh();
  const d = S.st || {}; showStage(forceStage ?? (d.has_topic_notes ? 5 : d.has_topics ? 4 : d.has_transcript ? 3 : d.split_ready ? 2 : 1));
  renderTree(); S.poll = setInterval(refresh, 1200);
}
function stepDone(d, n) { return [true, d.split_ready, d.has_transcript, d.has_topics, d.has_topic_notes, d.has_topic_notes][n]; }
function showStage(n) {
  S.stage = Math.max(0, Math.min(5, n)); $$('.stage').forEach(p => p.hidden = +p.dataset.panel !== S.stage);
  $('#stageCounter').textContent = `Step ${S.stage + 1} of 6`; $('#backStage').disabled = S.stage === 0; $('#nextStage').innerHTML = S.stage === 5 ? 'Done' : `Next${icon('arrow-right').replace('<svg', '<svg style="width:16px;height:16px"')}`;
  $('#nextStage').disabled = S.stage === 5; paintSteps(S.st || {}); $('#main').scrollTop = 0;
}
function paintSteps(d) { $$('.step').forEach(s => { const n = +s.dataset.stage; s.classList.toggle('active', n === S.stage); s.classList.toggle('done', !!stepDone(d, n) && n !== S.stage || (n === S.stage && n > 0 && !!stepDone(d, n)));
  s.classList.toggle('working', isBusy(d) && STAGE_OF[d.status === 'stopping' ? S.lastActiveStage : d.status] === n); s.querySelector('.dot').dataset.n = n + 1; }); }
$$('.step').forEach(s => s.onclick = () => showStage(+s.dataset.stage));
$('#backStage').onclick = () => showStage(S.stage - 1); $('#nextStage').onclick = () => showStage(S.stage + 1);

async function refresh() {
  if (!S.current) return; const id = S.current;
  try { const d = await api(`/api/project/${id}/status`); if (id !== S.current) return; const prev = S.lastStatus; S.st = d; render(d, prev); S.lastStatus = d.status; } catch (e) { console.error(e); }
}
function render(d, prev) {
  const busy = isBusy(d), runStage = d.status === 'stopping' ? S.lastActiveStage : STAGE_OF[d.status]; if (STAGE_OF[d.status]) S.lastActiveStage = STAGE_OF[d.status];
  $('#busyPill').hidden = !busy; $('#busyText').textContent = d.message || 'Working…';
  const p = S.projects.find(x => x.id === S.current); if (p && p.busy !== busy) { p.busy = busy; renderTree(); }
  // per-stage progress
  $$('.stage-progress').forEach(sp => { const n = +sp.dataset.progress, on = busy && runStage === n; sp.hidden = !on; if (!on) return; const bar = sp.querySelector('.bar'), fill = bar.firstElementChild; sp.querySelector('span').textContent = d.message || '';
    let pct = null; if (n === 1) pct = d.progress; else if (n === 2) pct = d.total_transcript_chunks ? d.completed_transcript_chunks / d.total_transcript_chunks * 100 : 0; else if (n === 4) pct = d.total_note_topics ? d.completed_note_topics / d.total_note_topics * 100 : 0;
    bar.classList.toggle('indet', pct == null); fill.style.width = pct == null ? '' : Math.max(3, pct) + '%'; });
  // status pills + texts
  const failed = d.status === 'error' ? ({ 'Splitting': 1, 'Transcri': 2, 'Topic ana': 3, 'Language ': 3, 'Notes gen': 4 }[Object.keys({ 'Splitting': 1, 'Transcri': 2, 'Topic ana': 3, 'Language ': 3, 'Notes gen': 4 }).find(k => (d.message || '').startsWith(k))] || S.stage) : 0;
  const pill = (n, text, cls) => { const e = $(`[data-pill="${n}"]`); if (!e) return; e.textContent = failed === n ? 'Failed — see activity' : text; e.className = 'status-pill ' + (failed === n ? 'err' : cls || ''); };
  pill(1, d.split_ready ? `${d.total_transcript_chunks} chunks` : '', 'ok'); pill(2, d.has_transcript ? 'Complete' : d.completed_transcript_chunks ? `${d.completed_transcript_chunks}/${d.total_transcript_chunks} chunks` : '', d.has_transcript ? 'ok' : 'warn');
  pill(3, d.has_topics ? `${d.topics.topics.length} topics` : d.language_profile ? 'Language ready' : '', d.has_topics ? 'ok' : 'warn'); pill(4, d.has_topic_notes ? 'Complete' : d.completed_note_topics ? `${d.completed_note_topics}/${d.total_note_topics} topics` : '', d.has_topic_notes ? 'ok' : 'warn');
  $('#splitStageStatus').textContent = d.split_ready ? `${d.total_transcript_chunks} chunks ready.` : '';
  $('#transcribeStageStatus').textContent = !d.split_ready ? 'Split the audio first.' : d.has_transcript ? '' : d.completed_transcript_chunks ? 'Partial progress is saved — resume any time.' : '';
  $('#reviewStageStatus').textContent = !d.has_transcript ? 'Transcribe the recording first.' : '';
  $('#notesStageStatus').textContent = !d.has_topics ? 'Detect topics first.' : d.completed_note_topics && !d.has_topic_notes ? 'Partial progress is saved — resume any time.' : '';
  const resumable = d.status === 'paused' || d.status === 'error';
  $('#splitBtn').disabled = busy; $('#transcribeBtn').disabled = busy || !d.split_ready; $('#resegmentBtn').disabled = busy || !d.has_transcript; $('#makeNotesBtn').disabled = busy || !d.has_topics; $('#redetectLang').disabled = busy;
  setBtn('#splitBtn', 'scissors', d.has_transcript || d.has_topics ? 'Re-split audio' : 'Split recording');
  setBtn('#transcribeBtn', 'play', resumable && d.completed_transcript_chunks ? 'Resume transcription' : d.has_transcript ? 'Re-transcribe' : 'Start transcription');
  setBtn('#resegmentBtn', 'sparkles', d.has_topics ? 'Re-detect language & topics' : 'Detect language & topics');
  setBtn('#makeNotesBtn', 'notes', resumable && d.completed_note_topics ? 'Resume notes generation' : d.has_topic_notes ? 'Regenerate notes' : 'Generate topic notes');
  $('#uploadSummary').replaceChildren(...[['Duration', fmt(S.meta?.duration || d.duration)], ['Files', (S.meta?.source_files || []).length || 1], ['Status', d.has_topic_notes ? 'Notes ready' : d.has_transcript ? 'Transcribed' : d.split_ready ? 'Split' : 'Imported']].map(([k, v]) => { const f = el('div', 'fact'); f.append(el('small', '', k), el('b', '', String(v))); return f; }));
  renderDots('#chunkDots', d.completed_transcript_chunks, d.total_transcript_chunks); renderDots('#noteDots', d.completed_note_topics, d.total_note_topics);
  renderLang(d); renderTranscript(d); renderTopics(d); renderOverview(d);
  const logs = d.logs || []; if (logs.length < S.seenLog) { S.seenLog = 0; $('#jobLog').replaceChildren(); } logs.slice(S.seenLog).forEach(x => addLog(x.time, x.message)); S.seenLog = logs.length;
  if (d.status !== prev) { if (d.status === 'error') { toast(d.message); $('#activity').open = true; } else if (['split_ready', 'transcript_ready', 'topics_ready', 'done'].includes(d.status) && prev && prev !== d.status) { toast(d.message); loadTree(); } }
  paintSteps(d);
}
function setBtn(sel, ic, label) { const b = $(sel), k = ic + label; if (b.dataset.k === k) return; b.dataset.k = k; b.innerHTML = icon(ic) + label; b.firstChild.style.cssText = 'width:16px;height:16px'; }
function renderDots(sel, done, total) { const k = sel + done + '/' + total; if (same(k, k)) return; const box = $(sel); box.replaceChildren(); if (!total) return; for (let i = 0; i < Math.min(total, 120); i++) box.append(el('i', i < done ? 'on' : '')); }
function addLog(time, message) { const box = $('#jobLog'); if (box.querySelector('.empty')) box.replaceChildren(); const r = el('div', 'log-line'); r.append(el('time', '', time), el('span', '', message)); box.append(r); box.scrollTop = box.scrollHeight; $('#activityLast').textContent = message; }

/* language card */
function renderLang(d) {
  const lp = d.language_profile; $('#langCard').hidden = !lp;
  const hint = $('#notesLangHint'); hint.hidden = false;
  hint.textContent = lp ? `Notes will be written in ${lp.language_name} (${lp.native_name}) with a ${lp.direction === 'rtl' ? 'right-to-left' : 'left-to-right'} Word layout.` : 'The spoken language is detected automatically before the notes are written.';
  if (!lp || same('lang', lp)) return;
  $('#langName').textContent = lp.language_name; $('#langNative').textContent = lp.native_name !== lp.language_name ? lp.native_name : '';
  $('#langDir').textContent = lp.direction === 'rtl' ? 'Right-to-left' : 'Left-to-right'; $('#langConf').textContent = `${Math.round(lp.confidence * 100)}% sure · ${lp.source === 'ai' ? 'AI' : 'offline'}`; $('#langScript').textContent = lp.script;
  $('#langDirection').value = lp.direction; const box = $('#langLabels'); box.replaceChildren();
  const names = { review: 'Review', summary: 'Summary', key_points: 'Key points', definitions: 'Definitions', examples: 'Examples', topics_index: 'Topics' };
  Object.entries(names).forEach(([k, n]) => { const s = el('span'); s.append(el('small', '', n)); s.append(lp.labels[k]); box.append(s); });
}
$('#langDirection').onchange = async () => { try { await put(`/api/project/${S.current}/language-profile`, { direction: $('#langDirection').value }); S.keys.lang = ''; toast('Text direction updated. Regenerate notes if you already created them.'); await refresh(); } catch (e) { toast(e.message); } };
$('#redetectLang').onclick = async () => { try { await flushSave(); await post(`/api/project/${S.current}/language`); toast('Detecting language…'); await refresh(); } catch (e) { toast(e.message); } };

/* transcript */
function renderTranscript(d) {
  const parts = d.transcript_parts?.length ? d.transcript_parts : d.transcript ? [{ start: 0, end: 0, text: d.transcript }] : [];
  if (same('tx', parts)) return; const box = $('#transcript'); box.replaceChildren(); if (!parts.length) return box.append(el('div', 'empty', 'No transcript yet.'));
  parts.forEach((pt, i) => { const part = el('div', 't-part'); if (parts.length > 1) part.append(el('div', 't-part-head', `Part ${i + 1} · ${fmt(pt.start)}–${fmt(pt.end)}`)); let ni = false;
    pt.text.split(/\n+/).forEach(line => { if (!line.trim()) return; const p = el('p', 't-line'); const re = /\[(\d{1,2}):(\d{2})\]|\[(REVIEW|UNCLEAR)\]|\[(\/?)NON-INFORMATIVE\]/gi; let last = 0, m;
      const text = t => { if (!t) return; if (ni) p.append(el('span', 'ni', t)); else p.append(t); };
      while ((m = re.exec(line))) { text(line.slice(last, m.index)); last = re.lastIndex;
        if (m[1] != null) { const b = el('button', 'ts', `${m[1].padStart(2, '0')}:${m[2]}`); b.dataset.sec = pt.start + (+m[1]) * 60 + (+m[2]); p.append(b); }
        else if (m[3]) p.append(el('mark', 'rv', 'review')); else ni = !m[4]; }
      text(line.slice(last)); part.append(p); }); box.append(part); });
}
$('#transcript').onclick = e => { const b = e.target.closest('.ts'); if (b) playRange(+b.dataset.sec, +b.dataset.sec + 60, `Transcript · ${b.textContent}`); };
$('#downloadTranscript').onclick = () => S.current && window.open(`/api/project/${S.current}/transcript`, '_self');

/* topics */
function renderTopics(d) {
  const list = d.topics?.topics || []; if (same('tp', list)) return; const box = $('#topics'); box.replaceChildren(); if (!list.length) return box.append(el('div', 'empty', 'Topics will appear here after detection.'));
  list.forEach(t => { const c = el('div', 'topic'); const tt = el('div', 'tt'); tt.append(el('b', '', t.title || 'Topic'), el('small', '', `${fmt(t.start_seconds)}–${fmt(t.end_seconds)}`)); c.append(tt, el('p', '', t.summary || ''));
    const b = el('button', 'btn-sm'); b.innerHTML = icon('play') + 'Listen'; b.firstChild.style.cssText = 'width:12px;height:12px'; c.append(b); c.onclick = () => playTopic(t); box.append(c); });
}

/* overview */
function renderOverview(d) {
  const items = d.topic_notes?.topics || []; const review = d.review_blocks || []; const dir = d.language_profile?.direction || 'auto'; if (same('ov', [items, review, dir])) return;
  const box = $('#overviewTopics'); box.replaceChildren(); if (!items.length) return box.append(el('div', 'empty', 'Generate notes to build the overview.'));
  const toc = el('nav', 'toc'); toc.append(el('h3', '', 'Topics')); const cards = el('div');
  items.forEach((t, i) => { const a = el('a'); a.href = '#'; a.append(el('em', '', String(i + 1)), t.title || `Topic ${i + 1}`); a.onclick = e => { e.preventDefault(); $(`#topic-${i}`).scrollIntoView({ behavior: 'smooth', block: 'start' }); }; toc.append(a);
    const card = el('article', 'topic-card'); card.id = `topic-${i}`; const h = el('header'); const title = el('h3', '', t.title || 'Topic'); title.dir = dir === 'auto' ? 'auto' : dir; const time = el('span', 'time', `${fmt(t.start_seconds)} – ${fmt(t.end_seconds)}`);
    const play = el('button', 'btn-sm'); play.innerHTML = icon('play') + 'Listen'; play.firstChild.style.cssText = 'width:12px;height:12px'; play.onclick = () => playRange(t.start_seconds, t.end_seconds, t.title); h.append(title, time, play);
    const notes = renderBlocks(t.blocks, dir); if (!t.blocks?.length) notes.append(el('p', 'muted', 'No notes for this topic.')); card.append(h, notes); cards.append(card); });
  if (review.length) { const label = d.language_profile?.labels?.review || 'Quick review'; const a = el('a'); a.href = '#'; a.append(el('em', '', '★'), label); a.onclick = e => { e.preventDefault(); $('#topic-review').scrollIntoView({ behavior: 'smooth', block: 'start' }); }; toc.append(a);
    const card = el('article', 'topic-card review'); card.id = 'topic-review'; const h = el('header'); const title = el('h3', '', label); title.dir = dir === 'auto' ? 'auto' : dir; h.append(title); card.append(h, renderBlocks(review, dir)); cards.append(card); }
  box.append(toc, cards);
}
$$('#exportFormat button').forEach(b => b.onclick = () => { S.exportFmt = b.dataset.fmt; $$('#exportFormat button').forEach(x => x.classList.toggle('on', x === b)); });
$('#downloadNotes').onclick = async () => { if (!S.current) return; try { const d = await post(`/api/project/${S.current}/export`, { format: S.exportFmt, timestamps: $('#exportTimes').checked }); const r = $('#exportResult'); r.replaceChildren(); r.hidden = false;
    const name = el('b', '', d.filename), open = el('button', 'btn-sm', 'Open file'), folder = el('button', 'btn-sm', 'Show folder'), dl = el('a', 'btn-sm'); dl.textContent = 'Download'; dl.style.cssText = 'text-decoration:none;display:inline-flex;align-items:center;min-height:28px;padding:0 10px;border:1px solid var(--line);border-radius:8px;background:var(--chrome);color:var(--ink)';
    dl.href = `/api/project/${S.current}/notes?format=${S.exportFmt}${$('#exportTimes').checked ? '&timestamps=1' : ''}`; dl.download = d.filename; open.onclick = () => post(`/api/project/${S.current}/open-output-file`, { name: d.filename }).catch(e => toast(e.message)); folder.onclick = () => post(`/api/project/${S.current}/open-output`).catch(e => toast(e.message));
    r.append(el('span', '', '✓ Saved'), name, open, folder, dl); } catch (e) { toast(e.message); } };
$('#openOutputFolder').onclick = () => S.current && post(`/api/project/${S.current}/open-output`).catch(e => toast(e.message));

function fillText(node, b) {
  const segs = b.segments;
  if (!segs || !segs.length) { node.textContent = b.text || ''; return node; }
  segs.forEach(s => {
    if (s.type === 'math' && s.mathml) { const m = el('span', 'n-inline-math'); m.innerHTML = s.mathml; node.append(m); }
    else if (s.text) node.append(document.createTextNode(s.text));
  });
  return node;
}
function renderBlocks(blocks, dir) {
  const notes = el('div', 'notes'); notes.dir = dir; let ul = null;
  (blocks || []).forEach(b => { if (b.type === 'bullet') { if (!ul) { ul = el('ul'); notes.append(ul); } ul.append(fillText(el('li', b.level > 1 ? 'l2' : ''), b)); return; } ul = null;
    if (b.type === 'heading') notes.append(fillText(el('div', b.level > 1 ? 'n-h2' : 'n-h1'), b)); else if (b.type === 'formula') { const f = el('div', 'n-math'); if (b.mathml) f.innerHTML = b.mathml; else f.textContent = b.text || b.latex || ''; notes.append(f); } else notes.append(fillText(el('p'), b)); });
  return notes;
}

/* ───────── player dock ───────── */
const player = $('#player');
const audioUrl = () => `/api/project/${S.current}/audio`;
function mountPlayer(src) { if (player.getAttribute('src') === src) return false; player.src = src; player.load(); return true; }
/* Play a section of the recording. The seek is awaited before playback starts, so the first sound
   heard is the requested one instead of the start of the file. */
function playRange(start, end, label) {
  if (!S.current) return; start = Math.max(0, +start || 0); end = Math.max(start + 1, +end || start + 60);
  player.onerror = null; $('#dock').hidden = false; $('#dockLabel').textContent = label || 'Recording';
  const go = () => {
    S.range = end;
    const play = () => { S.progSeek = false; player.play().catch(() => { }); };
    if (Math.abs(player.currentTime - start) < 0.25) return play();
    S.progSeek = true; player.addEventListener('seeked', play, { once: true }); player.currentTime = start;
    setTimeout(() => { if (S.progSeek) play(); }, 800);
  };
  if (mountPlayer(audioUrl())) player.addEventListener('loadedmetadata', go, { once: true });
  else if (player.readyState >= 1) go(); else player.addEventListener('loadedmetadata', go, { once: true });
}
/* Play one topic's own audio: the server cuts exactly [start, end) out of the recording, so there is
   no seek to land in the wrong place. Falls back to seeking the full recording if the crop fails. */
function playTopic(t) {
  if (!S.current || !t) return;
  S.range = null; S.progSeek = false; $('#dock').hidden = false; $('#dockLabel').textContent = t.title || 'Topic';
  player.onerror = () => { player.onerror = null; toast('Could not load this topic\'s audio — playing the recording instead.'); playRange(t.start_seconds, t.end_seconds, t.title); };
  player.src = `/api/project/${S.current}/topic-audio/${t.id}`; player.load(); player.play().catch(() => { });
}
player.addEventListener('timeupdate', () => { if (S.range && player.currentTime >= S.range) { player.pause(); S.range = null; } });
player.addEventListener('seeked', () => { S.progSeek = false; }); player.addEventListener('seeking', () => { if (!S.progSeek) S.range = null; });
$$('[data-seek]').forEach(b => b.onclick = () => { S.progSeek = false; S.range = null; player.currentTime = Math.max(0, player.currentTime + +b.dataset.seek); });
$('#dockClose').onclick = () => { player.pause(); $('#dock').hidden = true; };
$('#listenOriginal').onclick = () => { playRange(0, 1e9, S.meta?.name || 'Original recording'); };
$('#openProjectFolder').onclick = () => post(`/api/project/${S.current}/open-location`).catch(e => toast(e.message));
$$('[data-output-folder]').forEach(b => b.onclick = () => post(`/api/project/${S.current}/open-stage-folder`, { folder: b.dataset.outputFolder }).catch(e => toast(e.message)));
$('#stopProcess').onclick = async () => { try { await post(`/api/project/${S.current}/stop`); toast('Stopping — completed work is kept.'); } catch (e) { toast(e.message); } };
$('#renameProject').onclick = () => S.meta && renameProject(S.meta);

/* ───────── language selects ───────── */
function fillLanguageSelect(sel) { sel.replaceChildren(new Option('Auto-detect', 'Auto-detect'), ...S.languages.map(l => new Option(l.native && l.native !== l.name ? `${l.name} — ${l.native}` : l.name, l.name)), new Option('Other…', 'Custom')); }
function setLanguage(sel, custom, value) { value = value || 'Auto-detect'; if ([...sel.options].some(o => o.value === value && o.value !== 'Custom')) { sel.value = value; custom.value = ''; } else { sel.value = 'Custom'; custom.value = value; } custom.hidden = sel.value !== 'Custom'; }
const getLanguage = (sel, custom) => sel.value === 'Custom' ? (custom.value.trim() || 'Auto-detect') : sel.value;
$('#stageLanguage').addEventListener('change', () => { $('#customLanguage').hidden = $('#stageLanguage').value !== 'Custom'; if (!$('#customLanguage').hidden) $('#customLanguage').focus(); });
$('#language').addEventListener('change', () => { $('#customLanguageGlobal').hidden = $('#language').value !== 'Custom'; });

/* ───────── models + per-recording settings (autosave) ───────── */
const MODEL_SELECTS = { projectTranscribeModel: 'transcribe_model', projectLanguageModel: 'language_model', projectTopicModel: 'topic_model', projectNotesModel: 'notes_model' };
const GLOBAL_MODEL_SELECTS = { transcribeModel: 'transcribe_model', languageModel: 'language_model', topicModel: 'topic_model', notesModel: 'notes_model' };
function fillModel(sel, value) { const keep = value ?? sel.value; sel.replaceChildren(...S.models.map(m => new Option(m.label, m.id))); if (keep && ![...sel.options].some(o => o.value === keep)) sel.append(new Option(keep, keep)); if (keep) sel.value = keep; }
async function loadModels() {
  const d = await api(`/api/gemini/models?account=${''}`); S.models = d.models || [];
  [...Object.keys(MODEL_SELECTS), ...Object.keys(GLOBAL_MODEL_SELECTS)].forEach(id => fillModel($('#' + id)));
  $('#modelStatus').textContent = d.fallback ? `${d.error || 'Live discovery unavailable.'} Showing ${S.models.length} fallback models.` : `${S.models.length} compatible models loaded.`; return d;
}
async function loadProjectSettings() {
  const [saved, defaults] = await Promise.all([api(`/api/project/${S.current}/settings`), api('/api/settings')]); S.defaults = defaults; S.languages = defaults.languages || [];
  if (!$('#stageLanguage').options.length) fillLanguageSelect($('#stageLanguage'));
  const ov = saved.model_overrides || {}, st = saved.stage_settings || {};
  Object.entries(MODEL_SELECTS).forEach(([id, key]) => fillModel($('#' + id), ov[key] || defaults[key]));
  $('#stageChunkSeconds').value = st.chunk_seconds || defaults.chunk_seconds; markPreset(); setLanguage($('#stageLanguage'), $('#customLanguage'), st.language || defaults.language);
  $('#stageTranscribePrompt').value = st.transcribe_prompt || defaults.transcribe_prompt; $('#stageTopicPrompt').value = st.topic_prompt || defaults.topic_prompt; $('#stageNotesPrompt').value = st.notes_prompt || defaults.notes_prompt; $('#fillerDetection').checked = !!st.filler_detection;
}
const markPreset = () => $$('#chunkPresets button').forEach(b => b.classList.toggle('on', +b.dataset.sec === +$('#stageChunkSeconds').value));
$$('#chunkPresets button').forEach(b => b.onclick = () => { $('#stageChunkSeconds').value = b.dataset.sec; markPreset(); scheduleSave(); });
async function saveProjectSettings() {
  if (!S.current) return; const overrides = {}; Object.entries(MODEL_SELECTS).forEach(([id, key]) => { const v = $('#' + id).value; if (v && v !== S.defaults[key]) overrides[key] = v; });
  const diff = (id, key) => { const v = $('#' + id).value; return v.trim() === (S.defaults[key] || '').trim() ? '' : v; };
  const stage = { chunk_seconds: +$('#stageChunkSeconds').value || 600, language: getLanguage($('#stageLanguage'), $('#customLanguage')), transcribe_prompt: diff('stageTranscribePrompt', 'transcribe_prompt'), topic_prompt: diff('stageTopicPrompt', 'topic_prompt'), notes_prompt: diff('stageNotesPrompt', 'notes_prompt'), filler_detection: $('#fillerDetection').checked };
  await put(`/api/project/${S.current}/settings`, { model_overrides: overrides, stage_settings: stage });
  $$('.saved-tick').forEach(t => { t.hidden = false; clearTimeout(t._h); t._h = setTimeout(() => t.hidden = true, 1600); });
}
function scheduleSave() { clearTimeout(S.saveTimer); S.saveTimer = setTimeout(() => { S.saveTimer = null; saveProjectSettings().catch(e => toast(e.message)); }, 450); }
async function flushSave() { if (S.saveTimer) { clearTimeout(S.saveTimer); S.saveTimer = null; } await saveProjectSettings(); }
['stageChunkSeconds', 'stageLanguage', 'customLanguage', 'stageTranscribePrompt', 'stageTopicPrompt', 'stageNotesPrompt', 'fillerDetection', ...Object.keys(MODEL_SELECTS)].forEach(id => { const e = $('#' + id); e.addEventListener('input', scheduleSave); e.addEventListener('change', scheduleSave); });
$('#stageChunkSeconds').addEventListener('input', markPreset);
$$('[data-reset-stage]').forEach(b => b.onclick = async () => { try { await put(`/api/project/${S.current}/settings`, { model_overrides: {}, reset_stage_settings: true }); await loadProjectSettings(); toast('This recording now uses the global defaults.'); } catch (e) { toast(e.message); } });

/* ───────── run buttons ───────── */
async function run(url, body, start) { try { await flushSave(); await post(url, body); toast(start); await refresh(); } catch (e) { toast(e.message); } }
$('#splitBtn').onclick = async () => { const d = S.st || {}, force = !!(d.has_transcript || d.has_topics || d.has_topic_notes);
  if (force && !await askConfirm('Re-split the audio?', 'This replaces the chunks and clears the transcript, topics and notes.', 'Re-split', true)) return; run(`/api/project/${S.current}/split`, { force }, 'Splitting started.'); };
$('#transcribeBtn').onclick = async () => { const force = !!S.st?.has_transcript; if (force && !await askConfirm('Transcribe again?', 'The existing transcript, topics and notes will be replaced.', 'Transcribe again', true)) return; run(`/api/project/${S.current}/transcribe`, { force }, force ? 'Re-transcription started.' : 'Transcription started.'); };
$('#resegmentBtn').onclick = async () => { const force = !!S.st?.has_topics; if (force && !await askConfirm('Detect topics again?', 'Topic boundaries and all generated notes will be replaced.', 'Detect again', true)) return; run(`/api/project/${S.current}/resegment`, { force }, 'Detecting language and topics…'); };
$('#makeNotesBtn').onclick = async () => { const force = !!S.st?.has_topic_notes; if (force && !await askConfirm('Regenerate all notes?', 'Existing notes are replaced. The transcript and topics are kept.', 'Regenerate', true)) return; run(`/api/project/${S.current}/notes`, { force }, force ? 'Regenerating notes…' : 'Writing notes…'); };

/* ───────── settings dialog ───────── */
function tab(name) { $$('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === name)); $$('.settings-pane').forEach(p => p.hidden = p.id !== `pane-${name}`); }
$$('.tab').forEach(b => b.onclick = () => tab(b.dataset.tab));
$('#settingsBtn').onclick = async () => { try { const s = await api('/api/settings'); S.defaults = s; S.languages = s.languages || [];
  fillLanguageSelect($('#language')); fillLanguageSelect($('#stageLanguage')); $('#chunkSeconds').value = s.chunk_seconds; setLanguage($('#language'), $('#customLanguageGlobal'), s.language);
  $('#transcribePrompt').value = s.transcribe_prompt; $('#topicPrompt').value = s.topic_prompt; $('#notesPrompt').value = s.notes_prompt;
  await loadAccounts(); await loadModels(); Object.entries(GLOBAL_MODEL_SELECTS).forEach(([id, key]) => fillModel($('#' + id), s[key])); tab('general'); $('#settingsDialog').showModal(); } catch (e) { toast(e.message); } };
$('#closeSettings').onclick = () => $('#settingsDialog').close();
$$('[data-reset-prompt]').forEach(b => b.onclick = () => { const k = b.dataset.resetPrompt; $({ transcribe_prompt: '#transcribePrompt', topic_prompt: '#topicPrompt', notes_prompt: '#notesPrompt' }[k]).value = S.defaults[k + '_default']; });
async function loadAccounts() {
  const d = await api('/api/gemini/accounts'); const box = $('#accountList'); box.replaceChildren(); window._activeAccount = d.active_account;
  if (!d.accounts.length) box.append(el('p', 'muted', 'No account yet. Add your Gemini API key below.'));
  d.accounts.forEach(a => { const r = el('div', 'account-row' + (a.name === d.active_account ? ' active' : '')); r.append(el('b', '', a.name), el('small', '', a.key_hint));
    if (a.name === d.active_account) r.append(el('span', 'badge', 'Active')); else { const use = el('button', 'btn-sm', 'Use'); use.onclick = async () => { try { await put('/api/gemini/accounts/active', { name: a.name }); await loadAccounts(); await loadModels(); } catch (e) { $('#accountStatus').textContent = e.message; } }; r.append(use); }
    const rm = el('button', 'btn-sm danger', 'Remove'); rm.onclick = async () => { if (await askConfirm('Remove this account?', `The saved key for “${a.name}” is deleted from this computer.`, 'Remove', true)) { await del(`/api/gemini/accounts/${encodeURIComponent(a.name)}`); await loadAccounts(); await loadModels(); } }; r.append(rm); box.append(r); });
}
$('#saveAccount').onclick = async () => { try { const name = $('#accountName').value.trim(), key = $('#apiKey').value.trim(); if (!name || !key) throw Error('Enter an account name and API key.'); await post('/api/gemini/accounts', { name, api_key: key });
  $('#apiKey').value = ''; $('#accountName').value = ''; await loadAccounts(); await loadModels(); $('#accountStatus').textContent = 'Account saved and activated.'; } catch (e) { $('#accountStatus').textContent = e.message; } };
$('#refreshModels').onclick = () => loadModels().catch(e => $('#modelStatus').textContent = e.message);
$('#saveSettings').onclick = async () => { try { const body = { chunk_seconds: +$('#chunkSeconds').value, language: getLanguage($('#language'), $('#customLanguageGlobal')), transcribe_prompt: $('#transcribePrompt').value, topic_prompt: $('#topicPrompt').value, notes_prompt: $('#notesPrompt').value };
  Object.entries(GLOBAL_MODEL_SELECTS).forEach(([id, key]) => body[key] = $('#' + id).value); await put('/api/settings', body); $('#settingsDialog').close(); toast('Settings saved.'); if (S.current) await loadProjectSettings(); } catch (e) { toast(e.message); } };

/* ───────── theme + sidebar width ───────── */
function applyTheme(t) { document.documentElement.dataset.theme = t; try { localStorage.setItem('om-class-recs:theme', t); } catch { } $('#themeBtn').innerHTML = icon(t === 'dark' ? 'sun' : 'moon'); }
$('#themeBtn').onclick = () => { const t = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; applyTheme(t); put('/api/settings', { theme: t }).catch(() => { }); };
let saved = null; try { saved = localStorage.getItem('om-class-recs:theme'); } catch { } applyTheme(saved || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'));
$('#settingsBtn').innerHTML = icon('gear');
const rz = $('#sidebarResizer'); let rzOn = false; const setW = w => document.documentElement.style.setProperty('--side-w', Math.max(210, Math.min(520, w)) + 'px');
try { const w = +localStorage.getItem('om-sidebar-width'); if (w) setW(w); } catch { }
rz.onpointerdown = e => { rzOn = true; rz.setPointerCapture(e.pointerId); e.preventDefault(); }; rz.onpointermove = e => { if (rzOn) { const w = e.clientX - $('.layout').getBoundingClientRect().left; setW(w); localStorage.setItem('om-sidebar-width', w); } };
rz.onpointerup = rz.onpointercancel = () => rzOn = false;
rz.onkeydown = e => { if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); const w = (parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--side-w')) || 290) + (e.key === 'ArrowRight' ? 20 : -20); setW(w); localStorage.setItem('om-sidebar-width', w); } };

/* ───────── start ───────── */
hydrate(); (async () => { try { const s = await api('/api/settings'); S.defaults = s; S.languages = s.languages || []; fillLanguageSelect($('#stageLanguage')); } catch { } await loadTree(); fillImportFolders(''); })();
})();
