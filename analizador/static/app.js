'use strict';
const TOKEN = document.querySelector('meta[name="lupa-token"]').content;
const $app = document.getElementById('app');
const AREAS = ['título', 'miniatura', 'gancho', 'estructura', 'contenido', 'seo', 'descripción', 'etiquetas', 'engagement', 'posicionamiento', 'canal'];
const STEP_LABEL = {video: 'Datos del video, miniatura y transcripción', variantes: 'Prueba A/B/C de título y miniatura',
  privado: 'Datos privados de tu canal (Analytics)', canal: 'Videos del canal (línea base)',
  competencia: 'Competencia en la búsqueda', ejemplos: 'Videos del mismo tema (ejemplos)', 'análisis': 'Análisis e informe', fechas: 'Fechas de publicación', miniaturas: 'Miniaturas del canal', nicho: 'Otros canales del mismo tema', error: 'Error'};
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

// ---------------------------------------------------------------- íconos (trazos propios, estilo línea)
const ICONS = {
  play: '<polygon points="7 4 20 12 7 20 7 4"/>',
  tv: '<rect x="2" y="7" width="20" height="14" rx="2"/><polyline points="17 2 12 7 7 2"/>',
  key: '<circle cx="7.5" cy="15.5" r="4.5"/><path d="M10.8 12.2 20 3m-3 3 3 3m-6 0 2 2"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  like: '<path d="M7 10v11M7 10l4-8a2 2 0 0 1 3 2l-1 5h6a2 2 0 0 1 2 2.3l-1.5 7.4A2 2 0 0 1 17.5 21H7"/><rect x="2.5" y="10" width="4.5" height="11" rx="1"/>',
  msg: '<path d="M21 12a8 8 0 0 1-11.6 7.1L3 21l1.9-6.4A8 8 0 1 1 21 12z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15 14"/>',
  up: '<polyline points="3 17 9 11 13 15 21 7"/><polyline points="15 7 21 7 21 13"/>',
  down: '<polyline points="3 7 9 13 13 9 21 17"/><polyline points="15 17 21 17 21 11"/>',
  cal: '<rect x="3" y="5" width="18" height="16" rx="2"/><line x1="3" y1="10" x2="21" y2="10"/><line x1="8" y1="3" x2="8" y2="7"/><line x1="16" y1="3" x2="16" y2="7"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5L5 20"/>',
  type: '<polyline points="4 7 4 4 20 4 20 7"/><line x1="12" y1="4" x2="12" y2="20"/><line x1="9" y1="20" x2="15" y2="20"/>',
  zap: '<polygon points="13 2 4 14 12 14 11 22 20 10 12 10 13 2"/>',
  list: '<line x1="9" y1="6" x2="21" y2="6"/><line x1="9" y1="12" x2="21" y2="12"/><line x1="9" y1="18" x2="21" y2="18"/><circle cx="4.5" cy="6" r="1"/><circle cx="4.5" cy="12" r="1"/><circle cx="4.5" cy="18" r="1"/>',
  file: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><polyline points="14 3 14 9 20 9"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/>',
  search: '<circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16" y2="16"/>',
  align: '<line x1="4" y1="6" x2="20" y2="6"/><line x1="4" y1="11" x2="16" y2="11"/><line x1="4" y1="16" x2="20" y2="16"/><line x1="4" y1="21" x2="12" y2="21"/>',
  tag: '<path d="M3 12V4a1 1 0 0 1 1-1h8l9 9-9 9z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
  heart: '<path d="M20.8 5.6a5 5 0 0 0-7.6.4L12 7.4l-1.2-1.4a5 5 0 0 0-7.6 6.6L12 21l8.8-8.4a5 5 0 0 0 0-7z"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  users: '<circle cx="9" cy="8" r="4"/><path d="M2 21a7 7 0 0 1 14 0"/><path d="M16 4a4 4 0 0 1 0 8M22 21a7 7 0 0 0-5-6.7"/>',
  check: '<polyline points="4 12 10 18 20 6"/>',
  alert: '<path d="M12 3 2 20h20z"/><line x1="12" y1="10" x2="12" y2="14"/><line x1="12" y1="17" x2="12" y2="17.01"/>',
  info: '<circle cx="12" cy="12" r="9"/><line x1="12" y1="11" x2="12" y2="16"/><line x1="12" y1="8" x2="12" y2="8.01"/>',
  star: '<polygon points="12 2 15 9 22 9.3 16.5 14 18.5 21 12 17 5.5 21 7.5 14 2 9.3 9 9 12 2"/>',
  flask: '<path d="M9 3h6M10 3v6L4 19a1.5 1.5 0 0 0 1.3 2h13.4a1.5 1.5 0 0 0 1.3-2L14 9V3"/>',
  bars: '<line x1="6" y1="20" x2="6" y2="12"/><line x1="12" y1="20" x2="12" y2="5"/><line x1="18" y1="20" x2="18" y2="9"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  download: '<path d="M12 3v12m-5-5 5 5 5-5M4 21h16"/>',
  copy: '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
  trash: '<polyline points="3 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6M10 11v6M14 11v6M9 6V4h6v2"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><polyline points="21 3 21 8 16 8"/>',
  ext: '<path d="M14 3h7v7M21 3l-9 9M19 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h5"/>',
  spark: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 15l.7 1.8 1.8.7-1.8.7L19 20l-.7-1.8-1.8-.7 1.8-.7z"/>',
  text: '<path d="M4 5h16M4 10h16M4 15h10M4 20h7"/>',
  arrow: '<line x1="4" y1="12" x2="20" y2="12"/><polyline points="14 6 20 12 14 18"/>',
};
const ic = (name, cls = '') => `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ICONS.info}</svg>`;
const AREA_ICON = {título: 'type', miniatura: 'image', gancho: 'zap', estructura: 'list', contenido: 'file', seo: 'search',
  descripción: 'align', etiquetas: 'tag', engagement: 'heart', posicionamiento: 'target', canal: 'users',
  ritmo: 'cal', tendencia: 'up', éxitos: 'star', duración: 'clock'};
const AREA_TAB = {título: 'titulo', seo: 'titulo', descripción: 'titulo', etiquetas: 'titulo', miniatura: 'miniatura',
  gancho: 'gancho', estructura: 'gancho', contenido: 'gancho', engagement: 'canal', canal: 'canal', posicionamiento: 'competencia'};
const LEVEL_LABEL = {alta: 'Urgente', media: 'Importante', baja: 'Menor', ok: 'Funciona', info: 'Dato'};

// anillo de puntaje (0-10)
function ring(score, label) {
  const pct = score == null ? 0 : Math.max(0, Math.min(100, score * 10));
  const color = score == null ? 'var(--line)' : score >= 8 ? 'var(--good)' : score >= 5 ? 'var(--mid)' : 'var(--bad)';
  return `<div class="ring" data-bg="conic-gradient(${color} ${pct}%, var(--panel2) 0)"><div><b>${score ?? '–'}</b><small>${esc(label)}</small></div></div>`;
}

// cifra grande con ícono
const kpi = (icon, value, label, cls = '') => `<div class="kpi ${cls}">${ic(icon)}<b>${value}</b><span>${esc(label)}</span></div>`;

// barras horizontales simples: [{label, value, note}]
function hbars(rows, fmt = compact, best = true) {
  const max = Math.max(1, ...rows.map(r => r.value || 0));
  const top = best ? Math.max(...rows.map(r => r.value || 0)) : null;
  return `<div class="hbars">${rows.map(r => `<div class="hb${r.value === top ? ' best' : ''}"><span>${esc(r.label)}</span>
    <div class="bar"><i class="${r.value === top ? 'good' : 'base'}" data-w="${(r.value || 0) / max * 100}"></i></div><b>${fmt(r.value)}</b>${r.note ? `<small class="muted">${esc(r.note)}</small>` : '<small></small>'}</div>`).join('')}</div>`;
}

// tarjeta de recomendación grande (los «hacé esto primero»)
function bigRec(x, i, id) {
  return `<div class="bigrec ${x.level}"><div class="bignum">${i + 1}</div>${ic(AREA_ICON[x.area] || 'info', 'lg')}
    <span class="lvl ${x.level}">${LEVEL_LABEL[x.level] || x.level} · ${esc(x.area)}</span>
    <h3>${esc(x.msg)}</h3>${x.action ? `<p>${esc(x.action)}</p>` : ''}
    ${x.proof?.verdict === 'apoya' && x.proof.ratio ? `<div class="proofs"><span class="pf">${ic('users')} En otros videos del tema <b>${xfmt(x.proof.ratio)}</b></span></div>
      <div class="exstrip">${(x.proof.examples || []).slice(0, 3).map(e => miniEx(e, exThumb)).join('')}</div>` : ''}${whyBlock(x)}</div>`;
}

const xfmt = r => r == null ? '–' : num(Math.round(r * 10) / 10) + '×';
// miniatura de ejemplo con su rendimiento y canal
const miniEx = (e, thumb) => `<a class="mx" href="${esc(e.url)}" target="_blank" rel="noreferrer" title="${esc(e.title)}">
  <span class="mximg"><img src="${thumb(e.id)}" alt="" loading="lazy"><span class="xbadge good">${xfmt(e.perf)}</span></span>
  <small>${esc(e.channel || (e.source === 'tu canal' ? 'Tu canal' : ''))}</small></a>`;

// packaging de referencia: cómo titulan y hacen miniaturas otros canales del tema
function pkCard(x, th, mine) {
  return `<a class="pk${mine ? ' mine' : ''}" href="${esc(x.url)}" target="_blank" rel="noreferrer">
    <span class="mximg"><img src="${th(x.id)}" alt="" loading="lazy"><span class="xbadge ${x.perf >= 1 ? 'good' : 'bad'}">${xfmt(x.perf)}</span>${x.duration ? `<span class="dur">${esc(x.duration)}</span>` : ''}</span>
    <b>${esc(x.title)}</b><small>${mine ? 'Tu video' : esc(x.channel || '')}${x.views != null ? ' · ' + compact(x.views) + ' vistas' : ''}</small>
    ${x.done ? `<span class="pill na">ya tenés uno parecido</span>` : ''}</a>`;
}

function packagingSection(m, th) {
  const pk = m.packaging || {}, chans = m.reference_channels || [];
  if (!(pk.ideas || []).length && !(pk.redo || []).length && !chans.length) return '';
  return `<h2 class="sec">${ic('image')} Packaging de referencia <small>títulos y miniaturas de otros canales de tu tema que funcionan</small></h2>
    ${(pk.ideas || []).length ? `<div class="card"><h3 class="sub">${ic('spark')} Ideas para tus próximos videos</h3>
      <div class="pkgrid">${pk.ideas.map(x => pkCard(x, th)).join('')}</div></div>` : ''}
    ${(pk.redo || []).length ? `<div class="card"><h3 class="sub">${ic('refresh')} Para rehacer tus videos <small>los tuyos que rindieron menos, junto a versiones del mismo tema que funcionan</small></h3>
      ${pk.redo.map(r => `<div class="redo-row">${pkCard(r.video, th, true)}<span class="arrow">${ic('arrow', 'lg')}</span><div class="pkgrid three">${r.refs.map(x => pkCard(x, th)).join('')}</div></div>`).join('')}</div>` : ''}
    ${chans.length ? `<div class="card"><h3 class="sub">${ic('users')} Canales de referencia <small>${chans.length} canales de tu tema que rinden bien</small></h3>
      <div class="refch">${chans.map(c => `<a class="rc" href="${esc(c.url || c.best.url)}" target="_blank" rel="noreferrer">
        <img src="${th(c.best.id)}" alt="" loading="lazy"><span class="av">${esc((c.title || '?').trim()[0] || '?').toUpperCase()}</span>
        <b>${esc(c.title || 'Canal')}</b><small>${c.n} ${c.n === 1 ? 'video' : 'videos'} del tema · <span class="${c.median_perf >= 1.3 ? 'good' : ''}">${xfmt(c.median_perf)}</span></small></a>`).join('')}</div></div>` : ''}`;
}

// acción del análisis de canal, con prueba en el canal y en otros canales
function actionCard(a, i, th) {
  const both = a.own && a.niche;
  return `<div class="bigrec action ${a.level}"><div class="bignum">${i + 1}</div>${ic(AREA_ICON[a.area] || 'target', 'lg')}
    <span class="lvl ${a.level}">${both ? 'Probado en tu canal y en otros' : a.niche ? 'Probado en otros canales' : 'Probado en tu canal'}</span>
    <h3>${esc(a.title)}</h3><p>${esc(a.why)}</p>
    <div class="proofs">${a.own ? `<span class="pf">${ic('tv')} Tu canal <b>${xfmt(a.own.ratio)}</b></span>` : ''}
      ${a.niche ? `<span class="pf">${ic('users')} Otros canales <b>${xfmt(a.niche.ratio)}</b></span>` : ''}</div>
    ${a.examples?.length ? `<div class="exstrip">${a.examples.slice(0, 3).map(e => miniEx(e, th)).join('')}</div>` : ''}
    ${a.detail ? actionDetail(a, th) : a.own_examples?.length ? `<details class="why"><summary>${ic('info')} Tus videos que ya lo hacen</summary><div class="exstrip">${a.own_examples.map(e => miniEx(e, th)).join('')}</div></details>` : ''}</div>`;
}

// barras «lo hacen / no lo hacen», en veces la mediana (1× = un video típico)
function cmpBars(rows) {
  rows = rows.filter(c => c.yes != null && c.no != null);
  if (!rows.length) return '';
  const max = Math.max(1, ...rows.flatMap(c => [c.yes, c.no]));
  return `<div class="cmp">${rows.map(c => `<div class="cmprow"><p class="cmplab">${ic(c.label === 'Tu canal' ? 'tv' : 'users')} ${esc(c.label)}</p>
    <div class="cmpbar"><span>Lo hacen <small>${c.n_yes}</small></span><div class="bar"><i class="good" data-w="${c.yes / max * 100}"></i></div><b class="good">${xfmt(c.yes)}</b></div>
    <div class="cmpbar"><span>No lo hacen <small>${c.n_no}</small></span><div class="bar"><i class="low" data-w="${c.no / max * 100}"></i></div><b>${xfmt(c.no)}</b></div>
    ${c.no > 0 ? `<p class="cmpres ${c.yes / c.no >= 1.15 ? 'good' : c.yes / c.no <= 0.87 ? 'bad' : ''}">${xfmt(c.yes)} ÷ ${xfmt(c.no)} = <b>${xfmt(c.yes / c.no)}</b> ${c.yes >= c.no ? 'más vistas si lo hacés' : 'acá rinde menos'}</p>` : ''}</div>`).join('')}</div>`;
}

// duración: tu canal frente a otros canales, por tramo
function bucketBars(bs) {
  const max = Math.max(1, ...bs.flatMap(b => [b.own || 0, b.niche || 0]));
  return `<div class="bkt">${bs.map(b => `<div class="bktrow"><span>${esc(b.label)}</span>
    <div class="bar"><i class="good" data-w="${(b.own || 0) / max * 100}"></i></div><b>${b.own != null ? xfmt(b.own) : '–'}<small> ${b.n_own}</small></b>
    <div class="bar"><i class="alt" data-w="${(b.niche || 0) / max * 100}"></i></div><b>${b.niche != null ? xfmt(b.niche) : '–'}<small> ${b.n_niche}</small></b></div>`).join('')}
    <div class="legend"><span class="sw good"></span>tu canal <span class="sw alt"></span>otros canales <small class="muted">· número chico = cantidad de videos</small></div></div>`;
}

// detalle desplegable de una acción: por qué, cómo, comparación y ejemplos
function actionDetail(a, th) {
  const d = a.detail;
  return `<details class="more"><summary>${ic('list')} Ver el detalle</summary><div class="morebody">
    ${d.why_long ? `<div class="mblock"><h4>${ic('info')} Por qué funciona</h4><p>${esc(d.why_long)}</p></div>` : ''}
    ${cmpBars(d.compare || []) ? `<div class="mblock"><h4>${ic('bars')} La prueba</h4>
      <p class="small muted">Videos que ${esc(d.do)} frente a los que ${esc(d.dont)}. Cada barra es el rendimiento de un video típico de ese grupo
        (1× = lo normal en ese canal o tema). El × de la tarjeta es la división entre las dos: cuántas veces más vistas tiene el que lo hace.</p>${cmpBars(d.compare)}</div>` : ''}
    ${(d.buckets || []).length ? `<div class="mblock"><h4>${ic('clock')} Por duración</h4>${bucketBars(d.buckets)}</div>` : ''}
    ${(d.how || []).length ? `<div class="mblock"><h4>${ic('check')} Cómo aplicarlo</h4><ul class="how">${d.how.map(h => `<li>${esc(h)}</li>`).join('')}</ul></div>` : ''}
    ${d.closest ? `<div class="mblock"><h4>${ic('tv')} Lo más parecido que ya hiciste</h4><div class="pkgrid">${pkCard(d.closest, th, true)}</div></div>` : ''}
    ${(d.missing || []).length ? `<div class="mblock"><h4>${ic('alert')} Tus últimos videos que no lo hacen</h4><div class="pkgrid">${d.missing.map(x => pkCard(x, th, true)).join('')}</div></div>` : ''}
    ${(d.videos || []).length ? `<div class="mblock"><h4>${ic('users')} Videos de otros canales que lo hacen <small>los que mejor rinden</small></h4><div class="pkgrid">${d.videos.map(x => pkCard(x, th)).join('')}</div></div>` : ''}
  </div></details>`;
}

// bocetos de título y miniatura: un esbozo en HTML sobre una referencia del tema
const SK_KIND = {tema: ['Tema que ya te funciona', 'good'], 'tema nuevo': ['Idea nueva', 'baja'], rehacer: ['Rehacer un video tuyo', 'mid']};
const skLong = t => { const w = Math.max(0, ...String(t).split(/\s+/).map(x => x.length)); return w > 12 ? ' xlong' : w > 9 ? ' long' : ''; };
function sketchCard(s, th) {
  const [kl, kc] = SK_KIND[s.kind] || ['Idea', 'na'];
  return `<div class="sk"><div class="skthumb"><img class="skbg" src="${th(s.thumb.ref)}" alt="">
      <span class="skface">${ic('users')}</span><b class="sktext${skLong(s.thumb.text)}">${esc(s.thumb.text)}</b><span class="sktag">boceto</span></div>
    <div class="skbody"><span class="pill ${kc}">${kl}</span><h3>${esc(s.source)}</h3>
      <ol class="sktitles">${s.titles.map(t => `<li><span>${esc(t)}</span><small class="${t.length > 60 ? 'warn' : 'muted'}">${t.length}</small>
        <button class="ghost small icon" data-copy="${esc(t)}" title="Copiar título">${ic('copy')}</button></li>`).join('')}</ol>
      ${s.video ? `<p class="small muted">${ic('tv')} Tu video: <a href="${esc(s.video.url)}" target="_blank" rel="noreferrer">${esc(s.video.title)}</a> (${xfmt(s.video.perf)})</p>` : ''}
      <p class="small muted skbase">Basado en</p><div class="exstrip">${(s.refs || []).map(e => miniEx(e, th)).join('')}</div></div></div>`;
}

function sketchesSection(m, th) {
  const sk = m.sketches || [];
  if (!sk.length) return '';
  return `<h2 class="sec">${ic('spark')} Bocetos de títulos y miniaturas <small>esbozos armados con lo que funciona en tu tema: adaptalos, no los copies</small></h2>
    <div class="sks">${sk.map(s => sketchCard(s, th)).join('')}</div>
    <p class="small muted sknote">${ic('info')} El fondo es la miniatura de referencia, desenfocada: reemplazalo por una captura de tu video y el ícono por tu cara con una expresión clara. Texto: 1 a 3 palabras grandes. Título: menos de 60 caracteres para que no se corte.</p>`;
}

// «por qué»: evidencia y ejemplos, plegados
function whyBlock(x) {
  const p = x.proof;
  const useful = p && p.verdict !== 'pocos datos';
  if (!useful && !x.evidence && !(x.examples || []).length) return '';
  const [cls, label] = useful ? (VERDICT[p.verdict] || VERDICT['pocos datos']) : ['na', ''];
  return `<details class="why"><summary>${ic('info')} Por qué${useful ? ` <span class="pill ${cls}">${esc(label)}</span>` : ''}</summary>
    ${x.evidence ? `<blockquote>${esc(String(x.evidence).slice(0, 220))}</blockquote>` : ''}
    ${useful ? proofBlock(p, true) : ''}${(x.examples || []).length ? `<div class="exs">${x.examples.map(e => exCard(e)).join('')}</div>` : ''}</details>`;
}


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
  const navView = ['inicio', 'ideas', 'c'].includes(view) ? '' : view === 'r' || view === 'job' ? '' : view;
  document.querySelectorAll('.top nav a').forEach(a => a.classList.toggle('active', a.getAttribute('href') === '#/' + (navView || '')));
  if (!view) return home();
  if (view === 'inicio') return home(id);
  if (view === 'c') return channelReport(id);
  if (view === 'r') return report(id, h.split('/')[3] || 'resumen');
  if (view === 'job') return job(id);
  if (view === 'manual') return manual();
  if (view === 'ideas') return home('palabras');
  if (view === 'ajustes') return settings();
  if (view === 'canales') return channels(id, h.split('/').slice(3).join('/'));
  home();
}
window.addEventListener('hashchange', route);

// ---------------------------------------------------------------- inicio
const MODES = [
  ['video', 'play', 'Un video', '¿Por qué este video funciona, o no?', 'Pegá un enlace y te digo qué cambiar primero.'],
  ['canal', 'tv', 'Un canal', '¿Qué funciona en este canal?', 'Pegá el enlace o el @ y te muestro qué repetir y qué evitar.'],
  ['palabras', 'key', 'Palabras clave', '¿Qué busca la gente sobre tu tema?', 'Escribí un tema y te muestro lo que más se busca.']];

async function home(mode = 'video') {
  const M = MODES.find(m => m[0] === mode) || MODES[0];
  const forms = {
    video: `<form id="go" class="go">
      <input id="url" type="url" required placeholder="https://www.youtube.com/watch?v=…" aria-label="Enlace del video" autocomplete="off">
      <button>${ic('search')} Analizar video</button></form>
    <details class="advanced"><summary>Opciones</summary>
      <div class="grid2">
        <label>Búsqueda para comparar competencia<input id="query" placeholder="Se infiere del título si queda vacío"></label>
        <label>Palabra clave principal<input id="keyword" placeholder="Opcional"></label>
        <label>Objetivo del video<select id="goal"><option value="ambos">Búsqueda y recomendados</option>
          <option value="busqueda">Sobre todo búsqueda</option><option value="sugeridos">Sobre todo recomendados</option></select></label>
        <label>Región / idioma de búsqueda<span class="row"><input id="region" maxlength="2" placeholder="AR"><input id="lang" maxlength="5" placeholder="es"></span></label>
        <label class="check"><input id="channel" type="checkbox" checked> Comparar con el canal</label>
        <label class="check"><input id="competitors" type="checkbox" checked> Comparar con la competencia</label>
      </div></details>`,
    canal: `<form id="gochan" class="go">
      <input id="curl" required placeholder="@canal o https://www.youtube.com/@canal" aria-label="Canal" autocomplete="off">
      <select id="climit" aria-label="Cuántos videos"><option value="30">30 videos</option><option value="50" selected>50 videos</option><option value="100">100 videos</option></select>
      <label class="check" title="Por defecto solo se analizan videos largos"><input id="cshorts" type="checkbox"> Incluir Shorts</label>
      <button>${ic('search')} Analizar canal</button></form>`,
    palabras: `<form id="kform" class="go">
      <input id="kq" required placeholder="Tema, p. ej. pan casero" aria-label="Tema" autocomplete="off">
      <select id="kl" aria-label="Idioma"><option value="es">es</option><option value="en">en</option><option value="pt">pt</option></select>
      <label class="check"><input id="kd" type="checkbox" checked> A fondo</label><button>${ic('search')} Buscar</button></form>`};
  const hv = `<section class="hsec"><h2 class="sec">${ic('play')} Videos analizados <small id="hvn"></small></h2><div id="history" class="history"><p class="muted">Cargando…</p></div></section>`;
  const hc = `<section class="hsec"><h2 class="sec">${ic('tv')} Canales analizados <small id="hcn"></small></h2><div id="chistory" class="history"><p class="muted">Cargando…</p></div></section>`;
  render(`<section class="hero">
    <nav class="modes" aria-label="Qué analizar">${MODES.map(([k, icn, l]) => `<a href="#/${k === 'video' ? '' : 'inicio/' + k}" class="${k === M[0] ? 'on' : ''}"${k === M[0] ? ' aria-current="page"' : ''}>${ic(icn, 'lg')}<span>${l}</span></a>`).join('')}</nav>
    <h1>${M[3]}</h1><p>${M[4]}</p>${forms[M[0]]}
    <div id="status" class="chips"></div></section>
    ${M[0] === 'palabras' ? '<div id="kres"></div>' : '<div id="lastb"></div>' + (M[0] === 'canal' ? hc + hv : hv + hc)}`);
  const v = id => document.getElementById(id);
  if (M[0] === 'video') v('go').onsubmit = async e => {
    e.preventDefault();
    try {
      const j = await api('/api/analyze', {url: v('url').value, query: v('query').value, keyword: v('keyword').value,
        goal: v('goal').value, region: v('region').value.toUpperCase(), lang: v('lang').value,
        channel: v('channel').checked, competitors: v('competitors').checked});
      location.hash = '#/job/' + j.id;
    } catch (err) { toast(err.message, true); }
  };
  if (M[0] === 'canal') v('gochan').onsubmit = async e => {
    e.preventDefault();
    try { const j = await api('/api/channel', {channel: v('curl').value, limit: Number(v('climit').value), shorts: v('cshorts').checked}); location.hash = '#/job/' + j.id; }
    catch (err) { toast(err.message, true); }
  };
  if (M[0] === 'palabras') { v('kform').onsubmit = e => { e.preventDefault(); keywordSearch(); }; return; }
  api('/api/status').then(s => {
    v('status').innerHTML = (!s.ytdlp ? chip(false, 'yt-dlp', 'pip3 install yt-dlp') : '') + (!s.pillow ? chip(false, 'Análisis de miniatura', 'pip3 install pillow') : '') +
      (!s.ytdlp && !s.api_key ? '<p class="warn">Sin yt-dlp ni API key solo se obtiene el título. Instalá yt-dlp o usá la <a href="#/manual">carga manual</a>.</p>' : '');
  }).catch(() => {});
  const byDate = l => l.slice().sort((x, y) => String(y.created || '').localeCompare(String(x.created || '')));
  Promise.all([api('/api/reports').catch(err => { v('history').textContent = err.message; return []; }),
               api('/api/channels').catch(err => { v('chistory').textContent = err.message; return []; })]).then(([vids, chans]) => {
    vids = byDate(vids); chans = byDate(chans);
    v('history').innerHTML = vids.length ? vids.map((x, i) => histCard(x, 'video', i === 0)).join('') : '<p class="muted">Todavía no analizaste ningún video.</p>';
    v('chistory').innerHTML = chans.length ? chans.map((x, i) => histCard(x, 'canal', i === 0)).join('') : '<p class="muted">Todavía no analizaste ningún canal. Elegí «Un canal» arriba.</p>';
    v('hvn').textContent = vids.length ? `${vids.length} · del más reciente al más viejo` : '';
    v('hcn').textContent = chans.length ? `${chans.length} · del más reciente al más viejo` : '';
    const lv = vids[0], lc = chans[0];
    const last = lv && (!lc || String(lv.created) > String(lc.created)) ? [lv, 'video'] : lc ? [lc, 'canal'] : null;
    if (last) { v('lastb').innerHTML = lastBanner(...last); applyDynamic(v('lastb')); }
  });
}
// «hace 5 min», «hace 3 h», «ayer», «hace 4 días» o la fecha
function ago(iso) {
  if (!iso) return '';
  const d = new Date(iso), m = (Date.now() - d) / 60000;
  if (isNaN(m)) return '';
  if (m < 1) return 'recién';
  if (m < 60) return `hace ${Math.round(m)} min`;
  if (m < 60 * 24) return `hace ${Math.round(m / 60)} h`;
  if (m < 60 * 48) return 'ayer';
  if (m < 60 * 24 * 7) return `hace ${Math.round(m / 1440)} días`;
  return d.toLocaleDateString('es-AR');
}
const isNew = iso => iso && (Date.now() - new Date(iso)) < 864e5;
// cambio de puntaje frente al análisis anterior del mismo video o canal
function delta(now, prev) {
  if (now == null || prev == null) return '';
  const d = Math.round((now - prev) * 10) / 10;
  if (!d) return `<span class="delta same" title="Igual que el análisis anterior">sin cambios</span>`;
  return `<span class="delta ${d > 0 ? 'up' : 'down'}" title="Antes: ${num(prev)}">${ic(d > 0 ? 'up' : 'down')} ${d > 0 ? '+' : ''}${num(d)}</span>`;
}
// tarjeta del inicio: una por video o canal, la del análisis más reciente
function histCard(x, kind, newest) {
  const ch = kind === 'canal', score = ch ? x.score : x.average, fresh = newest && isNew(x.created);
  const img = ch ? (x.thumb ? `/cfiles/${x.id}/thumbs/${x.thumb}.jpg` : '') : (x.thumbnail ? `/files/${x.id}/thumbnail.jpg` : '');
  const sub = ch ? `${x.subscribers ? compact(x.subscribers) + ' suscriptores · ' : ''}${x.n || 0} videos` : `${esc(x.channel || '')} · ${compact(x.views)} vistas`;
  return `<a class="card hist${fresh ? ' fresh' : ''}" href="#/${ch ? 'c' : 'r'}/${x.id}">
    <span class="himg2">${img ? `<img src="${img}" alt="">` : `<span class="noimg">${ic(ch ? 'tv' : 'play', 'lg')}</span>`}${fresh ? '<span class="newb">Nuevo</span>' : ''}</span>
    <div><strong>${esc(x.title || (ch ? 'Canal' : 'Video'))}</strong><span class="muted">${sub}</span>
    <span><span class="score ${scoreClass(score)}">${score ?? '–'}</span>${delta(score, x.prev_score)}
      ${x.alerts ? `<span class="pill bad">${ic('alert')} ${x.alerts}</span>` : ''}</span>
    <span class="when">${ic('clock')} ${ago(x.created)}${x.runs > 1 ? ` · ${x.runs} análisis` : ''}</span></div></a>`;
}
// lo último que analizaste, grande, arriba de todo
function lastBanner(x, kind) {
  const ch = kind === 'canal', score = ch ? x.score : x.average;
  const img = ch ? (x.thumb ? `/cfiles/${x.id}/thumbs/${x.thumb}.jpg` : '') : (x.thumbnail ? `/files/${x.id}/thumbnail.jpg` : '');
  return `<a class="lastb" href="#/${ch ? 'c' : 'r'}/${x.id}">${img ? `<img src="${img}" alt="">` : ''}
    <div class="lastinfo"><p class="eyebrow">${ic('clock')} Lo último que analizaste · ${ago(x.created)}</p>
      <h2>${esc(x.title || '')}</h2><p class="muted">${ch ? 'Análisis de canal' : 'Análisis de video'}${x.runs > 1 ? ` · ${x.runs} veces` : ''} ${delta(score, x.prev_score)}</p>
      <span class="button small">${ic('arrow')} Abrir informe</span></div>${ring(score, 'de 10')}</a>`;
}
// otros análisis del mismo video o canal, para volver a uno anterior
function historyStrip(hist, cur, base) {
  if (!hist || hist.length < 2) return '';
  return `<div class="hstrip">${ic('clock')}<span class="muted">Análisis de este ${base === 'c' ? 'canal' : 'video'}:</span>
    ${hist.map((h, i) => `<a class="hrun${h.id === cur ? ' on' : ''}" href="#/${base}/${h.id}"${h.id === cur ? ' aria-current="page"' : ''}>
      ${h.created ? new Date(h.created).toLocaleString('es-AR', {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'}) : '?'}${i === 0 ? ' (último)' : ''}
      <b class="${scoreClass(h.score)}">${h.score ?? '–'}</b></a>`).join('')}</div>`;
}
const chip = (ok, label, hint) => `<span class="chip ${ok ? 'ok' : 'off'}" title="${esc(ok ? 'Disponible' : hint)}">${ok ? '✓' : '–'} ${label}${ok ? '' : ` <small>${esc(hint)}</small>`}</span>`;

async function keywordSearch() {
  const out = document.getElementById('kres');
  out.innerHTML = '<p class="muted center">Consultando… (a fondo hace unas 60 consultas)</p>';
  try {
    const rows = await api('/api/keywords', {query: document.getElementById('kq').value, lang: document.getElementById('kl').value, deep: document.getElementById('kd').checked});
    if (!rows.length) { out.innerHTML = '<p class="center">Sin sugerencias para ese tema.</p>'; return; }
    const max = Math.max(1, ...rows.map(x => x.hits));
    const top = rows.slice(0, 6), rest = rows.slice(6);
    out.innerHTML = `<h2 class="sec">${ic('star')} Las más repetidas</h2>
      <div class="kwtop">${top.map((x, i) => `<div class="kwt"><span class="kwn">${i + 1}</span><b>${esc(x.text)}</b><div class="bar"><i class="good" data-w="${x.hits / max * 100}"></i></div><small class="muted">${x.hits} ${x.hits === 1 ? 'aparición' : 'apariciones'}</small></div>`).join('')}</div>
      ${rest.length ? `<h2 class="sec">${ic('list')} Más ideas (${rest.length})</h2>${hbars(rest.map(x => ({label: x.text, value: x.hits})), n => n, false)}` : ''}
      <p class="muted small center">${ic('info')} Apariciones en el autocompletado de YouTube, no volumen de búsqueda.</p>`;
    applyDynamic(out);
  } catch (err) { out.innerHTML = `<p class="warn">${esc(err.message)}</p>`; }
}

// ---------------------------------------------------------------- progreso
function job(id) {
  render(`<section class="card narrow"><div class="jobhead">${ic('search', 'lg pulse')}<div><h1>Analizando…</h1><p id="jobmsg" class="muted">Entre 20 segundos y un par de minutos.</p></div></div>
    <div class="progress"><i id="jobbar" data-w="3"></i></div><ol id="steps" class="steps"></ol></section>`);
  const tick = async () => {
    let j;
    const msg = document.getElementById('jobmsg');
    if (!msg) { clearInterval(pollTimer); return; }
    try { j = await api('/api/jobs/' + id); tick.fails = 0; } catch (err) {
      // un corte de conexión pasajero no corta el análisis: reintentar ~1 minuto antes de rendirse
      if (/no encontrado/i.test(err.message)) {
        clearInterval(pollTimer);
        msg.innerHTML = `<span class="warn">Lupa se reinició y este análisis se perdió.</span> <a href="#/inicio/canal">Volvé a empezarlo</a>.`;
        return;
      }
      tick.fails = (tick.fails || 0) + 1;
      msg.textContent = 'Sin respuesta de Lupa, reintentando…';
      if (tick.fails >= 50) {
        clearInterval(pollTimer);
        msg.innerHTML = '<span class="warn">Lupa no responde. Revisá que su ventana negra siga abierta; si se cerró, abrila de nuevo con «Abrir Lupa».</span>';
      }
      return;
    }
    if (tick.fails === 0 && msg.textContent.startsWith('Sin respuesta')) msg.textContent = 'Entre 20 segundos y un par de minutos.';
    const isCh = j.kind === 'channel';
    const order = isCh ? ['canal', 'fechas', 'miniaturas', 'nicho', 'análisis'] : ['video', 'variantes', ...(j.steps.some(s => s.step === 'privado') ? ['privado'] : []), 'canal', 'competencia', 'ejemplos', 'análisis'];
    const steps = order.map(n => j.steps.find(s => s.step === n) || {step: n, status: 'pending', detail: ''}).concat(j.steps.filter(s => !order.includes(s.step)));
    document.getElementById('steps').innerHTML = steps.map(s => `<li class="${s.status}"><span class="ico">${{ok: '✓', error: '!', running: '◌', pending: '·'}[s.status] || '·'}</span>
      <div><strong>${esc(isCh && s.step === 'canal' ? 'Videos del canal' : STEP_LABEL[s.step] || s.step)}</strong><small>${esc(s.detail || '')}</small></div></li>`).join('');
    const done = steps.filter(s => s.status === 'ok' || s.status === 'error').length + steps.filter(s => s.status === 'running').length * 0.5;
    document.getElementById('jobbar').style.width = Math.max(3, Math.round(done / steps.length * 100)) + '%';
    if (j.status === 'done') { clearInterval(pollTimer); location.hash = (isCh ? '#/c/' : '#/r/') + j.report; }
    if (j.status === 'error') {
      clearInterval(pollTimer);
      document.getElementById('jobmsg').innerHTML = isCh ? `<span class="warn">No se pudo analizar el canal: ${esc(j.error)}</span><br>
        Revisá el enlace o el @ del canal. Si sigue fallando, actualizá yt-dlp (<code>pip3 install -U yt-dlp</code>) o agregá una API key en <a href="#/ajustes">Ajustes</a>.`
        : `<span class="warn">No se pudo obtener el video: ${esc(j.error)}</span><br>
        Probá instalar o actualizar yt-dlp (<code>pip3 install -U yt-dlp</code>), agregar una API key en <a href="#/ajustes">Ajustes</a>
        o cargar los datos en <a href="#/manual">Carga manual</a>.`;
    }
  };
  tick(); pollTimer = setInterval(tick, 1200);
}

// ---------------------------------------------------------------- informe
const TABS = [['resumen', 'Resumen', 'bars'], ['ab', 'Variantes A/B/C', 'flask'], ['privado', 'Mis datos', 'lock'], ['miniatura', 'Miniatura', 'image'],
  ['titulo', 'Título y SEO', 'type'], ['gancho', 'Gancho y ritmo', 'zap'], ['ejemplos', 'Ejemplos', 'star'], ['canal', 'Canal', 'users'],
  ['competencia', 'Competencia', 'target'], ['transcripcion', 'Transcripción', 'text']];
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
    <div class="rinfo"><p class="eyebrow">${ic('play')} Análisis de video</p><h1>${esc(v.title)}</h1>
      <p class="meta"><span>${ic('tv')} ${esc(v.channel_title || '')}${v.channel_subscribers ? ' · ' + compact(v.channel_subscribers) + ' suscriptores' : ''}</span>
        <span>${ic('cal')} ${(v.published_at || '').slice(0, 10)}</span><span>${ic('clock')} ${esc(v.duration)} · ${esc(v.format)}</span></p>
      <div class="kpis">${kpi('eye', compact(v.views), 'vistas')}${kpi('like', compact(v.likes), 'me gusta')}${kpi('msg', compact(v.comments), 'comentarios')}
        ${kpi('key', esc(r.keyword || 'n/d'), 'palabra clave', 'kw')}</div>
      <div class="toolbar"><a class="tbtn" href="${esc(v.url)}" target="_blank" rel="noreferrer">${ic('ext')}<span>YouTube</span></a>
        <a class="tbtn" href="/files/${id}/report.md?download">${ic('download')}<span>Informe .md</span></a>
        <button class="tbtn" id="copy">${ic('copy')}<span>Pedido para Claude</span></button>
        <details class="redo-d"><summary class="tbtn">${ic('refresh')}<span>Recalcular</span></summary>
          <form id="redo" class="redo"><label>Palabra clave<input id="redokw" value="${esc(r.keyword || '')}" placeholder="vacío = inferir"></label>
          <select id="redogoal" aria-label="Objetivo">${[['ambos', 'Búsqueda y recomendados'], ['busqueda', 'Búsqueda'], ['sugeridos', 'Recomendados']].map(([k, l]) => `<option value="${k}" ${r.goal === k ? 'selected' : ''}>${l}</option>`).join('')}</select>
          <button>Recalcular</button></form></details>
        <button class="tbtn danger" id="del">${ic('trash')}<span>Eliminar</span></button></div>
    </div></section>
    ${historyStrip(r.history, id, 'r')}
    ${S.variantes?.metrics?.test ? `<a class="abbanner" href="#/r/${id}/ab">${ic('flask')} <b>Prueba A/B/C activa</b> · ${S.variantes.metrics.titles.length} títulos y ${S.variantes.metrics.thumbnails.length} miniaturas en prueba → ver variantes</a>` : ''}
    <nav class="tabs">${TABS.filter(([k]) => tabVisible(k, r)).map(([k, l, i]) => `<a href="#/r/${id}/${k}" class="${k === tab ? 'active' : ''}">${ic(i)}<span>${l}</span></a>`).join('')}</nav>
    <section class="tab">${(views[tab] || tabSummary)(r, S, id)}</section>`);
  if (tab === 'ab') bindCompare(r, id, tab);
  document.getElementById('copy').onclick = () => copyPrompt(id);
  const del = document.getElementById('del');
  del.onclick = async () => {
    if (!del.dataset.armed) { del.dataset.armed = '1'; del.querySelector('span').textContent = '¿Seguro? Tocá de nuevo'; return; }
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
  if (more) more.onclick = () => { location.hash = '#/inicio/palabras'; setTimeout(() => { const q = document.getElementById('kq'); if (q) { q.value = r.keyword || ''; document.getElementById('kform').requestSubmit(); } }, 50); };
}

function recItem(x) {
  return `<li class="rec ${x.level}"><div class="rtop">${ic(AREA_ICON[x.area] || 'info')}<span class="lvl ${x.level}">${LEVEL_LABEL[x.level] || esc(x.level)}</span>
    <span class="area">${esc(x.area)}</span>${x.effort ? `<span class="muted">esfuerzo ${esc(x.effort)}</span>` : ''}
    ${x.level_original ? `<span class="muted" title="El nicho no la respalda">bajó de ${esc(x.level_original)}</span>` : ''}</div>
    <p class="rmsg">${esc(x.msg)}</p>${x.action ? `<p class="act">${ic('check')} ${esc(x.action)}</p>` : ''}${whyBlock(x)}</li>`;
}

// miniatura de un video de ejemplo: la copia local si se descargó, si no la de YouTube
const exThumb = vid => current && (current.example_thumbs || []).includes(vid) ? `/files/${current.id}/examples/${vid}.jpg`
  : !current && chanCtx && (chanCtx.thumbs || []).includes(vid) ? `/cfiles/${chanCtx.id}/thumbs/${vid}.jpg` : `https://i.ytimg.com/vi/${vid}/mqdefault.jpg`;
const VERDICT = {apoya: ['good', 'El tema lo respalda'], contradice: ['bad', 'El tema hace lo contrario y le va bien'],
  neutral: ['mid', 'Sin diferencia clara en el tema'], 'pocos datos': ['na', 'Pocos datos para comparar']};

function exCard(x, extra = '') {
  return `<a class="ex" href="${esc(x.url)}" target="_blank" rel="noreferrer"><img src="${exThumb(x.id)}" alt="" loading="lazy">
    <span><b>${esc(x.title)}</b><small class="muted">${esc(x.channel || '')} · ${compact(x.views)} vistas${x.age_days != null ? ' · ' + x.age_days + ' d' : ''}</small>
    <small><span class="pill ${x.perf >= 1.5 ? 'good' : x.perf >= 0.8 ? 'mid' : 'bad'}">${num(x.perf)}×</span> <span class="muted">${esc(x.perf_label || '')} · ${esc(x.source)}</span></small>${extra}</span></a>`;
}

function proofBlock(p, nested) {
  const [cls, label] = VERDICT[p.verdict] || VERDICT['pocos datos'];
  const list = p.verdict === 'contradice' ? p.counter : p.examples;
  return `<details class="proof" ${!nested && (p.verdict === 'apoya' || p.verdict === 'contradice') ? 'open' : ''}><summary><span class="pill ${cls}">${label}</span> Ejemplos reales (${p.n_yes + p.n_no} videos del tema)</summary>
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
    <div class="facts"><span>${ic('search')} Buscado ${m.found} veces como espectadores distintos</span>
      <span>${ic('lock')} Quién gana solo se ve en YouTube Studio → Probar y comparar</span></div></div>
    <div class="variants">${variants.map(v => `<div class="card variant"><div class="vhead"><span class="vletter">${esc(v.letter)}</span><small class="muted">vista ${v.count} de ${m.found} veces</small></div>
      ${v.thumb?.file ? `<img class="wide" src="/files/${id}/variants/${esc(v.thumb.file)}" alt="Miniatura ${esc(v.thumb.letter)}">` : ''}
      <h3>${esc(v.title?.title || '')}</h3>${v.title ? tRow(v.title) : ''}${thRow(v.thumb)}
      ${v.title?.flags?.length ? `<ul class="plain small">${v.title.flags.map(f => `<li><span class="pill ${f.level}">${esc(f.level)}</span> ${esc(f.msg)}</li>`).join('')}</ul>` : ''}
      ${v.title?.similar?.items?.length ? `<h4>Títulos parecidos en el tema <span class="pill ${v.title.similar.median_perf >= 1.2 ? 'good' : v.title.similar.median_perf >= 0.8 ? 'mid' : 'bad'}">${num(v.title.similar.median_perf)}× mediana</span></h4>
        <div class="exs">${v.title.similar.items.map(x => exCard(x, x.shared?.length ? `<small class="muted">en común: ${esc(x.shared.join(', '))}</small>` : '')).join('')}</div>` : ''}
    </div>`).join('')}</div>
    ${extraThumbs.length ? `<div class="card"><h2>Miniaturas en prueba</h2><div class="variants">${extraThumbs.map(t => `<div><b>${esc(t.letter)}</b> <small class="muted">${t.count} veces</small>${t.file ? `<img class="wide" src="/files/${id}/variants/${esc(t.file)}" alt="">` : ''}${thRow(t)}</div>`).join('')}</div></div>` : ''}
    <details class="card fold"><summary><h2 class="sec2">${ic('info')} Cómo leerla</h2></summary><ul class="plain">
      <li>Cada variante es una hipótesis distinta: ${esc((m.title_differences || []).join(' · '))}.</li>
      <li>«Títulos parecidos en el tema» muestra cómo rinden videos del mismo nicho con palabras en común: es una pista de qué ángulo ya funciona, no una predicción.</li>
      <li>Para ver el resultado: YouTube Studio → Contenido → el video → Probar y comparar. Si conectás tu cuenta de Google en <a href="#/canales">Mis canales</a>, Lupa suma tus datos privados (retención, tráfico) al informe.</li></ul></details>`;
}

function tabExamples(r, S, id) {
  const ref = r.references || {};
  if (ref.error) return `<div class="card"><p class="warn">No se pudieron armar los ejemplos: ${esc(ref.error)}</p></div>`;
  const withProof = [...r.recommendations, ...r.strengths].filter(x => x.proof);
  return `<div class="card"><h2>${ic('star')} Videos del mismo tema que funcionan</h2>
    <p class="muted small">${ref.n_search || 0} del tema y ${ref.n_channel || 0} del canal · × = veces la mediana</p>
    <div class="exs">${(ref.top_topic || []).map(x => exCard(x)).join('') || '<p class="muted">Sin datos.</p>'}</div>
    ${ref.top_channel?.length ? `<h3>Los que mejor le fueron al canal</h3><div class="exs">${ref.top_channel.map(x => exCard(x)).join('')}</div>` : ''}</div>
    <div class="card"><h2>${ic('list')} Cada consejo, con ejemplos</h2>${withProof.length ? `<ol class="recs">${withProof.map(recItem).join('')}</ol>` : '<p class="muted">Ningún consejo de este informe tiene una regla comparable.</p>'}</div>`;
}

function tabPrivate(r, S) {
  const P = S.privado;
  if (!P) return '<div class="card"><p>Este video no es de un canal conectado. Conectá tu cuenta en <a href="#/canales">Mis canales</a>.</p></div>';
  const m = P.metrics, t = m.totals || {}, b = m.baseline || {}, ret = m.retention || [];
  const maxp = Math.max(100, ...ret.map(p => p.pct));
  return `<div class="cols"><div class="card"><h2>${ic('lock')} Datos de YouTube Analytics</h2><p class="muted small">${esc(m.channel_title || '')} · ${esc(m.period?.start || '')} a ${esc(m.period?.end || '')}. Solo lectura.</p>
    ${m.note ? `<p class="warn">${esc(m.note)}</p>` : ''}
    ${metricRows([['Vistas', num(t.views)], ['Minutos vistos', num(t.estimatedMinutesWatched)], ['Duración media vista', t.averageViewDuration != null ? hms(t.averageViewDuration) : 'n/d'],
      ['% medio visto', `${num(t.averageViewPercentage)}% <small class="muted">(mediana del canal ${num(b.averageViewPercentage)}%)</small>`],
      ['Impresiones / CTR', m.impressions ? `${num(m.impressions.impressions)} · ${num(m.impressions.ctr)}% <small class="muted">(canal ${num(m.impressions.baseline_ctr)}%)</small>` : '<span class="muted">la API no los entregó</span>'],
      ['Suscriptores ganados', num(t.subscribersGained)], ['Me gusta / comentarios / compartidos', `${num(t.likes)} / ${num(t.comments)} / ${num(t.shares)}`]])}
    <ol class="recs">${P.flags.map(recItem).join('')}</ol>
    ${(m.errors || []).length ? `<details><summary class="muted small">Consultas sin datos (${m.errors.length})</summary><ul class="plain small">${m.errors.map(e => `<li>${esc(e)}</li>`).join('')}</ul></details>` : ''}</div>
    <div class="card"><h2>${ic('eye')} Retención</h2>${ret.length ? `<div class="pace ret">${ret.filter((_, i) => i % 2 === 0).map(p => `<div title="${hms(p.t)}: ${p.pct}%"><i data-h="${Math.round(p.pct / maxp * 100)}"></i></div>`).join('')}</div>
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

function tabSummary(r, S, id) {
  const sc = r.scorecard, scored = AREAS.filter(a => sc[a] != null);
  const avg = scored.length ? Math.round(scored.reduce((s, a) => s + sc[a], 0) / scored.length * 10) / 10 : null;
  const sorted = [...scored].sort((a, b) => sc[b] - sc[a]);
  const best = sorted.filter(a => sc[a] >= 8).slice(0, 2), worst = sorted.filter(a => sc[a] < 6).slice(-2).reverse();
  const rank = {alta: 0, media: 1, baja: 2, info: 3};
  const recs = [...r.recommendations].sort((a, b) => (rank[a.level] ?? 4) - (rank[b.level] ?? 4));
  const top = recs.slice(0, 3), rest = recs.slice(3);
  const EDIT = ['título', 'miniatura', 'descripción', 'seo', 'etiquetas'];
  const restEdit = rest.filter(x => EDIT.includes(x.area)), restNext = rest.filter(x => !EDIT.includes(x.area));
  const count = l => r.recommendations.filter(x => x.level === l).length;
  const verdict = avg == null ? 'Sin puntaje' : avg >= 8 ? 'Va muy bien' : avg >= 5 ? 'Funciona, con margen de mejora' : 'Hay cosas importantes para corregir';
  const errs = (r.steps || []).filter(s => s.status === 'error');
  return `<section class="sumhero card">${ring(avg, 'de 10')}
    <div><h2 class="verdict2 ${scoreClass(avg)}">${verdict}</h2>
      <div class="headline">${best.length ? `<span class="hl good">${ic('up')} <span>Lo mejor: ${best.map(a => `<b>${esc(a)}</b>`).join(', ')}</span></span>` : ''}
        ${worst.length ? `<span class="hl bad">${ic('down')} <span>Lo más flojo: ${worst.map(a => `<b>${esc(a)}</b>`).join(', ')}</span></span>` : ''}</div>
      <div class="kpis">${kpi('alert', count('alta'), 'urgentes', count('alta') ? 'bad' : '')}${kpi('info', count('media'), 'importantes', count('media') ? 'mid' : '')}
        ${kpi('check', r.strengths.length, 'fortalezas', 'good')}</div></div></section>
  ${top.length ? `<h2 class="sec">${ic('target')} Hacé esto primero</h2><div class="bigrecs">${top.map((x, i) => bigRec(x, i)).join('')}</div>`
    : `<h2 class="sec">${ic('check')} Nada urgente</h2>`}
  <h2 class="sec">${ic('bars')} Puntaje por área <small>10 = sin problemas · tocá un área para ver el detalle</small></h2>
  <div class="areas">${AREAS.map(a => `<a class="atile ${scoreClass(sc[a])}" href="#/r/${id}/${AREA_TAB[a] || 'resumen'}">${ic(AREA_ICON[a] || 'info')}<b>${sc[a] ?? '–'}</b><span>${esc(a)}</span>
    <div class="bar"><i class="${scoreClass(sc[a])}" data-w="${(sc[a] ?? 0) * 10}"></i></div></a>`).join('')}</div>
  ${rest.length ? `<div class="cols2">
    ${restEdit.length ? `<div class="card"><h2 class="sec2">${ic('type')} Cambialo hoy <small>sin reeditar</small></h2><ol class="recs">${restEdit.map(recItem).join('')}</ol></div>` : ''}
    ${restNext.length ? `<div class="card"><h2 class="sec2">${ic('play')} Para la edición o el próximo video</h2><ol class="recs">${restNext.map(recItem).join('')}</ol></div>` : ''}</div>` : ''}
  ${r.strengths.length ? `<h2 class="sec">${ic('star')} Lo que ya funciona</h2><div class="goods">${r.strengths.map(x => `<div class="good1">${ic(AREA_ICON[x.area] || 'check')}<div><b>${esc(x.msg)}</b>${whyBlock(x)}</div></div>`).join('')}</div>` : ''}
  ${r.observations.length ? `<details class="card fold"><summary><h2 class="sec2">${ic('info')} Para verificar (${r.observations.length})</h2></summary><ol class="recs">${r.observations.map(recItem).join('')}</ol></details>` : ''}
  <details class="card fold"><summary><h2 class="sec2">${ic('file')} Material analizado y próximos pasos</h2></summary>
    <ul class="plain small">${Object.entries(r.access || {}).map(([k, v]) => `<li><b>${esc(k)}:</b> ${esc(Array.isArray(v) ? (v.join('; ') || 'ninguno') : v)}</li>`).join('')}</ul>
    ${errs.map(s => `<p class="warn small">${esc(STEP_LABEL[s.step] || s.step)}: ${esc(s.detail)}</p>`).join('')}
    <p class="small">Lupa mide. Las variantes de título, los conceptos de miniatura y la apertura reescrita los escribe Claude con la skill:
      tocá <b>Pedido para Claude</b> arriba y pegalo en un chat con la skill instalada.</p></details>`;
}

function metricRows(rows) { return `<div class="mgrid">${rows.map(([k, v]) => `<div class="mt"><b>${v}</b><span>${esc(k)}</span></div>`).join('')}</div>`; }

function tabThumb(r, S, id) {
  const m = S.miniatura.metrics;
  if (m.available === false) return `<div class="card"><p>Sin miniatura o sin Pillow para medirla. ${esc(m.note || '')}</p></div>`;
  const pm = m.peer_medians || {};
  return `<div class="cols"><div class="card"><h2>${ic('image')} Cómo se ve en el feed</h2>
    <div class="previews"><figure><img src="/files/${id}/thumb_mobile.png" alt=""><figcaption>Celular</figcaption></figure>
    <figure><img src="/files/${id}/thumb_small.png" alt=""><figcaption>Sugeridos</figcaption></figure>
    <figure><img src="/files/${id}/thumb_gray.png" alt=""><figcaption>Sin color (legibilidad)</figcaption></figure></div>
    <h3>Colores dominantes</h3><div class="swatches">${m.dominant_colors.map(c => `<span data-bg="${esc(c.hex)}" title="${esc(c.hex)}"><small>${Math.round(c.share * 100)}%</small></span>`).join('')}</div>
    <h3>Dónde está la información (energía visual 3×3)</h3><div class="grid3">${m.grid_energy.flat().map(x => `<span data-bg="rgba(255,90,60,${Math.min(1, x * 4).toFixed(2)})">${(x * 100).toFixed(0)}</span>`).join('')}</div></div>
    <div class="card"><h2>${ic('bars')} Métricas</h2>${metricRows([
      ['Resolución', `${m.width}×${m.height}`], ['Contraste a tamaño chico', `${m.contrast_small} <small class="muted">(competencia ${num(pm.contrast)})</small>`],
      ['Brillo (0-255)', `${m.brightness} <small class="muted">(competencia ${num(pm.brightness)})</small>`],
      ['Saturación', `${m.saturation} <small class="muted">(competencia ${num(pm.saturation)})</small>`],
      ['Colorido', `${m.colorfulness} <small class="muted">(competencia ${num(pm.colorfulness)})</small>`],
      ['Desorden visual', `${m.edge_density} <small class="muted">(competencia ${num(pm.edge_density)})</small>`],
      ['Ocupación de la esquina de la duración', m.corner_busy], ['Diferencia con la competencia', m.distinctiveness_vs_peers ?? 'n/d']])}
    <ol class="recs">${S.miniatura.flags.map(recItem).join('') || '<li class="muted">Sin alertas técnicas.</li>'}</ol>
    <p class="muted small">Las métricas no ven caras, texto ni emociones: mirá las vistas previas.</p></div></div>
    ${r.files.includes('comparison_grid.png') ? `<div class="card"><h2>${ic('target')} Entre la competencia</h2><p class="muted small">Borde rojo: el video analizado.</p><img class="wide" src="/files/${id}/comparison_grid.png" alt="Grilla de miniaturas"></div>` : ''}`;
}

function tabTitle(r, S) {
  const t = S.titulo.metrics, d = S.descripcion.metrics, g = S.etiquetas.metrics, comp = S.competencia?.metrics;
  return `<div class="cols"><div class="card"><h2>${ic('type')} Título</h2>
    <p class="mobile-title">${esc(t.visible_mobile_aprox)}</p><p class="muted small">Así se vería aproximadamente en el celular.</p>
    ${metricRows([['Caracteres / palabras', `${t.chars} / ${t.words}`], ['Número, pregunta', `${t.has_number ? 'sí' : 'no'}, ${t.question ? 'sí' : 'no'}`],
      ['Primera / segunda persona', `${t.first_person ? 'sí' : 'no'} / ${t.second_person ? 'sí' : 'no'}`], ['Mayúsculas', Math.round(t.caps_ratio * 100) + '%'],
      ['Disparadores', esc([...t.curiosity, ...t.emotion].join(', ') || 'ninguno')],
      ['Palabra clave en el título', t.keyword_in_title == null ? 'n/d' : t.keyword_in_title ? 'sí' : 'no'],
      ...(t.competitor_title_len_median != null ? [['Competencia: largo mediano', t.competitor_title_len_median], ['Similitud máx. con un competidor', t.max_similarity_to_competitor]] : [])])}
    <ol class="recs">${S.titulo.flags.map(recItem).join('')}</ol>
    <h3>Palabras clave candidatas</h3><div class="tags">${(r.keyword_candidates || []).map(([, k]) => `<span>${esc(k)}</span>`).join('') || '<span class="muted">—</span>'}</div>
    <button class="ghost" id="kwmore">Buscar ideas de palabras clave</button></div>
    <div class="card"><h2>${ic('align')} Descripción y capítulos</h2><blockquote>${esc(d.first_150 || '(vacía)')}</blockquote>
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
  return `<div class="cols"><div class="card"><h2>${ic('zap')} Los primeros 30 segundos</h2><blockquote>${esc(h.first_30s || m.hook_first_75_words || '')}</blockquote>
    ${metricRows([['Primera voz', esc(h.first_speech_at || 'n/d')], ['Tema del título mencionado en', esc(h.first_title_word_at || 'nunca')],
      ['Palabra clave mencionada en', esc(h.keyword_first_at || 'n/d')], ['Promesa en el primer minuto', esc((h.promise_60s || []).join(', ') || 'no')],
      ['Bucles abiertos en el primer minuto', esc((h.open_loops_60s || []).join(', ') || 'no')], ['Relleno en 30 s', esc((h.intro_fluff_30s || []).join(', ') || 'no')]])}
    <ol class="recs">${T.flags.filter(f => f.area === 'gancho').map(recItem).join('')}</ol></div>
    <div class="card"><h2>${ic('bars')} Ritmo</h2>${metricRows([['Palabras', num(m.words)], ['Palabras por minuto', num(m.wpm)], ['Preguntas', m.questions],
      ['Contrastes cada 100 palabras', num(m.contrast_per_100w)], ['Muletillas cada 100 palabras', num(m.filler_per_100w)]])}
    <div class="pace">${deciles.map(b => `<div title="${esc(b.from)}–${esc(b.to)}: ${num(b.wpm)} palabras/min"><i data-h="${Math.round((b.wpm || 0) / maxw * 100)}"></i><small>${esc(b.from)}</small></div>`).join('')}</div>
    <p class="muted small">Palabras por minuto en cada décimo del video. Un tramo bajo puede ser una demostración visual o un tiempo muerto.</p>
    <h3>Línea de tiempo</h3><div class="timeline">${marks.map(([k, t, l]) => `<span class="mk ${k}" data-left="${Math.min(100, (secs(t) || 0) / dur * 100).toFixed(1)}" title="${esc(l)} · ${esc(t)}"></span>`).join('')}</div>
    <div class="legend"><span class="mk cta"></span>CTA <span class="mk loop"></span>bucle <span class="mk outro"></span>cierre <span class="mk gap"></span>silencio</div></div></div>
    <div class="cols"><div class="card"><h2>${ic('list')} Estructura y contenido</h2><ol class="recs">${T.flags.filter(f => f.area !== 'gancho').map(recItem).join('') || '<li class="muted">Sin alertas.</li>'}</ol></div>
    <div class="card"><h2>${ic('check')} ¿Cumple la promesa del título?</h2><table class="kv">${(m.title_words_in_speech || []).map(p => `<tr><th>${esc(p.word)}</th><td>${p.count}× ${p.first_at ? '<small class="muted">desde ' + esc(p.first_at) + '</small>' : '<span class="warn">no aparece</span>'}</td></tr>`).join('')}</table>
    ${m.chapters ? `<h3>Capítulos</h3><table class="kv">${m.chapters.map(c => `<tr><th>${esc(c.start)} ${esc(c.title)}</th><td>${esc(c.len)} · ${Math.round((c.share || 0) * 100)}%</td></tr>`).join('')}</table>` : ''}
    ${m.last_30s ? `<h3>Últimos 30 segundos</h3><blockquote>${esc(m.last_30s)}</blockquote>` : ''}</div></div>`;
}

function tabChannel(r, S) {
  if (!S.canal) return '<div class="card"><p>No se obtuvieron videos del canal. Activá «Comparar con el canal» al analizar (requiere yt-dlp o API key).</p></div>';
  const c = S.canal.metrics, tp = c.title_patterns, oa = c.owner_analytics;
  return `<div class="cols"><div class="card"><h2>${ic('up')} ¿Rindió más o menos de lo normal?</h2>
    <div class="big ${c.outlier_vs_median >= 1.5 ? 'good' : c.outlier_vs_median < 0.8 ? 'bad' : 'mid'}">${c.outlier_vs_median ?? 'n/d'}×</div>
    <p class="muted">las vistas de la mediana del canal (${num(c.median_views)} vistas, ${c.n} videos de referencia).</p>
    ${metricRows([['Frente a videos más antiguos', `${c.outlier_vs_older ?? 'n/d'}× (n=${c.n_older ?? 0})`], ['Duración mediana del canal', esc(c.median_duration || 'n/d')],
      ['Días entre subidas (mediana)', num(c.median_days_between_uploads)], ['Última subida', c.last_upload_days_ago != null ? `hace ${c.last_upload_days_ago} días` : 'n/d']])}
    <ol class="recs">${S.canal.flags.map(recItem).join('')}</ol>
    ${oa ? `<h3>Analytics del propietario</h3>${metricRows([['% medio visto (mediana)', num(oa.median.averageViewPercentage)], ['Este video', num(oa.target?.averageViewPercentage)]])}` : ''}
    <p class="muted small">Sesgo: las vistas acumuladas favorecen a los videos antiguos.</p></div>
    <div class="card"><h2>${ic('star')} Mejores videos del canal</h2><ol class="plain">${(c.top || []).map(x => `<li>${esc(x.title)} <small class="muted">${compact(x.views)} · ${x.x_median}× · ${x.age_days} días</small></li>`).join('')}</ol>
    <h2>${ic('down')} Menos vistos</h2><ol class="plain">${(c.bottom || []).map(x => `<li>${esc(x.title)} <small class="muted">${compact(x.views)} · ${x.age_days} días</small></li>`).join('')}</ol>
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
  return `<div class="card"><h2>${ic('text')} Transcripción</h2><input id="tsearch" placeholder="Buscar en la transcripción"><div id="tlist" class="transcript">${r.transcript.map(s =>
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

// ---------------------------------------------------------------- informe de canal
let chanCtx = null;
const TP_ROWS = [['brightness', 'Brillo', 'image'], ['colorfulness', 'Colorido', 'spark'], ['contrast_small', 'Contraste', 'eye'], ['saturation', 'Saturación', 'heart']];

async function channelReport(crid) {
  render('<p class="muted">Cargando informe del canal…</p>');
  let r;
  try { r = await api('/api/channels/' + crid); } catch (err) { render(`<p class="warn">${esc(err.message)}</p>`); return; }
  chanCtx = r; current = null;
  const m = r.metrics || {}, ch = r.channel || {}, tr = m.trend || {}, tp = m.thumb_profile || {};
  const th = vid => (r.thumbs || []).includes(vid) ? `/cfiles/${crid}/thumbs/${vid}.jpg`
    : (r.niche_thumbs || []).includes(vid) ? `/cfiles/${crid}/niche_thumbs/${vid}.jpg` : `https://i.ytimg.com/vi/${vid}/mqdefault.jpg`;
  const nm = m.niche || {}, acts = r.actions || [];
  const pct = tr.change == null ? null : Math.round(tr.change * 100);
  const recs = r.recommendations || [];
  const pats = (m.patterns || []).filter(p => p.verdict === 'apoya' || p.verdict === 'contradice');
  const vcard = (x, cls) => `<div class="hit"><a href="${esc(x.url)}" target="_blank" rel="noreferrer" class="himg"><img src="${th(x.id)}" alt="" loading="lazy">
      <span class="xbadge ${cls}">${num(x.perf)}×</span>${x.duration ? `<span class="dur">${esc(x.duration)}</span>` : ''}</a>
      <b>${esc(x.title)}</b><small class="muted">${ic('eye')} ${compact(x.views)} · hace ${x.age_days ?? '?'} d</small>
      <button class="ghost small" data-an="${esc(x.id)}">${ic('search')} Analizar</button></div>`;
  const verdict = m.score == null ? '' : m.score >= 8 ? 'Canal en forma' : m.score >= 5 ? 'Funciona, con margen claro de mejora' : 'Necesita cambios';
  const pattern = p => {
    const win = p.verdict === 'apoya', x = win ? p.ratio : (p.ratio ? 1 / p.ratio : null), ex = (win ? p.examples : p.counter) || [];
    return `<div class="pat"><div class="patx">${x != null ? num(Math.round(x * 10) / 10) + '×' : '–'}<small>más vistas</small></div>
      <p class="pyes">${ic('check')} Los que ${esc(win ? p.do : p.dont)}</p><p class="pno">${ic('down')} frente a los que ${esc(win ? p.dont : p.do)}</p>
      <div class="pthumbs">${ex.slice(0, 3).map(e => `<a href="${esc(e.url)}" target="_blank" rel="noreferrer" title="${esc(e.title)}"><img src="${th(e.id)}" alt="" loading="lazy"></a>`).join('')}</div>
      ${p.niche ? (() => { const nx = win ? p.niche.ratio : 1 / p.niche.ratio;
        return `<span class="pf ${nx >= 1.15 ? 'good' : nx <= 0.87 ? 'bad' : ''}">${ic('users')} Otros canales <b>${xfmt(nx)}</b>${nx <= 0.87 ? ' (al revés)' : ''}</span>`; })() : ''}
      <small class="muted">${p.n_yes} contra ${p.n_no} videos de tu canal</small></div>`;
  };
  render(`<section class="chero">
    ${ring(m.score, 'de 10')}
    <div class="rinfo"><p class="eyebrow">${ic('tv')} Análisis de canal</p><h1>${esc(ch.title || 'Canal')}</h1>
      <p class="meta">${ch.subscribers ? `<span>${ic('users')} ${compact(ch.subscribers)} suscriptores</span>` : ''}<span>${ic('play')} ${m.n || 0} ${m.n_shorts ? 'videos' : 'videos largos'}</span>
        <span>${ic('cal')} ${r.generated_at ? new Date(r.generated_at).toLocaleDateString('es-AR') : ''}</span></p>
      ${verdict ? `<h2 class="verdict2 ${scoreClass(m.score)}">${verdict}</h2>` : ''}
      <div class="toolbar"><a class="tbtn" href="https://www.youtube.com/channel/${esc(ch.id || '')}" target="_blank" rel="noreferrer">${ic('ext')}<span>YouTube</span></a>
        <a class="tbtn" href="/cfiles/${crid}/channel_report.md">${ic('download')}<span>Informe .md</span></a>
        <button class="tbtn" id="credo">${ic('refresh')}<span>Volver a analizar</span></button>
        <button class="tbtn danger" id="cdel">${ic('trash')}<span>Eliminar</span></button></div></div></section>
  ${historyStrip(r.history, crid, 'c')}
  <div class="kpis wide4">
    ${kpi('eye', compact(m.median_views), m.main_group === 'Shorts' ? 'vistas medianas por Short' : 'vistas medianas por video')}
    ${m.n_shorts && m.n_long ? kpi('zap', compact(m.median_views_shorts), `mediana de Shorts (${m.n_shorts})`) : ''}
    ${kpi('cal', m.per_week_90d != null ? num(m.per_week_90d) : '–', 'videos por semana (90 días)')}
    ${kpi('clock', m.days_since_last != null ? Math.round(m.days_since_last) + ' d' : '–', 'desde el último video', m.days_since_last > 21 ? 'bad' : '')}
    ${pct != null ? kpi(pct >= 0 ? 'up' : 'down', (pct > 0 ? '+' : '') + pct + '%', 'vistas recientes vs anteriores', pct >= 10 ? 'good' : pct <= -10 ? 'bad' : '') : ''}
    ${m.views_per_sub != null ? kpi('users', num(m.views_per_sub), 'vistas por suscriptor') : ''}
  </div>
  ${acts.length ? `<h2 class="sec">${ic('target')} Hacé esto primero <small>× = cuántas veces más vistas tienen los videos que lo hacen${nm.n_channels ? ` · comparado con ${nm.n} videos de ${nm.n_channels} canales del tema` : ''}</small></h2>
    <div class="bigrecs">${acts.map((a, i) => actionCard(a, i, th)).join('')}</div>`
    : recs.length ? `<h2 class="sec">${ic('target')} Hacé esto primero</h2><div class="bigrecs">${recs.slice(0, 3).map((x, i) => bigRec(x, i)).join('')}</div>` : ''}
  ${acts.length && recs.length ? `<details class="card fold"><summary><h2 class="sec2">${ic('alert')} Señales del canal (${recs.length})</h2></summary><ol class="recs">${recs.map(recItem).join('')}</ol></details>`
    : recs.length > 3 ? `<ol class="recs">${recs.slice(3).map(recItem).join('')}</ol>` : ''}
  ${sketchesSection(m, th)}
  ${packagingSection(m, th)}
  ${(m.top || []).length ? `<h2 class="sec">${ic('star')} Tus éxitos <small>cuántas veces la mediana del canal</small></h2><div class="hits">${m.top.map(x => vcard(x, 'good')).join('')}</div>` : ''}
  ${pats.length ? `<h2 class="sec">${ic('bars')} Qué funciona en tu canal</h2><div class="pats">${pats.map(pattern).join('')}</div>` : ''}
  <div class="cols2">
    ${(m.durations || []).length > 1 ? `<div class="card"><h2 class="sec2">${ic('clock')} Duración <small>vistas medianas</small></h2>
      ${hbars(m.durations.map(d => ({label: d.label, value: d.median_views, note: d.n + ' videos'})))}</div>` : ''}
    ${(m.weekdays || []).length > 1 ? `<div class="card"><h2 class="sec2">${ic('cal')} Día de publicación <small>vistas medianas</small></h2>
      ${hbars(m.weekdays.map(d => ({label: d.day, value: d.median_views, note: d.n + ' videos'})))}</div>` : ''}
  </div>
  ${tp.brightness ? `<h2 class="sec">${ic('image')} Miniaturas: éxitos frente a los que menos rinden</h2>
    <div class="cols2"><div class="card"><div class="tvs"><div><p class="lab good">${ic('up')} Éxitos</p><div class="pthumbs">${(m.top || []).slice(0, 3).map(x => `<img src="${th(x.id)}" alt="">`).join('')}</div></div>
      <div><p class="lab bad">${ic('down')} Los que menos rinden</p><div class="pthumbs">${(m.bottom || []).slice(0, 3).map(x => `<img src="${th(x.id)}" alt="">`).join('')}</div></div></div></div>
    <div class="card"><div class="vs">${TP_ROWS.filter(([k]) => tp[k]).map(([k, l, icn]) => { const a = tp[k].top, b = tp[k].bottom, mx = Math.max(a, b) || 1;
      return `<div class="vsrow">${ic(icn)}<span>${l}</span><div class="vsbars"><div class="bar"><i class="good" data-w="${a / mx * 100}"></i></div><div class="bar"><i class="low" data-w="${b / mx * 100}"></i></div></div><b>${num(a)}<small class="muted"> vs ${num(b)}</small></b></div>`; }).join('')}</div>
      <div class="legend"><span class="sw good"></span>éxitos <span class="sw low"></span>los que menos rinden</div></div></div>` : ''}
  ${(m.look_alikes || []).length ? `<h2 class="sec">${ic('spark')} Miniaturas que funcionan en tu tema <small>de otros canales, con estética parecida a tus éxitos</small></h2>
    <div class="hits">${m.look_alikes.map(x => `<div class="hit"><a href="${esc(x.url)}" target="_blank" rel="noreferrer" class="himg"><img src="${th(x.id)}" alt="" loading="lazy">
      <span class="xbadge good">${xfmt(x.perf)}</span>${x.duration ? `<span class="dur">${esc(x.duration)}</span>` : ''}</a>
      <b>${esc(x.title)}</b><small class="muted">${ic('tv')} ${esc(x.channel || '')} · ${ic('eye')} ${compact(x.views)}</small></div>`).join('')}</div>` : ''}
  ${(m.hit_phrases || []).length || m.title_len ? `<h2 class="sec">${ic('type')} Títulos de tus éxitos</h2><div class="card">
    ${m.title_len ? `<div class="kpis">${kpi('type', Math.round(m.title_len.top), 'caracteres en los éxitos', 'good')}${kpi('type', Math.round(m.title_len.bottom), 'caracteres en los que menos rinden')}</div>` : ''}
    ${(m.hit_phrases || []).length ? `<p class="muted small">Palabras que se repiten en los videos que mejor funcionan:</p><div class="tags big">${m.hit_phrases.map(p => `<span>${esc(Array.isArray(p) ? p[0] : p)}${Array.isArray(p) ? ` <small>×${p[1]}</small>` : ''}</span>`).join('')}</div>` : ''}</div>` : ''}
  ${(r.strengths || []).length ? `<h2 class="sec">${ic('check')} Lo que ya funciona</h2><div class="goods">${r.strengths.map(x => `<div class="good1">${ic(AREA_ICON[x.area] || 'check')}<div><b>${esc(x.msg)}</b>${x.action ? `<p class="small">${esc(x.action)}</p>` : ''}</div></div>`).join('')}</div>` : ''}
  ${(m.bottom || []).length ? `<details class="card fold"><summary><h2 class="sec2">${ic('down')} Los que menos rindieron (${m.bottom.length})</h2></summary><div class="hits">${m.bottom.map(x => vcard(x, 'bad')).join('')}</div></details>` : ''}
  ${(r.observations || []).length ? `<details class="card fold"><summary><h2 class="sec2">${ic('info')} Para verificar (${r.observations.length})</h2></summary><ol class="recs">${r.observations.map(recItem).join('')}</ol></details>` : ''}`);
  $app.querySelectorAll('[data-an]').forEach(b => b.onclick = async () => {
    try { const j = await api('/api/analyze', {url: 'https://www.youtube.com/watch?v=' + b.dataset.an}); location.hash = '#/job/' + j.id; } catch (err) { toast(err.message, true); }
  });
  $app.querySelectorAll('[data-copy]').forEach(b => b.onclick = async () => {
    try { await navigator.clipboard.writeText(b.dataset.copy); toast('Título copiado'); } catch (err) { toast('No se pudo copiar', true); }
  });
  document.getElementById('credo').onclick = async () => {
    try { const j = await api('/api/channel', {channel: ch.id, limit: m.n || 50, shorts: !!ch.include_shorts}); location.hash = '#/job/' + j.id; } catch (err) { toast(err.message, true); }
  };
  const del = document.getElementById('cdel');
  del.onclick = async () => {
    if (!del.dataset.armed) { del.dataset.armed = '1'; del.querySelector('span').textContent = '¿Seguro? Tocá de nuevo'; return; }
    try { await api(`/api/channels/${crid}/delete`, {}); chanCtx = null; location.hash = '#/inicio/canal'; } catch (err) { toast(err.message, true); }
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
