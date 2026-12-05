'use strict';
const TOKEN = document.querySelector('meta[name="lupa-token"]').content;
const $app = document.getElementById('app');
const AREAS = ['título', 'miniatura', 'gancho', 'estructura', 'contenido', 'seo', 'descripción', 'etiquetas', 'engagement', 'posicionamiento', 'canal'];
const STEP_LABEL = {video: 'Datos del video, miniatura y transcripción', canal: 'Videos del canal (línea base)',
  competencia: 'Competencia en la búsqueda', 'análisis': 'Análisis e informe', privado: 'Datos privados (YouTube Analytics)', error: 'Error'};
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
  if (view === 'cuenta') return id ? channelVideos(id) : account();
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
      chip(s.pillow, 'Análisis de miniatura', 'pip3 install pillow') +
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
    const order = ['video', 'canal', 'competencia', 'análisis'];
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
const TABS = [['resumen', 'Resumen'], ['miniatura', 'Miniatura'], ['titulo', 'Título y SEO'], ['gancho', 'Gancho y ritmo'],
  ['canal', 'Canal'], ['competencia', 'Competencia'], ['similares', 'Ejemplos'], ['variantes', 'Variantes A/B/C'], ['privado', 'Datos privados'], ['transcripcion', 'Transcripción']];

async function report(id, tab) {
  if (!current || current.id !== id) {
    render('<p class="muted">Cargando informe…</p>');
    try { current = await api('/api/reports/' + id); } catch (err) { render(`<p class="warn">${esc(err.message)}</p>`); return; }
  }
  const r = current, v = r.video, S = r.sections;
  const views = {resumen: tabSummary, miniatura: tabThumb, titulo: tabTitle, gancho: tabHook, canal: tabChannel,
    competencia: tabComp, similares: tabSimilar, variantes: tabVariants, privado: tabOwner, transcripcion: tabTranscript};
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
    <nav class="tabs">${TABS.map(([k, l]) => `<a href="#/r/${id}/${k}" class="${k === tab ? 'active' : ''}">${l}</a>`).join('')}</nav>
    <section class="tab">${(views[tab] || tabSummary)(r, S, id)}</section>`);
  if (tab === 'variantes') bindVariants(r, id, tab);
  if (tab === 'privado') bindOwner(r, id, tab);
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
    ${x.effort ? `<span class="muted">esfuerzo ${esc(x.effort)}</span>` : ''}</div><p>${esc(x.msg)}</p>${x.action ? `<p class="act">→ ${esc(x.action)}</p>` : ''}
    ${x.evidence ? `<blockquote>${esc(String(x.evidence).slice(0, 260))}</blockquote>` : ''}
    ${x.evidence_data ? evBlock(x.evidence_data) : ''}</li>`;
}

// ---------------------------------------------------------------- evidencia con ejemplos
// miniatura: la descargada en el análisis si existe; si no, la de YouTube
function thumbSrc(vid) {
  const f = (current?.competitor_thumbs || []).find(n => n.endsWith('_' + vid + '.jpg'));
  return f ? `/files/${current.id}/competitor_thumbs/${esc(f)}` : `https://i.ytimg.com/vi/${esc(vid)}/mqdefault.jpg`;
}

function perfText(e) {
  const bits = [`${compact(e.views)} vistas`];
  if (e.vpd != null) bits.push(`${compact(e.vpd)}/día`);
  if (e.vps != null) bits.push(`${num(e.vps)} vistas por suscriptor`);
  if (e.age_days != null) bits.push(e.age_days >= 365 ? `hace ${Math.round(e.age_days / 365)} a` : `hace ${e.age_days} d`);
  return bits.join(' · ');
}

function exCard(e, extra) {
  return `<a class="ex" href="${esc(e.url)}" target="_blank" rel="noreferrer"><img src="${thumbSrc(e.id)}" alt="" loading="lazy">
    <span class="ext">${esc(e.title)}</span><span class="exm">${esc(e.channel || '')}${e.origin === 'canal' ? ' (tu canal)' : ''}</span>
    <span class="exm">${perfText(e)}</span>${extra || ''}</a>`;
}

function evSentence(ev) {
  const lift = ev.lift != null ? (ev.lift >= 1 ? `${num(ev.lift)}× más` : `${num(1 / ev.lift)}× menos`) : null;
  let t = `Entre ${ev.n_follow + ev.n_other} videos comparables, los que ${esc(ev.label)} tienen una mediana de <b>${compact(ev.median_follow)} ${esc(ev.metric)}</b>`;
  t += ev.median_other != null ? ` frente a ${compact(ev.median_other)} de los que no (${lift}; ${ev.n_follow} contra ${ev.n_other} videos).` : ` (${ev.n_follow} videos; ninguno lo incumple).`;
  if (ev.n_top) t += ` De los ${ev.n_top} que mejor rinden, ${Math.round(ev.share_top_follow * ev.n_top)} lo hacen.`;
  if (Math.min(ev.n_follow, ev.n_other) < 3) t += ' <i>(Muestra chica: tomalo como indicio.)</i>';
  return t;
}

function evBlock(ev) {
  const weak = ev.lift != null && ev.lift < 1;
  return `<div class="evid${weak ? ' weak' : ''}"><p class="small">${evSentence(ev)}${weak ? ' <b>En esta muestra no se cumple:</b> tomalo como regla general, no como algo probado en tu nicho.' : ''}</p>
    ${ev.examples?.length ? `<div class="exs">${ev.examples.map(e => exCard(e)).join('')}</div>` : ''}</div>`;
}

function tabSimilar(r) {
  const E = r.evidence;
  if (!E) return `<div class="card"><p>No hay videos comparables para mostrar ejemplos. Activá «Comparar con la competencia» (y, si podés, «Videos del canal»)
    y recalculá; con carga manual, pegá la lista de competidores.</p></div>`;
  const W = E.winners || {items: []};
  return `<div class="card"><h2>Videos parecidos que funcionaron</h2>
    <p class="muted small">${E.n} videos comparables (competencia de la búsqueda${(r.sections.canal ? ' y tu canal' : '')}), ordenados por ${esc(W.basis)}.
    «× mediana» compara con el video típico de la muestra.</p>
    <div class="exs wide">${W.items.map(e => exCard(e, `<span class="exm"><b>${e.x_median != null ? num(e.x_median) + '× la mediana' : ''}</b> · ${esc(e.duration)} · título de ${e.title_len} caracteres</span>`)).join('')}</div></div>
    <div class="card"><h2>Qué hacen distinto los que mejor rinden</h2>
    <p class="muted small">Rasgos que más separan a los videos de esta muestra, medidos por ${esc(E.metric)}. Es una correlación en una muestra chica:
      sirve para justificar y dar ideas, no prueba causa (el tema, el canal y el momento pesan más).</p>
    ${(E.patterns || []).length ? `<ol class="recs">${E.patterns.map(p => `<li class="rec ${p.lift >= 1 ? (p.target_follows === false ? 'media' : 'ok') : 'baja'}">
      <div class="rtop"><span class="area">${p.target_follows === true ? 'tu video lo hace' : p.target_follows === false ? 'tu video no lo hace' : ''}</span></div>
      <p>${evSentence(p)}</p>${p.examples?.length ? `<div class="exs">${p.examples.map(e => exCard(e)).join('')}</div>` : ''}</li>`).join('')}</ol>`
      : '<p class="muted">Ningún rasgo separa con claridad a los mejores de esta muestra.</p>'}</div>`;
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
    ${r.evidence?.winners?.items?.length ? `<div class="card"><h2>Parecidos que funcionaron</h2><div class="exs">${r.evidence.winners.items.slice(0, 3).map(e => exCard(e)).join('')}</div>
      <p class="small"><a href="#/r/${r.id}/similares">Ver todos y qué hacen distinto →</a></p></div>` : ''}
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

function tabVariants(r, S, id) {
  const R = r.variants, v = r.video;
  const prev = R ? Object.fromEntries(R.variants.map(x => [x.label, x])) : {};
  const stamp = R ? encodeURIComponent(R.generated_at) : '';
  const cur = l => prev[l]?.thumb && !prev[l].thumb_is_original ? `/files/${id}/variantes/${l}.jpg?t=${stamp}`
    : r.files.includes('thumbnail.jpg') ? `/files/${id}/thumbnail.jpg` : null;
  const form = `<div class="card"><h2>Comparar variantes de título y miniatura</h2>
    <p class="small">YouTube no hace públicas las variantes de una prueba «Probar y comparar»: a cada espectador le muestra una sola,
      y la página y la API devuelven solo esa. Lupa leyó este título: <b>«${esc(v.title)}»</b>${r.files.includes('thumbnail.jpg') ? ' y la miniatura de arriba' : ''}.
      Cargá las otras variantes (las ves en YouTube Studio) para compararlas.</p>
    <form id="vform"><div class="vgrid">${['A', 'B', 'C'].map((l, i) => `<fieldset class="vin"><legend>Variante ${l}${i === 2 ? ' <span class="muted">(opcional)</span>' : ''}</legend>
      <label>Título<textarea name="t${l}" rows="2" maxlength="200" placeholder="${i ? 'Vacío = mismo título que A' : ''}">${esc(prev[l] ? (prev[l].title_is_original && i ? '' : prev[l].title) : (i ? '' : v.title))}</textarea></label>
      <label>Miniatura<input name="f${l}" type="file" accept="image/*"></label>
      ${cur(l) ? `<img class="vprev" src="${cur(l)}" alt="">` : ''}
      <p class="muted small">${prev[l]?.thumb && !prev[l].thumb_is_original ? 'Se mantiene la miniatura cargada antes si no elegís otra.' : 'Sin archivo = la miniatura actual del video.'}</p></fieldset>`).join('')}</div>
      <div class="row vact"><label>Palabra clave<input name="kw" value="${esc(R?.keyword || r.keyword || '')}"></label><button>Comparar</button></div></form></div>`;
  if (!R) return form;
  const V = R.variants;
  const res = `<div class="card"><h2>Resultado</h2><p class="verdict">${esc(R.verdict)}</p>
    ${R.reasons.length ? `<ul class="plain">${R.reasons.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
    ${R.notes.map(x => `<p class="warn small">${esc(x)}</p>`).join('')}
    <p class="muted small">Rúbrica de señales y contraste con ${R.n_peers ? `${R.n_peers} videos comparables (por ${esc(R.metric)})` : 'la muestra (sin videos comparables)'}.
      No es una predicción: en la prueba real YouTube elige la variante con mayor proporción de tiempo de reproducción.</p>
    <div class="vgrid">${V.map(x => `<div class="vres${x.label === R.best ? ' best' : ''}">
      <div class="rtop"><b>${x.label}</b>${x.label === R.best ? '<span class="pill ok">mejores señales</span>' : ''}</div>
      ${x.thumb ? `<img src="/files/${id}/variantes/${x.label}.jpg?t=${stamp}" alt="">` : ''}
      <p class="vt">${esc(x.title)}</p><p class="muted small">En móvil: «${esc(x.title_metrics.visible_mobile_aprox)}»</p>
      <ul class="scores">${[['título', x.title_score], ['miniatura', x.thumb_score], ['total', Math.min(10, x.total)]].map(([k, sc]) =>
        `<li><span>${k}</span><div class="bar"><i class="${scoreClass(sc)}" data-w="${(sc ?? 0) * 10}"></i></div><b>${sc ?? '–'}</b></li>`).join('')}</ul>
      ${[...x.title_flags, ...(x.thumb_flags || [])].filter(f => f.level !== 'ok').map(f => `<p class="small"><span class="pill ${f.level}">${esc(f.level)}</span>${esc(f.msg)}</p>`).join('')}
      ${x.fit.length ? `<h3>Frente a lo que funciona</h3><ul class="plain small">${x.fit.map(f => `<li>${f.follows ? '✓' : '✗'} ${esc(f.label)} <span class="muted">(${num(f.lift)}×)</span>
        ${f.example && f.follows ? `<br><a href="${esc(f.example.url)}" target="_blank" rel="noreferrer" class="muted">ej.: ${esc(f.example.title)}</a>` : ''}</li>`).join('')}</ul>` : ''}
      </div>`).join('')}</div></div>`;
  const feed = R.feed.length ? `<div class="card"><h2>Así se vería entre la competencia</h2>
    <p class="muted small">Resultados reales de la búsqueda con tu variante en el tercer lugar. Mirala a tamaño móvil: ¿se entiende y se distingue en un segundo?</p>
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
  const R = r.variants, box = document.getElementById('feed');
  if (!box) return;
  const x = R.variants.find(y => y.label === label), v = r.video, stamp = encodeURIComponent(R.generated_at);
  const img = x.thumb ? `/files/${id}/variantes/${x.label}.jpg?t=${stamp}` : `/files/${id}/thumbnail.jpg`;
  const cards = R.feed.map(c => feedCard(`/files/${id}/competitor_thumbs/${esc(c.thumb)}`, c.title,
    `${esc(c.channel || '')}<br>${compact(c.views)} vistas${c.age_days != null ? ' · hace ' + (c.age_days >= 365 ? Math.round(c.age_days / 365) + ' a' : c.age_days + ' d') : ''}`, c.duration));
  cards.splice(Math.min(2, cards.length), 0, feedCard(img, x.title, `${esc(v.channel_title || '')}<br>${compact(v.views)} vistas`, v.duration, true));
  box.innerHTML = cards.join('');
  document.querySelectorAll('[data-var]').forEach(b => b.classList.toggle('on', b.dataset.var === label));
}

function bindVariants(r, id, tab) {
  const f = document.getElementById('vform');
  f.onsubmit = async e => {
    e.preventDefault();
    const btn = f.querySelector('button'); btn.disabled = true; btn.textContent = 'Comparando…';
    try {
      const variants = [];
      for (const l of ['A', 'B', 'C']) {
        const title = f.elements['t' + l].value.trim(), file = f.elements['f' + l].files[0];
        const prevV = r.variants?.variants.find(x => x.label === l);
        if (l === 'C' && !title && !file && !(prevV && !prevV.thumb_is_original)) continue;
        variants.push({title, thumbnail: file ? await readFile(file) : null, keep_thumb: !!(prevV && !prevV.thumb_is_original)});
      }
      await api(`/api/reports/${id}/variants`, {variants, keyword: f.elements.kw.value});
      current = null; await report(id, tab); toast('Variantes comparadas.');
    } catch (err) { toast(err.message, true); btn.disabled = false; btn.textContent = 'Comparar'; }
  };
  if (!r.variants?.feed?.length) return;
  drawFeed(r, id, r.variants.best);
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
  <h2>Componentes</h2><div class="chips">${chip(s.ytdlp, 'yt-dlp', 'pip3 install yt-dlp')}${chip(s.pillow, 'Pillow', 'pip3 install pillow')}<span class="chip ok">Python ${esc(s.python)}</span></div>
  <p class="muted small">Si los videos dejan de descargarse, actualizá yt-dlp: <code>pip3 install -U yt-dlp</code>.</p></section>`);
  document.getElementById('kset').onsubmit = async e => { e.preventDefault(); try { await api('/api/settings', {youtube_api_key: document.getElementById('key').value}); toast('Clave guardada.'); settings(); } catch (err) { toast(err.message, true); } };
  document.getElementById('kdel').onclick = async () => { await api('/api/settings', {youtube_api_key: ''}); toast('Clave quitada.'); settings(); };
}

// ---------------------------------------------------------------- cuenta de Google
const GC = 'https://console.cloud.google.com';
async function account() {
  const g = await api('/api/google');
  if (g.message) toast(g.message.text, !g.message.ok);
  const setup = `<h2>${g.configured ? 'Cliente de Google' : 'Preparar el inicio de sesión (una sola vez, unos 10 minutos)'}</h2>
    ${g.configured ? '<p class="small">Cliente OAuth importado. Podés reemplazarlo importando otro JSON.</p>' : `<p class="small">Lupa corre en tu computadora y no tiene un servidor propio,
      así que el permiso de Google se crea en tu cuenta de Google Cloud (gratis):</p>
    <ol class="small steps-list">
      <li>Creá un proyecto en <a href="${GC}/projectcreate" target="_blank" rel="noreferrer">Google Cloud</a>.</li>
      <li>Habilitá <a href="${GC}/apis/library/youtube.googleapis.com" target="_blank" rel="noreferrer">YouTube Data API v3</a> y
        <a href="${GC}/apis/library/youtubeanalytics.googleapis.com" target="_blank" rel="noreferrer">YouTube Analytics API</a>.</li>
      <li>En <a href="${GC}/auth/overview" target="_blank" rel="noreferrer">Google Auth Platform</a> completá la marca (nombre «Lupa» y tu correo),
        elegí público <b>Externo</b> y en <a href="${GC}/auth/audience" target="_blank" rel="noreferrer">Público</a> agregá tu correo como usuario de prueba
        (y el del dueño de cualquier canal que quieras conectar).</li>
      <li>En <a href="${GC}/auth/clients" target="_blank" rel="noreferrer">Clientes</a>: Crear cliente → tipo <b>App de escritorio</b> → descargá el JSON.</li>
      <li>Importalo acá abajo.</li></ol>
    <p class="muted small">Mientras la app esté en modo «Prueba», Google corta la sesión a los 7 días: si ves «sesión vencida», iniciá sesión de nuevo.</p>`}
    <form id="gcfg" class="row"><input id="gjson" type="file" accept="application/json,.json" aria-label="JSON del cliente OAuth"><button class="ghost">Importar JSON</button></form>`;
  render(`<section class="card narrow"><h1>Tu cuenta de Google</h1>
    <p>Con la sesión iniciada, Lupa ve los videos de tus canales (también ocultos y privados) y suma al análisis los datos que solo ve el dueño:
      curva de retención, fuentes de tráfico, búsquedas que traen vistas y videos que te sugieren. Solo pide permisos de lectura.</p>
    ${g.configured ? `<p><button id="glogin">${g.channels.length ? 'Conectar otro canal' : 'Iniciar sesión con Google'}</button></p>` : ''}
    ${g.channels.length ? `<h2>Canales conectados</h2><ul class="chlist">${g.channels.map(c => `<li>
      ${c.thumbnail ? `<img src="${esc(c.thumbnail)}" alt="">` : '<span class="avatar">▶</span>'}
      <div><b>${esc(c.title)}</b><br><span class="muted small">${esc(c.handle || '')} · ${compact(c.subscribers)} suscriptores · ${compact(c.videos)} videos</span></div>
      <a class="button" href="#/cuenta/${esc(c.id)}">Ver videos</a><button class="ghost danger" data-disc="${esc(c.id)}">Desconectar</button></li>`).join('')}</ul>` : ''}
    <div class="note small"><b>Canales de marca:</b> al iniciar sesión, Google te deja elegir la cuenta personal o un canal de marca que administrás;
      repetí «Conectar otro canal» para sumar más.<br><b>Si sos editor invitado desde YouTube Studio</b> (Configuración → Permisos), Google no permite usar
      ese acceso desde aplicaciones externas: el dueño tiene que iniciar sesión una vez en tu Lupa, o darte el rol de administrador de la cuenta de marca.
      <a href="https://support.google.com/youtube/answer/9367690" target="_blank" rel="noreferrer">Ver la ayuda de Google</a>.</div>
    ${setup}</section>`);
  const login = document.getElementById('glogin');
  if (login) login.onclick = async () => { try { location.href = (await api('/api/google/login', {})).url; } catch (err) { toast(err.message, true); } };
  document.getElementById('gcfg').onsubmit = async e => {
    e.preventDefault();
    const f = document.getElementById('gjson').files[0];
    if (!f) return toast('Elegí el archivo JSON descargado de Google Cloud.', true);
    try { await api('/api/google/config', {client: await f.text()}); toast('Cliente importado. Ya podés iniciar sesión.'); account(); } catch (err) { toast(err.message, true); }
  };
  document.querySelectorAll('[data-disc]').forEach(b => b.onclick = async () => {
    if (!b.dataset.armed) { b.dataset.armed = '1'; b.textContent = 'Confirmar'; return; }
    try { await api('/api/google/disconnect', {channel: b.dataset.disc}); toast('Canal desconectado.'); account(); } catch (err) { toast(err.message, true); }
  });
}

const PRIVACY = {public: 'público', unlisted: 'oculto', private: 'privado'};
async function channelVideos(cid, page, acc) {
  if (!page) render('<p class="muted">Cargando videos…</p>');
  let d;
  try { d = await api(`/api/google/videos?channel=${encodeURIComponent(cid)}${page ? '&page=' + encodeURIComponent(page) : ''}`); }
  catch (err) { render(`<section class="card"><p class="warn">${esc(err.message)}</p><a href="#/cuenta">Volver</a></section>`); return; }
  const items = (acc || []).concat(d.items);
  render(`<section class="card"><p><a href="#/cuenta">← Tu cuenta</a></p><h1>${esc(d.channel.title)}</h1>
    <p class="muted small">Elegí un video para analizarlo con los datos públicos y los privados de YouTube Analytics.</p>
    <div class="exs wide">${items.map(v => `<div class="ex"><img src="${esc(v.thumbnail || '')}" alt="" loading="lazy">
      <span class="ext">${esc(v.title)}</span><span class="exm">${(v.published_at || '').slice(0, 10)} · ${v.views != null ? compact(v.views) + ' vistas' : ''}
      ${v.privacy !== 'public' ? `<span class="pill media">${esc(PRIVACY[v.privacy] || v.privacy)}</span>` : ''}</span>
      <button class="ghost" data-an="${esc(v.id)}">Analizar</button></div>`).join('') || '<p class="muted">Este canal no tiene videos.</p>'}</div>
    ${d.next ? '<p><button class="ghost" id="more">Cargar más</button></p>' : ''}</section>`);
  document.querySelectorAll('[data-an]').forEach(b => b.onclick = async () => {
    try { const j = await api('/api/analyze', {url: 'https://www.youtube.com/watch?v=' + b.dataset.an, owner_channel: cid}); location.hash = '#/job/' + j.id; }
    catch (err) { toast(err.message, true); }
  });
  const more = document.getElementById('more');
  if (more) more.onclick = () => channelVideos(cid, d.next, items);
}

// ---------------------------------------------------------------- datos privados en el informe
function retentionChart(o, dur) {
  const P = o.retention, W = 720, H = 220, L = 40, B = 24, T = 10;
  const maxY = Math.max(1, ...P.map(p => p.watch));
  const x = t => L + (t / dur) * (W - L - 10), y = w => T + (1 - w / maxY) * (H - T - B);
  const path = P.map((p, i) => `${i ? 'L' : 'M'}${x(p.t).toFixed(1)},${y(p.watch).toFixed(1)}`).join('');
  const ticksY = [0, 0.25, 0.5, 0.75, 1].filter(v => v <= maxY);
  const ticksX = [0, 0.25, 0.5, 0.75, 1].map(f => f * dur);
  const drops = (o.drops || []).map(d => { const p = P.find(q => q.t >= d.from) || P[0];
    return `<circle class="drop" cx="${x(p.t).toFixed(1)}" cy="${y(p.watch).toFixed(1)}" r="5"><title>${esc(d.at)}: −${num(d.drop * 100)}%</title></circle>`; }).join('');
  return `<div class="chart"><svg id="ret" viewBox="0 0 ${W} ${H}" role="img" aria-label="Curva de retención">
    ${ticksY.map(v => `<line class="grid" x1="${L}" x2="${W - 10}" y1="${y(v)}" y2="${y(v)}"/><text class="ax" x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${Math.round(v * 100)}%</text>`).join('')}
    ${ticksX.map(t => `<text class="ax" x="${x(t)}" y="${H - 6}" text-anchor="middle">${hms(t)}</text>`).join('')}
    <path class="line" d="${path}"/>${drops}<line id="cross" class="cross" y1="${T}" y2="${H - B}" x1="-10" x2="-10"/>
    <rect id="hit" x="${L}" y="${T}" width="${W - L - 10}" height="${H - T - B}" fill="transparent"/></svg>
    <div id="tip" class="tip" hidden></div></div>`;
}

function tabOwner(r, S, id) {
  const P = S.privado;
  if (!P) return `<div class="card"><h2>Datos privados</h2>
    <p>La retención, las fuentes de tráfico y las búsquedas que traen vistas solo las ve el dueño del canal.
      ${r.owner_connected ? 'Este video es de un canal conectado.' : 'Iniciá sesión con Google en <a href="#/cuenta">Tu cuenta</a> con el canal dueño de este video.'}</p>
    ${r.owner_connected ? '<button id="owner">Traer datos privados</button>' : ''}</div>`;
  const o = P.metrics, t = o.totals || {}, dur = r.video.duration_s;
  return `<div class="card"><h2>YouTube Analytics <small class="muted">(${esc(o.period?.start)} a ${esc(o.period?.end)})</small></h2>
    <div class="stats"><span><b>${compact(t.views)}</b> vistas</span><span><b>${compact(t.estimatedMinutesWatched)}</b> minutos vistos</span>
      <span><b>${hms(t.averageViewDuration)}</b> duración media vista</span><span><b>${num(t.averageViewPercentage)}%</b> visto en promedio</span>
      <span><b>${compact(t.subscribersGained)}</b> suscriptores ganados</span></div>
    ${o.avp_vs_channel ? `<p class="small">Porcentaje visto frente a la mediana de tu canal (${o.baseline.n} videos, ${esc(o.baseline.label)}): <b>${num(o.avp_vs_channel)}×</b></p>` : ''}
    <ol class="recs">${P.flags.map(recItem).join('')}</ol>
    ${r.owner_connected ? '<button class="ghost" id="owner">Actualizar datos</button>' : ''}</div>
    ${o.retention?.length && dur ? `<div class="card"><h2>Curva de retención</h2>
      <p class="muted small">Proporción de quienes empezaron el video que siguen mirando en cada momento (más de 100% = partes que se vuelven a ver).
      ${o.kept_30s != null ? `Retiene ${Math.round(o.kept_30s * 100)}% a los 30 s.` : ''} ${o.relative_median != null ? `Retención relativa ${num(o.relative_median)} (0,5 = mediana de videos de duración parecida).` : ''}
      Los puntos marcan las caídas más fuertes.</p>
      ${retentionChart(o, dur)}
      ${o.drops?.length ? `<h3>Qué se dice en las caídas</h3><ul class="plain small">${o.drops.map(d => `<li><b>${esc(d.at)}</b> · −${num(d.drop * 100)}%${d.text ? ` · «${esc(d.text)}»` : ''}</li>`).join('')}</ul>` : ''}
      ${o.rewatch?.length ? `<p class="small">Partes que se vuelven a ver: ${o.rewatch.map(esc).join(', ')}</p>` : ''}</div>` : ''}
    <div class="cols">${o.traffic?.length ? `<div class="card"><h2>De dónde vienen las vistas</h2>
      <table class="list bars">${o.traffic.map(x => `<tr><td>${esc(x.label)}</td><td class="barcell"><div class="bar"><i class="good" data-w="${x.share * 100}"></i></div></td>
        <td>${Math.round(x.share * 100)}%</td><td class="muted">${compact(x.views)}</td></tr>`).join('')}</table></div>` : '<div></div>'}
    <div>${o.search_terms?.length ? `<div class="card"><h2>Búsquedas que traen vistas</h2><table class="list"><tr><th>Término</th><th>Vistas</th></tr>
      ${o.search_terms.map(x => `<tr><td>${esc(x.term)}</td><td>${compact(x.views)}</td></tr>`).join('')}</table></div>` : ''}
    ${o.suggested_from?.length ? `<div class="card"><h2>Videos junto a los que te sugieren</h2><ul class="plain small">${o.suggested_from.map(x =>
      `<li><a href="${esc(x.url)}" target="_blank" rel="noreferrer">${esc(x.title || x.id)}</a> · ${compact(x.views)} vistas</li>`).join('')}</ul></div>` : ''}</div></div>`;
}

function bindOwner(r, id, tab) {
  const b = document.getElementById('owner');
  if (b) b.onclick = async () => {
    b.disabled = true; b.textContent = 'Consultando…';
    try { await api(`/api/reports/${id}/owner`, {}); current = null; await report(id, tab); toast('Datos privados actualizados.'); }
    catch (err) { toast(err.message, true); b.disabled = false; b.textContent = 'Reintentar'; }
  };
  const svg = document.getElementById('ret'), o = r.sections.privado?.metrics, dur = r.video.duration_s;
  if (!svg || !o?.retention?.length) return;
  const tip = document.getElementById('tip'), cross = document.getElementById('cross'), hit = document.getElementById('hit');
  const P = o.retention, L = 40, W = 720;
  hit.onmousemove = e => {
    const box = svg.getBoundingClientRect(), vx = (e.clientX - box.left) / box.width * W;
    const t = Math.max(0, Math.min(dur, (vx - L) / (W - L - 10) * dur));
    const p = P.reduce((a, q) => Math.abs(q.t - t) < Math.abs(a.t - t) ? q : a, P[0]);
    const px = L + p.t / dur * (W - L - 10);
    cross.setAttribute('x1', px); cross.setAttribute('x2', px);
    tip.hidden = false; tip.innerHTML = `<b>${hms(p.t)}</b> · ${Math.round(p.watch * 100)}% sigue mirando${p.relative != null ? `<br>relativa ${num(p.relative)}` : ''}`;
    tip.style.left = Math.min(box.width - 160, px / W * box.width + 10) + 'px';
  };
  hit.onmouseleave = () => { tip.hidden = true; cross.setAttribute('x1', -10); cross.setAttribute('x2', -10); };
}

route();
