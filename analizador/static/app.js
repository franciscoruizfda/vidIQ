'use strict';
const TOKEN = document.querySelector('meta[name="lupa-token"]').content;
const $app = document.getElementById('app');
const AREAS = ['título', 'miniatura', 'gancho', 'estructura', 'contenido', 'seo', 'descripción', 'etiquetas', 'engagement', 'posicionamiento', 'canal'];
const STEP_LABEL = {video: 'Datos del video, miniatura y transcripción', variantes: 'Prueba A/B/C de título y miniatura',
  privado: 'Datos privados de tu canal (Analytics)', canal: 'Videos del canal (línea base)',
  competencia: 'Competencia en la búsqueda', ejemplos: 'Videos del mismo tema (ejemplos)', 'análisis': 'Análisis e informe', error: 'Error'};
let pollTimer = null;
let current = null;

// ---------------------------------------------------------------- utilidades
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const num = n => n == null ? 'n/d' : Number(n).toLocaleString('es-AR', {maximumFractionDigits: 2});
const compact = n => n == null ? 'n/d' : Intl.NumberFormat('es-AR', {notation: 'compact', maximumFractionDigits: 1}).format(n);
const secs = t => { if (t == null) return null; const p = String(t).split(':').map(Number); return p.reduce((a, b) => a * 60 + b, 0); };
const hms = s => { if (s == null) return 'n/d'; s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60;
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(x).padStart(2, '0')}` : `${m}:${String(x).padStart(2, '0')}`; };
const scoreClass = s => s == null ? 'na' : s >= 8 ? 'good' : s >= 5 ? 'mid' : 'bad';

async function api(path, body) {
  const opt = body === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Lupa-Token': TOKEN}, body: JSON.stringify(body)};
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({error: 'Respuesta no válida del servidor.'}));
  if (!r.ok) throw new Error(data.error || 'Error ' + r.status);
  return data;
}

function toast(msg, bad) {
  const t = document.getElementById('toast');
  t.textContent = msg; t.className = 'show' + (bad ? ' bad' : '');
  clearTimeout(toast.t); toast.t = setTimeout(() => t.className = '', 4000);
}

// los estilos dinámicos se aplican por CSSOM (la política de seguridad bloquea style="" en línea)
function applyDynamic(root = $app) {
  root.querySelectorAll('[data-w]').forEach(e => e.style.width = e.dataset.w + '%');
  root.querySelectorAll('[data-h]').forEach(e => e.style.height = e.dataset.h + '%');
  root.querySelectorAll('[data-left]').forEach(e => e.style.left = e.dataset.left + '%');
  root.querySelectorAll('[data-bg]').forEach(e => e.style.background = e.dataset.bg);
}

function render(html) { $app.innerHTML = html; applyDynamic(); $app.focus({preventScroll: true}); }

// ---------------------------------------------------------------- rutas
function route() {
  clearInterval(pollTimer);
  const h = location.hash.slice(1) || '/';
  const [, view, id] = h.split('/');
  document.querySelectorAll('.top nav a').forEach(a => a.classList.toggle('active', a.getAttribute('href') === '#/' + (view || '')));
  if (!view) return home();
  if (view === 'r') return report(id, h.split('/')[3] || 'resumen');
  if (view === 'job') return job(id);
  if (view === 'manual') return manual();
  if (view === 'ideas') return ideas();
  if (view === 'ajustes') return settings();
  if (view === 'canales') return channels(id, h.split('/').slice(3).join('/'));
  home();
}
window.addEventListener('hashchange', route);

// ---------------------------------------------------------------- inicio
async function home() {
  render(`<section class="hero">
    <h1>¿Por qué este video funciona, o no?</h1>
    <p>Pegá el enlace de cualquier video público. Lupa revisa título, miniatura, SEO, gancho y ritmo,
    lo compara con el canal y con la competencia, y te dice qué cambiar primero.</p>
    <form id="go" class="go">
      <input id="url" type="url" required placeholder="https://www.youtube.com/watch?v=…" aria-label="Enlace del video" autocomplete="off">
      <button>Analizar</button>
    </form>
    <details class="advanced"><summary>Opciones</summary>
      <div class="grid2">
        <label>Búsqueda para comparar competencia<input id="query" placeholder="Se infiere del título si queda vacío"></label>
        <label>Palabra clave principal<input id="keyword" placeholder="Opcional"></label>
        <label>Objetivo del video<select id="goal"><option value="ambos">Búsqueda y recomendados</option>
          <option value="busqueda">Sobre todo búsqueda</option><option value="sugeridos">Sobre todo recomendados</option></select></label>
        <label>Región / idioma de búsqueda<span class="row"><input id="region" maxlength="2" placeholder="AR"><input id="lang" maxlength="5" placeholder="es"></span></label>
        <label class="check"><input id="channel" type="checkbox" checked> Comparar con el canal</label>
        <label class="check"><input id="competitors" type="checkbox" checked> Comparar con la competencia</label>
      </div>
    </details>
    <div id="status" class="chips"></div>
  </section>
  <section><h2>Análisis guardados</h2><div id="history" class="history"><p class="muted">Cargando…</p></div></section>`);
  document.getElementById('go').onsubmit = async e => {
    e.preventDefault();
    const v = id => document.getElementById(id);
    try {
      const j = await api('/api/analyze', {url: v('url').value, query: v('query').value, keyword: v('keyword').value,
        goal: v('goal').value, region: v('region').value.toUpperCase(), lang: v('lang').value,
        channel: v('channel').checked, competitors: v('competitors').checked});
      location.hash = '#/job/' + j.id;
    } catch (err) { toast(err.message, true); }
  };
  api('/api/status').then(s => {
    document.getElementById('status').innerHTML =
      chip(s.ytdlp, 'yt-dlp', 'pip3 install yt-dlp') + chip(s.api_key, 'API de YouTube', 'opcional, en Ajustes') +
      chip(s.pillow, 'Análisis de miniatura', 'pip3 install pillow') + chip(s.google.channels.length, 'Cuenta de Google', 'opcional, en Mis canales') +
      (!s.ytdlp && !s.api_key ? '<p class="warn">Sin yt-dlp ni API key solo se obtiene el título. Instalá yt-dlp o usá la <a href="#/manual">carga manual</a>.</p>' : '');
  }).catch(() => {});
  try {
    const list = await api('/api/reports');
    document.getElementById('history').innerHTML = list.length ? list.map(r => `<a class="card hist" href="#/r/${r.id}">
      ${r.thumbnail ? `<img src="/files/${r.id}/thumbnail.jpg" alt="">` : '<div class="noimg">sin miniatura</div>'}
      <div><strong>${esc(r.title)}</strong><span class="muted">${esc(r.channel || '')} · ${compact(r.views)} vistas</span>
      <span class="muted">${new Date(r.created).toLocaleString('es-AR', {hour12: false})}</span>
      <span class="pill ${scoreClass(r.average)}">promedio ${r.average ?? 'n/d'}</span>${r.alerts ? `<span class="pill bad">${r.alerts} prioridad alta</span>` : ''}</div></a>`).join('')
      : '<p class="muted">Todavía no analizaste ningún video.</p>';
  } catch (err) { document.getElementById('history').textContent = err.message; }
}
const chip = (ok, label, hint) => `<span class="chip ${ok ? 'ok' : 'off'}" title="${esc(ok ? 'Disponible' : hint)}">${ok ? '✓' : '–'} ${label}${ok ? '' : ` <small>${esc(hint)}</small>`}</span>`;

// ---------------------------------------------------------------- progreso
function job(id) {
  render(`<section class="card narrow"><h1>Analizando…</h1><ol id="steps" class="steps"></ol><p id="jobmsg" class="muted">Esto puede tardar entre 20 segundos y un par de minutos.</p></section>`);
  const tick = async () => {
    let j;
    try { j = await api('/api/jobs/' + id); } catch (err) { clearInterval(pollTimer); document.getElementById('jobmsg').textContent = err.message; return; }
    const order = ['video', 'variantes', ...(j.steps.some(s => s.step === 'privado') ? ['privado'] : []), 'canal', 'competencia', 'ejemplos', 'análisis'];
    const steps = order.map(n => j.steps.find(s => s.step === n) || {step: n, status: 'pending', detail: ''}).concat(j.steps.filter(s => !order.includes(s.step)));
    document.getElementById('steps').innerHTML = steps.map(s => `<li class="${s.status}"><span class="ico">${{ok: '✓', error: '!', running: '◌', pending: '·'}[s.status] || '·'}</span>
      <div><strong>${esc(STEP_LABEL[s.step] || s.step)}</strong><small>${esc(s.detail || '')}</small></div></li>`).join('');
    if (j.status === 'done') { clearInterval(pollTimer); location.hash = '#/r/' + j.report; }
    if (j.status === 'error') {
      clearInterval(pollTimer);
      document.getElementById('jobmsg').innerHTML = `<span class="warn">No se pudo obtener el video: ${esc(j.error)}</span><br>
        Probá instalar o actualizar yt-dlp (<code>pip3 install -U yt-dlp</code>), agregar una API key en <a href="#/ajustes">Ajustes</a>
        o cargar los datos en <a href="#/manual">Carga manual</a>.`;
    }
  };
  tick(); pollTimer = setInterval(tick, 1200);
}

// ---------------------------------------------------------------- informe
const TABS = [['resumen', 'Resumen'], ['ab', 'Variantes A/B/C'], ['privado', 'Mis datos'], ['miniatura', 'Miniatura'],
  ['titulo', 'Título y SEO'], ['gancho', 'Gancho y ritmo'], ['ejemplos', 'Ejemplos del tema'], ['canal', 'Canal'],
  ['competencia', 'Competencia'], ['transcripcion', 'Transcripción']];
const tabVisible = (k, r) => k === 'privado' ? !!r.sections.privado : true;

async function report(id, tab) {
  if (!current || current.id !== id) {
    render('<p class="muted">Cargando informe…</p>');
    try { current = await api('/api/reports/' + id); } catch (err) { render(`<p class="warn">${esc(err.message)}</p>`); return; }
  }
  const r = current, v = r.video, S = r.sections;
  const views = {resumen: tabSummary, ab: tabAB, privado: tabPrivate, miniatura: tabThumb, titulo: tabTitle, gancho: tabHook,
    ejemplos: tabExamples, canal: tabChannel, competencia: tabComp, transcripcion: tabTranscript};
  render(`<section class="rhead">
    ${r.files.includes('thumbnail.jpg') ? `<img class="rthumb" src="/files/${id}/thumbnail.jpg" alt="Miniatura">` : ''}
    <div><h1>${esc(v.title)}</h1>
      <p class="muted">${esc(v.channel_title || '')}${v.channel_subscribers ? ' · ' + compact(v.channel_subscribers) + ' suscriptores' : ''}
       · ${(v.published_at || '').slice(0, 10)} · ${esc(v.duration)} (${esc(v.format)})</p>
      <div class="stats"><span><b>${compact(v.views)}</b> vistas</span><span><b>${compact(v.likes)}</b> me gusta</span>
        <span><b>${compact(v.comments)}</b> comentarios</span><span>palabra clave: <b>${esc(r.keyword || 'n/d')}</b> <small>(${esc(r.keyword_source)})</small></span></div>
      <div class="actions"><a class="button ghost" href="${esc(v.url)}" target="_blank" rel="noreferrer">Ver en YouTube</a>
        <a class="button ghost" href="/files/${id}/report.md?download">Descargar informe .md</a>
        <button class="ghost" id="copy">Copiar pedido para Claude</button>
        <button class="ghost danger" id="del">Eliminar</button></div>
      <form id="redo" class="redo"><label>Palabra clave<input id="redokw" value="${esc(r.keyword || '')}" placeholder="vacío = inferir"></label>
        <select id="redogoal">${[['ambos', 'Búsqueda y recomendados'], ['busqueda', 'Búsqueda'], ['sugeridos', 'Recomendados']].map(([k, l]) => `<option value="${k}" ${r.goal === k ? 'selected' : ''}>${l}</option>`).join('')}</select>
        <button class="ghost">Recalcular</button></form>
    </div></section>
    ${S.variantes?.metrics?.test ? `<a class="abbanner" href="#/r/${id}/ab"><b>Prueba A/B/C activa</b> · ${S.variantes.metrics.titles.length} títulos y ${S.variantes.metrics.thumbnails.length} miniaturas en prueba → ver variantes</a>` : ''}
    <nav class="tabs">${TABS.filter(([k]) => tabVisible(k, r)).map(([k, l]) => `<a href="#/r/${id}/${k}" class="${k === tab ? 'active' : ''}">${l}</a>`).join('')}</nav>
    <section class="tab">${(views[tab] || tabSummary)(r, S, id)}</section>`);
  if (tab === 'ab') bindCompare(r, id, tab);
  document.getElementById('copy').onclick = () => copyPrompt(id);
  const del = document.getElementById('del');
  del.onclick = async () => {
    if (!del.dataset.armed) { del.dataset.armed = '1'; del.textContent = 'Confirmar: eliminar'; return; }
    await api(`/api/reports/${id}/delete`, {}); current = null; location.hash = '#/';
  };
  document.getElementById('redo').onsubmit = async e => {
    e.preventDefault();
    try {
      await api(`/api/reports/${id}/reanalyze`, {keyword: document.getElementById('redokw').value, goal: document.getElementById('redogoal').value});
      current = null; report(id, tab); toast('Análisis recalculado.');
    } catch (err) { toast(err.message, true); }
  };
  const more = document.getElementById('kwmore');
  if (more) more.onclick = () => { location.hash = '#/ideas'; setTimeout(() => { const q = document.getElementById('kq'); if (q) { q.value = r.keyword || ''; document.getElementById('kform').requestSubmit(); } }, 50); };
}

function recItem(x) {
  return `<li class="rec ${x.level}"><div class="rtop"><span class="pill ${x.level}">${esc(x.level)}</span><span class="area">${esc(x.area)}</span>
    ${x.effort ? `<span class="muted">esfuerzo ${esc(x.effort)}</span>` : ''}${x.level_original ? `<span class="muted">(bajó de ${esc(x.level_original)}: el nicho no la respalda)</span>` : ''}</div>
    <p>${esc(x.msg)}</p>${x.action ? `<p class="act">→ ${esc(x.action)}</p>` : ''}
    ${x.evidence ? `<blockquote>${esc(String(x.evidence).slice(0, 260))}</blockquote>` : ''}${x.proof ? proofBlock(x.proof) : ''}</li>`;
}

// miniatura de un video de ejemplo: la copia local si se descargó, si no la de YouTube
const exThumb = vid => current && (current.example_thumbs || []).includes(vid) ? `/files/${current.id}/examples/${vid}.jpg` : `https://i.ytimg.com/vi/${vid}/mqdefault.jpg`;
const VERDICT = {apoya: ['good', 'El tema lo respalda'], contradice: ['bad', 'El tema hace lo contrario y le va bien'],
  neutral: ['mid', 'Sin diferencia clara en el tema'], 'pocos datos': ['na', 'Pocos datos para comparar']};

function exCard(x, extra = '') {
  return `<a class="ex" href="${esc(x.url)}" target="_blank" rel="noreferrer"><img src="${exThumb(x.id)}" alt="" loading="lazy">
    <span><b>${esc(x.title)}</b><small class="muted">${esc(x.channel || '')} · ${compact(x.views)} vistas${x.age_days != null ? ' · ' + x.age_days + ' d' : ''}</small>
    <small><span class="pill ${x.perf >= 1.5 ? 'good' : x.perf >= 0.8 ? 'mid' : 'bad'}">${num(x.perf)}×</span> <span class="muted">${esc(x.perf_label || '')} · ${esc(x.source)}</span></small>${extra}</span></a>`;
}

function proofBlock(p) {
  const [cls, label] = VERDICT[p.verdict] || VERDICT['pocos datos'];
  const list = p.verdict === 'contradice' ? p.counter : p.examples;
  return `<details class="proof" ${p.verdict === 'apoya' || p.verdict === 'contradice' ? 'open' : ''}><summary><span class="pill ${cls}">${label}</span> Ejemplos reales (${p.n_yes + p.n_no} videos del tema)</summary>
    <p class="small">${esc(p.summary)}</p>
    ${list?.length ? `<p class="small muted">${p.verdict === 'contradice' ? 'Videos que NO siguen la regla y funcionan:' : `Videos que ${esc(p.do)} y funcionan:`}</p><div class="exs">${list.map(x => exCard(x)).join('')}</div>` : ''}
    ${p.verdict === 'contradice' && p.examples?.length ? `<p class="small muted">Y algunos que sí la siguen:</p><div class="exs">${p.examples.slice(0, 2).map(x => exCard(x)).join('')}</div>` : ''}
  </details>`;
}

function tabAB(r, S, id) { return abDetected(r, S, id) + tabCompare(r, S, id); }

function abDetected(r, S, id) {
  const va = S.variantes;
  if (!va) return '<div class="card"><p>En este análisis no se buscó una prueba A/B activa (se busca en los análisis nuevos).</p></div>';
  const m = va.metrics;
  if (!m.test) return `<div class="card"><h2>Prueba A/B/C</h2><p>${esc(m.note || 'Sin prueba detectada.')}</p></div>`;
  const thumbOf = l => m.thumbnails.find(t => t.letter === l);
  const variants = m.paired ? m.combos.map(c => ({letter: c.title_letter, title: m.titles.find(t => t.letter === c.title_letter), thumb: thumbOf(c.thumb_letter), count: c.count}))
    : m.titles.map(t => ({letter: t.letter, title: t, thumb: m.thumbnails.length === 1 ? m.thumbnails[0] : null, count: t.count}));
  const extraThumbs = m.paired ? [] : m.thumbnails.length > 1 ? m.thumbnails : [];
  const tRow = t => { const tm = t.metrics; return metricRows([['Caracteres', tm.chars], ['Mayúsculas', Math.round(tm.caps_ratio * 100) + '%'],
    ['Número / pregunta', `${tm.has_number ? 'sí' : 'no'} / ${tm.question ? 'sí' : 'no'}`], ['Primera persona', tm.first_person ? 'sí' : 'no'],
    ['Palabra clave', tm.keyword_in_title ? `sí (car. ${tm.keyword_char_pos})` : 'no']]); };
  const thRow = t => t?.metrics ? metricRows([['Brillo', t.metrics.brightness], ['Contraste a tamaño chico', t.metrics.contrast_small],
    ['Colorido', t.metrics.colorfulness], ['Detalle / desorden', t.metrics.edge_density]]) : '';
  return `<div class="card"><h2>Prueba A/B/C activa: ${variants.length} variantes</h2>
    <p>Lupa visitó la búsqueda ${m.found} veces como un espectador anónimo distinto y anotó qué versión le tocó.
    <b>Quién va ganando no se puede ver desde afuera:</b> YouTube elige por proporción de tiempo de reproducción y el resultado
    solo aparece en YouTube Studio → el video → Probar y comparar. Las veces que apareció cada variante reflejan el reparto, no el rendimiento.</p></div>
    <div class="variants">${variants.map(v => `<div class="card variant"><div class="vhead"><span class="vletter">${esc(v.letter)}</span><small class="muted">vista ${v.count} de ${m.found} veces</small></div>
      ${v.thumb?.file ? `<img class="wide" src="/files/${id}/variants/${esc(v.thumb.file)}" alt="Miniatura ${esc(v.thumb.letter)}">` : ''}
      <h3>${esc(v.title?.title || '')}</h3>${v.title ? tRow(v.title) : ''}${thRow(v.thumb)}
      ${v.title?.flags?.length ? `<ul class="plain small">${v.title.flags.map(f => `<li><span class="pill ${f.level}">${esc(f.level)}</span> ${esc(f.msg)}</li>`).join('')}</ul>` : ''}
      ${v.title?.similar?.items?.length ? `<h4>Títulos parecidos en el tema <span class="pill ${v.title.similar.median_perf >= 1.2 ? 'good' : v.title.similar.median_perf >= 0.8 ? 'mid' : 'bad'}">${num(v.title.similar.median_perf)}× mediana</span></h4>
        <div class="exs">${v.title.similar.items.map(x => exCard(x, x.shared?.length ? `<small class="muted">en común: ${esc(x.shared.join(', '))}</small>` : '')).join('')}</div>` : ''}
    </div>`).join('')}</div>
    ${extraThumbs.length ? `<div class="card"><h2>Miniaturas en prueba</h2><div class="variants">${extraThumbs.map(t => `<div><b>${esc(t.letter)}</b> <small class="muted">${t.count} veces</small>${t.file ? `<img class="wide" src="/files/${id}/variants/${esc(t.file)}" alt="">` : ''}${thRow(t)}</div>`).join('')}</div></div>` : ''}
    <div class="card"><h2>Cómo leerla</h2><ul class="plain">
      <li>Cada variante es una hipótesis distinta: ${esc((m.title_differences || []).join(' · '))}.</li>
      <li>«Títulos parecidos en el tema» muestra cómo rinden videos del mismo nicho con palabras en común: es una pista de qué ángulo ya funciona, no una predicción.</li>
      <li>Para ver el resultado: YouTube Studio → Contenido → el video → Probar y comparar. Si conectás tu cuenta de Google en <a href="#/canales">Mis canales</a>, Lupa suma tus datos privados (retención, tráfico) al informe.</li></ul></div>`;
}

function tabExamples(r, S, id) {
  const ref = r.references || {};
  if (ref.error) return `<div class="card"><p class="warn">No se pudieron armar los ejemplos: ${esc(ref.error)}</p></div>`;
  const withProof = [...r.recommendations, ...r.strengths].filter(x => x.proof);
  return `<div class="card"><h2>Videos del mismo tema que funcionan</h2>
    <p class="muted small">${ref.n_search || 0} videos de búsquedas del mismo tema y ${ref.n_channel || 0} del canal. Rendimiento = vistas por día frente a la mediana
    del tema (o vistas frente a la mediana del canal). Es una comparación con datos públicos: el tema y el canal pesan más que cualquier regla.</p>
    <div class="exs">${(ref.top_topic || []).map(x => exCard(x)).join('') || '<p class="muted">Sin datos.</p>'}</div>
    ${ref.top_channel?.length ? `<h3>Los que mejor le fueron al canal</h3><div class="exs">${ref.top_channel.map(x => exCard(x)).join('')}</div>` : ''}</div>
    <div class="card"><h2>Cada consejo, con ejemplos</h2>${withProof.length ? `<ol class="recs">${withProof.map(recItem).join('')}</ol>` : '<p class="muted">Ningún consejo de este informe tiene una regla comparable.</p>'}</div>`;
}

function tabPrivate(r, S) {
  const P = S.privado;
  if (!P) return '<div class="card"><p>Este video no es de un canal conectado. Conectá tu cuenta en <a href="#/canales">Mis canales</a>.</p></div>';
  const m = P.metrics, t = m.totals || {}, b = m.baseline || {}, ret = m.retention || [];
  const maxp = Math.max(100, ...ret.map(p => p.pct));
  return `<div class="cols"><div class="card"><h2>Datos de YouTube Analytics</h2><p class="muted small">${esc(m.channel_title || '')} · ${esc(m.period?.start || '')} a ${esc(m.period?.end || '')}. Solo lectura.</p>
    ${m.note ? `<p class="warn">${esc(m.note)}</p>` : ''}
    ${metricRows([['Vistas', num(t.views)], ['Minutos vistos', num(t.estimatedMinutesWatched)], ['Duración media vista', t.averageViewDuration != null ? hms(t.averageViewDuration) : 'n/d'],
      ['% medio visto', `${num(t.averageViewPercentage)}% <small class="muted">(mediana del canal ${num(b.averageViewPercentage)}%)</small>`],
      ['Impresiones / CTR', m.impressions ? `${num(m.impressions.impressions)} · ${num(m.impressions.ctr)}% <small class="muted">(canal ${num(m.impressions.baseline_ctr)}%)</small>` : '<span class="muted">la API no los entregó</span>'],
      ['Suscriptores ganados', num(t.subscribersGained)], ['Me gusta / comentarios / compartidos', `${num(t.likes)} / ${num(t.comments)} / ${num(t.shares)}`]])}
    <ol class="recs">${P.flags.map(recItem).join('')}</ol>
    ${(m.errors || []).length ? `<details><summary class="muted small">Consultas sin datos (${m.errors.length})</summary><ul class="plain small">${m.errors.map(e => `<li>${esc(e)}</li>`).join('')}</ul></details>` : ''}</div>
    <div class="card"><h2>Retención</h2>${ret.length ? `<div class="pace ret">${ret.filter((_, i) => i % 2 === 0).map(p => `<div title="${hms(p.t)}: ${p.pct}%"><i data-h="${Math.round(p.pct / maxp * 100)}"></i></div>`).join('')}</div>
      <p class="muted small">% de la audiencia que sigue viendo en cada momento. A los 30 s: <b>${num(m.retention_30s)}%</b>.</p>
      ${(m.biggest_drops || []).length ? `<h3>Dónde se va la gente y qué se dice ahí</h3><table class="kv">${m.biggest_drops.map(d => `<tr><th>${esc(d.from)}–${esc(d.to)}<br><small class="warn">−${d.drop_pts} pts</small></th><td>${esc(d.said || '(sin voz)')}</td></tr>`).join('')}</table>` : ''}`
      : '<p class="muted">Sin curva de retención todavía.</p>'}
    ${(m.traffic || []).length ? `<h3>De dónde vienen las vistas</h3><table class="kv">${m.traffic.map(x => `<tr><th>${esc(x.label || x.insightTrafficSourceType)}</th><td>${num(x.views)} vistas${x.share != null ? ` <small class="muted">(${Math.round(x.share * 100)}%)</small>` : ''}</td></tr>`).join('')}</table>` : ''}
    ${(m.search_terms || []).length ? `<h3>Búsquedas que traen vistas</h3><table class="kv">${m.search_terms.map(x => `<tr><th>${esc(x.term)}</th><td>${num(x.views)} vistas</td></tr>`).join('')}</table>` : ''}
    ${(m.suggested_from || []).length ? `<h3>Videos junto a los que te sugieren</h3><ul class="plain small">${m.suggested_from.map(x => `<li><a href="${esc(x.url)}" target="_blank" rel="noreferrer">${esc(x.title || x.id)}</a> · ${num(x.views)} vistas</li>`).join('')}</ul>` : ''}</div></div>`;
}

// ---------------------------------------------------------------- mis canales (Google)
async function channels(sub, rest) {
  if (sub === 'ok') toast('Cuenta de Google conectada.');
  if (sub === 'ok-sin-analytics') toast('Conectado, pero sin permiso de Analytics: volvé a conectar y marcá ambas casillas.', true);
  if (sub === 'error') toast(decodeURIComponent(rest || 'No se pudo conectar.'), true);
  let s;
  try { s = await api('/api/status'); } catch (err) { render(`<p class="warn">${esc(err.message)}</p>`); return; }
  const g = s.google;
  if (!g.client) {
    render(`<section class="card narrow"><h1>Mis canales</h1><p>Para conectar tu cuenta de Google primero hay que cargar una vez el «cliente OAuth» de tu proyecto de Google Cloud.
      Es gratis y lleva unos 5 minutos: seguí los pasos en <a href="#/ajustes">Ajustes → Cuenta de Google</a>.</p></section>`);
    return;
  }
  const active = g.channels.find(c => c.id === g.active);
  render(`<section class="card"><div class="rowsb"><h1>Mis canales</h1><button id="gconnect">${g.channels.length ? 'Conectar otro canal' : 'Iniciar sesión con Google'}</button></div>
    <p class="muted small">Solo lectura: Lupa ve tus videos (también privados y no listados) y tus estadísticas de Analytics, y no puede publicar, editar ni borrar nada.
    Aparecen los canales de la cuenta que elegís en Google, incluidas las <b>cuentas de marca</b> que administrás. Un permiso de «editor» dado desde YouTube Studio
    no da acceso por la API: el propietario tiene que agregarte como administrador de la cuenta de marca.</p>
    <div class="chans">${g.channels.map(c => `<div class="chan ${c.id === g.active ? 'on' : ''}">${c.thumbnail ? `<img src="${esc(c.thumbnail)}" alt="">` : ''}
      <div><b>${esc(c.title)}</b><small class="muted">${esc(c.handle || '')} · ${compact(c.subscribers)} suscriptores · ${num(c.videos)} videos${c.analytics ? '' : ' · sin Analytics'}</small></div>
      ${c.id === g.active ? '<span class="pill good">activo</span>' : `<button class="ghost small" data-act="${esc(c.id)}">Usar</button>`}
      <button class="ghost small danger" data-del="${esc(c.id)}">Desconectar</button></div>`).join('') || '<p class="muted">Todavía no conectaste ningún canal.</p>'}</div></section>
    ${active ? `<section class="card"><h2>Videos de ${esc(active.title)}</h2><div id="vids" class="vids"><p class="muted">Cargando…</p></div><button id="more" class="ghost" hidden>Ver más</button></section>` : ''}`);
  document.getElementById('gconnect').onclick = async () => { try { location.href = (await api('/api/google/connect', {})).url; } catch (err) { toast(err.message, true); } };
  $app.querySelectorAll('[data-act]').forEach(b => b.onclick = async () => { await api('/api/google/active', {id: b.dataset.act}); channels(); });
  $app.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
    if (!b.dataset.armed) { b.dataset.armed = '1'; b.textContent = 'Confirmar'; return; }
    await api('/api/google/disconnect', {id: b.dataset.del}); toast('Canal desconectado.'); channels();
  });
  if (!active) return;
  let next = null;
  const box = document.getElementById('vids'), more = document.getElementById('more');
  const load = async () => {
    try {
      const page = await api(`/api/google/videos?channel=${encodeURIComponent(active.id)}${next ? '&page=' + encodeURIComponent(next) : ''}`);
      if (!next) box.innerHTML = '';
      box.insertAdjacentHTML('beforeend', page.videos.map(v => `<div class="vid">${v.thumbnail ? `<img src="${esc(v.thumbnail)}" alt="" loading="lazy">` : ''}
        <div><b>${esc(v.title)}</b><small class="muted">${(v.published_at || '').slice(0, 10)} · ${compact(v.views)} vistas · ${compact(v.likes)} me gusta${v.privacy !== 'public' ? ` · <span class="pill mid">${esc(v.privacy)}</span>` : ''}</small></div>
        <button class="small" data-an="${esc(v.id)}">Analizar</button></div>`).join('') || '<p class="muted">Sin videos.</p>');
      next = page.next; more.hidden = !next;
      box.querySelectorAll('[data-an]').forEach(b => b.onclick = async () => {
        try { const j = await api('/api/analyze', {url: 'https://www.youtube.com/watch?v=' + b.dataset.an}); location.hash = '#/job/' + j.id; } catch (err) { toast(err.message, true); }
      });
    } catch (err) { box.innerHTML = `<p class="warn">${esc(err.message)}</p>`; }
  };
  more.onclick = load;
  load();
}

function tabSummary(r) {
  const sc = r.scorecard;
  const editable = r.recommendations.filter(x => ['título', 'miniatura', 'descripción', 'seo', 'etiquetas'].includes(x.area));
  const next = r.recommendations.filter(x => !['título', 'miniatura', 'descripción', 'seo', 'etiquetas'].includes(x.area));
  return `<div class="cols"><div class="card"><h2>Tablero</h2><p class="muted small">Rúbrica editorial: 10 = sin señales de problema. No es una probabilidad de éxito.</p>
    <ul class="scores">${AREAS.map(a => `<li><span>${a}</span><div class="bar"><i class="${scoreClass(sc[a])}" data-w="${(sc[a] ?? 0) * 10}"></i></div><b>${sc[a] ?? '–'}</b></li>`).join('')}</ul>
    <h3>Material analizado</h3><ul class="plain small">${Object.entries(r.access || {}).map(([k, v]) => `<li><b>${esc(k)}:</b> ${esc(Array.isArray(v) ? (v.join('; ') || 'ninguno') : v)}</li>`).join('')}</ul>
    ${(r.steps || []).filter(s => s.status === 'error').map(s => `<p class="warn small">${esc(STEP_LABEL[s.step] || s.step)}: ${esc(s.detail)}</p>`).join('')}
    </div>
    <div><div class="card"><h2>Qué cambiar ya <small class="muted">(sin reeditar el video)</small></h2>
      ${editable.length ? `<ol class="recs">${editable.map(recItem).join('')}</ol>` : '<p class="muted">Nada urgente en título, miniatura ni metadatos.</p>'}</div>
    <div class="card"><h2>Para la edición o el próximo video</h2>
      ${next.length ? `<ol class="recs">${next.map(recItem).join('')}</ol>` : '<p class="muted">Sin señales automáticas. Revisá la pestaña Gancho y ritmo.</p>'}</div>
    ${r.strengths.length ? `<div class="card"><h2>Fortalezas</h2><ul class="recs">${r.strengths.map(recItem).join('')}</ul></div>` : ''}
    ${r.observations.length ? `<div class="card"><h2>Para verificar</h2><ul class="recs">${r.observations.map(recItem).join('')}</ul></div>` : ''}
    <div class="card"><h2>Lo que falta: la lectura editorial</h2><p>Lupa mide; las variantes de título, los conceptos de miniatura y la apertura reescrita
      los escribe Claude con la skill. Usá <b>Copiar pedido para Claude</b> y pegalo en un chat con la skill instalada.</p></div></div></div>`;
}

function metricRows(rows) { return `<table class="kv">${rows.map(([k, v]) => `<tr><th>${esc(k)}</th><td>${v}</td></tr>`).join('')}</table>`; }

function tabThumb(r, S, id) {
  const m = S.miniatura.metrics;
  if (m.available === false) return `<div class="card"><p>Sin miniatura o sin Pillow para medirla. ${esc(m.note || '')}</p></div>`;
  const pm = m.peer_medians || {};
  return `<div class="cols"><div class="card"><h2>Cómo se ve en el feed</h2>
    <div class="previews"><figure><img src="/files/${id}/thumb_mobile.png" alt=""><figcaption>Celular</figcaption></figure>
    <figure><img src="/files/${id}/thumb_small.png" alt=""><figcaption>Sugeridos</figcaption></figure>
    <figure><img src="/files/${id}/thumb_gray.png" alt=""><figcaption>Sin color (legibilidad)</figcaption></figure></div>
    <h3>Colores dominantes</h3><div class="swatches">${m.dominant_colors.map(c => `<span data-bg="${esc(c.hex)}" title="${esc(c.hex)}"><small>${Math.round(c.share * 100)}%</small></span>`).join('')}</div>
    <h3>Dónde está la información (energía visual 3×3)</h3><div class="grid3">${m.grid_energy.flat().map(x => `<span data-bg="rgba(255,90,60,${Math.min(1, x * 4).toFixed(2)})">${(x * 100).toFixed(0)}</span>`).join('')}</div></div>
    <div class="card"><h2>Métricas</h2>${metricRows([
      ['Resolución', `${m.width}×${m.height}`], ['Contraste a tamaño chico', `${m.contrast_small} <small class="muted">(competencia ${num(pm.contrast)})</small>`],
      ['Brillo (0-255)', `${m.brightness} <small class="muted">(competencia ${num(pm.brightness)})</small>`],
      ['Saturación', `${m.saturation} <small class="muted">(competencia ${num(pm.saturation)})</small>`],
      ['Colorido', `${m.colorfulness} <small class="muted">(competencia ${num(pm.colorfulness)})</small>`],
      ['Desorden visual', `${m.edge_density} <small class="muted">(competencia ${num(pm.edge_density)})</small>`],
      ['Ocupación de la esquina de la duración', m.corner_busy], ['Diferencia con la competencia', m.distinctiveness_vs_peers ?? 'n/d']])}
    <ol class="recs">${S.miniatura.flags.map(recItem).join('') || '<li class="muted">Sin alertas técnicas.</li>'}</ol>
    <p class="muted small">Las métricas no ven caras, texto ni emociones: mirá las vistas previas.</p></div></div>
    ${r.files.includes('comparison_grid.png') ? `<div class="card"><h2>Entre la competencia</h2><p class="muted small">Borde rojo: el video analizado.</p><img class="wide" src="/files/${id}/comparison_grid.png" alt="Grilla de miniaturas"></div>` : ''}`;
}

function tabTitle(r, S) {
  const t = S.titulo.metrics, d = S.descripcion.metrics, g = S.etiquetas.metrics, comp = S.competencia?.metrics;
  return `<div class="cols"><div class="card"><h2>Título</h2>
    <p class="mobile-title">${esc(t.visible_mobile_aprox)}</p><p class="muted small">Así se vería aproximadamente en el celular.</p>
    ${metricRows([['Caracteres / palabras', `${t.chars} / ${t.words}`], ['Número, pregunta', `${t.has_number ? 'sí' : 'no'}, ${t.question ? 'sí' : 'no'}`],
      ['Primera / segunda persona', `${t.first_person ? 'sí' : 'no'} / ${t.second_person ? 'sí' : 'no'}`], ['Mayúsculas', Math.round(t.caps_ratio * 100) + '%'],
      ['Disparadores', esc([...t.curiosity, ...t.emotion].join(', ') || 'ninguno')],
      ['Palabra clave en el título', t.keyword_in_title == null ? 'n/d' : t.keyword_in_title ? 'sí' : 'no'],
      ...(t.competitor_title_len_median != null ? [['Competencia: largo mediano', t.competitor_title_len_median], ['Similitud máx. con un competidor', t.max_similarity_to_competitor]] : [])])}
    <ol class="recs">${S.titulo.flags.map(recItem).join('')}</ol>
    <h3>Palabras clave candidatas</h3><ul class="plain">${(r.keyword_candidates || []).map(([s, k]) => `<li>${esc(k)} <small class="muted">${s}</small></li>`).join('') || '<li class="muted">—</li>'}</ul>
    <button class="ghost" id="kwmore">Buscar ideas de palabras clave</button></div>
    <div class="card"><h2>Descripción y capítulos</h2><blockquote>${esc(d.first_150 || '(vacía)')}</blockquote>
    ${metricRows([['Caracteres', d.chars], ['Enlaces', `${d.links} ${d.link_domains?.length ? '<small class="muted">' + esc(d.link_domains.join(', ')) + '</small>' : ''}`],
      ['Hashtags', `${d.hashtag_count} ${d.hashtags?.length ? '<small class="muted">#' + esc(d.hashtags.slice(0, 8).join(' #')) + '</small>' : ''}`],
      ['Capítulos', d.chapters], ['Palabra clave en las primeras líneas', d.keyword_in_first_150 ? 'sí' : 'no']])}
    ${d.chapter_check?.list?.length ? `<ul class="plain small">${d.chapter_check.list.map(c => `<li>${esc(c)}</li>`).join('')}</ul>` : ''}
    <ol class="recs">${S.descripcion.flags.map(recItem).join('')}</ol>
    <h3>Etiquetas (${g.count}, ≈${g.chars_aprox} car.)</h3><div class="tags">${(g.tags || []).map(x => `<span>${esc(x)}</span>`).join('') || '<span class="muted">sin etiquetas públicas</span>'}</div>
    <ol class="recs">${S.etiquetas.flags.map(recItem).join('')}</ol>
    ${comp?.missing_phrases?.length ? `<h3>Frases de la competencia que no usás</h3><div class="tags">${comp.missing_phrases.map(x => `<span>${esc(x)}</span>`).join('')}</div>` : ''}</div></div>`;
}

function tabHook(r, S) {
  const T = S.transcripcion;
  if (!T) return `<div class="card"><p>No hay transcripción. En YouTube abrí «…Más» en la descripción → «Mostrar transcripción», copiala y usá la <a href="#/manual">carga manual</a>.</p></div>`;
  const m = T.metrics, h = m.hook || {}, dur = r.video.duration_s || 1;
  const deciles = m.pace_deciles || [];
  const maxw = Math.max(1, ...deciles.map(b => b.wpm || 0));
  const marks = [...(m.cta_at || []).map(t => ['cta', t, 'Llamado a la acción']), ...(m.open_loops_at || []).map(t => ['loop', t, 'Bucle abierto']),
    ...(m.outro_signals_at || []).map(t => ['outro', t, 'Señal de cierre']), ...(m.speech_gaps_over_6s || []).map(g => ['gap', g.at, `Silencio de ${g.seconds} s`])];
  return `<div class="cols"><div class="card"><h2>Los primeros 30 segundos</h2><blockquote>${esc(h.first_30s || m.hook_first_75_words || '')}</blockquote>
    ${metricRows([['Primera voz', esc(h.first_speech_at || 'n/d')], ['Tema del título mencionado en', esc(h.first_title_word_at || 'nunca')],
      ['Palabra clave mencionada en', esc(h.keyword_first_at || 'n/d')], ['Promesa en el primer minuto', esc((h.promise_60s || []).join(', ') || 'no')],
      ['Bucles abiertos en el primer minuto', esc((h.open_loops_60s || []).join(', ') || 'no')], ['Relleno en 30 s', esc((h.intro_fluff_30s || []).join(', ') || 'no')]])}
    <ol class="recs">${T.flags.filter(f => f.area === 'gancho').map(recItem).join('')}</ol></div>
    <div class="card"><h2>Ritmo</h2>${metricRows([['Palabras', num(m.words)], ['Palabras por minuto', num(m.wpm)], ['Preguntas', m.questions],
      ['Contrastes cada 100 palabras', num(m.contrast_per_100w)], ['Muletillas cada 100 palabras', num(m.filler_per_100w)]])}
    <div class="pace">${deciles.map(b => `<div title="${esc(b.from)}–${esc(b.to)}: ${num(b.wpm)} palabras/min"><i data-h="${Math.round((b.wpm || 0) / maxw * 100)}"></i><small>${esc(b.from)}</small></div>`).join('')}</div>
    <p class="muted small">Palabras por minuto en cada décimo del video. Un tramo bajo puede ser una demostración visual o un tiempo muerto.</p>
    <h3>Línea de tiempo</h3><div class="timeline">${marks.map(([k, t, l]) => `<span class="mk ${k}" data-left="${Math.min(100, (secs(t) || 0) / dur * 100).toFixed(1)}" title="${esc(l)} · ${esc(t)}"></span>`).join('')}</div>
    <div class="legend"><span class="mk cta"></span>CTA <span class="mk loop"></span>bucle <span class="mk outro"></span>cierre <span class="mk gap"></span>silencio</div></div></div>
    <div class="cols"><div class="card"><h2>Estructura y contenido</h2><ol class="recs">${T.flags.filter(f => f.area !== 'gancho').map(recItem).join('') || '<li class="muted">Sin alertas.</li>'}</ol></div>
    <div class="card"><h2>¿Cumple la promesa del título?</h2><table class="kv">${(m.title_words_in_speech || []).map(p => `<tr><th>${esc(p.word)}</th><td>${p.count}× ${p.first_at ? '<small class="muted">desde ' + esc(p.first_at) + '</small>' : '<span class="warn">no aparece</span>'}</td></tr>`).join('')}</table>
    ${m.chapters ? `<h3>Capítulos</h3><table class="kv">${m.chapters.map(c => `<tr><th>${esc(c.start)} ${esc(c.title)}</th><td>${esc(c.len)} · ${Math.round((c.share || 0) * 100)}%</td></tr>`).join('')}</table>` : ''}
    ${m.last_30s ? `<h3>Últimos 30 segundos</h3><blockquote>${esc(m.last_30s)}</blockquote>` : ''}</div></div>`;
}

function tabChannel(r, S) {
  if (!S.canal) return '<div class="card"><p>No se obtuvieron videos del canal. Activá «Comparar con el canal» al analizar (requiere yt-dlp o API key).</p></div>';
  const c = S.canal.metrics, tp = c.title_patterns, oa = c.owner_analytics;
  return `<div class="cols"><div class="card"><h2>¿Rindió más o menos de lo normal?</h2>
    <div class="big ${c.outlier_vs_median >= 1.5 ? 'good' : c.outlier_vs_median < 0.8 ? 'bad' : 'mid'}">${c.outlier_vs_median ?? 'n/d'}×</div>
    <p class="muted">las vistas de la mediana del canal (${num(c.median_views)} vistas, ${c.n} videos de referencia).</p>
    ${metricRows([['Frente a videos más antiguos', `${c.outlier_vs_older ?? 'n/d'}× (n=${c.n_older ?? 0})`], ['Duración mediana del canal', esc(c.median_duration || 'n/d')],
      ['Días entre subidas (mediana)', num(c.median_days_between_uploads)], ['Última subida', c.last_upload_days_ago != null ? `hace ${c.last_upload_days_ago} días` : 'n/d']])}
    <ol class="recs">${S.canal.flags.map(recItem).join('')}</ol>
    ${oa ? `<h3>Analytics del propietario</h3>${metricRows([['% medio visto (mediana)', num(oa.median.averageViewPercentage)], ['Este video', num(oa.target?.averageViewPercentage)]])}` : ''}
    <p class="muted small">Sesgo: las vistas acumuladas favorecen a los videos antiguos.</p></div>
    <div class="card"><h2>Mejores videos del canal</h2><ol class="plain">${(c.top || []).map(x => `<li>${esc(x.title)} <small class="muted">${compact(x.views)} · ${x.x_median}× · ${x.age_days} días</small></li>`).join('')}</ol>
    <h2>Menos vistos</h2><ol class="plain">${(c.bottom || []).map(x => `<li>${esc(x.title)} <small class="muted">${compact(x.views)} · ${x.age_days} días</small></li>`).join('')}</ol>
    ${tp ? `<h3>Títulos: 25% superior vs 25% inferior</h3>${metricRows([['Largo mediano', `${num(tp.top_25.len)} vs ${num(tp.bottom_25.len)}`],
      ['Con números', `${tp.top_25.number} vs ${tp.bottom_25.number}`], ['Con pregunta', `${tp.top_25.question} vs ${tp.bottom_25.question}`],
      ['En primera persona', `${tp.top_25.first_person} vs ${tp.bottom_25.first_person}`]])}
      <div class="tags">${tp.top_phrases.map(([p, n]) => `<span>${esc(p)} ×${n}</span>`).join('')}</div>` : ''}</div></div>`;
}

function tabComp(r, S, id) {
  if (!S.competencia) return '<div class="card"><p>Sin competencia. Activá «Comparar con la competencia» o cargala en la carga manual.</p></div>';
  const c = S.competencia.metrics;
  const vids = (current.competitor_thumbs || []);
  return `<div class="card"><h2>Búsqueda: «${esc(c.query)}»</h2>
    ${metricRows([['Videos', c.n], ['Vistas medianas', num(c.median_views)], ['Duración mediana', esc(c.median_duration)],
      ['Publicados en el último año', c.share_published_last_year != null ? Math.round(c.share_published_last_year * 100) + '%' : 'n/d'],
      ['Posición del video analizado', c.target_rank || 'no aparece'], ['Duración frente a la mediana', c.duration_vs_median ? c.duration_vs_median + '×' : 'n/d']])}
    <ol class="recs">${S.competencia.flags.map(recItem).join('')}</ol>
    <h3>Frases comunes en los títulos</h3><div class="tags">${(c.common_title_phrases || []).map(([p, n]) => `<span>${esc(p)} ×${n}</span>`).join('')}</div>
    <h3>Los más vistos</h3><table class="list"><tr><th>Video</th><th>Canal</th><th>Vistas</th><th>Antigüedad</th><th>Duración</th></tr>
    ${(c.top_by_views || []).map(x => `<tr><td>${esc(x.title)}</td><td>${esc(x.channel || '')}</td><td>${compact(x.views)}</td><td>${x.age_days} d</td><td>${esc(x.duration)}</td></tr>`).join('')}</table>
    ${c.small_channel_breakouts?.length ? `<h3>Canales chicos que superan sus suscriptores</h3><table class="list"><tr><th>Video</th><th>Vistas</th><th>Suscriptores</th><th>Vistas/sub</th></tr>
      ${c.small_channel_breakouts.map(x => `<tr><td>${esc(x.title)}</td><td>${compact(x.views)}</td><td>${compact(x.subs)}</td><td>${x.views_per_sub}</td></tr>`).join('')}</table>` : ''}
    ${vids.length ? `<h3>Miniaturas</h3><div class="thumbs">${vids.map(f => `<img src="/files/${id}/competitor_thumbs/${esc(f)}" alt="">`).join('')}</div>` : ''}</div>`;
}

// ---------------------------------------------------------------- variantes A/B/C
const readFile = file => new Promise((ok, bad) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = bad; r.readAsDataURL(file); });

// variantes que detectó la prueba A/B/C, como {title, file} (para precargar el comparador)
function detectedVariants(r) {
  const m = r.sections.variantes?.metrics;
  if (!m?.test) return [];
  const thumbOf = l => m.thumbnails.find(t => t.letter === l)?.file || null;
  if (m.paired) return m.combos.slice(0, 3).map(c => ({title: m.titles.find(t => t.letter === c.title_letter)?.title || '', file: thumbOf(c.thumb_letter)}));
  if (m.titles.length > 1) return m.titles.slice(0, 3).map(t => ({title: t.title, file: m.thumbnails.length === 1 ? m.thumbnails[0].file : null}));
  return m.thumbnails.slice(0, 3).map(t => ({title: '', file: t.file}));
}

function tabCompare(r, S, id) {
  const R = r.comparador, v = r.video;
  const prev = R ? Object.fromEntries(R.variants.map(x => [x.label, x])) : {};
  const stamp = R ? encodeURIComponent(R.generated_at) : '';
  const cur = l => prev[l]?.thumb && !prev[l].thumb_is_original ? `/files/${id}/comparador/${l}.jpg?t=${stamp}`
    : !prev[l] && pre(l)?.file ? `/files/${id}/variants/${esc(pre(l).file)}`
    : r.files.includes('thumbnail.jpg') ? `/files/${id}/thumbnail.jpg` : null;
  // sin comparación previa, se precargan las variantes que detectó la prueba A/B/C
  const det = detectedVariants(r);
  const pre = l => { const d = det[{A: 0, B: 1, C: 2}[l]]; return d || null; };
  const form = `<div class="card"><h2>Comparar variantes de título y miniatura</h2>
    <p class="small">Cargá 2 o 3 combinaciones de título y miniatura (por ejemplo, antes de armar una prueba en Studio) y Lupa las compara
      con lo que funciona en los videos del mismo tema y las muestra entre la competencia.${det.length && !R ? ' Precargué las variantes que encontró la prueba A/B/C.' : ''}</p>
    <form id="vform"><div class="vgrid">${['A', 'B', 'C'].map((l, i) => `<fieldset class="vin"><legend>Variante ${l}${i === 2 ? ' <span class="muted">(opcional)</span>' : ''}</legend>
      <label>Título<textarea name="t${l}" rows="2" maxlength="200" placeholder="${i ? 'Vacío = mismo título que A' : ''}">${esc(prev[l] ? (prev[l].title_is_original && i ? '' : prev[l].title) : pre(l) ? pre(l).title : (i ? '' : v.title))}</textarea></label>
      ${!prev[l] && pre(l)?.file ? `<input type="hidden" name="d${l}" value="${esc(pre(l).file)}">` : ''}
      <label>Miniatura<input name="f${l}" type="file" accept="image/*"></label>
      ${cur(l) ? `<img class="vprev" src="${cur(l)}" alt="">` : ''}
      <p class="muted small">${prev[l]?.thumb && !prev[l].thumb_is_original ? 'Se mantiene la miniatura cargada antes si no elegís otra.' : !prev[l] && pre(l)?.file ? 'Miniatura detectada en la prueba.' : 'Sin archivo = la miniatura actual del video.'}</p></fieldset>`).join('')}</div>
      <div class="row vact"><label>Palabra clave<input name="kw" value="${esc(R?.keyword || r.keyword || '')}"></label><button>Comparar</button></div></form></div>`;
  if (!R) return form;
  const V = R.variants;
  const res = `<div class="card"><h2>Resultado</h2><p class="verdict">${esc(R.verdict)}</p>
    ${R.reasons.length ? `<ul class="plain">${R.reasons.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
    ${R.notes.map(x => `<p class="warn small">${esc(x)}</p>`).join('')}
    <p class="muted small">Rúbrica de señales y contraste con ${R.n_peers ? `${R.n_peers} videos del mismo tema` : 'la muestra (sin videos comparables)'}.
      No es una predicción: en la prueba real YouTube elige la variante con mayor proporción de tiempo de reproducción.</p>
    <div class="vgrid">${V.map(x => `<div class="vres${x.label === R.best ? ' best' : ''}">
      <div class="rtop"><b>${x.label}</b>${x.label === R.best ? '<span class="pill ok">mejores señales</span>' : ''}</div>
      ${x.thumb ? `<img src="/files/${id}/comparador/${x.label}.jpg?t=${stamp}" alt="">` : ''}
      <p class="vt">${esc(x.title)}</p><p class="muted small">En móvil: «${esc(x.title_metrics.visible_mobile_aprox)}»</p>
      <ul class="scores">${[['título', x.title_score], ['miniatura', x.thumb_score], ['total', Math.min(10, x.total)]].map(([k, sc]) =>
        `<li><span>${k}</span><div class="bar"><i class="${scoreClass(sc)}" data-w="${(sc ?? 0) * 10}"></i></div><b>${sc ?? '–'}</b></li>`).join('')}</ul>
      ${[...x.title_flags, ...(x.thumb_flags || [])].filter(f => f.level !== 'ok').map(f => `<p class="small"><span class="pill ${f.level}">${esc(f.level)}</span>${esc(f.msg)}</p>`).join('')}
      ${x.fit.length ? `<h3>Frente a lo que funciona en el tema</h3><ul class="plain small">${x.fit.map(f => `<li title="${esc(f.summary)}">${f.follows ? '✓' : '✗'} ${esc(f.label)}${f.ratio ? ` <span class="muted">(${num(f.ratio)}×)</span>` : ''}
        ${f.example ? `<br><a href="${esc(f.example.url)}" target="_blank" rel="noreferrer" class="muted">ej.: ${esc(f.example.title)} · ${num(f.example.perf)}×</a>` : ''}</li>`).join('')}</ul>` : ''}
      ${x.similar?.median_perf ? `<p class="small">Títulos parecidos en el tema: <b>${num(x.similar.median_perf)}×</b> la mediana</p>` : ''}
      </div>`).join('')}</div></div>`;
  const feed = R.feed.length ? `<div class="card"><h2>Así se vería entre la competencia</h2>
    <p class="muted small">Resultados reales de la búsqueda con la variante en el tercer lugar. Mirala a tamaño móvil: ¿se entiende y se distingue en un segundo?</p>
    <div class="row feedctl">${V.map(x => `<button type="button" class="ghost${x.label === R.best ? ' on' : ''}" data-var="${x.label}">Variante ${x.label}</button>`).join('')}
      <label class="check"><input type="checkbox" id="feedsm"> Tamaño móvil</label></div>
    <div class="feed" id="feed"></div></div>` : '';
  return form + res + feed;
}

function feedCard(img, title, meta, dur, mine) {
  return `<div class="fc${mine ? ' mine' : ''}"><div class="fimg"><img src="${img}" alt="">${dur && dur !== 'n/d' ? `<span class="dur">${esc(dur)}</span>` : ''}</div>
    <p class="ft">${esc(title)}</p><p class="fm">${meta}</p></div>`;
}

function drawFeed(r, id, label) {
  const R = r.comparador, box = document.getElementById('feed');
  if (!box) return;
  const x = R.variants.find(y => y.label === label), v = r.video, stamp = encodeURIComponent(R.generated_at);
  const img = x.thumb ? `/files/${id}/comparador/${x.label}.jpg?t=${stamp}` : `/files/${id}/thumbnail.jpg`;
  const cards = R.feed.map(c => feedCard(`/files/${id}/${esc(c.thumb)}`, c.title,
    `${esc(c.channel || '')}<br>${compact(c.views)} vistas${c.age_days != null ? ' · hace ' + (c.age_days >= 365 ? Math.round(c.age_days / 365) + ' a' : c.age_days + ' d') : ''}`, c.duration));
  cards.splice(Math.min(2, cards.length), 0, feedCard(img, x.title, `${esc(v.channel_title || '')}<br>${compact(v.views)} vistas`, v.duration, true));
  box.innerHTML = cards.join('');
  document.querySelectorAll('[data-var]').forEach(b => b.classList.toggle('on', b.dataset.var === label));
}

function bindCompare(r, id, tab) {
  const f = document.getElementById('vform');
  f.onsubmit = async e => {
    e.preventDefault();
    const btn = f.querySelector('button'); btn.disabled = true; btn.textContent = 'Comparando…';
    try {
      const variants = [];
      for (const l of ['A', 'B', 'C']) {
        const title = f.elements['t' + l].value.trim(), file = f.elements['f' + l].files[0];
        const prevV = r.comparador?.variants.find(x => x.label === l), detected = f.elements['d' + l]?.value || null;
        if (l === 'C' && !title && !file && !detected && !(prevV && !prevV.thumb_is_original)) continue;
        variants.push({title, detected, thumbnail: file ? await readFile(file) : null, keep_thumb: !!(prevV && !prevV.thumb_is_original)});
      }
      await api(`/api/reports/${id}/compare`, {variants, keyword: f.elements.kw.value});
      current = null; await report(id, tab); toast('Variantes comparadas.');
    } catch (err) { toast(err.message, true); btn.disabled = false; btn.textContent = 'Comparar'; }
  };
  if (!r.comparador?.feed?.length) return;
  drawFeed(r, id, r.comparador.best);
  document.querySelectorAll('[data-var]').forEach(b => b.onclick = () => drawFeed(r, id, b.dataset.var));
  document.getElementById('feedsm').onchange = e => document.getElementById('feed').classList.toggle('small', e.target.checked);
}

function tabTranscript(r) {
  if (!r.transcript) return '<div class="card"><p>Sin transcripción.</p></div>';
  return `<div class="card"><h2>Transcripción</h2><input id="tsearch" placeholder="Buscar en la transcripción"><div id="tlist" class="transcript">${r.transcript.map(s =>
    `<p><a href="${esc(r.video.url)}&t=${Math.floor(s.start || 0)}s" target="_blank" rel="noreferrer">${hms(s.start)}</a> ${esc(s.text)}</p>`).join('')}</div></div>`;
}
document.addEventListener('input', e => {
  if (e.target.id !== 'tsearch') return;
  const q = e.target.value.toLowerCase();
  document.querySelectorAll('#tlist p').forEach(p => p.hidden = q && !p.textContent.toLowerCase().includes(q));
});

async function copyPrompt(id) {
  try {
    const md = await (await fetch(`/files/${id}/report.md`)).text();
    const text = `Usá la skill youtube-video-strategist. Abajo está el informe base que calculó la app Lupa para este video.
Completá la lectura editorial: evaluá título y miniatura juntos, proponé 3 combinaciones título + concepto de miniatura con hipótesis distintas,
reescribí los primeros 20-30 segundos, proponé capítulos y las dos primeras frases de la descripción, y armá un plan de prueba A/B.
Separá hechos de hipótesis. Si te sirve la miniatura o la transcripción completa, pedímelas.

${md}`;
    await navigator.clipboard.writeText(text);
    toast('Pedido copiado. Pegalo en un chat de Claude con la skill instalada.');
  } catch (err) { toast('No se pudo copiar: ' + err.message, true); }
}

// ---------------------------------------------------------------- carga manual
function manual() {
  render(`<section class="card narrow"><h1>Carga manual</h1>
  <p class="muted">Para cuando la descarga automática falla. Copiá los datos de la página del video; las cifras pueden ir como las muestra YouTube («134 mil», «1,4 M»).</p>
  <form id="mform" class="form">
    <label>Enlace del video<input name="url" placeholder="https://www.youtube.com/watch?v=…"></label>
    <label>Título *<input name="title" required></label>
    <div class="grid3f"><label>Canal<input name="channel"></label><label>Suscriptores<input name="subs" placeholder="134 mil"></label>
    <label>Vistas<input name="views" placeholder="96.370"></label><label>Me gusta<input name="likes"></label>
    <label>Comentarios<input name="comments"></label><label>Duración<input name="duration" placeholder="9:41"></label>
    <label>Publicado<input name="published" placeholder="2026-03-08 o hace 8 meses"></label>
    <label>Palabra clave<input name="keyword" placeholder="opcional"></label>
    <label>Objetivo<select name="goal"><option value="ambos">Búsqueda y recomendados</option><option value="busqueda">Búsqueda</option><option value="sugeridos">Recomendados</option></select></label></div>
    <label>Descripción<textarea name="description" rows="5"></textarea></label>
    <label>Etiquetas (separadas por coma)<input name="tags"></label>
    <label>Transcripción <small class="muted">(pegala tal cual desde «Mostrar transcripción»)</small><textarea name="transcript" rows="8"></textarea></label>
    <label>Miniatura<input type="file" name="thumb" accept="image/*"></label>
    <label>Competidores <small class="muted">(una línea por video: título | canal | vistas | duración | antigüedad | suscriptores | enlace)</small><textarea name="competitors" rows="5"></textarea></label>
    <label>Búsqueda usada para los competidores<input name="query"></label>
    <button>Analizar</button></form></section>`);
  document.getElementById('mform').onsubmit = async e => {
    e.preventDefault();
    const f = new FormData(e.target), body = Object.fromEntries([...f.entries()].filter(([k]) => k !== 'thumb'));
    const file = f.get('thumb');
    if (file && file.size) body.thumbnail = await new Promise((ok, bad) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = bad; r.readAsDataURL(file); });
    try { const res = await api('/api/manual', body); current = null; location.hash = '#/r/' + res.report; } catch (err) { toast(err.message, true); }
  };
}

// ---------------------------------------------------------------- ideas
function ideas() {
  render(`<section class="card narrow"><h1>Ideas de palabras clave</h1>
  <p class="muted">Frases que la gente escribe en la búsqueda de YouTube (autocompletado). No da volumen: cuantas más expansiones repiten una frase, más señal.</p>
  <form id="kform" class="go"><input id="kq" required placeholder="Tema, p. ej. pan casero"><select id="kl"><option value="es">es</option><option value="en">en</option><option value="pt">pt</option></select>
  <label class="check"><input id="kd" type="checkbox" checked> Exploración profunda</label><button>Buscar</button></form>
  <div id="kres"></div></section>`);
  document.getElementById('kform').onsubmit = async e => {
    e.preventDefault();
    const out = document.getElementById('kres');
    out.innerHTML = '<p class="muted">Consultando… (la exploración profunda hace ~60 consultas)</p>';
    try {
      const rows = await api('/api/keywords', {query: document.getElementById('kq').value, lang: document.getElementById('kl').value, deep: document.getElementById('kd').checked});
      const max = Math.max(1, ...rows.map(x => x.hits));
      out.innerHTML = rows.length ? `<table class="list"><tr><th>Frase</th><th>Repeticiones</th></tr>${rows.map(x => `<tr><td>${esc(x.text)}</td><td><div class="bar small"><i class="good" data-w="${x.hits / max * 100}"></i></div> ${x.hits}</td></tr>`).join('')}</table>` : '<p>Sin sugerencias.</p>';
      applyDynamic(out);
    } catch (err) { out.innerHTML = `<p class="warn">${esc(err.message)}</p>`; }
  };
}

// ---------------------------------------------------------------- ajustes
async function settings() {
  const s = await api('/api/status');
  render(`<section class="card narrow"><h1>Ajustes</h1>
  <h2>API key de YouTube Data <small class="muted">(opcional)</small></h2>
  <p>Con una clave propia los datos llegan por la API oficial (más estable que yt-dlp) y la competencia incluye suscriptores. Creala en
  <a href="https://console.cloud.google.com/apis/library/youtube.googleapis.com" target="_blank" rel="noreferrer">Google Cloud</a> → habilitá YouTube Data API v3 → Credenciales → Crear clave de API.
  Un análisis completo usa unas 110 unidades de la cuota diaria gratuita (10.000).</p>
  <p>Estado: <b>${s.api_key ? 'configurada' + (s.api_key_source ? ' (' + esc(s.api_key_source) + ')' : '') : 'sin clave'}</b></p>
  <form id="kset" class="go"><input id="key" type="password" autocomplete="off" placeholder="AIza…"><button>Guardar</button><button type="button" class="ghost" id="kdel">Quitar</button></form>
  <p class="muted small">Se guarda en <code>analizador/data/config.json</code> en esta computadora, sin cifrar y con permisos solo para tu usuario. No la compartas ni la subas a GitHub.</p>
  <h2 id="google">Cuenta de Google <small class="muted">(para Mis canales y tus datos privados)</small></h2>
  <p>Estado: <b>${s.google.client ? 'cliente OAuth cargado' : 'falta el cliente OAuth'}</b>${s.google.channels.length ? ` · ${s.google.channels.length} canal(es) conectado(s) — <a href="#/canales">ver</a>` : ''}</p>
  <details ${s.google.client ? '' : 'open'}><summary>Cómo crear el cliente (una sola vez, gratis)</summary><ol class="small">
    <li>Entrá a <a href="https://console.cloud.google.com/projectcreate" target="_blank" rel="noreferrer">Google Cloud</a> y creá un proyecto (por ejemplo «Lupa»).</li>
    <li>En <a href="https://console.cloud.google.com/apis/library" target="_blank" rel="noreferrer">Biblioteca de APIs</a> habilitá <b>YouTube Data API v3</b> y <b>YouTube Analytics API</b>.</li>
    <li>En <a href="https://console.cloud.google.com/auth/overview" target="_blank" rel="noreferrer">Google Auth Platform</a> configurá la pantalla de consentimiento: tipo <b>Externo</b>, y en «Público» agregá tu Gmail como <b>usuario de prueba</b> (y el de cada cuenta que vayas a conectar).</li>
    <li>En <a href="https://console.cloud.google.com/auth/clients" target="_blank" rel="noreferrer">Clientes</a> → Crear cliente → tipo <b>App de escritorio</b> → Crear → <b>Descargar JSON</b>.</li>
    <li>Elegí ese archivo acá abajo (o pegá su contenido) y tocá Guardar. Después andá a <a href="#/canales">Mis canales</a> → Iniciar sesión con Google.</li></ol>
    <p class="muted small">En modo de prueba Google puede pedirte que vuelvas a conectar cada 7 días. Las credenciales quedan cifradas en esta computadora (Windows: solo tu usuario puede abrirlas).</p></details>
  <form id="gclient" class="form"><input type="file" id="gfile" accept=".json,application/json"><textarea id="gjson" rows="3" placeholder='{"installed": {"client_id": "….apps.googleusercontent.com", …}}'></textarea><button>Guardar cliente OAuth</button></form>
  <h2>Componentes</h2><div class="chips">${chip(s.ytdlp, 'yt-dlp', 'pip3 install yt-dlp')}${chip(s.pillow, 'Pillow', 'pip3 install pillow')}<span class="chip ok">Python ${esc(s.python)}</span></div>
  <p class="muted small">Si los videos dejan de descargarse, actualizá yt-dlp: <code>pip3 install -U yt-dlp</code>.</p></section>`);
  document.getElementById('kset').onsubmit = async e => { e.preventDefault(); try { await api('/api/settings', {youtube_api_key: document.getElementById('key').value}); toast('Clave guardada.'); settings(); } catch (err) { toast(err.message, true); } };
  document.getElementById('kdel').onclick = async () => { await api('/api/settings', {youtube_api_key: ''}); toast('Clave quitada.'); settings(); };
  document.getElementById('gfile').onchange = async e => { const f = e.target.files[0]; if (f) document.getElementById('gjson').value = await f.text(); };
  document.getElementById('gclient').onsubmit = async e => {
    e.preventDefault();
    try { await api('/api/google/client', {document: document.getElementById('gjson').value}); toast('Cliente guardado. Ahora iniciá sesión en Mis canales.'); location.hash = '#/canales'; }
    catch (err) { toast(err.message, true); }
  };
}

route();
