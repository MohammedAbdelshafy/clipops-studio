'use strict';
const $ = selector => document.querySelector(selector);
const escapeText = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
const options = (entries, selected) => Object.entries(entries).map(([key, label]) => `<option value="${escapeText(key)}" ${String(selected) === key ? 'selected' : ''}>${escapeText(label)}</option>`).join('');
const styles = {podcast:'Premium podcast', business:'Business education', value:'Value-driven', cinematic:'Cinematic story', egyptian:'Egyptian education', fashion:'Fashion campaign', workshop:'Founder workshop', gaming:'Gaming & entertainment', minimal:'Minimal professional'};
const platforms = {shorts:'YouTube Shorts · 9:16', reels:'Instagram Reels · 9:16', tiktok:'TikTok · 9:16', square:'Square · 1:1', landscape:'Landscape · 16:9'};
const reviews = {pending:'Pending review', approved:'Approved', rejected:'Rejected'};
const statuses = {queued:'Queued', processing:'Processing', review:'In review', failed:'Needs attention'};
const names = {projects:'Project library', desk:'Review desk', exports:'Export center', publish:'Publishing desk'};
const publishPlatforms = {
  tiktok:{label:'TikTok',url:'https://www.tiktok.com/upload?lang=en',maxChars:2200},
  instagram:{label:'Instagram',url:'https://www.instagram.com/',maxChars:2200},
  facebook:{label:'Facebook',url:'https://business.facebook.com/latest/composer',maxChars:2200},
  youtube:{label:'YouTube',url:'https://studio.youtube.com/',maxChars:100},
  threads:{label:'Threads',url:'https://www.threads.net/',maxChars:500},
  linkedin:{label:'LinkedIn',url:'https://www.linkedin.com/feed/',maxChars:3000},
  x:{label:'X',url:'https://x.com/compose/post',maxChars:280},
  bluesky:{label:'Bluesky',url:'https://bsky.app/',maxChars:300}
};
function readStoredArray(key) {
  try {
    const raw=localStorage.getItem(key)||'[]';
    if (raw.length>16384) return [];
    const value=JSON.parse(raw);
    if (!Array.isArray(value)) return [];
    const clean=[], ids=new Set(), labels=new Set();
    for (const item of value) {
      if (!item || typeof item!=='object' || !/^[a-z0-9_-]{1,80}$/i.test(item.id || '') ||
          !Object.hasOwn(publishPlatforms,item.platform) || typeof item.label!=='string') continue;
      const label=item.label.trim(), identity=item.platform+':'+label.toLocaleLowerCase();
      if (!label || label.length>80 || ids.has(item.id) || labels.has(identity) || clean.length>=30) continue;
      ids.add(item.id); labels.add(identity);
      clean.push({id:item.id,platform:item.platform,label});
    }
    return clean;
  } catch { return []; }
}
const MAX_PUBLISH_CAPTION = Math.max(3200, ...Object.values(publishPlatforms).map(p => p.maxChars || 0));
function readStoredObject(key, valueType) {
  try {
    const raw=localStorage.getItem(key)||'{}';
    if (raw.length>2000000) return Object.create(null);
    const value=JSON.parse(raw);
    if (!value || typeof value!=='object' || Array.isArray(value)) return Object.create(null);
    const clean=Object.create(null), validKey=/^c\d{2,4}:[a-z0-9_-]{1,80}$/i;
    for (const name of Object.keys(value).slice(0,500)) {
      if (!validKey.test(name)) continue;
      if (valueType==='mark' && value[name]===true) clean[name]=true;
      else if (valueType==='caption' && typeof value[name]==='string' && value[name].length<=MAX_PUBLISH_CAPTION) clean[name]=value[name];
    }
    return clean;
  } catch { return Object.create(null); }
}
const tabNames = {details:'Clip details', captions:'Transcript & captions', creative:'Creative review', tools:'Tools', settings:'Render settings', review:'Review & delivery'};
const ambientPreference = (() => {
  try { return localStorage.getItem('clipops-ambient-video') !== 'off'; }
  catch { return true; }
})();
const state = {csrf:'', model:false, projects:[], project:null, clipId:null, view:'projects', tab:'details', filter:'all', query:'', page:0, busy:false, version:0, ambient:ambientPreference, creative:null, proposal:null, moments:null, momentQuery:'', visual:null, cutDraft:null, toolResult:null, toolBusy:'', toolStartedAt:0, toolTimings:{}, toolTimer:null, toolCategory:'all', toolQuery:'', editHistory:null, captionStyle:'bold', showArchived:false, destinations:readStoredArray('clipops-publish-destinations'), publishMarks:readStoredObject('clipops-publish-marks','mark'), publishCaptions:readStoredObject('clipops-publish-captions','caption')};
let noticeTimer;

function clock(seconds) {
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  const m = Math.floor(s / 60);
  return (m > 59 ? `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}` : m) + ':' + String(s % 60).padStart(2, '0');
}
function meta(items) {
  return `<div class="meta">${items.filter(Boolean).map(v => `<span>${escapeText(v)}</span>`).join('')}</div>`;
}
function badge(label, tone='') { return `<span class="badge ${tone}">${escapeText(label)}</span>`; }
function notice(message, error=false) {
  const node = $('#notice');
  node.textContent = message;
  node.className = error ? 'bad' : '';
  node.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { node.hidden = true; }, error ? 8000 : 3500);
}
async function api(url, body) {
  const response = await fetch(url, body === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json', 'X-ClipOps-CSRF':state.csrf}, body:JSON.stringify(body)});
  const raw = await response.text();
  let data = {};
  if (raw) {
    try { data = JSON.parse(raw); }
    catch { data = {error:`Request failed (${response.status})`}; }
  }
  if (!response.ok) {
    const parts = [data.what_happened || data.error || `Request failed (${response.status})`];
    if (data.what_to_do) parts.push('What to do: ' + data.what_to_do);
    if (data.what_was_saved) parts.push(data.what_was_saved);
    throw new Error(parts.join(' '));
  }
  return data;
}
function current() { return (state.project?.candidates || []).find(c => c.id === state.clipId); }
function projectUrl(action) { return `/api/projects/${state.project.id}/${action}`; }
function mediaUrl(kind, clip=current()) {
  const base = `/media/${state.project.id}/`;
  return kind === 'source' ? base + 'source' : base + clip.id + '/' + kind;
}
function notifyError(error) {
  const box = $('#dialog[open] .error-banner');
  if (box) box.textContent = error.message;
  else notice(error.message + ' · See Free fallbacks in the top bar.', true);
}
function openDialog(title, html) {
  $('#dialog-title').textContent = title;
  $('#dialog-body').innerHTML = `<p role="alert" class="error-banner"></p>${html}`;
  if (!$('#dialog').open) $('#dialog').showModal();
}
function closeDialog() { $('#dialog').close(); }
$('#dialog').addEventListener('close', () => {
  for (const media of $('#dialog').querySelectorAll('video,audio')) media.pause();
});
async function showFreeFallbacks() {
  const payload = await api('/api/fallbacks');
  if (!Array.isArray(payload.routes)) throw new Error('Fallback directory unavailable.');
  const groups = {intake:'Large video intake', speech:'Transcription', editing:'Editing', assets:'Artwork', distribution:'Publishing'};
  const body = Object.entries(groups).map(([category,label]) => {
    const entries = payload.routes.filter(r => r.workflow === category).map(r => {
      const title = typeof r.url === 'string' && r.url.startsWith('https://')
        ? '<a href="' + escapeText(r.url) + '" target="_blank" rel="noopener noreferrer">' + escapeText(r.title) + '</a>'
        : '<strong>' + escapeText(r.title) + '</strong>';
      const status = r.mode === 'local_optional' ? (r.available_here ? 'Configured here' : 'Needs local setup')
        : r.mode === 'manual_external' ? 'External, manual only' : 'Built into ClipOps';
      return '<div class="fallback-entry"><div>' + title + '<span>' + escapeText(status) + '</span></div><p>' + escapeText(r.description) + '</p></div>';
    }).join('');
    return '<section class="fallback-group"><h3>' + escapeText(label) + '</h3>' + entries + '</section>';
  }).join('');
  openDialog('Free fallback tools', '<p class="hint">Choose an offline or manually opened tool when an optional API is unavailable. Nothing automatically receives your footage.</p><div class="fallback-groups">' + body + '</div><p class="hint">' + escapeText(payload.policy) + '</p>');
}
function formField(label, control, wide=false) { return `<label class="field ${wide ? 'wide' : ''}">${label}${control}</label>`; }
function button(action, label, cls='', disabled=false) { return `<button type="button" class="button ${cls}" data-action="${action}" ${disabled ? 'disabled' : ''}>${label}</button>`; }
function titleBar(text, subtitle, buttons='') {
  return `<div class="heading"><div><h1>${escapeText(text)}</h1>${subtitle}</div><div class="actions">${buttons}</div></div>`;
}
function empty(title, message, action='') {
  return `<div class="empty"><h3>${escapeText(title)}</h3><p>${escapeText(message)}</p>${action}</div>`;
}
function setNav() {
  $('#breadcrumb').textContent = names[state.view];
  document.title = `${names[state.view]} · ClipOps Studio`;
  for (const link of document.querySelectorAll('[data-view]')) {
    if (link.dataset.view === state.view) link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
    if (link.dataset.view !== 'projects') link.href = `#${link.dataset.view}/${state.project?.id || ''}`;
  }
  $('#project-links').innerHTML = state.projects.map(p => `<a class="${p.id === state.project?.id ? 'selected' : ''}" href="#desk/${p.id}">${escapeText(p.name)}</a>`).join('');
}
function setClip(project, newId) {
  if (state.project?.id !== project.id) {
    state.tab = 'details'; state.query = ''; state.page = 0; state.filter = 'all'; state.creative = null; state.proposal = null; state.moments = null; state.momentQuery = ''; state.visual = null; state.cutDraft = null; state.editHistory = null; state.toolResult = null; state.toolCategory = 'all'; state.toolQuery = '';
  }
  state.project = project;
  const preferred = newId || state.clipId;
  state.clipId = project.candidates.find(c => c.id === preferred)?.id || project.candidates[0]?.id || null;
}
async function route() {
  const version = ++state.version;
  let [view, id] = location.hash.slice(1).split('/');
  if (!names[view]) view = state.projects.length ? 'desk' : 'projects';
  state.view = view;
  if (view !== 'projects') {
    id ||= state.project?.id || state.projects[0]?.id;
    if (id) {
      if (!/^[a-f0-9]{32}$/.test(id)) throw new Error('Invalid project link. Choose a project from the library.');
      const [project, history] = await Promise.all([
        api('/api/projects/' + id),
        api('/api/projects/' + id + '/edit-history').catch(() => null),
      ]);
      if (version !== state.version) return;
      setClip(project);
      state.editHistory = history ? {projectId:id, ...history} : null;
    }
  }
  draw();
}
async function refresh() {
  const version = ++state.version;
  const projectId = state.project?.id;
  const [projects, project, history] = await Promise.all([
    api('/api/projects'),
    projectId ? api('/api/projects/' + projectId) : Promise.resolve(null),
    projectId ? api('/api/projects/' + projectId + '/edit-history').catch(() => null) : Promise.resolve(null),
  ]);
  if (version !== state.version) return;
  state.projects = projects;
  if (project) setClip(project);
  state.editHistory = history && projectId ? {projectId, ...history} : null;
  draw();
}

function library() {
  const projects = state.projects;
  const hero = `<section class="library-hero" aria-labelledby="studio-hero-title">
    <div class="library-hero-copy"><p class="hero-eyebrow">CLIPOPS STUDIO / PRIVATE CREATIVE WORKSPACE</p>
    <h2 id="studio-hero-title">One recording. A whole story to tell.</h2>
    <p>Bring your footage into the edit room, discover moments worth sharing, and review each frame before delivery.</p>
    <div class="hero-actions">${button('import','Import new footage','primary')}<span>Local-first · Review-led · No automatic publishing</span></div></div>
    <div class="hero-reels" aria-hidden="true"><div class="reel-card reel-left"><span>01</span><i></i></div><div class="reel-card reel-center"><span>02</span><i></i><b>PLAY / REVIEW</b></div><div class="reel-card reel-right"><span>03</span><i></i></div></div>
  </section>`;
  const heading = titleBar('Project library', meta([projects.length ? `${projects.length} local project${projects.length === 1 ? '' : 's'}` : 'Your local production workspace']));
  if (!projects.length) return heading + hero + `<section class="panel empty-studio">${empty('Start a project', 'Import authorized footage and a timestamped transcript, or use a local speech model.', button('import','Import project','primary'))}</section>`;
  const visible = projects.filter(p => state.showArchived || !p.archived);
  const archivedCount = projects.filter(p => p.archived).length;
  return heading + hero + `<section class="panel"><div class="panel-head"><h2>Recent projects</h2><div class="actions">${archivedCount ? button('toggle-archived', state.showArchived ? 'Hide archived' : `Show archived (${archivedCount})`) : ''}${button('health','Health check')}${button('shortcuts','Keyboard shortcuts')}</div></div><div class="library-table">${visible.map(p => `<div class="list-row"><div><a class="project-link" href="#desk/${p.id}">${escapeText(p.name)}</a><small>${escapeText([p.source.name, platforms[p.platform], p.updated_at ? new Date(p.updated_at).toLocaleString() : ''].filter(Boolean).join(' · '))}</small></div><div class="actions">${badge(p.archived ? 'Archived' : (statuses[p.status] || p.status), p.status === 'failed' ? 'bad' : '')}<button type="button" class="button" data-project-action="duplicate" data-project="${p.id}">Duplicate</button><button type="button" class="button" data-project-action="archive" data-project="${p.id}">${p.archived ? 'Restore' : 'Archive'}</button></div></div>`).join('') || empty('No active projects','Archived projects are hidden.')}</div></section>`;
}
function downloads(clip) {
  return ['export','srt','vtt'].map(type => `<a class="download" href="${mediaUrl(type, clip)}" download>${type === 'export' ? '↓ MP4' : type.toUpperCase()}</a>`).join('');
}
function pendingForClip(clip) {
  const pending = state.project?.caption_review_pending;
  if (!Array.isArray(pending)) return null;
  const cuts = (clip.remove_ranges || []).slice().sort((a,b) => a[0] - b[0]);
  return pending.filter(cue => {
    let start = Math.max(Number(cue.start), Number(clip.start));
    const end = Math.min(Number(cue.end), Number(clip.end));
    if (!(start < end)) return false;
    for (const [a,b] of cuts) {
      if (a > start) return true;
      start = Math.max(start, b);
      if (start >= end) return false;
    }
    return start < end;
  });
}
function exportsPage() {
  const p = state.project;
  const approved = p.candidates.filter(c => c.rendered && c.qc?.passed && c.review === 'approved');
  const deliverable = approved.filter(c => pendingForClip(c)?.length === 0);
  const awaiting = approved.length - deliverable.length;
  const history = (p.export_history || []).map(h => `<div class="list-row"><div><strong>${escapeText(h.preset)} · ${escapeText(h.profile)}</strong><small>${escapeText(new Date(h.at).toLocaleString())} · ${(h.clip_ids || []).length} clip(s) · ${escapeText((h.files || []).join(', '))}</small></div><button type="button" class="button" data-reexport="${escapeText(h.id)}" ${p.busy ? 'disabled' : ''}>Re-export</button></div>`).join('');
  return titleBar('Export center', meta([p.name, `${deliverable.length} approved for delivery`])) + `<section class="panel"><div class="panel-head"><h2>Export history</h2></div>${history || empty('No exports yet','Approved delivery downloads and re-exports are recorded here.')}</section><section class="panel"><div class="panel-head"><h2>Approved clips</h2>${deliverable.length && !awaiting ? `<a class="button dark" href="/api/projects/${p.id}/approved-delivery.zip" download="approved-clips.zip">↓ Download approved batch ZIP</a>` : ''}</div>${awaiting ? `<p class="caption-notice">${awaiting} previously approved clip${awaiting === 1 ? '' : 's'} ${awaiting === 1 ? 'needs' : 'need'} caption review before delivery. <a href="#desk/${p.id}">Open review desk</a></p>` : ''}${deliverable.length ? `<div class="export-list">${deliverable.map(c => `<div class="list-row"><div><strong dir="auto">${escapeText(c.title)}</strong><small>${clock(c.start)}–${clock(c.end)} · ${escapeText(c.editor || '')}</small></div><div class="actions">${downloads(c)}</div></div>`).join('')}</div>` : empty('No approved exports', 'Review a rendered clip and confirm its rights to unlock delivery.', `<a class="button" href="#desk/${p.id}">Open review desk</a>`)}</section>`;
}
function projectMeta(p) {
  const src = p.source;
  return meta([statuses[p.status] || p.status, src.duration ? clock(src.duration) + ' source' : '', src.dimensions?.join(' × '), src.name]);
}
function progress(p) {
  if (!p.busy && p.status !== 'processing') return '';
  const stage = typeof p.stage === 'string' ? p.stage.replaceAll('_',' ') : 'Processing';
  let value = p.progress;
  if (value && typeof value === 'object') value = 100 * Number(value.completed ?? value.done) / Number(value.total);
  const measured = typeof value === 'number' && Number.isFinite(value);
  const eta = p.eta?.eta_seconds_range ? ` · ETA ~${clock(p.eta.eta_seconds_range[0])}–${clock(p.eta.eta_seconds_range[1])} (estimate)` : '';
  return `<div class="progress" role="status"><progress ${measured ? `value="${Math.max(0, Math.min(100, value))}" max="100"` : ''}></progress>${escapeText(stage + eta)}</div>`;
}
function candidateRows() {
  const rows = state.project.candidates.map((c,i) => ({c, rank:i + 1})).filter(({c}) => state.filter === 'all' || c.review === state.filter);
  if (!rows.length) return empty('No matching candidates', state.project.candidates.length ? 'Choose another review filter.' : 'The queue fills when transcript analysis finds suitable material.');
  return rows.map(({c,rank}) => `<button type="button" class="candidate ${c.id === state.clipId ? 'selected' : ''}" data-clip="${c.id}" aria-pressed="${c.id === state.clipId}"><span class="rank">${rank}</span><span><strong dir="auto">${escapeText(c.title || c.preview)}</strong><small><span>${clock(c.start)}–${clock(c.end)}</span><span>·</span><span>${escapeText(reviews[c.review] || 'Pending review')}</span></small></span><span class="score" title="Editorial ranking points" aria-label="${escapeText(c.score)} editorial points">${escapeText(c.score)} <s>pts</s></span></button>`).join('');
}
function monitor() {
  const c = current(), p = state.project;
  const rendered = Boolean(c?.rendered && !state.sourceView);
  const length = c && rendered ? c.render?.duration ?? c.end - c.start : p.source.duration;
  const title = c?.title || p.source.name;
  const platform = rendered ? (platforms[p.platform] || p.platform).split(' · ')[0] : 'Original footage';
  return `<section class="monitor" aria-label="Video preview"><div class="monitor-head"><span>${rendered ? 'Rendered preview' : 'Source preview'}</span><span class="mono">${escapeText(platform)}</span></div><div class="cinema-stage"><div class="screen"><video id="video" preload="${rendered ? 'auto' : 'metadata'}" playsinline aria-label="${escapeText(title)}" src="${mediaUrl(rendered ? 'preview' : 'source')}?v=${state.version}"></video></div></div><div class="transport"><button class="icon-button" data-action="play" aria-label="Play preview" id="play-toggle">▶</button><input id="scrub" type="range" min="0" max="${Number(length) || 0}" step="0.001" value="0" aria-label="Preview timeline"><span class="mono"><time id="elapsed">0:00</time> / ${clock(length)}</span><button class="icon-button" data-action="full" aria-label="Full screen preview">⛶</button></div><div class="monitor-actions"><button type="button" class="button ambient-switch" data-action="ambient" aria-label="Toggle cinematic video backdrop" aria-pressed="false">Ambient video: Off</button>
    ${c?.rendered ? button('compare',rendered ? 'View source' : 'View render') : ''}
    ${c && !rendered ? button('mark-in','Set In')+button('mark-out','Set Out') : ''}
    ${!p.proxy_ready ? button('proxy','Build browser preview','',p.busy) : ''}
  </div><div class="monitor-foot"><strong dir="auto">${escapeText(title)}</strong><span>${c ? `${clock(c.start)}–${clock(c.end)}` : 'Full source'}</span></div></section>`;
}
function desk() {
  const p = state.project;
  const disabled = p.busy;
  const actions = p.candidates.length ? button('batch','Render batch','dark',disabled) : button('resume',p.status === 'failed' || p.status === 'processing' ? 'Resume processing' : 'Analyze source','dark',disabled);
  return titleBar(p.name, projectMeta(p), actions) + (p.error ? `<div role="alert" class="error-banner">${escapeText(p.error)}</div>` : '') + progress(p) + `<div class="studio-grid">${monitor()}<section class="panel queue"><div class="panel-head"><h2>Candidates <span class="count">${p.candidates.length}</span></h2><select class="compact" id="filter" aria-label="Filter candidates">${options({all:'All decisions', ...reviews}, state.filter)}</select></div><div class="candidate-list" id="candidates">${candidateRows()}</div></section></div><section class="panel timeline-panel" id="timeline-editor" aria-label="Selection timeline">${timeline()}</section><section class="panel inspector"><div class="tabs" role="group" aria-label="Inspector views">${Object.entries(tabNames).map(([k,v]) => `<button data-tab="${k}" aria-pressed="${k === state.tab}">${v}</button>`).join('')}</div><div class="tab-body" id="tab-body"></div></section>`;
}
function timingSnapshot(clip) {
  return {start:Number(clip.start), end:Number(clip.end),
    remove_ranges:(clip.remove_ranges || []).map(pair => pair.map(Number)),
    punch_ins:(clip.punch_ins || []).map(item => ({start:Number(item.start),end:Number(item.end),scale:Number(item.scale)}))};
}
function projectHistoryCounts(projectId) {
  const history = state.editHistory;
  return history?.projectId === projectId ? history : {undo_count:0, redo_count:0};
}
function sameTiming(a,b) { return JSON.stringify(a) === JSON.stringify(b); }
function timelineRect(clip, start, end, cls, label) {
  const left = Math.max(Number(clip.start),Number(start));
  const right = Math.min(Number(clip.end),Number(end));
  if (!Number.isFinite(left) || !Number.isFinite(right) || left >= right) return '';
  const span = clip.end - clip.start;
  const x = 1000 * (left - clip.start) / span, width = 1000 * (right - left) / span;
  return `<rect x="${x.toFixed(2)}" y="2" width="${width.toFixed(2)}" height="20" class="${cls}"><title>${escapeText(label)}</title></rect>`;
}
function timeline() {
  const c = current(), p = state.project;
  if (!c) return empty('No selection timeline','Select a candidate to inspect its source timing.');
  const h = projectHistoryCounts(p.id), draft = state.cutDraft || {};
  const cues = (p.segments || []).filter(s => s.start < c.end && s.end > c.start);
  const rendered = Boolean(c.rendered && !state.sourceView);
  const removals = (c.remove_ranges || []).map(([a,b]) => timelineRect(c,a,b,'timeline-cut',`Removed ${a}–${b} seconds`)).join('');
  const captions = cues.slice(0,400).map(s => timelineRect(c,s.start,s.end,'timeline-caption',`${s.start}–${s.end}: ${s.text}`)).join('');
  const zooms = (c.punch_ins || []).map(z => timelineRect(c,z.start,z.end,'timeline-zoom',`${z.scale}× zoom, ${z.start}–${z.end} seconds`)).join('');
  const lane = (name, contents) => `<div class="timeline-row"><span>${name}</span><svg viewBox="0 0 1000 24" preserveAspectRatio="none" aria-hidden="true"><rect width="1000" height="24" rx="3" class="timeline-base"/>${contents}<rect class="timeline-playhead" x="0" y="0" width="4" height="24" rx="1"/></svg></div>`;
  return `<div class="timeline-head"><div><h2>Selection timeline</h2><p class="hint">Source seconds · ${Number(c.start).toFixed(3)}–${Number(c.end).toFixed(3)}</p></div><div class="actions">${button('timing-undo','Undo last edit','',p.busy || !h.undo_count)}${button('timing-redo','Redo edit','',p.busy || !h.redo_count)}</div></div>
    <div class="timeline-tracks ${rendered ? '' : 'can-seek'}" role="img" aria-label="Video and audio selection with ${c.remove_ranges?.length || 0} removed intervals, ${cues.length} caption cues and ${c.punch_ins?.length || 0} punch-in${c.punch_ins?.length === 1 ? '' : 's'}">
      ${lane('Video + audio',`<rect x="0" y="2" width="1000" height="20" class="timeline-media"/>${removals}`)}
      ${lane('Captions',captions)}${lane('Punch-ins',zooms)}
    </div>
    ${cues.length > 400 ? '<p class="hint">The first 400 overlapping caption cues are shown.</p>' : ''}
    <label class="timeline-seek">Seek within selection <input id="timeline-scrub" type="range" min="${Number(c.start)}" max="${Number(c.end)}" step="0.001" value="${Number(c.start)}" aria-label="Seek within source selection" ${rendered ? 'disabled' : ''}><output id="timeline-position">${Number(c.start).toFixed(3)} s</output></label>
    ${rendered ? '<p class="hint">Choose View source to seek the original selection.</p>' : ''}
    <form id="timeline-cut-form" class="timeline-cut-form"><div><strong>Remove reviewed interval</strong><p class="hint">Listen first. Removing a source interval closes the gap in the rendered clip.</p></div>
      <label>Cut start (s)<input name="start" type="number" step="0.001" min="${Number(c.start)}" max="${Number(c.end)}" required value="${escapeText(draft.start ?? '')}"></label>
      ${button('cut-mark-start','Mark start')}
      <label>Cut end (s)<input name="end" type="number" step="0.001" min="${Number(c.start)}" max="${Number(c.end)}" required value="${escapeText(draft.end ?? '')}"></label>
      ${button('cut-mark-end','Mark end')}
      <button class="button dark" ${p.busy ? 'disabled' : ''}>Remove interval</button>
    </form><p class="hint timeline-note">Changing clip boundaries clears reviewed cuts and punch-ins. Timing changes require a new render and approval. This timeline shows your selection, caption cues and punch-ins. Use Project edit history to undo saved edits across the Studio and connected agents.</p>`;
}
function drawTimeline() {
  const target = $('#timeline-editor');
  if (target) { target.innerHTML = timeline(); syncTimelinePosition(); }
}
function syncTimelinePosition() {
  const c = current(), video = $('#video'), slider = $('#timeline-scrub'), position = $('#timeline-position');
  if (!c || !video || !slider || !position) return;
  const rendered = Boolean(c.rendered && !state.sourceView);
  const sourceTime = rendered ? mapPlayhead(c,video.currentTime,true) : video.currentTime;
  if (!Number.isFinite(sourceTime)) return;
  slider.value = sourceTime;
  position.textContent = sourceTime.toFixed(3) + ' s';
  const span = Math.max(0.001, Number(c.end) - Number(c.start));
  const pct = Math.max(0, Math.min(996, 1000 * (sourceTime - Number(c.start)) / span)).toFixed(2);
  for (const head of document.querySelectorAll('.timeline-playhead')) {
    head.setAttribute('x', pct);
  }
}
function details() {
  const c = current();
  if (!c) return empty('No clip selected','Select a candidate once analysis finishes.');
  const warnings = (c.render?.warnings || []).map(w => `<p class="caption-notice">${escapeText(w)}</p>`).join('');
  return `<div class="detail-grid"><form id="details-form"><div class="form-grid">${formField('Clip title', `<input name="title" required maxlength="160" value="${escapeText(c.title)}" dir="auto">`, true)}${formField('Start (source seconds)',`<input name="start" type="number" step="0.001" min="0" required value="${Number(c.start)}">`)}${formField('End (source seconds)',`<input name="end" type="number" step="0.001" min="0.01" required value="${Number(c.end)}">`)}${formField('Description',`<textarea name="description" rows="2" dir="auto">${escapeText(c.description)}</textarea>`,true)}${formField('Call to action',`<input name="cta" value="${escapeText(c.cta)}" dir="auto">`,true)}</div><div class="form-footer"><button class="button dark" ${state.project.busy ? 'disabled' : ''}>Save clip edits</button>${button('cut-dialog','Review pause and filler cuts','',state.project.busy)}${button('punch-dialog','Edit punch-ins','',state.project.busy)}${button('edit-history','Project edit history','',state.project.busy)}${button('render-one','Render this clip','',state.project.busy)}</div></form><aside><h3>Selection rationale</h3><p class="hint">${c.selection_edited ? 'Original selection score' : 'Editorial score'} · ${escapeText(c.score)} points</p>${c.render_error ? `<p class="error-banner">${escapeText(c.render_error)}</p>` : ''}${warnings}${c.render?.framing_reason ? `<p class="hint">${escapeText(c.render.framing_reason)}</p>` : ''}${c.render?.encoder ? `<p class="hint">Encoder · ${escapeText(c.render.encoder)}${c.render.encoder_requested && c.render.encoder_requested !== c.render.encoder ? ` (requested ${escapeText(c.render.encoder_requested)})` : ''}</p>` : ''}<ul class="rationale">${(Array.isArray(c.rationale) ? c.rationale : [c.rationale]).filter(Boolean).map(reason => `<li>${escapeText(reason)}</li>`).join('')}</ul>${(state.project.edits || []).some(e => e.candidate === c.id) ? `<details><summary>Selection edit history</summary><ul class="rationale">${state.project.edits.filter(e => e.candidate === c.id).slice(-6).reverse().map(e => `<li>${escapeText(new Date(e.at).toLocaleString())} · ${escapeText(e.fields.map(x => x.replaceAll('_',' ')).join(', '))}</li>`).join('')}</ul></details>` : ''}</aside></div>`;
}
async function openProjectHistory() {
  if (!state.project) return;
  const projectId = state.project.id;
  const summary = await api(`/api/projects/${projectId}/edit-history`);
  if (state.project?.id !== projectId) return;
  state.editHistory = {projectId, ...summary};
  const undoDisabled = !summary.undo_count || state.project.busy;
  const redoDisabled = !summary.redo_count || state.project.busy;
  const latest = summary.latest_undo;
  const latestText = latest
    ? `<p class="hint">Latest saved edit · ${escapeText(new Date(latest.at).toLocaleString())} · ${escapeText((latest.fields || []).map(x => x.replaceAll('_',' ')).join(', '))}</p>`
    : '<p class="hint">No saved edits yet. The next saved project change starts the history.</p>';
  openDialog('Project edit history',
    `<p class="hint">${summary.undo_count} undo step(s) · ${summary.redo_count} redo step(s) · maximum depth ${summary.maximum_depth}</p>
    ${latestText}
    <div class="actions">${button('project-history-undo','Undo last saved edit','danger',undoDisabled)}${button('project-history-redo','Redo saved edit','',redoDisabled)}</div>
    <p class="hint">History is shared with connected editing agents and stored locally. Undo/redo restores editorial project state only. It clears rendered output validity, technical QC, caption review and delivery approval; review and render again before delivery. Existing source media is not modified.</p>`);
}
async function restoreProjectHistory(direction, options={}) {
  const projectId = state.project?.id;
  if (!projectId) return;
  let history = state.editHistory;
  if (!history || history.projectId !== projectId) {
    const summary = await api('/api/projects/' + projectId + '/edit-history');
    if (state.project?.id !== projectId) return;
    history = {projectId, ...summary};
    state.editHistory = history;
  }
  const count = direction === 'undo' ? history.undo_count : history.redo_count;
  if (!count) {
    notice(direction === 'undo' ? 'Nothing to undo in this project.' : 'Nothing to redo in this project.');
    return;
  }
  if (state.busy || state.project.busy) return;
  state.busy = true;
  let result;
  try {
    result = await api('/api/projects/' + projectId + '/edit-history/' + direction, {
      confirm:true, revision:history.revision,
    });
  } catch (error) {
    const stale = /changed since history inspection/i.test(error.message);
    if (stale && state.project?.id === projectId) {
      state.busy = false;
      await refresh();
      throw new Error('Project changed since history inspection. The latest revision is now shown; review it before retrying.');
    }
    throw error;
  } finally {
    state.busy = false;
  }
  if (state.project?.id !== projectId) return;
  if ($('#dialog').open) closeDialog();
  state.editHistory = null;
  state.cutDraft = null;
  await refresh();
  notice(options.successMessage || result.note ||
    ('Project edit ' + direction + ' complete. Review and rerender before delivery.'));
}

function transcriptList() {
  const all = state.project.segments;
  const query = state.query.toLocaleLowerCase();
  const hits = all.map((segment,i) => ({segment,i})).filter(({segment}) => String(segment.text).toLocaleLowerCase().includes(query));
  const size = 16;
  const last = Math.max(0,Math.ceil(hits.length / size) - 1);
  state.page = Math.min(last, state.page);
  const rows = hits.slice(state.page * size, (state.page + 1) * size);
  const pending = state.project.caption_review_pending;
  const required = new Set((pending || []).map(item => item.index));
  return `<p class="hint">${hits.length} ${query ? 'matching' : 'timestamped'} cue${hits.length === 1 ? '' : 's'}. Listen to each flagged cue before marking it reviewed.</p>${rows.map(({segment:s,i}) => `<div class="cue"><button class="link" data-seek="${i}" title="Play source from this cue"><time>${clock(s.start)}</time></button><p dir="auto">${escapeText(s.speaker ? s.speaker + ' · ' : '')}${escapeText(s.text)}</p><div class="cue-actions"><button class="link" data-edit-cue="${i}" aria-label="Edit cue at ${clock(s.start)}">Edit</button>${Array.isArray(pending) ? required.has(i) ? `<button class="link" data-review-cue="${i}" aria-label="Review caption at ${clock(s.start)}" ${state.project.busy ? 'disabled' : ''}>Review</button>` : '<small>Reviewed</small>' : '<small>Review status unavailable</small>'}</div></div>`).join('')}${!hits.length ? empty('No cues found', query ? 'Try another search term.' : 'Import or transcribe the source to edit timed captions.') : ''}${last > 0 ? `<div class="pages">${button('previous','Previous','',state.page === 0)}<small>Page ${state.page + 1} of ${last + 1}</small>${button('next','Next','',state.page === last)}</div>` : ''}`;
}
function captions() {
  return `<div class="transcript-tools"><h3>Source transcript</h3><input id="search" class="search" type="search" placeholder="Search transcript" aria-label="Search transcript" value="${escapeText(state.query)}"></div><div id="transcript-list">${transcriptList()}</div>`;
}
function creativeReview() {
  const c = current(), p = state.project;
  if (!c) return empty('No clip selected', 'Select a candidate to review its source material.');
  const pack = state.creative?.candidate_id === c.id ? state.creative : null;
  const proposal = state.proposal?.candidate_id === c.id ? state.proposal : null;
  const hook = pack?.hook_source;
  const quotes = (pack?.quote_bank || []).map(q => '<li><strong>'+clock(q.start)+'–'+clock(q.end)+'</strong> · <span dir="auto">'+escapeText(q.verbatim)+'</span>'+(q.speaker ? ' <small>('+escapeText(q.speaker)+')</small>' : '')+'</li>').join('');
  const warnings = (pack?.warnings || []).map(w => '<li>'+escapeText(w)+'</li>').join('');
  const skillChecks = (pack?.editorial_skill_review?.checks || []).map(check => '<li><strong>'+escapeText(check.label)+'</strong> · '+escapeText(String(check.status).replace(/_/g, ' '))+'<p class="hint">'+escapeText(check.detail)+'</p></li>').join('');
  const momentMatches = (state.moments?.matches || []).map((m,i) =>
    '<li><strong>'+clock(m.start)+'–'+clock(m.end)+'</strong> · <span dir="auto">'+escapeText(m.verbatim)+'</span>'
    + '<p class="hint">Matched: '+escapeText(m.matched_terms.join(', '))+' · source token match '+escapeText(m.match_score)+'/100 (not viral score)'+'</p>'
    + '<div class="actions">'+button('moment-seek','Play source').replace('data-action="moment-seek"','data-action="moment-seek" data-moment="'+i+'"')
    +button('moment-preview','Preview clip boundaries','dark',p.busy).replace('data-action="moment-preview"','data-action="moment-preview" data-moment="'+i+'"')+'</div></li>').join('');
  const visual = state.visual?.candidate_id === c.id ? state.visual : null;
  const sceneList = (visual?.scene_boundaries || []).map(t => '<li>'+clock(t)+' · <span class="hint">Frame-change suggestion only</span></li>').join('');
  return '<div class="review-block"><h3>Source-grounded creative review</h3>'
    + '<p class="hint">Offline, editable suggestions only. No cloud AI, automatic edits or publishing.</p>'
    + button('creative-refresh', pack ? 'Refresh source analysis' : 'Analyze this clip', 'dark', p.busy)
    + '<form id="moment-form" class="review-block"><label class="field wide">Find moments by subject or exact quote'
    + '<input name="query" maxlength="220" minlength="2" required placeholder="e.g. biggest customer mistake / غلطة العميل" dir="auto" value="'+escapeText(state.momentQuery)+'">'
    + '<small class="hint">Offline word/phrase matching of real transcript only; no visual/sentiment AI or invented dialogue.</small></label>'
    + '<button class="button dark" type="submit" '+(p.busy ? 'disabled' : '')+'>Find source moments</button></form>'
    + (state.moments ? '<section class="panel"><h3>Found source moments</h3>'
      + (momentMatches ? '<ul class="rationale">'+momentMatches+'</ul>' : '<p class="hint">No matching contiguous moments; try a different source word.</p>')
      + '</section>' : '')
    + button('visual-refresh','Analyze visual scene changes','dark',p.busy)
    + (visual ? '<section class="panel"><h3>Visual transitions in selected clip</h3>'
      + (sceneList ? '<ul class="rationale">'+sceneList+'</ul>' : '<p class="hint">No strong frame changes detected at sampled rate.</p>')
      + '<p class="hint">'+escapeText(visual.warning)+'</p></section>' : '')
    + (pack ? '<section class="panel"><h3>Suggested opening hook</h3><p dir="auto">'
      + (hook ? escapeText(hook.verbatim) : 'No complete source quote found; choose a hook manually.')+'</p>'
      + (hook ? '<small class="hint">Source: '+clock(hook.start)+'–'+clock(hook.end)+'. Editorial suggestion only.</small>' : '')
      + '<h3>Verbatim quote bank</h3>'+(quotes ? '<ul class="rationale">'+quotes+'</ul>' : '<p class="hint">No suitable quotes found.</p>')
      + '<h3>Manual editorial checks</h3>'+(warnings ? '<ul class="rationale">'+warnings+'</ul>' : '<p class="hint">Still review story, facts, audio and caption quality.</p>')
      + (pack.editorial_skill_review ? '<section class="skill-evidence"><h3>Editorial skill checks</h3><p class="hint">Offline structural evidence, not a virality score. Visual quality, rights and final output always require human review.</p><ul class="rationale">'+skillChecks+'</ul></section>' : '')
      + (pack.possible_profanity.length ? '<p class="hint">Review words: '+escapeText(pack.possible_profanity.join(', '))+'</p>' : '')
      + '</section>' : '')
    + '<form id="creative-form"><label class="field wide">Preview an edit instruction'
    + '<textarea rows="3" name="instruction" maxlength="1000" required placeholder="start 00:05; end 00:38; title: A useful lesson"></textarea>'
    + '<small class="hint">Supported: start, end, title:, cta:, remove X to Y. Separate commands with semicolons. Structured editing, not generative AI.</small></label>'
    + '<div class="form-footer"><button class="button dark" type="submit" '+(p.busy ? 'disabled' : '')+'>Preview safe edit</button></div></form>'
    + (proposal ? '<section class="panel"><h3>Edit preview — not applied</h3><pre class="hint">'+escapeText(JSON.stringify(proposal.proposed_updates,null,2))+'</pre>'
      + '<p class="hint">Edits require rerendering and review before delivery.</p>'
      + button('apply-proposal','Apply reviewed edits','primary',p.busy)+'</section>' : '')
    + '</div>';
}

function settings() {
  const p = state.project, brand = p.brand || {};
  const fonts = Object.fromEntries(['DejaVu Sans','DejaVu Serif','Liberation Sans','Noto Sans Arabic'].map(f => [f,f]));
  const speakerLabels = [...new Set((p.segments || []).map(cue =>
    typeof cue.speaker === 'string' ? cue.speaker.trim() : '').filter(Boolean))].slice(0,16);
  // Sixteen distinct colors; the full palette stays above 4.5:1 against every built-in caption panel.
  const speakerDefaults = ['#56B4E9','#E69F00','#009E73','#CC79A7','#F0E442','#6FC4F5','#5CD4B0','#D6B3FF',
    '#F4A261','#E76F51','#E9C46A','#B8D8BA','#A8DADC','#F4A6C1','#CDB4DB','#FFC8A2'];
  const speakerColors = brand.speaker_colors || {};
  const speakerPaletteField = speakerLabels.length
    ? `<section class="speaker-palette wide" aria-labelledby="speaker-colors-heading">
        <div><h3 id="speaker-colors-heading">Speaker caption colors</h3>
        <p class="hint">Choose a distinct caption color for each labeled speaker. Mixed-speaker overlaps stay neutral for readability.</p></div>
        <div class="speaker-color-grid">${speakerLabels.map((speaker,index) =>
          `<label class="speaker-color-row"><span>${escapeText(speaker)}</span>
          <input type="color" data-speaker-color="${escapeText(speaker)}"
            value="${escapeText(speakerColors[speaker] || speakerDefaults[index % speakerDefaults.length])}"
            aria-label="Caption color for ${escapeText(speaker)}"></label>`).join('')}</div>
      </section>`
    : '<p class="hint wide">Add speaker labels to transcript cues to configure individual caption colors.</p>';
  return `<form id="settings-form"><div class="form-grid">${formField('Editing style',`<select name="style">${options(styles,p.style)}</select>`)}${formField('Export format',`<select name="platform">${options(platforms,p.platform)}</select>`)}${formField('Canvas resolution',`<select name="resolution">${options({720:'720p',1080:'1080p',2160:'4K · source-supported'},p.resolution || 1080)}</select>`)}${formField('Framing',`<select name="framing">${options({contain:'Keep the full frame',crop:'Center crop',faces:'Face-guided crop',speaker:'Follow labeled speakers',split:'Two-speaker layout'},p.framing || 'contain')}</select>`)}${formField('Video encoder',`<select name="encoder">${options({auto:'Auto · CPU',cpu:'CPU · libx264',qsv:'Intel Quick Sync',nvenc:'NVIDIA NVENC',videotoolbox:'Apple VideoToolbox'},p.encoder || 'auto')}</select><small class="hint">Explicit hardware choices are compared with a short synthetic CPU encode. Failures fall back to CPU; benchmark representative footage on this computer.</small>`,true)}${formField('Caption font',`<select name="font"><option value="">Style default</option>${options(fonts,brand.font)}</select>`)}${formField('Brand accent',`<input name="accent" placeholder="#A4DC66" maxlength="7" pattern="#[0-9A-Fa-f]{6}" value="${escapeText(brand.accent)}">`)}${formField('Caption text color',`<input name="text" placeholder="Style default" maxlength="7" pattern="#[0-9A-Fa-f]{6}" value="${escapeText(brand.text)}">`)}${formField('Fill color',`<input name="background" placeholder="Style default" maxlength="7" pattern="#[0-9A-Fa-f]{6}" value="${escapeText(brand.background)}">`)}${speakerPaletteField}${formField('Speaker positions',`<input name="positions" placeholder='{"Host":0.28,"Guest":0.72}' value="${escapeText(Object.keys(p.speaker_positions || {}).length ? JSON.stringify(p.speaker_positions) : '')}"><small class="hint">Use transcript speaker labels and horizontal positions from 0 to 1.</small>`,true)}<label class="check"><input type="checkbox" name="cleanup" ${p.cleanup ? 'checked' : ''}> Reduce background noise</label><label class="check"><input type="checkbox" name="push_in" ${p.push_in ? 'checked' : ''}> Add a gentle push-in</label></div><div class="form-footer"><button class="button dark" ${p.busy ? 'disabled' : ''}>Save render settings</button><small class="hint">Changed settings require a new render and review.</small></div></form><div class="form-footer">${button('purge','Delete local project','danger',p.busy)}</div>`;
}
function review() {
  const c = current();
  if (!c) return empty('No clip selected','Select a candidate to begin editorial review.');
  const passed = c.qc?.passed === true;
  const checks = c.qc?.checks || {};
  const failed = Array.isArray(checks) ? checks.filter(v => v?.passed === false).map(v => v.name || v.id) : Object.entries(checks).filter(([,v]) => v === false || v?.passed === false).map(([k]) => k);
  const pending = pendingForClip(c), needsReview = pending === null || pending.length > 0;
  const cueList = (pending || []).slice(0,40).map(item => {
    const cue = state.project.segments[item.index];
    return `<li><span>${clock(item.start)}–${clock(item.end)}</span> <span dir="auto">${escapeText(cue?.text)}</span><button type="button" class="link" data-review-cue="${item.index}" aria-label="Review caption at ${clock(item.start)}" ${state.project.busy ? 'disabled' : ''}>Review caption</button></li>`;
  }).join('');
  const captionStatus = pending === null ? 'Caption review status is unavailable. Refresh before approving.' : pending.length ? `${pending.length} caption${pending.length === 1 ? '' : 's'} in this clip ${pending.length === 1 ? 'needs' : 'need'} individual review.` : 'No captions in this clip need individual review.';
  const approvalLabel = c.review === 'approved' && needsReview ? 'Approval requires caption review' : reviews[c.review] || reviews.pending;
  return `<div class="review-block"><div class="inline">${badge(approvalLabel, c.review === 'approved' && !needsReview ? 'good' : c.review === 'rejected' ? 'bad' : 'warn')}${badge(passed ? 'Technical QC passed' : c.qc ? 'Technical QC needs attention' : 'Awaiting render QC', passed ? 'good' : 'warn')}</div>${failed.length ? `<p class="hint">Flagged checks · ${escapeText(failed.join(', '))}</p>` : ''}${(c.render?.warnings || []).map(w => `<p class="caption-notice">${escapeText(w)}</p>`).join('')}<section class="caption-review-list"><h3>Caption review</h3><p class="hint">${escapeText(captionStatus)}</p>${cueList ? `<ul>${cueList}</ul>` : ''}${pending?.length > 40 ? '<p class="hint">Showing the first 40 pending captions.</p>' : ''}</section><p class="hint">Check the story, subject framing, caption accuracy, lip sync and asset permissions before approval.</p><form id="review-form" class="review-block">${formField('Editor',`<input name="editor" maxlength="100" placeholder="Editor name" required value="${escapeText(c.editor)}">`)}<label class="check"><input type="checkbox" name="rights"> I have reviewed this exact render and confirm editorial approval and media rights.</label><div class="actions"><button class="button" name="decision" value="assigned">Assign editor</button><button class="button danger" name="decision" value="rejected">Reject clip</button><button class="button primary" name="decision" value="approved" ${needsReview || !passed || !c.rendered || state.project.busy ? 'disabled' : ''}>Approve for delivery</button></div></form>${c.review === 'approved' && passed && c.rendered && !needsReview ? `<div class="actions">${downloads(c)}</div>` : ''}</div>`;
}
function drawTab() {
  const area = $('#tab-body');
  if (!area) return;
  for (const tab of document.querySelectorAll('[data-tab]')) tab.setAttribute('aria-pressed', String(tab.dataset.tab === state.tab));
  area.innerHTML = ({details,captions,creative:creativeReview,tools:toolsPanel,settings,review})[state.tab]();
}
/* ClipOps 3D depth: UI-only, no media manipulation and no network. */
const DEPTH_QUERY = '(min-width: 901px) and (hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)';
let depthEnabled = true;
try { depthEnabled = localStorage.getItem('clipops-depth-motion') !== 'off'; }
catch { /* Private mode works without persistent settings. */ }

function depthAllowed() {
  return window.matchMedia(DEPTH_QUERY).matches && !navigator.connection?.saveData;
}
function syncDepth() {
  const active = Boolean(depthEnabled && depthAllowed() && !document.hidden);
  document.documentElement.classList.toggle('depth-on', active);
  const toggle = document.querySelector('[data-action="depth"]');
  if (toggle) {
    toggle.disabled = !depthAllowed();
    toggle.setAttribute('aria-pressed', String(active));
    toggle.setAttribute('aria-label', active ? 'Disable 3D depth motion' : 'Enable 3D depth motion');
    toggle.title = !depthAllowed()
      ? '3D depth is disabled for touch, compact screens, data saving, or reduced-motion preferences.'
      : 'Decorative depth only. Original footage, timing and exports are unchanged.';
  }
  if (window.__clipopsCosmos) {
    if (active) window.__clipopsCosmos.start();
    else window.__clipopsCosmos.stop();
  }
}
function initCosmos3D() {
  const canvas = document.getElementById('cosmos-stage');
  if (!canvas || !canvas.getContext) return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const particles = Array.from({length:86}, (_, i) => ({
    x:(Math.abs(Math.sin(i * 12.9898) * 43758.5453) % 1) * 2 - 1,
    y:(Math.abs(Math.sin(i * 78.233) * 19341.1234) % 1) * 2 - 1,
    z:(i + 1) / 86,
    hue:[268,284,296,252,276][i % 5],
    size:1.1 + (i % 4) * 0.55
  }));
  const orbs = [
    {x:0.22,y:0.25,r:0.38,hue:270,phase:0.3,speed:0.00028},
    {x:0.78,y:0.22,r:0.34,hue:295,phase:2.1,speed:0.00022},
    {x:0.52,y:0.78,r:0.42,hue:258,phase:4.2,speed:0.00019}
  ];
  const pulses = [];
  const state3d = {running:false, frames:0, pulses:0, raf:0, pointerX:0, pointerY:0, camX:0, camY:0, last:0};
  let width = 1, height = 1, dpr = 1;
  function resize() {
    dpr = Math.min(2, window.devicePixelRatio || 1);
    width = Math.max(1, window.innerWidth);
    height = Math.max(1, window.innerHeight);
    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  function drawFrame(now) {
    if (!state3d.running) return;
    const dt = state3d.last ? Math.min(0.06, (now - state3d.last) / 1000) : 0.016;
    state3d.last = now;
    state3d.frames += 1;
    state3d.camX += (state3d.pointerX - state3d.camX) * 0.06;
    state3d.camY += (state3d.pointerY - state3d.camY) * 0.06;
    const video = document.getElementById('video');
    const playingBoost = video && !video.paused ? 1.8 : 1.0;

    ctx.clearRect(0, 0, width, height);
    for (const orb of orbs) {
      const ox = (orb.x + Math.sin(now * orb.speed + orb.phase) * 0.08 - state3d.camX * 0.03) * width;
      const oy = (orb.y + Math.cos(now * orb.speed * 0.8 + orb.phase) * 0.06 - state3d.camY * 0.03) * height;
      const rad = Math.min(width, height) * orb.r;
      const grad = ctx.createRadialGradient(ox, oy, 0, ox, oy, rad);
      grad.addColorStop(0, `hsla(${orb.hue},90%,66%,0.26)`);
      grad.addColorStop(0.55, `hsla(${orb.hue},82%,48%,0.10)`);
      grad.addColorStop(1, 'hsla(270,80%,20%,0)');
      ctx.fillStyle = grad;
      ctx.beginPath(); ctx.arc(ox, oy, rad, 0, Math.PI * 2); ctx.fill();
    }
    const horizon = height * 0.62 - state3d.camY * 18;
    const vanishX = width * 0.5 - state3d.camX * 42;
    ctx.strokeStyle = 'rgba(192,132,252,0.28)';
    ctx.lineWidth = 1.1;
    const scroll = ((now * 0.00018 * playingBoost) % 1);
    for (let i = 1; i <= 10; i++) {
      const depth = (i - 1 + scroll) / 10;
      const y = horizon + Math.pow(depth, 2.2) * (height - horizon + 40);
      ctx.globalAlpha = 0.22 + depth * 0.24;
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(width, y); ctx.stroke();
    }
    for (let i = -7; i <= 7; i++) {
      ctx.globalAlpha = 0.24;
      ctx.beginPath();
      ctx.moveTo(vanishX + i * 28, horizon);
      ctx.lineTo(vanishX + i * 210, height + 20);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
    const projected = [];
    const mx = (state3d.pointerX * 0.5 + 0.5) * width;
    const my = (state3d.pointerY * 0.5 + 0.5) * height;
    for (const p of particles) {
      p.z -= dt * 0.055 * playingBoost;
      if (p.z <= 0.04) p.z = 1.0;
      const inv = 1 / (p.z * 1.15 + 0.15);
      const sx = width * 0.5 + (p.x - state3d.camX * 0.22) * width * 0.52 * inv;
      const sy = height * 0.5 + (p.y - state3d.camY * 0.18) * height * 0.5 * inv;
      if (sx < -60 || sx > width + 60 || sy < -60 || sy > height + 60) continue;
      const alpha = Math.max(0.18, Math.min(0.95, (1 - p.z) * 1.05));
      const r = Math.min(5.2, p.size * inv * 0.88);
      projected.push({sx, sy, alpha, hue:p.hue, r});
    }
    ctx.lineWidth = 1.0;
    for (let i = 0; i < projected.length; i++) {
      const a = projected[i];
      const nearMouse = Math.hypot(a.sx - mx, a.sy - my) < 260;
      if (nearMouse) {
        ctx.strokeStyle = `rgba(232,121,249,${(a.alpha * 0.42).toFixed(3)})`;
        ctx.beginPath(); ctx.moveTo(a.sx, a.sy); ctx.lineTo(mx, my); ctx.stroke();
      }
      for (let j = i + 1; j < projected.length; j++) {
        const b = projected[j];
        const dist = Math.hypot(a.sx - b.sx, a.sy - b.sy);
        if (dist < 132) {
          ctx.strokeStyle = `rgba(192,132,252,${((1 - dist / 132) * 0.30 * Math.min(a.alpha, b.alpha)).toFixed(3)})`;
          ctx.beginPath(); ctx.moveTo(a.sx, a.sy); ctx.lineTo(b.sx, b.sy); ctx.stroke();
        }
      }
      ctx.fillStyle = `hsla(${a.hue},95%,86%,${a.alpha.toFixed(3)})`;
      ctx.beginPath(); ctx.arc(a.sx, a.sy, a.r, 0, Math.PI * 2); ctx.fill();
    }
    for (let i = pulses.length - 1; i >= 0; i--) {
      const ring = pulses[i];
      ring.age += dt;
      if (ring.age > 0.95) { pulses.splice(i, 1); continue; }
      const prog = ring.age / 0.95;
      const rad = 18 + prog * 260;
      ctx.strokeStyle = `rgba(216,180,254,${((1 - prog) * 0.55).toFixed(3)})`;
      ctx.lineWidth = 2.2 * (1 - prog * 0.6);
      ctx.beginPath(); ctx.arc(ring.x, ring.y, rad, 0, Math.PI * 2); ctx.stroke();
    }
    state3d.raf = requestAnimationFrame(drawFrame);
  }
  window.addEventListener('resize', () => { if (state3d.running) resize(); }, {passive:true});
  document.addEventListener('pointermove', event => {
    if (!state3d.running) return;
    state3d.pointerX = Math.max(-1, Math.min(1, (event.clientX / width) * 2 - 1));
    state3d.pointerY = Math.max(-1, Math.min(1, (event.clientY / height) * 2 - 1));
  }, {passive:true});
  document.addEventListener('pointerdown', event => {
    if (!state3d.running) return;
    state3d.pulses += 1;
    pulses.push({x:event.clientX, y:event.clientY, age:0});
    if (pulses.length > 6) pulses.shift();
  }, {passive:true});
  window.__clipopsCosmos = {
    get running() { return state3d.running; },
    get frames() { return state3d.frames; },
    get pulses() { return state3d.pulses; },
    pulse(x, y) { state3d.pulses += 1; pulses.push({x, y, age:0}); },
    start() {
      if (state3d.running) return;
      resize();
      state3d.running = true; state3d.last = 0;
      state3d.raf = requestAnimationFrame(drawFrame);
    },
    stop() {
      state3d.running = false;
      if (state3d.raf) cancelAnimationFrame(state3d.raf);
      state3d.raf = 0;
      pulses.length = 0;
      ctx.clearRect(0, 0, width, height);
    }
  };
}
initCosmos3D();
let depthFrame = null, pendingDepth = null;
document.addEventListener('pointermove', event => {
  if (!document.documentElement.classList.contains('depth-on') || !(event.target instanceof Element)) return;
  const hero = event.target.closest('.library-hero');
  const card = event.target.closest('.tool-button, .candidate, .publish-target');
  if (!hero && !card) return;
  pendingDepth = {hero, card, x:event.clientX, y:event.clientY};
  if (depthFrame !== null) return;
  depthFrame = requestAnimationFrame(() => {
    depthFrame = null;
    const point = pendingDepth;
    if (!point) return;
    if (point.hero && point.hero.isConnected) {
      const bounds = point.hero.getBoundingClientRect();
      if (bounds.width && bounds.height) {
        const x = Math.max(-1, Math.min(1, 2 * (point.x - bounds.left) / bounds.width - 1));
        const y = Math.max(-1, Math.min(1, 2 * (point.y - bounds.top) / bounds.height - 1));
        point.hero.style.setProperty('--depth-ry', (x * 8).toFixed(2) + 'deg');
        point.hero.style.setProperty('--depth-rx', (-y * 5).toFixed(2) + 'deg');
      }
    }
    if (point.card && point.card.isConnected) {
      const rect = point.card.getBoundingClientRect();
      if (rect.width && rect.height) {
        const rx = point.x - rect.left;
        const ry = point.y - rect.top;
        point.card.style.setProperty('--spot-x', rx.toFixed(1) + 'px');
        point.card.style.setProperty('--spot-y', ry.toFixed(1) + 'px');
        if (point.card.classList.contains('tool-button')) {
          const nx = Math.max(-1, Math.min(1, (rx / rect.width) * 2 - 1));
          const ny = Math.max(-1, Math.min(1, (ry / rect.height) * 2 - 1));
          point.card.style.setProperty('--tilt-ry', (nx * 6).toFixed(2) + 'deg');
          point.card.style.setProperty('--tilt-rx', (-ny * 6).toFixed(2) + 'deg');
        }
      }
    }
  });
}, {passive:true});
document.addEventListener('pointerout', event => {
  if (!(event.target instanceof Element)) return;
  const hero = event.target.closest('.library-hero');
  if (hero && (!event.relatedTarget || !hero.contains(event.relatedTarget))) {
    pendingDepth = null;
    if (depthFrame !== null) cancelAnimationFrame(depthFrame);
    depthFrame = null;
    hero.style.removeProperty('--depth-rx');
    hero.style.removeProperty('--depth-ry');
  }
  const card = event.target.closest('.tool-button, .candidate, .publish-target');
  if (card && (!event.relatedTarget || !card.contains(event.relatedTarget))) {
    card.style.removeProperty('--spot-x');
    card.style.removeProperty('--spot-y');
    card.style.removeProperty('--tilt-rx');
    card.style.removeProperty('--tilt-ry');
  }
});

function motionAllowed() {
  return !window.matchMedia('(prefers-reduced-motion: reduce)').matches &&
    !window.matchMedia('(max-width: 640px)').matches && !navigator.connection?.saveData;
}
function needsWebmReview(video) {
  // Preview only: the approved delivery always stays high-quality H.264/AAC MP4.
  return !video.canPlayType('video/mp4; codecs="avc1.42E01E, mp4a.40.2"') &&
    Boolean(video.canPlayType('video/webm; codecs="vp8, opus"'));
}
function syncAmbient() {
  const stage = document.querySelector('.cinema-stage');
  if (!stage) return;
  const clip = current();
  const enabled = Boolean(state.ambient && clip?.rendered && !state.sourceView && motionAllowed());
  const background = stage.querySelector('.ambient-preview');
  if (!enabled && background) { background.pause(); background.remove(); }
  if (enabled && !background) {
    const video = document.createElement('video');
    video.className = 'ambient-preview';
    video.src = document.querySelector('#video')?.src || (mediaUrl('preview',clip) + '?v=' + state.version);
    video.muted = true;
    video.loop = true;
    video.autoplay = true;
    video.playsInline = true;
    video.preload = 'none';
    video.setAttribute('aria-hidden','true');
    video.tabIndex = -1;
    video.disablePictureInPicture = true;
    stage.prepend(video);
    video.play().catch(() => {}); // Cosmetic playback must never block editing.
  }
  stage.classList.toggle('ambient-on',enabled);
  const toggle = stage.closest('.monitor').querySelector('[data-action="ambient"]');
  toggle.disabled = !clip?.rendered || !motionAllowed() || Boolean(state.sourceView);
  toggle.setAttribute('aria-pressed',String(enabled));
  toggle.textContent = 'Ambient video: ' + (enabled ? 'On' : 'Off');
  toggle.title = !clip?.rendered ? 'Render a clip to preview its ambient background.' :
    !motionAllowed() ? 'Ambient motion is disabled on compact screens or by reduced-motion/data-saver preferences.' : '';
}

function persistPublishing() {
  try {
    localStorage.setItem('clipops-publish-destinations',JSON.stringify(state.destinations));
    localStorage.setItem('clipops-publish-marks',JSON.stringify(state.publishMarks));
    localStorage.setItem('clipops-publish-captions',JSON.stringify(state.publishCaptions));
  } catch { notice('Publishing shortcuts could not be saved in this browser.',true); }
}
function publishingCaption(clip) {
  return [clip.title,clip.description,clip.cta].map(value => String(value || '').trim()).filter(Boolean).join('\n\n');
}
function charCountLabel(text, platformKey) {
  const max = publishPlatforms[platformKey]?.maxChars || 2200;
  const len = String(text || '').length;
  return {label:`${len} / ${max} chars`, over:len > max};
}
function publishingPage() {
  const p=state.project;
  const approved=p.candidates.filter(c => c.rendered && c.qc?.passed===true && c.review==='approved');
  const accountRows=state.destinations.length ? state.destinations.map(destination => {
    const platform=publishPlatforms[destination.platform];
    if (!platform) return '';
    return '<div class="list-row"><div><strong>'+escapeText(platform.label)+'</strong><small dir="auto">'+escapeText(destination.label)+'</small></div><div class="actions"><a class="button" href="'+escapeText(platform.url)+'" target="_blank" rel="noopener noreferrer">Open '+escapeText(platform.label)+'</a><button type="button" class="button danger" data-action="remove-destination" data-destination="'+escapeText(destination.id)+'">Remove</button></div></div>';
  }).join('') : '<div class="empty"><h3>No publishing destinations yet</h3><p>Add the real accounts or Pages you control. These are local shortcuts only; no login or password is stored.</p></div>';
  const clips=approved.map(clip => {
    const baseCaption=publishingCaption(clip);
    const rows=state.destinations.map(destination => {
      const platform=publishPlatforms[destination.platform];
      if (!platform) return '';
      const key=clip.id+':'+destination.id;
      const caption=Object.prototype.hasOwnProperty.call(state.publishCaptions,key) ? state.publishCaptions[key] : baseCaption;
      const marked=Boolean(state.publishMarks[key]);
      const cc=charCountLabel(caption, destination.platform);
      return '<div class="publish-target"><div class="publish-target-head"><div><strong>'+escapeText(platform.label)+'</strong><small dir="auto">'+escapeText(destination.label)+'</small></div>'+badge(marked?'Marked posted by you':'Not yet marked',marked?'good':'')+'</div>' +
        '<label class="field">Caption for this account<textarea rows="3" maxlength="'+MAX_PUBLISH_CAPTION+'" dir="auto" data-publish-caption data-clip="'+escapeText(clip.id)+'" data-destination="'+escapeText(destination.id)+'" data-platform="'+escapeText(destination.platform)+'">'+escapeText(caption)+'</textarea><span class="char-count '+(cc.over?'over':'')+'" data-char-for="'+escapeText(key)+'">'+escapeText(cc.label)+'</span></label>' +
        '<div class="actions"><button type="button" class="button" data-action="copy-caption" data-clip="'+escapeText(clip.id)+'" data-destination="'+escapeText(destination.id)+'">Copy caption</button>' +
        '<a class="button primary" href="'+escapeText(platform.url)+'" target="_blank" rel="noopener noreferrer">Open '+escapeText(platform.label)+' upload</a>' +
        '<button type="button" class="button" data-action="toggle-posted" data-clip="'+escapeText(clip.id)+'" data-destination="'+escapeText(destination.id)+'">'+(marked?'Undo mark':'Mark posted')+'</button></div></div>';
    }).join('');
    return '<section class="panel publish-clip"><div class="panel-head"><div><h2 dir="auto">'+escapeText(clip.title || 'Approved clip')+'</h2><p class="hint">QC passed · editorial approval recorded</p></div><a class="button dark" href="/media/'+escapeText(p.id)+'/'+escapeText(clip.id)+'/export" download="'+escapeText((clip.title || 'clip').replace(/[^a-z0-9_-]+/gi,'-'))+'.mp4">Download MP4</a></div><div class="publish-clip-body">'+(rows || '<p class="hint">Add publishing destinations above to prepare this clip for multiple accounts.</p>')+'</div></section>';
  }).join('');
  const heading=titleBar('Publishing desk',meta([p.name,approved.length+' approved clips',state.destinations.length+' destinations']));
  const form='<form id="destination-form" class="publish-add">'+formField('Platform','<select name="platform">'+options({tiktok:'TikTok',instagram:'Instagram',facebook:'Facebook Page',youtube:'YouTube',threads:'Threads',linkedin:'LinkedIn',x:'X (Twitter)',bluesky:'Bluesky'},'tiktok')+'</select>')+
    formField('Account name or handle','<input name="label" required maxlength="80" placeholder="@brandhandle or Page name" autocomplete="off">')+
    '<button class="button primary">＋ Add destination</button></form>';
  const safety='<p class="hint publish-note">Manual handoff: ClipOps prepares the video and account-specific caption, then opens the platform. You choose the account in that platform and confirm the post there. “Marked posted” is your own checklist entry, not platform verification. No passwords, cookies, access tokens or automated engagement are handled here.</p>';
  const clipContent=approved.length ? clips : '<section class="panel">'+empty('No approved clips ready','Only rendered clips that passed QC and received explicit editorial approval appear here. Open Review & delivery to approve a clip.')+'</section>';
  return heading+'<section class="panel publish-accounts"><div class="panel-head"><div><h2>Publishing destinations</h2><p class="hint">Save shortcuts for the accounts you are authorised to operate.</p></div><span class="badge">'+state.destinations.length+' saved</span></div><div class="publish-account-list">'+accountRows+'</div><div class="publish-add-wrap">'+form+'</div></section>'+safety+'<div class="publish-clips">'+clipContent+'</div>';
}
function draw() {
  setNav();
  const main = $('#main');
  main.setAttribute('aria-busy', 'false');
  if (state.view === 'projects') main.innerHTML = library();
  else if (!state.project) main.innerHTML = titleBar(names[state.view], '') + `<section class="panel empty-studio">${empty('Choose a project','Import footage or select a project in the library.',`<a href="#projects" class="button">Project library</a>`)}</section>`;
  else if (state.view === 'exports') main.innerHTML = exportsPage();
  else if (state.view === 'publish') main.innerHTML = publishingPage();
  else { main.innerHTML = desk(); bindVideo(); drawTab(); syncAmbient(); }
}
function bindVideo(requestedTime=null, fullSource=false) {
  const video = $('#video');
  if (!video) return;
  const c = current();
  const rendered = c?.rendered && !state.sourceView && !fullSource;
  if (rendered && needsWebmReview(video)) {
    video.src = mediaUrl('webm', c) + '?v=' + state.version;
  }
  const start = 0;
  const end = rendered ? c.render?.duration ?? c.end - c.start : state.project.source.duration;
  const seek = requestedTime ?? (rendered ? 0 : (c?.start || 0));
  const slider = $('#scrub');
  slider.max = end - start;
  const play = $('#play-toggle');
  const toggle = () => {
    play.textContent = video.paused ? '▶' : 'Ⅱ';
    play.setAttribute('aria-label', video.paused ? 'Play preview' : 'Pause preview');
  };
  const seekWhenReady = () => {
    if (requestedTime !== null || seek > 0) video.currentTime = Math.max(0, Math.min(seek, end));
    syncTimelinePosition();
  };
  video.onloadedmetadata = seekWhenReady;
  if (video.readyState > 0) seekWhenReady();
  video.ontimeupdate = () => {
    if (video.currentTime > end && !video.paused) { video.pause(); video.currentTime = end; }
    $('#elapsed').textContent = clock(video.currentTime - start);
    slider.value = Math.max(0,video.currentTime - start);
    syncTimelinePosition();
  };
  video.onplay = toggle; video.onpause = toggle; video.onended = toggle;
  play.onclick = () => {
    if (video.paused) {
      if (video.currentTime >= end - 0.05 || video.currentTime < start) video.currentTime = start;
      video.play().catch(notifyError);
    } else video.pause();
  };
  slider.oninput = () => { video.currentTime = start + Number(slider.value); };
  slider.onkeydown = ev => {
    if (rendered || !c || !['i','o'].includes(ev.key.toLowerCase())) return;
    ev.preventDefault();
    markTime(ev.key.toLowerCase() === 'i' ? 'start' : 'end', video.currentTime);
  };
}

function markTime(field, time) {
  if (state.tab !== 'details') {
    state.tab = 'details';
    drawTab();
  }
  const input = $(`#details-form [name="${field}"]`);
  input.value = time.toFixed(3);
  input.focus();
}

function mapPlayhead(clip, seconds, toSource) {
  let elapsed = 0;
  for (const [start,end] of clip.render?.retained_source_ranges || [[clip.start,clip.end]]) {
    if (toSource && seconds <= elapsed + end - start) return start + Math.max(0,seconds-elapsed);
    if (!toSource && seconds <= end) return elapsed + Math.max(0,seconds-start);
    elapsed += end-start;
  }
  return toSource ? clip.end : elapsed;
}
async function importDialog() {
  const local = state.session.local_sources ? await api('/api/local-sources') : [];
  const onDisk = local.length ? formField('Open from the configured source folder',
    `<select id="local-source" name="local"><option value="">Upload a video instead</option>
      ${local.map(name => `<option value="${escapeText(name)}">${escapeText(name)}</option>`).join('')}</select>
      <small class="hint">Direct access leaves the original in place.</small>`,true) : '';
  openDialog('Import project', `<form id="import-form"><div class="form-grid">
    ${formField('Project name','<input name="name" maxlength="140" placeholder="Use source filename">',true)}
    ${onDisk}
    ${formField('Source video','<input name="video" type="file" accept=".mp4,.mov,.mkv,.webm"><small class="hint">MP4, MOV, MKV or WebM. Resumable uploads up to 20 GiB.</small>',true)}
    ${formField('Timestamped transcript',`<input name="transcript" type="file" accept=".json,application/json"><small class="hint">${state.model ? 'Optional. Local speech recognition is available.' : 'Provide a timed JSON transcript or explicitly choose captionless analysis below.'} When resuming an upload, its original import choices are retained.</small>`,true)}
    <label class="check wide"><input type="checkbox" name="visual_only"> Analyze without a transcript (captionless)</label>
    <p class="hint wide">This uses local scene changes and audio pauses; it cannot understand speech or verify hooks or endings. Listen to each suggestion before approving delivery.</p>
    ${formField('Editing style',`<select name="style">${options(styles,'podcast')}</select>`)}
    ${formField('Export format',`<select name="platform">${options(platforms,'shorts')}</select>`)}
    ${formField('Initial renders','<input type="number" min="0" max="30" name="count" value="5" required><small class="hint">Use zero to rank candidates first.</small>',true)}
    <label class="check wide"><input type="checkbox" name="rights" required> I have permission to process this footage and transcript locally.</label>
    <div id="upload-status" class="wide" aria-live="polite" role="status" hidden>
      <progress class="upload-progress" id="upload-progress" max="100" value="0" aria-label="Committed upload progress"></progress>
      <span id="upload-message" class="hint"></span>
    </div>
  </div><div class="form-footer">
    <button class="button" type="button" data-action="pause-upload" hidden>Pause upload</button>
    <button class="button danger" type="button" data-action="cancel-upload" hidden>Cancel upload</button>
    <button class="button primary">Import & process</button>
  </div></form>`);
}

async function sha256(buffer) {
  return new Uint8Array(await crypto.subtle.digest('SHA-256', buffer));
}

const hexDigest = value => Array.from(value, x => x.toString(16).padStart(2,'0')).join('');

async function verifyPrefix(form, file, offset, receipt) {
  if (!Number.isSafeInteger(offset) || offset < 0 || offset > file.size) throw new Error('Invalid saved upload offset.');
  const step = state.session.chunk_bytes;
  let chain = new Uint8Array(32);
  for (let start = 0; start < offset; start += step) {
    reportUpload(form,start,offset,'Checking the previously uploaded portion…');
    const block = await file.slice(start,Math.min(offset,start+step)).arrayBuffer();
    const record = new Uint8Array(72);
    record.set(chain);
    new DataView(record.buffer).setBigUint64(32, BigInt(block.byteLength));
    record.set(await sha256(block),40);
    chain = await sha256(record.buffer);
  }
  if (hexDigest(chain) !== receipt) throw new Error('The selected file differs from the saved upload. Choose the original file to resume.');
}

async function fileKey(file) {
  const chunk = 65536;
  const head = file.slice(0, chunk);
  const tail = file.slice(Math.max(file.size - chunk, 0));
  const sample = new Blob([file.name, '?', String(file.size), '?', String(file.lastModified), head, tail]);
  return 'clipops-upload-' + hexDigest(await sha256(await sample.arrayBuffer()));
}

async function uploadCall(path, method, init={}) {
  const response = await fetch(path, {...init, method,
    headers:{'X-ClipOps-CSRF':state.csrf,'Tus-Resumable':'1.0.0',...init.headers}});
  if (!response.ok) {
    const info = await response.json().catch(() => ({}));
    throw Object.assign(new Error(info.error || `Upload request failed (${response.status}).`),{status:response.status});
  }
  return response;
}

function reportUpload(form, bytes, total, text) {
  const progress = form.querySelector('#upload-status');
  progress.hidden = false;
  progress.querySelector('progress').value = 100 * bytes / total;
  progress.querySelector('#upload-message').textContent = text;
}

async function uploadSpec(form, filename, mime) {
  const transcript = form.transcript.files[0];
  if (transcript?.size > 15 * 1024**2) throw new Error('Choose a transcript under 15 MiB.');
  const visualOnly = form.elements.namedItem('visual_only').checked;
  if (visualOnly && transcript) throw new Error('Choose a transcript or captionless analysis, not both.');
  if (!visualOnly && !transcript && !state.model) throw new Error('Choose a timed transcript or select captionless analysis.');
  return {filename, mime, name:form.elements.namedItem('name').value, rights:form.rights.checked,
    transcript:transcript ? JSON.parse(await transcript.text()) : null, visual_only:visualOnly, style:form.elements.namedItem('style').value,
    platform:form.platform.value, render_count:Number(form.count.value)};
}

async function upload(form) {
  const local = form.elements.namedItem('local')?.value;
  let result;
  if (local) {
    result = await api('/api/import-local', await uploadSpec(form,local,'application/octet-stream'));
  } else {
    const file = form.video.files[0];
    if (!file?.size) throw new Error('Choose a source video.');
    if (file.size > state.session.upload_limit) throw new Error('This video exceeds the workspace upload limit.');
    const storage = await fileKey(file);
    let id = localStorage.getItem(storage), offset = 0;
    const controller = new AbortController(), signal = controller.signal;
    if (id) {
      try {
        const reply = await uploadCall('/api/uploads/'+id,'HEAD',{signal});
        if (Number(reply.headers.get('Upload-Length')) !== file.size) throw new Error('The saved upload is for another file.');
        offset = Number(reply.headers.get('Upload-Offset'));
        if (offset) await verifyPrefix(form,file,offset,reply.headers.get('Upload-Receipt'));
      } catch (error) {
        if (![404,410].includes(error.status)) throw error;
        localStorage.removeItem(storage);
        id = null;
      }
    }
    if (!id) {
      const spec = await uploadSpec(form,file.name,file.type);
      id = crypto.randomUUID().replaceAll('-','');
      localStorage.setItem(storage,id);
      await uploadCall('/api/uploads','POST',{signal,headers:{'Content-Type':'application/json'},
        body:JSON.stringify({id, size:file.size,metadata:spec})});
    }
    const path = '/api/uploads/'+id;
    state.transfer = {controller,path,storage,active:true};
    const pause = form.querySelector('[data-action="pause-upload"]');
    const cancel = form.querySelector('[data-action="cancel-upload"]');
    pause.hidden = cancel.hidden = false;
    const size = state.session.chunk_bytes;
    let failures = 0;
    try {
      while (offset < file.size) {
        const mib = Math.floor(offset/1024**2), total = Math.ceil(file.size/1024**2);
        reportUpload(form,offset,file.size,`${mib} of ${total} MiB confirmed`);
        const block = await file.slice(offset,offset+size).arrayBuffer();
        const sum = btoa(String.fromCharCode(...await sha256(block)));
        try {
          const reply = await uploadCall(path,'PATCH',{signal, headers:{
            'Content-Type':'application/offset+octet-stream','Upload-Offset':String(offset),
            'Upload-Checksum':'sha256 '+sum},body:block});
          const next = Number(reply.headers.get('Upload-Offset'));
          if (next !== offset + block.byteLength) throw new Error('The server returned an unexpected checkpoint.');
          offset = next;
          failures = 0;
        } catch (error) {
          if (signal.aborted) throw error;
          if (error.status && ![409,429,460,500,502,503,504].includes(error.status)) throw error;
          if (++failures > 5) throw new Error('Upload paused after repeated errors. Select the same video to resume.');
          await new Promise(resolve => setTimeout(resolve, Math.min(4000, 250 * 2 ** failures)));
          const saved = await uploadCall(path,'HEAD',{signal});
          offset = Number(saved.headers.get('Upload-Offset'));
        }
      }
      pause.hidden = cancel.hidden = true;
      reportUpload(form,file.size,file.size,'Verifying the source and opening the project…');
      result = await api(path+'/complete',{});
      localStorage.removeItem(storage);
      state.transfer = null;
    } catch (error) {
      state.transfer.active = false;
      pause.hidden = true;
      if (signal.aborted) {
        reportUpload(form,offset,file.size,'Paused. Select the same video to resume.');
        return;
      }
      throw error;
    }
  }
  closeDialog(); state.projects = await api('/api/projects'); location.hash = `desk/${result.id}`;
  notice(result.message || 'Footage imported. Processing locally.');
}

async function cancelUpload() {
  const transfer = state.transfer;
  if (!transfer) return;
  transfer.controller.abort();
  for (let attempt = 0; attempt < 5; attempt++) {
    try {
      await uploadCall(transfer.path,'DELETE');
      if (state.transfer === transfer) state.transfer = null;
      localStorage.removeItem(transfer.storage);
      closeDialog();
      notice('Upload cancelled.');
      return;
    } catch (error) {
      if (error.status !== 409 || attempt === 4) throw error;
      await new Promise(resolve => setTimeout(resolve, 300 * (attempt + 1)));
    }
  }
}
function batchDialog() {
  const candidates = state.project.candidates;
  openDialog('Render batch', `<form id="batch-form"><p class="hint">Choose the clips to render with the current project settings.</p><div class="batch-list">${candidates.map(c => `<label class="check"><input type="checkbox" name="ids" value="${c.id}" ${c.id === state.clipId ? 'checked' : ''}><span dir="auto">${escapeText(c.title)}</span></label>`).join('')}</div><div class="form-footer"><button class="button primary">Render selected clips</button></div></form>`);
}
function cueDialog(index) {
  const s = state.project.segments[index];
  openDialog('Edit caption',`<form id="cue-form" data-index="${index}"><div class="caption-preview caption-style-${escapeText(state.captionStyle)}" dir="auto">${escapeText(s.text)}</div><div class="form-grid">${formField('Caption style preview',`<select name="caption_style" id="caption-style">${options({bold:'Bold punch',karaoke:'Karaoke highlight',minimal:'Minimal',arabic:'Arabic RTL'},state.captionStyle)}</select><small class="hint">Preview only here; saved style applies on rerender. Caption QC runs before save.</small>`)}${formField('Start (source seconds)',`<input type="number" step="0.001" name="start" required min="0" value="${Number(s.start)}">`)}${formField('End (source seconds)',`<input type="number" step="0.001" name="end" required min="0.001" value="${Number(s.end)}">`)}${formField('Speaker',`<input name="speaker" maxlength="80" dir="auto" value="${escapeText(s.speaker)}">`,true)}${formField('Caption text',`<textarea rows="3" name="text" dir="auto" required>${escapeText(s.text)}</textarea>`,true)}</div><div class="form-footer"><button class="button primary">Save caption</button></div></form>`);
}
function captionReviewDialog(index) {
  const cue = state.project.segments[index];
  const pending = state.project.caption_review_pending?.find(item => item.index === index);
  if (!cue || !pending) throw new Error('This caption is no longer awaiting review. Refresh and try again.');
  openDialog('Review caption', `<form id="caption-review-form" data-index="${index}" data-cue-key="${escapeText(pending.cue_key)}">
    <p class="hint">Source ${Number(cue.start).toFixed(3)}–${Number(cue.end).toFixed(3)} seconds</p>
    <p class="caption-review-text" dir="auto">${escapeText(cue.text)}</p>
    <video id="caption-review-source" controls preload="metadata" src="${mediaUrl('source')}" aria-label="Source video for this caption"></video>
    <p class="hint">Listen to this source interval. If playback is unavailable, use the source preview before marking it reviewed.</p>
    ${formField('Reviewer name','<input name="reviewer" maxlength="100" required autocomplete="name">')}
    <label class="check"><input type="checkbox" name="heard" required> I checked this caption against the source audio.</label>
    <p class="hint">This records only this caption review. The rendered clip still requires separate editorial and rights approval.</p>
    <div class="form-footer"><button class="button primary">Mark caption reviewed</button></div></form>`);
  const video = $('#caption-review-source');
  video.addEventListener('loadedmetadata', () => { video.currentTime = Number(cue.start); }, {once:true});
  video.addEventListener('timeupdate', () => { if (video.currentTime >= Number(cue.end)) video.pause(); });
}
function punchDialog() {
  const c = current();
  const values = (c.punch_ins || []).map(z => [z.start,z.end,z.scale].join(', ')).join('\n');
  openDialog('Edit punch-ins', `<form id="punch-form">${formField('Timed punch-ins',`<textarea name="punches" rows="5" placeholder="12.400, 15.000, 1.08">${escapeText(values)}</textarea><small class="hint">One start, end, zoom triplet per line in source seconds. Choose 1.02–1.18×, within one retained interval.</small>`)}<div class="form-footer"><button class="button primary">Save punch-ins</button></div></form>`);
}
function intervals(text, count) {
  return text.trim() ? text.trim().split(/\n+/).map(line => {
    const parts = line.split(',').map(part => part.trim());
    if (parts.length !== count || parts.some(part => !part || !Number.isFinite(Number(part)))) {
      throw new Error(`Use ${count} numbers separated by commas on each line.`);
    }
    return parts.map(Number);
  }) : [];
}
async function cutDialog() {
  const c = current();
  const suggestions = await api(projectUrl(c.id + '/cuts'));
  const ranges = (c.remove_ranges || []).map(pair => pair.join(', ')).join('\n');
  const rows = suggestions.map((cut, i) => `<div class="cut-suggestion"><span><b>${cut.start.toFixed(3)} – ${cut.end.toFixed(3)} s</b><br><small>${escapeText(cut.reason)}</small></span><button class="button" type="button" data-cut-append="${i}" data-start="${cut.start}" data-end="${cut.end}">Add interval</button></div>`).join('');
  openDialog('Review cuts', `<form id="cuts-form"><p class="hint">Listen at each interval before applying it. Keep breaths or pauses that carry meaning.</p>${rows || '<p class="hint">No pauses or isolated filler were suggested in this selection.</p>'}${formField('Reviewed source intervals', `<textarea name="cuts" rows="4" placeholder="12.400, 13.200">${escapeText(ranges)}</textarea><small class="hint">Enter one start, end pair per line, in source seconds. A blank list keeps the entire selection.</small>`)}<div class="form-footer"><button class="button primary">Save reviewed cuts</button></div></form>`);
}
async function ensureCurrentTiming(projectId, clipId, expected) {
  const latest = await api(`/api/projects/${projectId}`);
  const clip = latest.candidates.find(item => item.id === clipId);
  if (!clip || !sameTiming(timingSnapshot(clip),expected)) {
    if (state.project?.id === projectId) { setClip(latest); draw(); }
    throw new Error('Clip timing changed elsewhere. The latest selection is shown; review it before editing.');
  }
  if (state.project?.id !== projectId || state.clipId !== clipId) throw new Error('The selected clip changed. Review it before editing.');
}
async function editRequest(data, message) {
  const projectId = state.project.id, clipId = data.candidate_id;
  const timingEdit = clipId === state.clipId && ['start','end','remove_ranges','punch_ins'].some(key => key in data);
  const before = timingEdit ? timingSnapshot(current()) : null;
  if (timingEdit) await ensureCurrentTiming(projectId,clipId,before);
  await api('/api/projects/' + projectId + '/edit', timingEdit ? {...data,expected_timing:before} : data);
  if ($('#dialog').open) closeDialog();
  if (state.project?.id !== projectId) return;
  state.editHistory = null;
  await refresh();
  notice(message);
}
async function restoreTiming(direction) {
  if (state.project?.busy) return;
  await restoreProjectHistory(direction, {
    successMessage: (direction === 'undo' ? 'Undid' : 'Redid') + ' timing. Rerender and review before delivery.',
  });
}

async function renderRequest(ids=null) {
  await api(projectUrl('render'), {render_count:ids?.length || 5, clip_ids:ids});
  if ($('#dialog').open) closeDialog(); await refresh(); notice('Added to the local render queue.');
}
async function onSubmit(form, submitter) {
  const data = Object.fromEntries(new FormData(form));
  switch (form.id) {
    case 'import-form': return upload(form);
    case 'details-form': return editRequest({candidate_id:current().id,title:data.title,start:Number(data.start),end:Number(data.end),description:data.description,cta:data.cta},'Clip edits saved.');
    case 'timeline-cut-form': {
      const c = current(), start = Number(data.start), end = Number(data.end);
      if (!Number.isFinite(start) || !Number.isFinite(end) || start >= end) throw new Error('Cut end must be after cut start.');
      const remove_ranges = [...(c.remove_ranges || []).map(pair => pair.slice()), [start,end]].sort((a,b) => a[0] - b[0]);
      await editRequest({candidate_id:c.id,remove_ranges},'Reviewed interval removed. Rerender before approval.');
      state.cutDraft = null; drawTimeline(); return;
    }
    case 'moment-form': {
      state.momentQuery = String(data.query || '');
      state.moments = await api(projectUrl('search-moments'), {query:state.momentQuery});
      drawTab(); notice('Matched the local transcript. Review source before changing cuts.'); return;
    }
    case 'creative-form': {
      state.proposal = await api(projectUrl('propose'),{candidate_id:current().id,instruction:data.instruction});
      drawTab(); notice('Edit preview ready. Nothing has been applied.'); return;
    }
    case 'settings-form': {
      const brand = {};
      for (const key of ['font','accent','text','background']) if (data[key]) brand[key] = data[key];
      const speaker_colors = {...(state.project?.brand?.speaker_colors || {})};
      for (const input of form.querySelectorAll('[data-speaker-color]')) {
        speaker_colors[input.dataset.speakerColor] = input.value;
      }
      if (Object.keys(speaker_colors).length) brand.speaker_colors = speaker_colors;
      const speaker_positions = data.positions ? JSON.parse(data.positions) : {};
      return editRequest({style:data.style,platform:data.platform,resolution:Number(data.resolution),framing:data.framing,encoder:data.encoder,brand,
        speaker_positions, cleanup:form.cleanup.checked, push_in:form.push_in.checked},'Render settings saved.');
    }
    case 'cuts-form':
      return editRequest({candidate_id:current().id,remove_ranges:intervals(data.cuts,2)},'Reviewed cuts saved.');
    case 'punch-form': {
      const punches = intervals(data.punches,3).map(([start,end,scale]) => ({start,end,scale}));
      return editRequest({candidate_id:current().id,punch_ins:punches},'Punch-ins saved.');
    }
    case 'cue-form': {
      const index = Number(form.dataset.index), segments = state.project.segments.slice();
      const previous = segments[index];
      if (data.text !== previous.text || Number(data.start) !== previous.start || Number(data.end) !== previous.end) {
        const {words, ...other} = previous;
        segments[index] = {...other,start:Number(data.start),end:Number(data.end),text:data.text};
      }
      if (data.speaker?.trim() !== (previous.speaker || '')) {
        const {speaker,...cue} = segments[index];
        segments[index] = data.speaker.trim() ? {...cue,speaker:data.speaker.trim()} : cue;
      }
      state.captionStyle = data.caption_style || state.captionStyle;
      const qc = await api(projectUrl('tools/caption-qc'), {clip_id:current()?.id, cues:[segments[index]]});
      if (!qc.result.ok) throw new Error('Caption QC: ' + qc.result.issues.map(i => i.detail).join('; ') + ' — shorten or retime, then save.');
      return editRequest({segments},'Caption saved. Ctrl+Z undoes saved project edits.');
    }
    case 'caption-review-form': {
      if (!form.elements.namedItem('heard').checked) throw new Error('Listen to and check this caption first.');
      const index = Number(form.dataset.index), cue_key = form.dataset.cueKey;
      await api(projectUrl('review-caption'),{index,cue_key,reviewer:data.reviewer});
      closeDialog(); await refresh(); notice('Caption review recorded.'); return;
    }
    case 'review-form': {
      const decision = submitter?.value;
      if (decision === 'approved' && !form.rights.checked) throw new Error('Confirm editorial review and media rights before approval.');
      await api(projectUrl('review'),{clip_id:current().id,decision,editor:data.editor,rights:form.rights.checked});
      await refresh(); notice(decision === 'assigned' ? 'Editor assigned.' : `Clip ${decision}.`); return;
    }
    case 'batch-form': {
      const ids = new FormData(form).getAll('ids');
      if (!ids.length) throw new Error('Choose at least one candidate.');
      return renderRequest(ids);
    }
    case 'destination-form': {
      const platform=String(data.platform||'');
      const label=String(data.label||'').trim();
      if (!publishPlatforms[platform] || !label || label.length>80) throw new Error('Choose a supported platform and enter an account label.');
      if (state.destinations.length>=30) throw new Error('Keep no more than 30 publishing shortcuts in this browser.');
      if (state.destinations.some(item => item.platform===platform && item.label.toLocaleLowerCase()===label.toLocaleLowerCase())) throw new Error('That destination is already saved.');
      const id=(crypto.randomUUID ? crypto.randomUUID() : Date.now().toString(16)+Math.random().toString(16).slice(2)).replace(/[^a-z0-9]/gi,'');
      state.destinations.push({id,platform,label}); persistPublishing(); draw(); notice('Publishing destination saved in this browser.'); return;
    }
    case 'purge-form': {
      await api(projectUrl('purge'),{confirm_name:data.confirm_name});
      closeDialog(); state.project = null; state.clipId = null; state.projects = await api('/api/projects'); location.hash = 'projects'; notice('Local project deleted.'); return;
    }
  }
}
document.addEventListener('submit',async event => {
  event.preventDefault(); if (state.busy) return;
  state.busy = true; const form = event.target, submitter = event.submitter;
  if (submitter) submitter.disabled = true;
  try { await onSubmit(form,submitter); } catch(error) { notifyError(error); }
  finally { state.busy = false; if (submitter) submitter.disabled = false; }
});
document.addEventListener('click', async event => {
  const node = event.target.closest('button'); if (!node || node.disabled) return;
  try {
    if (node.dataset.clip && !['copy-caption','toggle-posted'].includes(node.dataset.action)) { if (state.clipId !== node.dataset.clip) state.cutDraft = null; state.clipId = node.dataset.clip; state.sourceView = false; state.creative = null; state.proposal = null; state.visual = null; state.moments = null; draw(); return; }
    if (node.dataset.tab) { state.tab = node.dataset.tab; drawTab(); return; }
    if (node.dataset.toolCat) { state.toolCategory = node.dataset.toolCat; applyToolFilter(); return; }
    if (node.dataset.paletteIdx !== undefined) { runPaletteItem(Number(node.dataset.paletteIdx)); return; }
    if (node.dataset.tool) { await runTool(node.dataset.tool); return; }
    if (node.dataset.projectAction) {
      const id = node.dataset.project;
      if (node.dataset.projectAction === 'duplicate') {
        const copy = await api(`/api/projects/${id}/duplicate`, {});
        notice(`Duplicated as ${copy.name}. ${copy.note}`);
      } else {
        const project = state.projects.find(p => p.id === id);
        await api(`/api/projects/${id}/archive`, {archived:!project?.archived});
        notice(project?.archived ? 'Project restored.' : 'Project archived (files kept).');
      }
      state.projects = await api('/api/projects'); draw(); return;
    }
    if (node.dataset.reexport) {
      const queued = await api(projectUrl('re-export'), {history_id:node.dataset.reexport});
      notice(queued.note); await refresh(); return;
    }
    if (node.dataset.action === 'edit-history') { await openProjectHistory(); return; }
    if (node.dataset.cutAppend !== undefined) {
      const field = $('#cuts-form textarea'), range = node.dataset.start + ', ' + node.dataset.end;
      if (!field.value.split('\n').includes(range)) field.value = [field.value.trim(), range].filter(Boolean).join('\n');
      return;
    }
    if (node.dataset.editCue !== undefined) { cueDialog(Number(node.dataset.editCue)); return; }
    if (node.dataset.reviewCue !== undefined) { captionReviewDialog(Number(node.dataset.reviewCue)); return; }
    if (node.dataset.seek !== undefined) {
      const cue = state.project.segments[Number(node.dataset.seek)];
      const video = $('#video');
      video.src = mediaUrl('source');
      state.sourceView = true;
      drawTimeline();
      syncAmbient();
      bindVideo(cue.start,true);
      $('.monitor-head span').textContent = 'Source preview';
      $('.monitor-head .mono').textContent = 'Original footage';
      $('.monitor-foot strong').textContent = state.project.source.name;
      $('.monitor-foot span').textContent = 'Full source';
      $('#elapsed').parentElement.lastChild.textContent = ' / ' + clock(state.project.source.duration);
      video.play().catch(notifyError); return;
    }
    switch (node.dataset.action) {
      case 'palette': openCommandPalette(); break;
      case 'copy-tool-json': {
        const pre = document.querySelector('.tool-json');
        if (!pre) throw new Error('No tool output to copy.');
        try { await navigator.clipboard.writeText(pre.textContent || ''); notice('Tool result JSON copied.'); }
        catch { notice('Select the JSON output and copy it manually.'); }
        break;
      }
      case 'depth':
        if (!depthAllowed()) break;
        depthEnabled = !depthEnabled;
        try { localStorage.setItem('clipops-depth-motion', depthEnabled ? 'on' : 'off'); }
        catch { /* Preference stays in memory only. */ }
        syncDepth();
        break;
      case 'fallbacks': await showFreeFallbacks(); break;
      case 'remove-destination': {
        const id=node.dataset.destination;
        state.destinations=state.destinations.filter(item => item.id!==id);
        for (const key of Object.keys(state.publishMarks)) if (key.endsWith(':'+id)) delete state.publishMarks[key];
        for (const key of Object.keys(state.publishCaptions)) if (key.endsWith(':'+id)) delete state.publishCaptions[key];
        persistPublishing(); draw(); notice('Publishing shortcut removed. No platform account was disconnected.'); break;
      }
      case 'copy-caption': {
        const field=document.querySelector('[data-publish-caption][data-clip="'+CSS.escape(node.dataset.clip)+'"][data-destination="'+CSS.escape(node.dataset.destination)+'"]');
        if (!field) throw new Error('Caption field not found.');
        try { await navigator.clipboard.writeText(field.value); notice('Caption copied.'); }
        catch { field.focus(); field.select(); notice('Select the caption and copy it manually.'); }
        break;
      }
      case 'toggle-posted': {
        const key=node.dataset.clip+':'+node.dataset.destination;
        if (state.publishMarks[key]) delete state.publishMarks[key]; else state.publishMarks[key]=true;
        const marked=Boolean(state.publishMarks[key]);
        persistPublishing(); draw(); notice(marked ? 'Marked as posted by you. ClipOps has not verified the live post.' : 'Manual post mark removed.'); break;
      }
      case 'health': {
        const report = await api('/api/tools/health', {});
        openDialog('Health check', `<p>${escapeText(report.summary)}</p><ul class="rationale">${report.result.checks.map(c => `<li>${c.ok ? 'PASS' : 'FAIL'} · <strong>${escapeText(c.name)}</strong> — ${escapeText(c.detail)}${!c.ok && c.fix ? `<br><small>Fix: ${escapeText(c.fix)}</small>` : ''}</li>`).join('')}</ul>`);
        break;
      }
      case 'shortcuts': shortcutsDialog(); break;
      case 'toggle-archived': state.showArchived = !state.showArchived; draw(); break;
      case 'template-save': {
        const p = state.project;
        const saved = await api(projectUrl('tools/templates'), {save:{name:p.name.slice(0,60) || 'Client template',
          preset:$('#tool-preset')?.value || p.platform || 'reels', profile:'final',
          caption_style:state.captionStyle, font:p.brand?.font || undefined,
          accent:p.brand?.accent || undefined}});
        state.toolResult = saved; drawTab(); notice(saved.summary); break;
      }
      case 'ambient':
        state.ambient = !state.ambient;
        try { localStorage.setItem('clipops-ambient-video',state.ambient ? 'on' : 'off'); }
        catch { /* Studio works without browser storage. */ }
        syncAmbient();
        break;
      case 'close':
        if (state.transfer?.active) state.transfer.controller.abort();
        closeDialog(); break;
      case 'import': await importDialog(); break;
      case 'pause-upload': state.transfer?.controller.abort(); break;
      case 'cancel-upload': await cancelUpload(); break;
      case 'batch': batchDialog(); break;
      case 'cut-dialog': await cutDialog(); break;
      case 'punch-dialog': punchDialog(); break;
      case 'timing-undo': case 'timing-redo':
        await restoreTiming(node.dataset.action === 'timing-undo' ? 'undo' : 'redo'); break;
      case 'project-history-undo': case 'project-history-redo':
        await restoreProjectHistory(node.dataset.action === 'project-history-undo' ? 'undo' : 'redo'); break;
      case 'cut-mark-start': case 'cut-mark-end': {
        const video = $('#video'), c = current();
        if (!video || video.readyState < 1 || video.seeking) throw new Error('Wait for the video to finish seeking before marking a cut.');
        const sourceTime = c.rendered && !state.sourceView ? mapPlayhead(c,video.currentTime,true) : video.currentTime;
        const field = node.dataset.action === 'cut-mark-start' ? 'start' : 'end';
        const value = sourceTime.toFixed(3);
        state.cutDraft ||= {}; state.cutDraft[field] = value;
        $('#timeline-cut-form').elements.namedItem(field).value = value;
        break;
      }
      case 'moment-seek': {
        const m = state.moments?.matches?.[Number(node.dataset.moment)];
        if (!m) throw new Error('Source moment is no longer available. Search again.');
        state.sourceView = true;
        draw(); bindVideo(m.start); syncAmbient();
        $('#video').play().catch(notifyError); break;
      }
      case 'moment-preview': {
        const m = state.moments?.matches?.[Number(node.dataset.moment)], c = current();
        if (!m || !c || state.project.busy) throw new Error('Select a moment and a candidate to review.');
        state.proposal = await api(projectUrl('propose'),{candidate_id:c.id,
          instruction:'start '+m.start.toFixed(3)+'; end '+m.end.toFixed(3)});
        drawTab(); notice('Candidate boundary preview ready. Nothing applied.'); break;
      }
      case 'visual-refresh': {
        const c = current(); if (!c || state.project.busy) break;
        state.visual = await api(projectUrl(c.id + '/visual'));
        drawTab(); notice('Local visual analysis complete. No cuts were made.'); break;
      }
      case 'creative-refresh': {
        const c = current(); if (!c || state.project.busy) break;
        state.creative = await api(projectUrl(c.id + '/creative'));
        drawTab(); break;
      }
      case 'apply-proposal': {
        const p = state.proposal, c = current();
        if (!p || !c || p.candidate_id !== c.id || state.project.busy) throw new Error('Preview the current candidate before applying edits.');
        await editRequest({candidate_id:c.id, ...p.proposed_updates},'Reviewed edits saved. Rerender before approval.');
        state.proposal = null; state.creative = null; drawTab(); break;
      }
      case 'compare': {
        const seconds = mapPlayhead(current(),$('#video').currentTime,!state.sourceView);
        state.sourceView = !state.sourceView;
        draw();
        bindVideo(seconds);
        break;
      }
      case 'mark-in': case 'mark-out':
        markTime(node.dataset.action === 'mark-in' ? 'start' : 'end', $('#video').currentTime);
        break;
      case 'proxy':
        await api(projectUrl('proxy'),{});
        await refresh();
        notice('Browser preview added to the local queue.');
        break;
      case 'resume': await renderRequest(); break;
      case 'render-one': await renderRequest([current().id]); break;
      case 'previous': case 'next': state.page += node.dataset.action === 'next' ? 1 : -1; $('#transcript-list').innerHTML = transcriptList(); break;
      case 'full': if (document.fullscreenElement) await document.exitFullscreen(); else { const video = $('#video'); video.controls = true; await video.requestFullscreen(); } break;
      case 'purge': openDialog('Delete local project', `<form id="purge-form"><p class="hint">This removes the project, private source copy, transcript and all renders from local storage.</p><br>${formField(`Type <strong>${escapeText(state.project.name)}</strong> to confirm`,`<input required name="confirm_name" autocomplete="off">`)}<div class="form-footer"><button class="button danger">Delete project</button></div></form>`); break;
    }
  } catch(error) { notifyError(error); }
});
document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement && $('#video')) $('#video').controls = false; });
document.addEventListener('click', event => {
  const svg = event.target.closest?.('.timeline-tracks.can-seek svg');
  if (!svg) return;
  const c = current(), video = $('#video');
  if (!c || !video || (c.rendered && !state.sourceView)) return;
  const rect = svg.getBoundingClientRect();
  if (!rect.width || video.readyState < 1) return;
  const span = Number(c.end) - Number(c.start);
  if (!(span > 0)) return;
  const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
  const target = Number(c.start) + ratio * span;
  if (!Number.isFinite(target)) return;
  video.currentTime = target;
  const slider = $('#timeline-scrub'), position = $('#timeline-position');
  if (slider) slider.value = target;
  if (position) position.textContent = target.toFixed(3) + ' s';
  syncTimelinePosition();
});
document.addEventListener('input', event => {
  if (event.target.id === 'search') { state.query = event.target.value; state.page = 0; $('#transcript-list').innerHTML = transcriptList(); }
  if (event.target.id === 'tool-filter') { state.toolQuery = event.target.value; applyToolFilter(); }
  if (event.target.id === 'palette-input') { renderPaletteItems(event.target.value); }
  if (event.target.matches('[data-publish-caption]')) {
    const key=event.target.dataset.clip+':'+event.target.dataset.destination;
    state.publishCaptions[key]=event.target.value;
    const badgeNode=document.querySelector('[data-char-for="'+CSS.escape(key)+'"]');
    if (badgeNode) {
      const cc=charCountLabel(event.target.value, event.target.dataset.platform);
      badgeNode.textContent=cc.label;
      badgeNode.className='char-count '+(cc.over?'over':'');
    }
    try { localStorage.setItem('clipops-publish-captions',JSON.stringify(state.publishCaptions)); } catch { /* Keep current-page edits usable without browser storage. */ }
  }
  if (event.target.id === 'timeline-scrub') $('#video').currentTime = Number(event.target.value);
  if (event.target.form?.id === 'timeline-cut-form' && ['start','end'].includes(event.target.name)) {
    state.cutDraft ||= {}; state.cutDraft[event.target.name] = event.target.value;
  }
});
document.addEventListener('change', event => {
  if (event.target.id === 'filter') { state.filter = event.target.value; $('#candidates').innerHTML = candidateRows(); }
  if (event.target.id === 'caption-style') {
    state.captionStyle = event.target.value;
    const preview = document.querySelector('.caption-preview');
    if (preview) preview.className = 'caption-preview caption-style-' + state.captionStyle;
  }
});
window.addEventListener('hashchange',() => route().catch(notifyError));
window.matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change',syncAmbient);
window.matchMedia(DEPTH_QUERY).addEventListener('change',syncDepth);
document.addEventListener('visibilitychange',syncDepth);
syncDepth();
window.matchMedia('(max-width: 640px)').addEventListener('change',syncAmbient);
document.addEventListener('visibilitychange', () => {
  const background = document.querySelector('.ambient-preview');
  if (!background) return;
  if (document.hidden) background.pause();
  else if (motionAllowed()) background.play().catch(() => {});
});

/* Round 4: the remaining tested local modules, exposed without fake actions. */
const TOOL_BUTTONS = [
  ['health','Health check','Python, ffmpeg, fonts, port, disk'],
  ['presets','Export presets','Reels/TikTok/Shorts/square/landscape'],
  ['caption-qc','Caption QC','Length, reading speed, safe areas'],
  ['hooks','Hook variants','5 ranked opening hooks'],
  ['tighten','Tighten proposals','Pauses + fillers, proposal only'],
  ['audio-qc','Audio QC','Loudness / true-peak pass-fail'],
  ['thumbnails','Thumbnail candidates','3 frames + headline sizes'],
  ['posting','Posting pack','Title, tags, comments (nothing posted)'],
  ['moments','Find 3 clips','Best-moment proposals'],
  ['broll','B-roll suggestions','Dead air + talking-head flags'],
  ['bilingual','Bilingual / RTL check','Arabic cues + shaping checks'],
  ['accessibility','Accessibility pack','SRT, VTT, transcript'],
  ['estimator','Render estimate','Time + size, labelled estimate'],
  ['templates','Client templates','Saved per-client styles'],
  ['queue','Batch queue (diagnostic)','Queue file check — renders use studio queue'],
  ['delivery-pack','Verify delivery pack','Approved clips pack check'],
  ['transcript-edit','Transcript edit proposal','Keep ranges from selected word cuts'],
  ['reframe','Smart reframe','9:16 crop + scene-change evidence'],
  ['caption-ass','Generate ASS captions','Karaoke, bold, minimal, Arabic RTL'],
  ['brand-check','Brand kit check','Safe areas, contrast and font'],
  ['proxy-generate','Generate edit proxy','540p speed-first; finals use original'],
  ['approval-pack','Approval pack','Local HTML preview and review notes'],
  ['watermark-plan','Watermark plan','Preview stamped; final clean by default'],
  ['archive-restore','Backup + verify restore','Metadata and captions; no video duplication'],
  ['autosave','Save recovery snapshot','Local recovery copy; never auto-applied'],
  ['render-cache','Render cache (diagnostic)','Lookup only — not yet wired into candidate renders'],
  ['storyboard','Build beat storyboard','Source-anchored beats with cached local frame previews'],
  ['beat-preview','Render beat previews','Separate cached 720p MP4 previews using the existing FFmpeg editor renderer'],
  ['astra-review','Astra 6.3 review','Transcript-grounded evidence ranking and editorial checks; read-only'],
  ['social-intel','Daily social intelligence','Local platform performance + public trend report; read-only'],
  ['local-ai','Local AI status','Private Ollama model and loopback API availability'],
  ['ai-creative','AI creative assistant','Local hooks, titles and source-anchored visual ideas'],
  ['update-check','Check for updates','Fetch/report only; never pulls or merges'],
  ['config-logging','Config + logging','Local config and structured log'],
  ['instruction-plan','Plan from instruction','Describe the edit; get editable steps'],
  ['social-pack','Social pack','IG/FB/TikTok/Shorts copy EN+AR, safe zones'],
  ['meta-pack','Meta pack','IG vs FB, cross-post list, dry-run manifest'],
  ['loop-plan','Loop plan','Loop score + seamless crossfade plan'],
];
const TOOL_CATEGORIES = [
  ['all','All (38)',null],
  ['discovery','Discovery & Hooks',['moments','hooks','instruction-plan','astra-review','transcript-edit','tighten']],
  ['captions','Captions & Arabic',['caption-qc','caption-ass','bilingual','accessibility','brand-check']],
  ['framing','Framing & Beats',['presets','reframe','broll','thumbnails','storyboard','beat-preview','loop-plan','proxy-generate','watermark-plan']],
  ['qc','QC & Safety',['health','audio-qc','estimator','templates','queue','delivery-pack','approval-pack','archive-restore','autosave','render-cache','update-check','config-logging']],
  ['social','Social & AI',['posting','social-pack','meta-pack','social-intel','local-ai','ai-creative']],
];
function toolMatches(tool, hint, label) {
  if (state.toolCategory !== 'all') {
    const cat = TOOL_CATEGORIES.find(entry => entry[0] === state.toolCategory);
    if (cat && cat[2] && !cat[2].includes(tool)) return false;
  }
  const q = String(state.toolQuery || '').trim().toLocaleLowerCase();
  if (!q) return true;
  return (tool + ' ' + label + ' ' + hint).toLocaleLowerCase().includes(q);
}
function applyToolFilter() {
  for (const chip of document.querySelectorAll('.tool-chip[data-tool-cat]')) {
    chip.setAttribute('aria-pressed', String(chip.dataset.toolCat === state.toolCategory));
  }
  for (const btn of document.querySelectorAll('.tool-grid button[data-tool]')) {
    const info = TOOL_BUTTONS.find(entry => entry[0] === btn.dataset.tool);
    if (info) btn.hidden = !toolMatches(info[0], info[2], info[1]);
  }
}
function toolArtifacts(result) {
  const data = result?.result || {};
  return [data.artifact, data.proxy_artifact, data.archive,
    ...(Array.isArray(data.artifacts) ? data.artifacts : [])].filter(item => item && item.url);
}
function toolsPanel() {
  const p = state.project, c = current();
  const result = state.toolResult;
  const chips = TOOL_CATEGORIES.map(([key,title]) =>
    `<button type="button" class="tool-chip" data-tool-cat="${key}" aria-pressed="${state.toolCategory === key}">${escapeText(title)}</button>`).join('');
  const grid = TOOL_BUTTONS.map(([tool,label,hint]) =>
    `<button type="button" class="button tool-button" data-tool="${tool}" ${state.toolBusy ? 'disabled' : ''} ${toolMatches(tool,hint,label) ? '' : 'hidden'}><strong>${label}</strong><small>${hint}</small>${state.toolBusy === tool ? '<small>Running…</small>' : ''}</button>`).join('');
  const artifacts = result && p ? toolArtifacts(result).map(item => {
    const path = String(item.url).split('/').map(encodeURIComponent).join('/');
    const href = `/api/projects/${p.id}/tool-files/${path}`;
    const isPage = String(item.name).toLowerCase().endsWith('.html');
    return `<a class="download" href="${href}" ${isPage ? 'target="_blank" rel="noopener noreferrer"' : 'download'}>${escapeText(item.label || item.name)}</a>`;
  }).join('') : '';
  const resultData = result?.result || {};
  const resultSummary = result ? `<section class="panel tool-result" aria-live="polite"><h3>${escapeText(result.tool)}</h3><p>${escapeText(result.summary)} <small class="hint">(${escapeText(result.seconds)}s measured)</small></p><div class="actions tool-artifacts">${artifacts}<button type="button" class="button" data-action="copy-tool-json">Copy result JSON</button></div><pre class="hint tool-json">${escapeText(JSON.stringify(resultData,null,2).slice(0,12000))}</pre></section>` : '<p class="hint">Pick a tool to run its local module and see the result here.</p>';
  const progress = state.toolBusy ? `<div class="tool-progress" role="status" aria-live="polite" aria-busy="true"><progress></progress><span id="tool-progress-label">Starting ${escapeText(state.toolBusy)}…</span></div>` : '';
  return `<div class="review-block tools-block"><h3>Tools ${c ? '· ' + escapeText(c.title || c.id) : ''}</h3>
    <p class="hint">Each action runs its real local module against this project${c ? ' and selected clip' : ''}. Proposals do not change edits or publish content. Preview exports are speed-first; final exports remain quality-first.</p>
    <div class="tool-filter-bar"><input id="tool-filter" class="search" type="search" placeholder="Filter 38 tools (e.g. Arabic, Astra, loop, social…)" aria-label="Filter studio tools" value="${escapeText(state.toolQuery)}"><div class="tool-chips" role="group" aria-label="Tool categories">${chips}</div></div>
    <div class="form-grid">${formField('Preset',`<select id="tool-preset">${options(platforms,p.platform || 'reels')}</select>`)}
    ${formField('Profile',`<select id="tool-profile">${options({final:'Final · quality-first',preview:'Preview · speed-first, do not deliver'},'final')}</select>`)}
    ${formField('ASS caption style',`<select id="tool-caption-style">${options({bold_punch:'Bold punch',karaoke:'Karaoke',minimal:'Minimal',arabic_rtl:'Arabic RTL'},'bold_punch')}</select>`)}
    ${formField('Logo corner',`<select id="tool-logo-corner">${options({'top-left':'Top left','top-right':'Top right','bottom-left':'Bottom left','bottom-right':'Bottom right'},'top-right')}</select>`)}</div>
    <div class="form-grid">${formField('Transcript words to delete (zero-based indexes)',`<input id="tool-delete-indexes" placeholder="e.g. 4, 5, 6">`)}
    ${formField('Transcript time ranges to delete (start,end seconds)',`<textarea id="tool-delete-ranges" rows="2" placeholder="e.g. 12.4, 13.2"></textarea>`)}
    ${formField('Focal X (0–1)',`<input id="tool-focal-x" type="number" min="0" max="1" step="0.01" value="0.5">`)}
    ${formField('Focal Y (0–1)',`<input id="tool-focal-y" type="number" min="0" max="1" step="0.01" value="0.5">`)}
    ${formField('Preview watermark text',`<input id="tool-watermark-text" maxlength="40" value="PREVIEW">`)}
    ${formField('Edit instruction (EN/AR)',`<input id="tool-instruction" dir="auto" maxlength="300" placeholder="Find strongest 10 moments, 30-60 second vertical clips, Arabic captions, export approved">`)}
    ${formField('Locale for hashtags (optional)',`<input id="tool-locale" maxlength="80" placeholder="e.g. Cairo, Egypt">`)}
    ${formField('Past metrics CSV (optional, learning loop)',`<textarea id="tool-metrics-csv" rows="3" placeholder="platform,clip,views,likes,comments,shares,saves,watch_through,hook_type,duration_s"></textarea>`)}</div>
    ${progress}
    <div class="tool-grid">${grid}</div>
    <div class="actions">${button('template-save','Save current style as template','',state.toolBusy)}${button('shortcuts','Keyboard shortcuts')}</div>
    ${resultSummary}
  </div>`;
}
function updateToolProgress(tool) {
  const label = $('#tool-progress-label');
  if (!label || !state.toolBusy) return;
  const elapsed = Math.max(0, (performance.now() - state.toolStartedAt) / 1000);
  const last = state.toolTimings[tool];
  const estimate = Number.isFinite(last)
    ? `last run ~${last.toFixed(1)}s; rough ETA ~${Math.max(0,last-elapsed).toFixed(1)}s`
    : 'ETA calibrating · first run on this machine';
  label.textContent = `Running ${tool} · elapsed ${clock(elapsed)} · ${estimate}`;
}
async function runTool(tool) {
  if (state.toolBusy) {
    notice('Wait for the current tool to finish.', true);
    return;
  }
  const preset = $('#tool-preset')?.value || state.project?.platform || 'reels';
  const profile = $('#tool-profile')?.value || 'final';
  const parseList = value => String(value || '').split(/[,\s]+/).filter(Boolean).map(Number);
  const rangeLines = String($('#tool-delete-ranges')?.value || '').split(/\r?\n/).filter(line => line.trim());
  const deleteRanges = rangeLines.map(line => line.split(/[,\s]+/).filter(Boolean).map(Number));
  const payload = {preset, profile, clip_id:current()?.id,
    delete_indexes:parseList($('#tool-delete-indexes')?.value),
    delete_ranges:deleteRanges,
    caption_style:$('#tool-caption-style')?.value || 'bold_punch',
    logo_corner:$('#tool-logo-corner')?.value || 'top-right',
    focal_x:Number($('#tool-focal-x')?.value ?? 0.5),
    focal_y:Number($('#tool-focal-y')?.value ?? 0.5),
    watermark_text:$('#tool-watermark-text')?.value || 'PREVIEW',
    instruction:$('#tool-instruction')?.value || '',
    locale:$('#tool-locale')?.value || '',
    metrics_csv:$('#tool-metrics-csv')?.value || '',
    fetch:true};
  clearInterval(state.toolTimer);
  state.toolBusy = tool; state.toolStartedAt = performance.now(); drawTab();
  updateToolProgress(tool);
  state.toolTimer = setInterval(() => updateToolProgress(tool), 500);
  const toolProjectId = state.project?.id || null;
  try {
    const url = state.project ? projectUrl('tools/' + tool) : '/api/tools/' + tool;
    const toolOutcome = await api(url, payload);
    if ((state.project?.id || null) !== toolProjectId) return;  // switched mid-run: drop stale result
    state.toolResult = toolOutcome;
    const seconds = Number(state.toolResult.seconds);
    if (Number.isFinite(seconds) && seconds > 0) state.toolTimings[tool] = seconds;
    notice(state.toolResult.summary);
  } finally {
    clearInterval(state.toolTimer); state.toolTimer = null; state.toolBusy = '';
    if (state.tab === 'tools') drawTab();
  }
}
let paletteItems = [], paletteActive = 0;
function buildPaletteItems() {
  const items = [
    {label:'Go to Project library', meta:'View', run:() => { location.hash = 'projects'; }},
    {label:'Go to Review desk', meta:'View', run:() => { location.hash = state.project ? `desk/${state.project.id}` : 'desk'; }},
    {label:'Go to Export center', meta:'View', run:() => { location.hash = state.project ? `exports/${state.project.id}` : 'exports'; }},
    {label:'Go to Publishing desk', meta:'View', run:() => { location.hash = state.project ? `publish/${state.project.id}` : 'publish'; }},
    {label:'Import project', meta:'Action', run:() => importDialog()},
    {label:'Toggle 3D depth motion', meta:'Visual', run:() => { if (depthAllowed()) { depthEnabled = !depthEnabled; try { localStorage.setItem('clipops-depth-motion', depthEnabled ? 'on' : 'off'); } catch {} syncDepth(); } }},
    {label:'Run health check', meta:'Diagnostic', run:async () => { const r = await api('/api/tools/health', {}); notice(r.summary); }},
    {label:'Keyboard shortcuts', meta:'Help', run:() => shortcutsDialog()},
  ];
  for (const [key, label] of Object.entries(tabNames)) {
    items.push({label:`Open tab: ${label}`, meta:'Inspector', run:() => {
      if (!state.project) return;
      state.view = 'desk'; state.tab = key;
      if (location.hash !== `#desk/${state.project.id}`) history.replaceState(null, '', `#desk/${state.project.id}`);
      draw();
    }});
  }
  for (const c of (state.project?.candidates || []).slice(0, 20)) {
    items.push({label:`Select clip: ${c.title || c.id}`, meta:`${clock(c.start)}–${clock(c.end)}`, run:() => {
      if (state.clipId !== c.id) state.cutDraft = null;
      state.view = 'desk'; state.clipId = c.id; state.sourceView = false;
      state.creative = null; state.proposal = null; state.visual = null; state.moments = null;
      if (state.project && location.hash !== `#desk/${state.project.id}`) history.replaceState(null, '', `#desk/${state.project.id}`);
      draw();
    }});
  }
  for (const [tool, label, hint] of TOOL_BUTTONS) {
    items.push({label:`${label} (${tool})`, meta:'Tool', search:hint, run:() => {
      if (!state.project) { notice('Open a project first to run project tools.', true); return; }
      if (state.toolBusy) { notice('Wait for the current tool to finish.', true); return; }
      state.view = 'desk'; state.tab = 'tools';
      if (location.hash !== `#desk/${state.project.id}`) history.replaceState(null, '', `#desk/${state.project.id}`);
      draw();
      runTool(tool).catch(notifyError);
    }});
  }
  return items;
}
function renderPaletteItems(query='') {
  const list = $('#palette-list');
  const input = $('#palette-input');
  if (!list) return;
  const q = String(query || '').trim().toLocaleLowerCase();
  paletteItems = buildPaletteItems().filter(item =>
    !q || (item.label + ' ' + item.meta + ' ' + (item.search || '')).toLocaleLowerCase().includes(q));
  paletteActive = 0;
  list.innerHTML = paletteItems.slice(0, 30).map((item, idx) =>
    `<li role="none"><button type="button" id="palette-opt-${idx}" role="option" class="palette-item" data-palette-idx="${idx}" aria-selected="${idx === 0}"><span dir="auto">${escapeText(item.label)}</span><small>${escapeText(item.meta)}</small></button></li>`).join('')
    || '<li role="none"><p class="hint">No matching commands.</p></li>';
  if (input) {
    if (paletteItems.length) input.setAttribute('aria-activedescendant', 'palette-opt-0');
    else input.removeAttribute('aria-activedescendant');
  }
}
function runPaletteItem(idx) {
  const item = paletteItems[idx];
  if (!item) return;
  closeDialog();
  Promise.resolve(item.run()).catch(notifyError);
}
function openCommandPalette() {
  if (state.transfer?.active) { notice('Finish or pause the active upload before opening the command palette.', true); return; }
  openDialog('Command palette', '<input id="palette-input" type="search" role="combobox" aria-autocomplete="list" aria-expanded="true" aria-controls="palette-list" dir="auto" placeholder="Jump to view, clip, tab, or any of the 38 tools…" aria-label="Search commands" autocomplete="off"><ul id="palette-list" role="listbox" aria-label="Commands"></ul>');
  renderPaletteItems('');
  $('#palette-input')?.focus();
}
function shortcutsDialog() {
  openDialog('Keyboard shortcuts', `<ul class="rationale">
    <li><strong>Ctrl+K</strong> — open command palette</li>
    <li><strong>Space</strong> — play / pause preview</li>
    <li><strong>J / K</strong> — previous / next candidate</li>
    <li><strong>1–6</strong> — switch inspector tabs (Details, Captions, Creative, Tools, Settings, Review)</li>
    <li><strong>← / →</strong> — switch inspector tabs when tab strip is focused</li>
    <li><strong>Ctrl+Z</strong> — undo last saved project edit (shared with agents)</li>
    <li><strong>Ctrl+Y / Ctrl+Shift+Z</strong> — redo the last undone project edit</li>
    <li><strong>?</strong> — this help</li></ul>
    <p class="hint">Shortcuts pause while you type in a field.</p>`);
}
document.addEventListener('keydown', async event => {
  const typing = event.target.matches?.('input, textarea, select, [contenteditable]');
  const modifier = event.ctrlKey || event.metaKey;
  if (modifier && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    if (!$('#dialog')?.open) openCommandPalette();
    return;
  }
  if ($('#dialog')?.open) {
    if (event.target.id === 'palette-input' && event.key === 'Escape') {
      event.preventDefault();
      closeDialog();
      return;
    }
    if ((event.target.id === 'palette-input' || event.target.classList?.contains('palette-item')) && ['ArrowDown','ArrowUp','Enter'].includes(event.key)) {
      const buttons = [...document.querySelectorAll('.palette-item')];
      if (!buttons.length) return;
      event.preventDefault();
      if (event.key === 'Enter') { runPaletteItem(paletteActive); return; }
      paletteActive = (paletteActive + (event.key === 'ArrowDown' ? 1 : -1) + buttons.length) % buttons.length;
      buttons.forEach((b, i) => b.setAttribute('aria-selected', String(i === paletteActive)));
      $('#palette-input')?.setAttribute('aria-activedescendant', buttons[paletteActive].id);
      buttons[paletteActive].scrollIntoView({block:'nearest'});
    }
    return;  // no shortcuts behind a modal, including undo/redo
  }
  if (modifier && !typing && event.key.toLowerCase() === 'z') {
    event.preventDefault();
    try {
      if (event.shiftKey) await restoreProjectHistory('redo');
      else await restoreProjectHistory('undo');
    } catch(error) { notifyError(error); }
    return;
  }
  if (modifier && !typing && event.key.toLowerCase() === 'y') {
    event.preventDefault();
    try { await restoreProjectHistory('redo'); } catch(error) { notifyError(error); }
    return;
  }
  if (typing || modifier || event.altKey) return;
  if (event.target.matches?.('.tabs button[data-tab]') && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
    const keys = Object.keys(tabNames);
    const idx = keys.indexOf(event.target.dataset.tab);
    const next = keys[(idx + (event.key === 'ArrowRight' ? 1 : -1) + keys.length) % keys.length];
    event.preventDefault();
    state.tab = next; drawTab();
    document.querySelector(`.tabs button[data-tab="${next}"]`)?.focus();
    return;
  }
  if (event.target.matches?.('button, a, select') && (event.key === ' ' || /^[1-6]$/.test(event.key))) return;
  try {
    if (event.key === '?') shortcutsDialog();
    else if (event.key === ' ' && $('#video')) { event.preventDefault(); const v = $('#video'); v.paused ? v.play() : v.pause(); }
    else if ((event.key === 'j' || event.key === 'k') && state.project?.candidates?.length) {
      const ids = state.project.candidates.map(c => c.id);
      const i = Math.max(0, ids.indexOf(state.clipId));
      state.clipId = ids[Math.min(ids.length - 1, Math.max(0, i + (event.key === 'k' ? 1 : -1)))];
      state.creative = null; state.proposal = null; state.visual = null; draw();
    } else if (/^[1-6]$/.test(event.key) && state.view === 'desk') {
      state.tab = Object.keys(tabNames)[Number(event.key) - 1]; drawTab();
    }
  } catch(error) { notifyError(error); }
});

async function boot() {
  const session = await api('/api/session'); state.csrf = session.csrf; state.model = session.local_model; state.session = session;
  state.projects = await api('/api/projects'); await route();
  setInterval(async () => {
    const p = state.project;
    if (!p || (!p.busy && p.status !== 'processing') || state.view !== 'desk' || state.busy || $('#dialog').open || document.hidden) return;
    // A finishing render must not replace a transcript edit in progress.
    if (document.activeElement?.matches('input:not([type="range"]), textarea, select')) return;
    try {
      const updated = await api(`/api/projects/${p.id}`);
      if (state.project?.id !== p.id || state.busy) return;
      if (JSON.stringify([p.busy,p.status,p.stage,p.progress,p.error]) !== JSON.stringify([updated.busy,updated.status,updated.stage,updated.progress,updated.error])) {
        setClip(updated); draw();
      }
    } catch(error) { notice(error.message,true); }
  }, 1300);
}
boot().catch(error => { $('#main').innerHTML = empty('Workspace unavailable', error.message); $('#main').setAttribute('aria-busy','false'); });
