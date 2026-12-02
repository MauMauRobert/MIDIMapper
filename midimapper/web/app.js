/* MIDIMapper UI */
'use strict';

let S = { config: null, runtime: { devices: {}, seen: {}, obs: {}, last: [] } };
let api = null;
let obsLists = { scenes: [], inputs: [], hotkeys: [] };
let outputDevices = [];
const midiListeners = new Set();

const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const clone = o => JSON.parse(JSON.stringify(o));

/* ------------------------------------------------------------------ icons */
const I = {
  keyboard: '<rect x="2" y="6" width="20" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
  text: '<path d="M4 7V5h16v2M9 19h6M12 5v14"/>',
  app: '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M10 8l6 4-6 4z"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  terminal: '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="M6 9l3 3-3 3M12 15h5"/>',
  sound: '<path d="M11 5L6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/>',
  stop: '<rect x="5" y="5" width="14" height="14" rx="2"/>',
  wait: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  media: '<path d="M5 5l9 7-9 7zM16 5v14M20 5v14"/>',
  volume: '<path d="M11 5L6 9H3v6h3l5 4z"/><path d="M16 9a3 3 0 0 1 0 6"/>',
  mouse: '<rect x="6" y="3" width="12" height="18" rx="6"/><path d="M12 7v4"/>',
  obs: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="8" r="2.2"/><circle cx="8.5" cy="14" r="2.2"/><circle cx="15.5" cy="14" r="2.2"/>',
  profile: '<path d="M17 3l4 4-4 4M21 7H9M7 21l-4-4 4-4M3 17h12"/>',
  midi: '<circle cx="12" cy="12" r="9"/><path d="M8 12h.01M16 12h.01M12 8h.01M9.5 15.5h.01M14.5 15.5h.01"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  grip: '<path d="M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01"/>',
  chevron: '<path d="M6 9l6 6 6-6"/>',
  x: '<path d="M18 6L6 18M6 6l12 12"/>',
  play: '<path d="M7 4l13 8-13 8z"/>',
  pads: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  palette: '<path d="M12 3a9 9 0 1 0 0 18c1.1 0 1.8-.8 1.8-1.8 0-.5-.2-.9-.5-1.2-.3-.3-.5-.7-.5-1.2 0-1 .8-1.8 1.8-1.8H17a4 4 0 0 0 4-4c0-4.4-4-8-9-8z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="14.5" cy="7" r="1"/><circle cx="17" cy="10.5" r="1"/>',
  save: '<path d="M5 3h11l3 3v13a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M7 3v5h8V3M7 21v-7h10v7"/>',
};
const isSmcPad = d => /SMC-?PAD/i.test(d) && !/^MIDI(IN|OUT)\d/i.test(d);
const svg = (name, cls = '') => `<svg viewBox="0 0 24 24" class="${cls}">${I[name] || ''}</svg>`;

/* ------------------------------------------------------------------ MIDI naming */
const NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
function keyInfo(key) {
  const [type, n] = key.split(':');
  const num = Number(n);
  if (type === 'note') return { type, num, label: NOTE_NAMES[num % 12] + (Math.floor(num / 12) - 2), sub: `Nota ${num}`, cont: false };
  if (type === 'cc') return { type, num, label: `CC${num}`, sub: 'Controle', cont: true };
  if (type === 'pc') return { type, num, label: `PC${num}`, sub: 'Program', cont: false };
  if (type === 'pb') return { type, num: 0, label: 'Pitch', sub: 'Pitch bend', cont: true };
  return { type, num, label: key, sub: '', cont: false };
}
function sortKeys(keys) {
  const order = { note: 0, cc: 1, pc: 2, pb: 3 };
  return keys.sort((a, b) => {
    const A = keyInfo(a), B = keyInfo(b);
    return (order[A.type] ?? 9) - (order[B.type] ?? 9) || A.num - B.num;
  });
}

/* ------------------------------------------------------------------ step catalog */
const MEDIA_KEYS = [['playpause', 'Play / Pause'], ['nexttrack', 'Próxima faixa'], ['prevtrack', 'Faixa anterior'], ['stop', 'Parar'], ['mute', 'Mudo (tecla)'], ['volumeup', 'Volume + (tecla)'], ['volumedown', 'Volume − (tecla)'], ['browserback', 'Navegador: voltar'], ['browserforward', 'Navegador: avançar'], ['browserrefresh', 'Navegador: recarregar'], ['browserhome', 'Navegador: início'], ['calculator', 'Calculadora'], ['mycomputer', 'Este Computador'], ['launchmail', 'E-mail']];
const OBS_OPS = [['scene', 'Trocar cena'], ['record', 'Gravação'], ['pause', 'Pausar gravação'], ['stream', 'Transmissão'], ['virtualcam', 'Câmera virtual'], ['replay', 'Replay buffer'], ['sceneitem', 'Mostrar/ocultar fonte'], ['mute', 'Mutar áudio (fonte)'], ['volume', 'Volume de fonte de áudio'], ['hotkey', 'Atalho do OBS']];

const STEP_TYPES = {
  shortcut: { name: 'Atalho de teclado', icon: 'keyboard', desc: 'Ctrl+C, Alt+Tab, F5…', def: { keys: '' } },
  launch: { name: 'Abrir programa', icon: 'app', desc: 'Inicia ou traz para frente', def: { path: '', args: '', focus_existing: true } },
  folder: { name: 'Abrir pasta', icon: 'folder', desc: 'No Explorador de Arquivos', def: { path: '' } },
  open: { name: 'Abrir site / arquivo', icon: 'link', desc: 'URL ou documento', def: { target: '' } },
  command: { name: 'Executar comando', icon: 'terminal', desc: 'CMD ou PowerShell', def: { command: '', shell: 'cmd', show_window: false, wait: false } },
  text: { name: 'Digitar texto', icon: 'text', desc: 'Escreve um texto', def: { text: '', enter: false } },
  media: { name: 'Controle de mídia', icon: 'media', desc: 'Play/pause, próxima…', def: { key: 'playpause' } },
  volume: { name: 'Volume do sistema', icon: 'volume', desc: 'Subir, baixar, mudo, knob', def: { mode: 'up', value: 5 } },
  mouse: { name: 'Mouse', icon: 'mouse', desc: 'Clique, rolagem, mover', def: { action: 'left', amount: 1 } },
  sound: { name: 'Tocar som', icon: 'sound', desc: 'WAV / MP3', def: { path: '', mode: 'each', volume: 100 } },
  stopsounds: { name: 'Parar sons', icon: 'stop', desc: 'Para todos os sons', def: {} },
  wait: { name: 'Aguardar', icon: 'wait', desc: 'Pausa em ms', def: { ms: 500 } },
  obs: { name: 'OBS Studio', icon: 'obs', desc: 'Cenas, gravação, live…', def: { op: 'scene', mode: 'toggle', scene: '' } },
  profile: { name: 'Trocar perfil', icon: 'profile', desc: 'Muda o perfil ativo', def: { profile: 'next' } },
  midiout: { name: 'Enviar MIDI (LED)', icon: 'midi', desc: 'Acende LEDs / envia nota', def: { device: '', kind: 'note_on', number: 36, value: 127, channel: 0 } },
};

function prettyKeys(k) {
  return (k || '').split(',').map(ch => ch.split('+').filter(Boolean).map(x => KEY_LABEL[x.trim()] || cap(x.trim())).join(' + ')).join(', ');
}
const cap = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
const base = p => (p || '').split(/[\\/]/).filter(Boolean).pop() || '';

function stepSummary(s) {
  switch (s.type) {
    case 'shortcut': return prettyKeys(s.keys) || '(sem teclas)';
    case 'launch': return s.app_name || base(s.path) || '(sem programa)';
    case 'folder': return s.path || '(sem pasta)';
    case 'open': return s.target || '(vazio)';
    case 'command': return (s.command || '').split('\n')[0] || '(vazio)';
    case 'text': return `"${(s.text || '').slice(0, 40)}"`;
    case 'media': return (MEDIA_KEYS.find(m => m[0] === s.key) || [0, s.key])[1];
    case 'volume': return ({ up: `+${s.value}%`, down: `−${s.value}%`, set: `${s.value}%`, mute: 'Mudo', unmute: 'Tirar mudo', toggle: 'Alternar mudo', cc: 'Seguir knob/fader' })[s.mode];
    case 'mouse': return ({ left: 'Clique esquerdo', right: 'Clique direito', middle: 'Clique do meio', double: 'Duplo clique', scrollup: 'Rolar ↑', scrolldown: 'Rolar ↓', scrollleft: 'Rolar ←', scrollright: 'Rolar →', move: `Mover para ${s.x},${s.y}` })[s.action];
    case 'sound': return base(s.path) || '(sem arquivo)';
    case 'stopsounds': return 'Todos';
    case 'wait': return `${s.ms} ms`;
    case 'obs': {
      const op = (OBS_OPS.find(o => o[0] === s.op) || [0, s.op])[1];
      const m = { toggle: 'alternar', start: 'iniciar', stop: 'parar', save: 'salvar' }[s.mode] || '';
      const det = s.op === 'scene' ? s.scene : s.op === 'hotkey' ? s.hotkey : s.op === 'sceneitem' ? s.source : (s.op === 'mute' || s.op === 'volume') ? s.input : m;
      return `${op}${det ? ': ' + det : ''}`;
    }
    case 'profile': return s.profile === 'next' ? 'Próximo' : s.profile === 'prev' ? 'Anterior' : (profileById(s.profile)?.name || '?');
    case 'midiout': return `${s.kind} ${s.number} → ${s.device || '?'}`;
  }
  return '';
}
function macroTitle(m) {
  if (m.name) return m.name;
  const st = m.steps?.[0] || m.steps_down?.[0];
  if (!st) return '(vazia)';
  return stepSummary(st);
}

/* ------------------------------------------------------------------ keyboard recording */
const KEY_LABEL = { ctrl: 'Ctrl', rctrl: 'Ctrl Dir.', shift: 'Shift', rshift: 'Shift Dir.', alt: 'Alt', ralt: 'AltGr', win: 'Win', esc: 'Esc', enter: 'Enter', space: 'Espaço', backspace: 'Backspace', tab: 'Tab', delete: 'Delete', insert: 'Insert', home: 'Home', end: 'End', pageup: 'PgUp', pagedown: 'PgDn', up: '↑', down: '↓', left: '←', right: '→', printscreen: 'PrtSc', minus: '-', equals: '=', comma: ',', period: '.', slash: '/', backslash: '\\', semicolon: ';', quote: "'", backquote: '`', bracketleft: '[', bracketright: ']', intlbackslash: '\\ (ABNT)', intlro: '/ (ABNT)', playpause: 'Play/Pause', nexttrack: 'Próxima', prevtrack: 'Anterior', volumeup: 'Vol+', volumedown: 'Vol−', mute: 'Mudo', menu: 'Menu' };
function codeToName(code) {
  let m;
  if ((m = code.match(/^Key([A-Z])$/))) return m[1].toLowerCase();
  if ((m = code.match(/^Digit(\d)$/))) return m[1];
  if ((m = code.match(/^F(\d+)$/))) return 'f' + m[1];
  if ((m = code.match(/^Numpad(\d)$/))) return 'num' + m[1];
  const map = {
    ControlLeft: 'ctrl', ControlRight: 'ctrl', ShiftLeft: 'shift', ShiftRight: 'shift', AltLeft: 'alt', AltRight: 'ralt', MetaLeft: 'win', MetaRight: 'win', OSLeft: 'win', OSRight: 'win',
    NumpadMultiply: 'num*', NumpadAdd: 'num+', NumpadSubtract: 'num-', NumpadDecimal: 'num.', NumpadComma: 'num.', NumpadDivide: 'num/', NumpadEnter: 'numenter',
    Minus: 'minus', Equal: 'equals', BracketLeft: 'bracketleft', BracketRight: 'bracketright', Backslash: 'backslash', Semicolon: 'semicolon', Quote: 'quote', Backquote: 'backquote', Comma: 'comma', Period: 'period', Slash: 'slash', IntlBackslash: 'intlbackslash', IntlRo: 'intlro',
    Enter: 'enter', Escape: 'esc', Tab: 'tab', Space: 'space', Backspace: 'backspace', Delete: 'delete', Insert: 'insert', Home: 'home', End: 'end', PageUp: 'pageup', PageDown: 'pagedown',
    ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', CapsLock: 'capslock', PrintScreen: 'printscreen', ScrollLock: 'scrolllock', Pause: 'pause', NumLock: 'numlock', ContextMenu: 'menu',
    MediaPlayPause: 'playpause', MediaTrackNext: 'nexttrack', MediaTrackPrevious: 'prevtrack', MediaStop: 'stop', AudioVolumeMute: 'mute', AudioVolumeUp: 'volumeup', AudioVolumeDown: 'volumedown',
  };
  return map[code] || null;
}
const MOD_ORDER = ['ctrl', 'win', 'alt', 'ralt', 'shift'];
let recorder = null;
function startRecording(onDone, onUpdate) {
  stopRecording();
  const held = new Set();
  let combo = null;
  const finish = () => { const c = combo; stopRecording(); onDone(c); };
  const kd = e => {
    e.preventDefault(); e.stopPropagation();
    const n = codeToName(e.code);
    if (!n) return;
    held.add(n);
    // modifier flags are more reliable than tracking modifier keydowns
    const flags = { ctrl: e.ctrlKey && !held.has('ralt'), alt: e.altKey && !held.has('ralt'), shift: e.shiftKey, win: e.metaKey };
    const mods = MOD_ORDER.filter(m => held.has(m) || flags[m]);
    const others = [...held].filter(k => !MOD_ORDER.includes(k));
    combo = [...mods, ...others].join('+');
    onUpdate(combo);
  };
  const ku = e => {
    e.preventDefault(); e.stopPropagation();
    const n = codeToName(e.code);
    const nonMod = n && !MOD_ORDER.includes(n);
    held.delete(n);
    if (nonMod || held.size === 0) finish();
  };
  window.addEventListener('keydown', kd, true);
  window.addEventListener('keyup', ku, true);
  recorder = { stop: () => { window.removeEventListener('keydown', kd, true); window.removeEventListener('keyup', ku, true); } };
}
function stopRecording() { if (recorder) { recorder.stop(); recorder = null; } }

/* ------------------------------------------------------------------ helpers */
const activeProfile = () => S.config.profiles.find(p => p.id === S.config.active_profile);
const profileById = id => S.config.profiles.find(p => p.id === id);
const devInfo = d => S.config.devices[d] || { nickname: '', disabled: false };
const devName = d => devInfo(d).nickname || d;

function toast(text, type = 'info', ms = 3200) {
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = text;
  $('#toasts').appendChild(el);
  setTimeout(() => el.remove(), ms);
}

/* ------------------------------------------------------------------ modal system */
function openModal(html, cls = '') {
  const ov = document.createElement('div');
  ov.className = 'overlay';
  ov.innerHTML = `<div class="modal ${cls}">${html}</div>`;
  $('#modals').appendChild(ov);
  const m = ov.firstElementChild;
  m.close = () => { stopRecording(); ov.remove(); m.onclose && m.onclose(); };
  ov.addEventListener('mousedown', e => { if (e.target === ov) ov._down = true; });
  ov.addEventListener('mouseup', e => { if (e.target === ov && ov._down) m.close(); ov._down = false; });
  $$('[data-close]', m).forEach(b => b.onclick = () => m.close());
  return m;
}
function confirmBox(text, okLabel = 'Confirmar', danger = true) {
  return new Promise(res => {
    const m = openModal(`<div class="modal-head"><h3>Confirmar</h3></div><div class="modal-body">${esc(text)}</div>
      <div class="modal-foot"><div class="spacer"></div><button class="btn" data-close>Cancelar</button><button class="btn ${danger ? 'danger solid' : 'primary'}" id="ok">${esc(okLabel)}</button></div>`, 'small');
    m.onclose = () => res(false);
    $('#ok', m).onclick = () => { m.onclose = null; m.close(); res(true); };
  });
}
function promptBox(title, value = '', placeholder = '') {
  return new Promise(res => {
    const m = openModal(`<div class="modal-head"><h3>${esc(title)}</h3></div><div class="modal-body"><input type="text" id="v" value="${esc(value)}" placeholder="${esc(placeholder)}"></div>
      <div class="modal-foot"><div class="spacer"></div><button class="btn" data-close>Cancelar</button><button class="btn primary" id="ok">OK</button></div>`, 'small');
    const inp = $('#v', m); inp.focus(); inp.select();
    m.onclose = () => res(null);
    const ok = () => { m.onclose = null; m.close(); res(inp.value); };
    $('#ok', m).onclick = ok;
    inp.onkeydown = e => { if (e.key === 'Enter') ok(); };
  });
}

/* ------------------------------------------------------------------ rendering */
function render() {
  if (!S.config) return;
  renderHeader();
  renderBanner();
  renderLast();
  renderDevices();
}

function renderHeader() {
  const p = activeProfile();
  $('#profileName').textContent = p ? p.name : '—';
}

function usesObs() {
  return S.config.profiles.some(p => Object.values(p.macros).some(dm => Object.values(dm).some(m => [...(m.steps || []), ...(m.steps_down || [])].some(s => s.type === 'obs'))));
}
function renderBanner() {
  const o = S.runtime.obs || {};
  const b = $('#banner');
  if (S.runtime.config_error) {
    const ro = S.runtime.config_readonly;
    b.innerHTML = `<div class="banner" style="${ro ? 'background:rgba(255,84,112,.1);border-color:rgba(255,84,112,.5);color:#ff9aab' : ''}">${svg('save')}<span>${esc(S.runtime.config_error)}</span><div class="spacer"></div>
      ${ro ? '<button class="btn small" id="cfgRetry">Tentar novamente</button>' : '<button class="btn small" id="cfgOk">OK</button>'}
      <button class="btn small ghost" id="cfgFolder">Abrir pasta</button></div>`;
    const r = $('#cfgRetry'); if (r) r.onclick = async () => { const x = await api.reload_config(); toast(x.ok ? 'Macros carregadas.' : (x.error || 'Ainda não foi possível ler.'), x.ok ? 'ok' : 'error', 5000); };
    const k = $('#cfgOk'); if (k) k.onclick = () => api.dismiss_config_error();
    $('#cfgFolder').onclick = () => api.open_config_folder();
    return;
  }
  if (usesObs() && o.status !== 'connected') {
    const why = o.status === 'disabled' ? 'A integração com o OBS está desativada nas configurações.' : (o.error || 'Conectando…');
    b.innerHTML = `<div class="banner">${svg('obs')}<span><b>OBS não conectado.</b> Macros com ações do OBS não vão funcionar. ${esc(why)}</span><div class="spacer"></div><button class="btn small" id="bannerFix">Configurar</button></div>`;
    $('#bannerFix').onclick = openSettings;
  } else b.innerHTML = '';
}

function renderLast() {
  const list = S.runtime.last || [];
  const el = $('#lastList');
  if (!list.length) { el.innerHTML = '<span class="muted">Nada ainda — pressione um controle com macro.</span>'; return; }
  el.innerHTML = list.slice(0, 8).map(e => {
    const m = S.config && findMacroAny(e.device, e.key);
    const title = e.name || (m ? macroTitle(m) : e.steps.map(t => STEP_TYPES[t]?.name || t).join(' → '));
    return `<div class="last-chip"><span class="k">${esc(keyInfo(e.key).label)}${e.phase === 'down' ? ' ↓' : ''}</span><b>${esc(title)}</b>${e.steps.length > 1 ? `<span class="muted">+${e.steps.length - 1}</span>` : ''}</div>`;
  }).join('');
}
function findMacroAny(device, key) {
  const p = activeProfile();
  return p?.macros?.[device]?.[key];
}

function deviceList() {
  const p = activeProfile();
  const ids = new Set([...Object.keys(S.runtime.devices || {}), ...Object.keys(p.macros || {}), ...Object.keys(S.config.devices || {})]);
  const hide = S.config.settings.hide_disabled_devices;
  const arr = [...ids].filter(d => !(hide && devInfo(d).disabled));
  const rank = d => devInfo(d).disabled ? 2 : (S.runtime.devices[d]?.connected ? 0 : 1);
  const used = d => (Object.keys(p.macros[d] || {}).length ? 2 : 0) + (Object.keys(S.runtime.seen[d] || {}).length ? 1 : 0);
  const sub = d => /^MIDI(IN|OUT)\d/i.test(d) ? 1 : 0; // secondary ports of the same device
  return arr.sort((a, b) => rank(a) - rank(b) || used(b) - used(a) || sub(a) - sub(b) || a.localeCompare(b));
}

function renderDevices() {
  const main = $('#devices');
  const devs = deviceList();
  if (!devs.length) {
    main.innerHTML = `<div class="empty-state">${svg('pads', 'big')}<h2>Nenhum controlador MIDI encontrado</h2>
      <p>Conecte seu controlador USB. Ele aparece aqui automaticamente — não precisa de driver.</p>
      <p class="muted">Se ele já estiver conectado, feche outros programas de música que possam estar usando o dispositivo.</p>
      <button class="btn" id="rescan">Procurar novamente</button></div>`;
    $('#rescan').onclick = () => api.rescan();
    return;
  }
  const scroll = main.scrollTop;
  main.innerHTML = devs.map(renderDevice).join('');
  main.scrollTop = scroll;
  bindDevices();
}

function renderDevice(d) {
  const st = S.runtime.devices[d];
  const info = devInfo(d);
  const p = activeProfile();
  const macros = p.macros[d] || {};
  const seen = S.runtime.seen[d] || {};
  const keys = sortKeys([...new Set([...Object.keys(macros), ...Object.keys(seen)])]);
  const connected = st?.connected;
  let status = '<span class="pill">Desconectado</span>';
  if (info.disabled) status = '<span class="pill">Desativado</span>';
  else if (st?.error) status = `<span class="pill err" title="${esc(st.error)}">${esc(st.error)}</span>`;
  else if (connected) status = '<span class="pill" style="color:var(--ok)">Conectado</span>';
  const cls = info.disabled ? 'disabled' : connected ? '' : 'offline';
  // SMC-PAD: show the 16 pads of the active bank in the device's layout, lit with their real colours
  const pc = S.runtime.pad_colors?.[d];
  let padSection = '', restKeys = keys;
  if (pc && connected && !info.disabled && pc.pads?.length === 16) {
    const ORDER = [12, 13, 14, 15, 8, 9, 10, 11, 4, 5, 6, 7, 0, 1, 2, 3];
    const padKeys = new Set(pc.pads.map(p => 'note:' + p.note));
    restKeys = keys.filter(k => !padKeys.has(k));
    padSection = `<div class="pads-head">Pads · Pad Bank ${pc.bank + 1} <span class="muted">(Preset ${pc.preset + 1}) — cores reais do aparelho</span></div>
      <div class="grid pads">${ORDER.map(i => { const p = pc.pads[i]; const k = 'note:' + p.note; return renderTile(d, k, macros[k], seen[k], { rgb: p.rgb, num: i + 1 }); }).join('')}</div>
      ${restKeys.length ? '<div class="pads-head" style="margin-top:16px">Outros controles</div>' : ''}`;
  }
  const tiles = restKeys.map(k => renderTile(d, k, macros[k], seen[k])).join('');
  return `<section class="device ${cls}" data-device="${esc(d)}">
    <div class="device-head">
      <span class="status-dot ${connected && !info.disabled ? 'on' : st?.error ? 'err' : ''}"></span>
      <div><div class="title">${esc(devName(d))}</div>${info.nickname ? `<div class="sub">${esc(d)}</div>` : ''}</div>
      <button class="btn icon ghost small" data-act="rename" title="Renomear">${svg('edit')}</button>
      ${status}
      <div class="spacer"></div>
      ${isSmcPad(d) && connected && !info.disabled ? `<button class="btn small" data-act="colors" title="Mudar as cores dos pads no aparelho">${svg('palette')} Cores dos pads</button>` : ''}
      ${!connected && !Object.keys(macros).length ? `<button class="btn small ghost" data-act="forget" title="Remover da lista">${svg('x')} Esquecer</button>` : ''}
      <label class="inline" title="Ativar / desativar este dispositivo"><span class="muted" style="font-size:12px">${info.disabled ? 'Desativado' : 'Ativo'}</span>
        <span class="switch"><input type="checkbox" data-act="toggle" ${info.disabled ? '' : 'checked'}><span></span></span></label>
    </div>
    <div class="device-body">
      ${padSection}
      ${keys.length || padSection ? `<div class="grid">${tiles}<div class="tile add" data-act="add" title="Adicionar controle manualmente">${svg('plus')}</div></div>`
      : `<div class="device-hint inline">Pressione um pad, botão ou gire um knob deste dispositivo para criar um bloco aqui.<div class="spacer"></div><button class="btn small ghost" data-act="add">${svg('plus')} Adicionar manualmente</button></div>`}
    </div>
  </section>`;
}

function renderTile(d, k, macro, val, pad) {
  const ki = keyInfo(k);
  const bar = ki.cont && val != null ? `<div class="bar" style="width:${(val / 127) * 100}%"></div><div class="val">${val}</div>` : '';
  // pad = {rgb, num}: tile mirrors the LED colour of that physical pad
  const off = pad && pad.rgb.every(v => v < 20);
  const lit = pad ? ` lit${off ? ' off' : ''}" style="--pc:${rgbHex(pad.rgb)}` : '';
  const sub = pad ? `PAD ${pad.num} · ${ki.num}` : ki.sub;
  if (!macro) {
    return `<div class="tile unassigned${lit}" data-key="${k}"><div class="tile-top"><span class="tile-key">${esc(ki.label)}</span><span class="tile-type">${esc(sub)}</span></div>
      <div class="assign">${svg('plus')} Atribuir</div>${bar}</div>`;
  }
  const all = [...(macro.steps || []), ...(macro.steps_down || [])];
  const icons = [...new Set(all.map(s => STEP_TYPES[s.type]?.icon))].slice(0, 5).map(i => svg(i)).join('');
  const more = all.length > 1 ? `<div class="tile-more">+${all.length - 1} passo${all.length > 2 ? 's' : ''}</div>` : '';
  return `<div class="tile assigned ${macro.disabled ? 'disabled-macro' : ''}${lit}" data-key="${k}" title="${esc(macroTitle(macro))}">
    <div class="tile-top"><span class="tile-key">${esc(ki.label)}</span><span class="tile-type">${esc(sub)}</span></div>
    <div class="tile-name">${esc(macroTitle(macro))}</div>${more}
    <div class="tile-icons">${icons}</div>${bar}${macro.pad_color && !pad ? `<span class="pad-dot" style="--c:${esc(macro.pad_color)}" title="Cor do pad"></span>` : ''}
    <div class="actions"><button data-act="edit" title="Editar">${svg('edit')}</button><button data-act="dup" title="Duplicar">${svg('copy')}</button><button class="del" data-act="del" title="Excluir">${svg('trash')}</button></div>
  </div>`;
}

function bindDevices() {
  $$('.device').forEach(sec => {
    const d = sec.dataset.device;
    $('[data-act=rename]', sec).onclick = async () => {
      const v = await promptBox('Apelido do dispositivo', devInfo(d).nickname, d);
      if (v !== null) api.update_device(d, v, null);
    };
    $('[data-act=toggle]', sec).onchange = e => api.update_device(d, null, !e.target.checked);
    const f = $('[data-act=forget]', sec); if (f) f.onclick = () => api.forget_device(d);
    const c = $('[data-act=colors]', sec); if (c) c.onclick = () => openPadColors(d);
    $('[data-act=add]', sec).onclick = () => addManualTile(d);
    $$('.tile[data-key]', sec).forEach(t => {
      const k = t.dataset.key;
      t.onclick = e => {
        const act = e.target.closest('[data-act]')?.dataset.act;
        const macro = activeProfile().macros[d]?.[k];
        if (act === 'del') return deleteMacro(S.config.active_profile, d, k);
        if (act === 'dup') return duplicateMacro(S.config.active_profile, d, k);
        openEditor(d, k, macro);
      };
    });
  });
}

async function deleteMacro(pid, d, k) {
  if (await confirmBox(`Excluir a macro de ${keyInfo(k).label} (${devName(d)})?`, 'Excluir')) api.delete_macro(pid, d, k);
}

function addManualTile(d) {
  const m = openModal(`<div class="modal-head"><h3>Adicionar controle</h3><span class="badge">${esc(devName(d))}</span></div>
    <div class="modal-body">
      <p class="muted" style="margin-top:0">Dica: é mais fácil simplesmente pressionar o controle no aparelho. Use isto se o dispositivo estiver desconectado.</p>
      <div class="row2"><div class="field"><label>Tipo</label><select id="t"><option value="note">Nota (pad / tecla)</option><option value="cc">CC (knob / fader / botão)</option><option value="pc">Program Change</option><option value="pb">Pitch bend</option></select></div>
      <div class="field"><label>Número (0–127)</label><input type="number" id="n" min="0" max="127" value="36"></div></div>
    </div>
    <div class="modal-foot"><div class="spacer"></div><button class="btn" data-close>Cancelar</button><button class="btn primary" id="ok">Continuar</button></div>`, 'small');
  $('#ok', m).onclick = () => {
    const t = $('#t', m).value, n = Math.max(0, Math.min(127, parseInt($('#n', m).value) || 0));
    m.close();
    openEditor(d, t === 'pb' ? 'pb' : `${t}:${n}`, null);
  };
}

/* ------------------------------------------------------------------ macro editor */
function openEditor(device, key, existing, pid = S.config.active_profile) {
  const ki = keyInfo(key);
  const macro = existing ? clone(existing) : { name: '', trigger: 'press', threshold: 64, channel: 0, encoder: 'abs', steps: [], steps_down: [] };
  macro.steps ||= []; macro.steps_down ||= [];
  const isCont = ki.cont;
  const trigOpts = isCont
    ? [['press', 'Ao pressionar (valor sobe acima do limite)'], ['release', 'Ao soltar (valor desce abaixo do limite)'], ['hold', 'Segurar (mantém as teclas pressionadas)'], ['change', 'A cada mudança de valor (knob / fader)'], ['updown', 'Girar: uma ação para cada direção']]
    : [['press', 'Ao pressionar'], ['release', 'Ao soltar'], ['hold', 'Segurar (mantém teclas pressionadas enquanto segura o pad)']];
  if (!trigOpts.some(o => o[0] === macro.trigger)) macro.trigger = 'press';
  const prof = profileById(pid);
  const padColorOK = isSmcPad(device) && ki.type === 'note';
  const origPadColor = existing?.pad_color || null;

  const m = openModal(`
    <div class="modal-head"><h3>${existing ? 'Editar macro' : 'Atribuir macro'}</h3>
      <span class="badge">${esc(ki.label)} · ${esc(ki.sub)}</span><span class="badge">${esc(devName(device))}</span>${prof.id !== S.config.active_profile ? `<span class="badge">${esc(prof.name)}</span>` : ''}</div>
    <div class="modal-body">
      <div class="row2">
        <div class="field"><label>Nome (opcional)</label><input type="text" id="mName" placeholder="Ex.: Abrir Spotify" value="${esc(macro.name)}"></div>
        <div class="field"><label>Disparar</label><select id="mTrig">${trigOpts.map(o => `<option value="${o[0]}" ${o[0] === macro.trigger ? 'selected' : ''}>${o[1]}</option>`).join('')}</select></div>
      </div>
      <div class="row3" id="advRow">
        <div class="field" id="thField"><label>Limite (0–127)</label><input type="number" id="mTh" min="1" max="127" value="${macro.threshold ?? 64}"></div>
        <div class="field" id="encField"><label>Tipo de knob</label><select id="mEnc">
          <option value="abs">Absoluto (0–127)</option><option value="rel2c">Relativo (1 = direita, 127 = esquerda)</option><option value="relbin">Relativo (65 = direita, 63 = esquerda)</option></select></div>
        <div class="field"><label>Canal MIDI</label><select id="mCh"><option value="0">Qualquer</option>${Array.from({ length: 16 }, (_, i) => `<option value="${i + 1}" ${macro.channel == i + 1 ? 'selected' : ''}>${i + 1}</option>`).join('')}</select></div>
      </div>
      <div id="holdHelp" class="help">No modo “Segurar”, atalhos de teclado ficam pressionados enquanto o controle estiver pressionado (ótimo para push-to-talk).</div>
      ${padColorOK ? `<div class="pad-color-row">
        <label class="check" style="margin:0"><input type="checkbox" id="pcOn" ${macro.pad_color ? 'checked' : ''}> Cor do pad no SMC-PAD</label>
        <img id="pcIcon" class="app-icon hidden" alt="">
        <input type="color" id="pcVal" value="${macro.pad_color || '#ffffff'}" ${macro.pad_color ? '' : 'disabled'}>
        <button class="btn small" id="pcFromIcon" title="Usa a cor principal do ícone do programa deste macro">${svg('palette')} Puxar do ícone</button>
        <span class="muted" id="pcMsg" style="font-size:12px"></span>
      </div>` : ''}
      <div id="stepsUpWrap"><div class="section-title" id="upTitle">Passos</div><div class="steps" id="stepsUp"></div>${addStepButton('up')}</div>
      <div id="stepsDownWrap" style="margin-top:16px"><div class="section-title">Ao girar para baixo / esquerda</div><div class="steps" id="stepsDown"></div>${addStepButton('down')}</div>
    </div>
    <div class="modal-foot">
      ${existing ? `<button class="btn danger" id="mDel">${svg('trash')} Excluir</button>` : ''}
      <label class="check" style="margin:0 0 0 6px" title="Desativa temporariamente sem apagar"><input type="checkbox" id="mOff" ${macro.disabled ? 'checked' : ''}> Desativada</label>
      <div class="spacer"></div>
      <button class="btn" id="mTest" title="Executa em 1,5 s — troque para a janela de destino">${svg('play')} Testar</button>
      <button class="btn" data-close>Cancelar</button>
      <button class="btn primary" id="mSave">Salvar</button>
    </div>`, 'wide');

  $('#mEnc', m).value = macro.encoder || 'abs';
  const upList = $('#stepsUp', m), downList = $('#stepsDown', m);
  const refreshMode = () => {
    macro.trigger = $('#mTrig', m).value;
    const ud = macro.trigger === 'updown';
    $('#stepsDownWrap', m).classList.toggle('hidden', !ud);
    $('#upTitle', m).textContent = ud ? 'Ao girar para cima / direita' : 'Passos (executados em ordem)';
    $('#thField', m).classList.toggle('hidden', !isCont || ['change', 'updown'].includes(macro.trigger));
    $('#encField', m).classList.toggle('hidden', macro.trigger !== 'updown');
    $('#holdHelp', m).classList.toggle('hidden', macro.trigger !== 'hold');
  };
  $('#mTrig', m).onchange = refreshMode;
  refreshMode();

  // ---- pad colour (SMC-PAD): from the app icon or chosen by hand
  let padColorManual = !!origPadColor;
  const appTarget = () => {
    const st = [...macro.steps, ...macro.steps_down].find(s => (s.type === 'launch' && s.path) || (s.type === 'open' && s.target && !/^(https?:|www\.)/i.test(s.target)));
    return st ? (st.path || st.target) : null;
  };
  const setPadColor = hex => {
    macro.pad_color = hex;
    $('#pcOn', m).checked = true;
    $('#pcVal', m).disabled = false;
    $('#pcVal', m).value = hex;
  };
  const fromIcon = async (auto) => {
    const t = appTarget();
    if (!t) { if (!auto) $('#pcMsg', m).textContent = 'Adicione um passo “Abrir programa” primeiro.'; return; }
    $('#pcMsg', m).textContent = 'Lendo ícone…';
    const r = await api.app_icon_info(t);
    if (!r.ok) { $('#pcMsg', m).textContent = 'Ícone não encontrado.'; return; }
    $('#pcIcon', m).src = r.icon; $('#pcIcon', m).classList.remove('hidden');
    $('#pcMsg', m).textContent = '';
    if (!auto || !padColorManual) setPadColor(r.color);
    if (!auto) padColorManual = false;
  };
  if (padColorOK) {
    $('#pcOn', m).onchange = e => {
      $('#pcVal', m).disabled = !e.target.checked;
      macro.pad_color = e.target.checked ? $('#pcVal', m).value : null;
      if (e.target.checked && !origPadColor && !padColorManual) fromIcon(true);
    };
    $('#pcVal', m).oninput = e => { macro.pad_color = e.target.value; padColorManual = true; };
    $('#pcFromIcon', m).onclick = () => fromIcon(false);
    // a step picked a new app: pull its colour unless the user set one by hand
    m.addEventListener('apppicked', () => fromIcon(true));
    if (appTarget()) {
      api.app_icon_info(appTarget()).then(r => { if (r.ok) { $('#pcIcon', m).src = r.icon; $('#pcIcon', m).classList.remove('hidden'); } });
    }
  }

  const lists = { up: macro.steps, down: macro.steps_down };
  const containers = { up: upList, down: downList };
  const expanded = new WeakSet();
  const draw = which => renderSteps(containers[which], lists[which], expanded, () => draw(which));
  draw('up'); draw('down');

  $$('.add-step-btn', m).forEach(btn => {
    const which = btn.dataset.which;
    const menu = btn.nextElementSibling;
    btn.onclick = e => {
      e.stopPropagation();
      $$('.add-menu', m).forEach(x => x !== menu && x.classList.add('hidden'));
      menu.classList.toggle('hidden');
      if (menu.classList.contains('hidden')) return;
      const r = btn.getBoundingClientRect();
      Object.assign(menu.style, { position: 'fixed', left: r.left + 'px', top: 'auto', bottom: 'auto' });
      if (r.top > window.innerHeight - r.bottom) menu.style.bottom = (window.innerHeight - r.top + 6) + 'px';
      else menu.style.top = (r.bottom + 6) + 'px';
    };
    $$('button[data-type]', menu).forEach(b => b.onclick = () => {
      const t = b.dataset.type;
      const step = { type: t, ...clone(STEP_TYPES[t].def) };
      if (t === 'volume' && isCont && macro.trigger === 'change') step.mode = 'cc';
      lists[which].push(step);
      expanded.add(step);
      menu.classList.add('hidden');
      draw(which);
      const last = containers[which].lastElementChild; last && last.scrollIntoView({ block: 'nearest' });
    });
  });
  m.addEventListener('click', e => { if (!e.target.closest('.add-step-wrap')) $$('.add-menu', m).forEach(x => x.classList.add('hidden')); });

  const collect = () => {
    macro.name = $('#mName', m).value.trim();
    macro.trigger = $('#mTrig', m).value;
    macro.threshold = Math.max(1, Math.min(127, parseInt($('#mTh', m).value) || 64));
    macro.encoder = $('#mEnc', m).value;
    macro.channel = parseInt($('#mCh', m).value) || 0;
    macro.disabled = $('#mOff', m).checked;
    if (macro.trigger !== 'updown') macro.steps_down = [];
    return macro;
  };
  $('#mSave', m).onclick = async () => {
    const mc = collect();
    if (!mc.steps.length && !mc.steps_down.length) { toast('Adicione pelo menos um passo.', 'error'); return; }
    if (!padColorOK || !$('#pcOn', m).checked) mc.pad_color = null;
    const colorChanged = !!mc.pad_color && mc.pad_color !== origPadColor;
    await api.save_macro(pid, device, key, mc, colorChanged);
    m.close();
    toast(colorChanged ? 'Macro salva. Aplicando a cor no pad…' : 'Macro salva.', 'ok', 1800);
  };
  $('#mTest', m).onclick = () => { api.test_macro(collect(), 1.5); toast('Executando em 1,5 s… troque para a janela de destino.'); };
  if (existing) $('#mDel', m).onclick = async () => { if (await confirmBox('Excluir esta macro?', 'Excluir')) { api.delete_macro(pid, device, key); m.close(); } };
}

function addStepButton(which) {
  return `<div class="add-step-wrap"><button class="btn add-step-btn" data-which="${which}">${svg('plus')} Adicionar passo</button>
    <div class="dropdown add-menu hidden">${Object.entries(STEP_TYPES).map(([k, t]) =>
      `<button data-type="${k}"><span class="ico">${svg(t.icon)}</span><span><div>${t.name}</div><div class="d">${t.desc}</div></span></button>`).join('')}</div></div>`;
}

function renderSteps(container, list, expanded, redraw) {
  if (!list.length) { container.innerHTML = '<div class="steps-empty">Nenhum passo ainda. Clique em “Adicionar passo”.</div>'; return; }
  container.innerHTML = '';
  list.forEach((step, i) => {
    const t = STEP_TYPES[step.type] || { name: step.type, icon: 'app' };
    const el = document.createElement('div');
    el.className = 'step' + (step.disabled ? ' off' : '');
    el.draggable = false;
    el.innerHTML = `<div class="step-head">
        <span class="handle" title="Arraste para reordenar">${svg('grip')}</span>
        <span class="num">${i + 1}</span>
        <span class="ico">${svg(t.icon)}</span>
        <span class="t">${esc(t.name)}</span>
        <span class="s">${esc(stepSummary(step))}</span>
        <button data-a="off" title="${step.disabled ? 'Ativar' : 'Desativar'} passo">${svg('eye')}</button>
        <button data-a="dup" title="Duplicar passo">${svg('copy')}</button>
        <button data-a="del" class="del" title="Remover passo">${svg('trash')}</button>
        <button data-a="tog" title="Expandir">${svg('chevron')}</button>
      </div><div class="step-body ${expanded.has(step) ? '' : 'hidden'}"></div>`;
    const body = $('.step-body', el);
    const head = $('.step-head', el);
    const updSummary = () => { $('.s', el).textContent = stepSummary(step); };
    if (expanded.has(step)) buildStepForm(body, step, updSummary);
    head.onclick = e => {
      const a = e.target.closest('button')?.dataset.a;
      if (a === 'del') { list.splice(i, 1); redraw(); return; }
      if (a === 'dup') { const c = clone(step); list.splice(i + 1, 0, c); expanded.add(c); redraw(); return; }
      if (a === 'off') { step.disabled = !step.disabled; redraw(); return; }
      if (e.target.closest('.handle')) return;
      if (expanded.has(step)) { expanded.delete(step); body.classList.add('hidden'); stopRecording(); }
      else { expanded.add(step); body.classList.remove('hidden'); body.innerHTML = ''; buildStepForm(body, step, updSummary); }
    };
    // drag & drop via handle
    const handle = $('.handle', el);
    handle.onmousedown = () => { el.draggable = true; };
    el.ondragstart = e => { el.classList.add('dragging'); e.dataTransfer.setData('text/plain', String(i)); e.dataTransfer.effectAllowed = 'move'; };
    el.ondragend = () => { el.draggable = false; el.classList.remove('dragging'); };
    el.ondragover = e => { e.preventDefault(); $$('.drop-before', container).forEach(x => x.classList.remove('drop-before')); el.classList.add('drop-before'); };
    el.ondragleave = () => el.classList.remove('drop-before');
    el.ondrop = e => {
      e.preventDefault();
      const from = parseInt(e.dataTransfer.getData('text/plain'));
      if (isNaN(from) || from === i) { redraw(); return; }
      const [moved] = list.splice(from, 1);
      list.splice(from < i ? i - 1 : i, 0, moved);
      redraw();
    };
    container.appendChild(el);
  });
  // drop at the end
  container.ondragover = e => e.preventDefault();
  container.ondrop = e => {
    if (e.target !== container) return;
    const from = parseInt(e.dataTransfer.getData('text/plain'));
    if (isNaN(from)) return;
    const [moved] = list.splice(from, 1); list.push(moved); redraw();
  };
}

/* ---------- form builder for each step type ---------- */
function F(label, inner, help = '') { return `<div class="field"><label>${label}</label>${inner}${help ? `<div class="help" style="margin:2px 0 0">${help}</div>` : ''}</div>`; }
const opt = (v, l, cur) => `<option value="${esc(v)}" ${String(v) === String(cur) ? 'selected' : ''}>${esc(l)}</option>`;
const ck = (k, label, val) => `<label class="check"><input type="checkbox" data-k="${k}" ${val ? 'checked' : ''}> ${label}</label>`;
const browseRow = (k, val, kind, ph = '') => `<div class="inline"><input type="text" data-k="${k}" value="${esc(val)}" placeholder="${esc(ph)}"><button class="btn" data-browse="${kind}" data-target="${k}">Procurar…</button></div>`;

function buildStepForm(body, s, onChange) {
  let h = '';
  let drawKbd = () => { };
  switch (s.type) {
    case 'shortcut':
      h = F('Teclas', `<div class="keys-box"><input type="text" data-k="keys" value="${esc(s.keys)}" placeholder="ex.: ctrl+shift+s"><button class="btn rec" data-rec>● Gravar</button></div>
        <div class="inline" style="margin-top:8px;gap:6px"><span class="muted" style="font-size:12px">Adicionar:</span>
        ${['ctrl', 'shift', 'alt', 'win'].map(x => `<button class="chip" data-mod="${x}">${KEY_LABEL[x]}</button>`).join('')}
        <select data-special style="width:auto;flex:none;padding:4px 8px"><option value="">Tecla especial…</option>${['printscreen', 'playpause', 'nexttrack', 'prevtrack', 'volumeup', 'volumedown', 'mute', 'f13', 'f14', 'f15', 'f16', 'f17', 'f18', 'f19', 'f20', 'f21', 'f22', 'f23', 'f24', 'pause', 'menu'].map(x => `<option value="${x}">${KEY_LABEL[x] || cap(x)}</option>`).join('')}</select></div>
        <div class="kbd-preview" data-preview></div>`,
        'Clique em Gravar e pressione a combinação. Para sequências use vírgula: <code>ctrl+k, ctrl+c</code>. A tecla Win pode ser adicionada pelo botão.');
      break;
    case 'launch':
      h = F('Programa', `<div class="inline"><input type="text" data-k="path" value="${esc(s.path)}" placeholder="C:\\Program Files\\...\\programa.exe"><button class="btn primary" data-pickapp>Escolher app…</button><button class="btn" data-browse="exe" data-target="path">Procurar…</button></div>`,
        s.app_name ? `App: <b>${esc(s.app_name)}</b>` : '“Escolher app…” lista todos os programas do Menu Iniciar, inclusive os da Microsoft Store (WhatsApp, Calculadora…).') +
        F('Argumentos (opcional)', `<input type="text" data-k="args" value="${esc(s.args)}" placeholder="ex.: caminho de um projeto, URL…">`) +
        ck('focus_existing', 'Se já estiver aberto, trazer a janela para frente', s.focus_existing);
      break;
    case 'folder': h = F('Pasta', browseRow('path', s.path, 'folder', 'C:\\Users\\...')); break;
    case 'open': h = F('Endereço ou arquivo', browseRow('target', s.target, 'any', 'https://… ou C:\\arquivo.pdf')); break;
    case 'command':
      h = F('Comando', `<textarea data-k="command" placeholder="ex.: shutdown /s /t 60">${esc(s.command)}</textarea>`) +
        `<div class="row2">${F('Shell', `<select data-k="shell">${opt('cmd', 'Prompt de Comando (cmd)', s.shell)}${opt('powershell', 'PowerShell', s.shell)}</select>`)}<div>${ck('show_window', 'Mostrar janela', s.show_window)}${ck('wait', 'Aguardar terminar antes do próximo passo', s.wait)}</div></div>`;
      break;
    case 'text':
      h = F('Texto', `<textarea data-k="text" placeholder="Texto a ser digitado">${esc(s.text)}</textarea>`) + ck('enter', 'Pressionar Enter no final', s.enter);
      break;
    case 'media': h = F('Tecla de mídia', `<select data-k="key">${MEDIA_KEYS.map(m => opt(m[0], m[1], s.key)).join('')}</select>`); break;
    case 'volume':
      h = `<div class="row2">${F('Ação', `<select data-k="mode">${[['up', 'Aumentar'], ['down', 'Diminuir'], ['set', 'Definir em'], ['mute', 'Mudo'], ['unmute', 'Tirar mudo'], ['toggle', 'Alternar mudo'], ['cc', 'Seguir o knob / fader (valor MIDI)']].map(o => opt(o[0], o[1], s.mode)).join('')}</select>`)}
        ${['up', 'down', 'set'].includes(s.mode) ? F('Porcentagem', `<input type="number" data-k="value" min="0" max="100" value="${s.value}">`) : '<div></div>'}</div>` +
        (s.mode === 'cc' ? '<div class="help">Use com o disparo “A cada mudança de valor”: o volume do Windows acompanha o knob (0–127 → 0–100%).</div>' : '');
      break;
    case 'mouse':
      h = `<div class="row3">${F('Ação', `<select data-k="action">${[['left', 'Clique esquerdo'], ['right', 'Clique direito'], ['middle', 'Clique do meio'], ['double', 'Duplo clique'], ['scrollup', 'Rolar para cima'], ['scrolldown', 'Rolar para baixo'], ['scrollleft', 'Rolar para esquerda'], ['scrollright', 'Rolar para direita'], ['move', 'Mover cursor para']].map(o => opt(o[0], o[1], s.action)).join('')}</select>`)}
        ${s.action?.startsWith('scroll') ? F('Quantidade', `<input type="number" data-k="amount" min="1" max="50" value="${s.amount || 1}">`) : ''}
        ${s.action === 'move' ? F('X', `<input type="number" data-k="x" value="${s.x || 0}">`) + F('Y', `<input type="number" data-k="y" value="${s.y || 0}">`) : ''}</div>`;
      break;
    case 'sound':
      h = F('Arquivo de áudio', browseRow('path', s.path, 'sound', 'C:\\sons\\aplausos.mp3')) +
        `<div class="row2">${F('Modo', `<select data-k="mode">${opt('each', 'Tocar do início a cada toque', s.mode)}${opt('toggle', 'Iniciar / parar', s.mode)}</select>`)}${F(`Volume: <span data-vol>${s.volume}</span>%`, `<input type="range" data-k="volume" min="0" max="100" value="${s.volume}">`)}</div>`;
      break;
    case 'stopsounds': h = '<div class="help">Interrompe todos os sons tocados pelo MIDIMapper.</div>'; break;
    case 'wait': h = F('Duração (milissegundos)', `<input type="number" data-k="ms" min="0" step="50" value="${s.ms}">`); break;
    case 'profile':
      h = F('Perfil', `<select data-k="profile">${opt('next', 'Próximo perfil', s.profile)}${opt('prev', 'Perfil anterior', s.profile)}${S.config.profiles.map(p => opt(p.id, p.name, s.profile)).join('')}</select>`);
      break;
    case 'midiout':
      h = `<div class="row2">${F('Dispositivo de saída', `<input type="text" data-k="device" list="dl-outs" value="${esc(s.device)}" placeholder="ex.: SMC-PAD Pocket">`)}
        ${F('Mensagem', `<select data-k="kind">${opt('note_on', 'Nota ligada (LED aceso)', s.kind)}${opt('note_off', 'Nota desligada (LED apagado)', s.kind)}${opt('cc', 'Control Change', s.kind)}${opt('pc', 'Program Change', s.kind)}</select>`)}</div>
        <div class="row3">${F('Nota / CC / Programa', `<input type="number" data-k="number" min="0" max="127" value="${s.number}">`)}${F('Valor / velocity', `<input type="number" data-k="value" min="0" max="127" value="${s.value}">`)}${F('Canal', `<select data-k="channel">${Array.from({ length: 16 }, (_, i) => opt(i, i + 1, s.channel)).join('')}</select>`)}</div>
        <datalist id="dl-outs">${outputDevices.map(o => `<option value="${esc(o)}">`).join('')}</datalist>`;
      break;
    case 'obs': h = obsForm(s); break;
  }
  body.innerHTML = h;

  // generic binding
  $$('[data-k]', body).forEach(inp => {
    const k = inp.dataset.k;
    const ev = inp.tagName === 'SELECT' || inp.type === 'checkbox' ? 'change' : 'input';
    inp.addEventListener(ev, () => {
      let v = inp.type === 'checkbox' ? inp.checked : inp.value;
      if (inp.type === 'number' || inp.type === 'range' || ['channel'].includes(k)) v = v === '' ? 0 : Number(v);
      s[k] = v;
      if (k === 'volume' && s.type === 'sound') { const vl = $('[data-vol]', body); if (vl) vl.textContent = v; }
      onChange();
      if (k === 'keys') drawKbd();
      // structural fields → rebuild form
      if (['mode', 'action', 'op'].includes(k) || (s.type === 'obs' && k === 'scene')) {
        if (s.type === 'obs' && k === 'op') Object.assign(s, { mode: s.op === 'replay' ? 'save' : 'toggle' });
        buildStepForm(body, s, onChange);
      }
    });
  });
  $$('[data-browse]', body).forEach(b => b.onclick = async () => {
    const r = await api.browse(b.dataset.browse);
    if (r) { delete s.app_name; const t = $(`[data-k="${b.dataset.target}"]`, body); t.value = r; t.dispatchEvent(new Event('input')); }
  });
  const pick = $('[data-pickapp]', body);
  if (pick) pick.onclick = () => pickInstalledApp(app => {
    // desktop apps come with their .exe path; Store apps with an app ID
    const isExe = /^[a-z]:\\.*\.exe$/i.test(app.id);
    s.path = isExe ? app.id : 'shell:AppsFolder\\' + app.id;
    s.app_name = app.name;
    onChange();
    buildStepForm(body, s, onChange);
    body.dispatchEvent(new CustomEvent('apppicked', { bubbles: true }));
  });
  const pathInp = $('[data-k="path"]', body);
  if (pathInp && s.type === 'launch') pathInp.addEventListener('input', () => { delete s.app_name; });

  if (s.type === 'shortcut') {
    const inp = $('[data-k=keys]', body), rec = $('[data-rec]', body);
    const set = v => { inp.value = v; s.keys = v; drawKbd(); onChange(); };
    rec.onclick = () => {
      if (rec.classList.contains('recording')) { stopRecording(); rec.classList.remove('recording'); rec.textContent = '● Gravar'; return; }
      rec.classList.add('recording'); rec.textContent = 'Pressione as teclas…';
      startRecording(c => { rec.classList.remove('recording'); rec.textContent = '● Gravar'; if (c) set(c); }, c => { inp.value = c; drawKbd(c); });
    };
    $$('[data-mod]', body).forEach(b => b.onclick = () => {
      const parts = (s.keys || '').split('+').filter(Boolean);
      if (!parts.includes(b.dataset.mod)) parts.unshift(b.dataset.mod);
      set(parts.join('+'));
    });
    $('[data-special]', body).onchange = e => {
      if (!e.target.value) return;
      const parts = (s.keys || '').split('+').filter(Boolean).filter(p => MOD_ORDER.includes(p));
      parts.push(e.target.value); set(parts.join('+')); e.target.value = '';
    };
    drawKbd = v => {
      const keys = (v ?? s.keys ?? '').split(',').map(c => c.split('+').filter(Boolean));
      $('[data-preview]', body).innerHTML = keys.map(ch => ch.map(k => `<kbd>${esc(KEY_LABEL[k.trim()] || cap(k.trim()))}</kbd>`).join('<span class="muted">+</span>')).join('<span class="muted" style="margin:0 6px">depois</span>');
    };
    drawKbd();
  }
  if (s.type === 'obs') bindObsForm(body, s);
  if (s.type === 'midiout' && !outputDevices.length) api.output_devices().then(o => { outputDevices = o; const dl = $('#dl-outs', body); if (dl) dl.innerHTML = o.map(x => `<option value="${esc(x)}">`).join(''); });
}

/* ---------- installed app picker ---------- */
let installedApps = null;
function pickInstalledApp(onPick) {
  const m = openModal(`<div class="modal-head"><h3>Escolher app</h3></div>
    <div class="modal-body"><input type="text" id="apSearch" placeholder="Buscar… (ex.: WhatsApp)"><div id="apList" class="app-list"><div class="muted" style="padding:14px">Carregando apps instalados…</div></div></div>
    <div class="modal-foot"><span class="muted" id="apCount" style="font-size:12.5px"></span><div class="spacer"></div><button class="btn" data-close>Cancelar</button></div>`, 'small');
  const draw = () => {
    const q = $('#apSearch', m).value.trim().toLowerCase();
    const list = (installedApps || []).filter(a => !q || a.name.toLowerCase().includes(q));
    $('#apCount', m).textContent = `${list.length} apps`;
    $('#apList', m).innerHTML = list.length ? list.map((a, i) => `<button data-i="${installedApps.indexOf(a)}"><b>${esc(a.name)}</b><span>${/^[a-z]:\\/i.test(a.id) ? 'Programa' : (a.id.includes('!') ? 'Microsoft Store' : 'Atalho')}</span></button>`).join('')
      : '<div class="muted" style="padding:14px">Nenhum app encontrado.</div>';
    $$('#apList button', m).forEach(b => b.onclick = () => { m.close(); onPick(installedApps[+b.dataset.i]); });
  };
  $('#apSearch', m).oninput = draw;
  $('#apSearch', m).focus();
  const ready = installedApps ? Promise.resolve() : api.list_installed_apps().then(r => {
    if (!r.ok) throw new Error(r.error);
    installedApps = r.apps;
  });
  ready.then(draw).catch(e => { $('#apList', m).innerHTML = `<div class="muted" style="padding:14px">Erro: ${esc(e.message)}</div>`; });
}

/* ---------- OBS step form ---------- */
function obsForm(s) {
  const modes = {
    record: [['toggle', 'Alternar'], ['start', 'Iniciar'], ['stop', 'Parar']],
    stream: [['toggle', 'Alternar'], ['start', 'Iniciar'], ['stop', 'Parar']],
    pause: [['toggle', 'Alternar'], ['start', 'Pausar'], ['stop', 'Retomar']],
    virtualcam: [['toggle', 'Alternar'], ['start', 'Ligar'], ['stop', 'Desligar']],
    replay: [['save', 'Salvar replay'], ['toggle', 'Alternar buffer'], ['start', 'Iniciar buffer'], ['stop', 'Parar buffer']],
    sceneitem: [['toggle', 'Alternar'], ['start', 'Mostrar'], ['stop', 'Ocultar']],
    mute: [['toggle', 'Alternar'], ['start', 'Mutar'], ['stop', 'Desmutar']],
  }[s.op];
  const connected = S.runtime.obs?.status === 'connected';
  let h = `<div class="row2">${F('Ação do OBS', `<select data-k="op">${OBS_OPS.map(o => opt(o[0], o[1], s.op)).join('')}</select>`)}
    ${modes ? F('Modo', `<select data-k="mode">${modes.map(o => opt(o[0], o[1], s.mode)).join('')}</select>`) : '<div></div>'}</div>`;
  if (s.op === 'scene' || s.op === 'sceneitem') h += F('Cena', `<input type="text" data-k="scene" list="dl-scenes" value="${esc(s.scene || '')}" placeholder="Nome da cena">`);
  if (s.op === 'sceneitem') h += F('Fonte', `<input type="text" data-k="source" list="dl-sources" value="${esc(s.source || '')}" placeholder="Nome da fonte">`);
  if (s.op === 'mute' || s.op === 'volume') h += F('Fonte de áudio', `<input type="text" data-k="input" list="dl-inputs" value="${esc(s.input || '')}" placeholder="ex.: Mic/Aux">`);
  if (s.op === 'volume') h += ck('use_value', 'Usar o valor do knob/fader (0–127)', s.use_value) + (s.use_value ? '' : F('Volume (dB)', `<input type="number" data-k="db" min="-100" max="26" step="0.5" value="${s.db ?? 0}">`));
  if (s.op === 'hotkey') h += F('Atalho', `<input type="text" data-k="hotkey" list="dl-hotkeys" value="${esc(s.hotkey || '')}" placeholder="ex.: OBSBasic.Screenshot">`);
  h += `<datalist id="dl-scenes">${obsLists.scenes.map(x => `<option value="${esc(x)}">`).join('')}</datalist>
    <datalist id="dl-inputs">${obsLists.inputs.map(x => `<option value="${esc(x)}">`).join('')}</datalist>
    <datalist id="dl-hotkeys">${obsLists.hotkeys.map(x => `<option value="${esc(x)}">`).join('')}</datalist>
    <datalist id="dl-sources"></datalist>`;
  if (!connected) h += `<div class="help">OBS não conectado — as listas de cenas/fontes aparecem quando conectar (Configurações → OBS).</div>`;
  return h;
}
function bindObsForm(body, s) {
  if (S.runtime.obs?.status !== 'connected') return;
  const fill = () => {
    const set = (id, arr) => { const dl = $('#' + id, body); if (dl) dl.innerHTML = arr.map(x => `<option value="${esc(x)}">`).join(''); };
    set('dl-scenes', obsLists.scenes); set('dl-inputs', obsLists.inputs); set('dl-hotkeys', obsLists.hotkeys);
  };
  api.obs_lists().then(r => { if (r.ok) { obsLists = r; fill(); } });
  if (s.op === 'sceneitem' && s.scene) api.obs_scene_items(s.scene).then(items => { const dl = $('#dl-sources', body); if (dl) dl.innerHTML = items.map(x => `<option value="${esc(x)}">`).join(''); });
}

/* ------------------------------------------------------------------ duplicate */
function duplicateMacro(srcPid, srcDev, srcKey) {
  let target = null;
  const m = openModal(`<div class="modal-head"><h3>Duplicar macro</h3><span class="badge">${esc(keyInfo(srcKey).label)}</span></div>
    <div class="modal-body">
      <div class="field"><label>Perfil de destino</label><select id="dp">${S.config.profiles.map(p => opt(p.id, p.name, srcPid)).join('')}</select></div>
      <div class="capture-box" id="cap"><b>Pressione o controle de destino</b> no seu controlador MIDI…</div>
      <label class="check"><input type="checkbox" id="ow"> Sobrescrever macro existente</label>
    </div>
    <div class="modal-foot"><div class="spacer"></div><button class="btn" data-close>Cancelar</button><button class="btn primary" id="ok" disabled>Duplicar</button></div>`, 'small');
  api.set_capture(true);
  const listener = ev => {
    if (ev.event === 'release') return;
    target = { device: ev.device, key: ev.key };
    const cap = $('#cap', m);
    cap.classList.add('got');
    cap.innerHTML = `Destino: <b>${esc(keyInfo(ev.key).label)}</b> em ${esc(devName(ev.device))}<div class="muted" style="font-size:12px;margin-top:4px">Pressione outro controle para trocar</div>`;
    $('#ok', m).disabled = false;
  };
  midiListeners.add(listener);
  m.onclose = () => { midiListeners.delete(listener); api.set_capture(false); };
  $('#ok', m).onclick = async () => {
    const r = await api.duplicate_macro(srcPid, srcDev, srcKey, $('#dp', m).value, target.device, target.key, $('#ow', m).checked);
    if (!r.ok) { toast(r.error, 'error'); return; }
    toast('Macro duplicada.', 'ok'); m.close();
  };
}

/* ------------------------------------------------------------------ profiles */
function toggleProfileMenu(force) {
  const menu = $('#profileMenu');
  const show = force ?? menu.classList.contains('hidden');
  $('#fileMenu').classList.add('hidden');
  if (!show) { menu.classList.add('hidden'); return; }
  menu.innerHTML = S.config.profiles.map(p => `<div class="row ${p.id === S.config.active_profile ? 'active' : ''}" data-pid="${p.id}">
      <span class="name">${esc(p.name)}</span>${p.pad_bank ? `<span class="tag" title="Troca o SMC-PAD para o Pad Bank ${p.pad_bank.bank + 1}">bank ${p.pad_bank.bank + 1}</span>` : ''}${p.auto_apps.length ? `<span class="tag" title="${esc(p.auto_apps.join(', '))}">auto</span>` : ''}
      <button class="edit" data-edit="${p.id}" title="Editar perfil">${svg('edit')}</button></div>`).join('') +
    `<div class="sep"></div><button id="newProfile">${svg('plus')} Novo perfil…</button>`;
  menu.classList.remove('hidden');
  $$('.row', menu).forEach(r => r.onclick = e => {
    const ed = e.target.closest('[data-edit]');
    menu.classList.add('hidden');
    if (ed) openProfileEditor(ed.dataset.edit); else api.set_active_profile(r.dataset.pid);
  });
  $('#newProfile').onclick = async () => {
    menu.classList.add('hidden');
    const name = await promptBox('Novo perfil', '', 'ex.: Streaming, Edição, Música');
    if (name) { await api.create_profile(name); toast(`Perfil “${name}” criado e ativado.`, 'ok'); }
  };
}

function openProfileEditor(pid) {
  const p = clone(profileById(pid));
  const apps = new Set(p.auto_apps);
  let detected = [];
  const m = openModal(`<div class="modal-head"><h3>Editar perfil</h3></div>
    <div class="modal-body">
      <div class="field"><label>Nome</label><input type="text" id="pn" value="${esc(p.name)}"></div>
      <div class="section-title">Ativar automaticamente para aplicativos</div>
      <div class="help">Quando um destes programas estiver em foco, este perfil é ativado sozinho.</div>
      <div class="chips" id="sel" style="margin-bottom:10px"></div>
      <div class="inline" style="margin-bottom:10px"><input type="text" id="addApp" placeholder="ex.: obs64.exe"><button class="btn" id="addBtn">Adicionar</button><button class="btn" id="detect">${svg('eye')} Detectar apps abertos</button></div>
      <div class="chips" id="det"></div>
      <label class="check" style="margin-top:14px"><input type="checkbox" id="sb" ${p.switch_back ? 'checked' : ''}> Voltar ao perfil anterior quando o app perder o foco</label>
      ${padBankSection(p)}
    </div>
    <div class="modal-foot"><button class="btn danger" id="del">${svg('trash')} Excluir perfil</button><div class="spacer"></div>
      <button class="btn" data-close>Cancelar</button><button class="btn primary" id="ok">Salvar</button></div>`);
  const draw = () => {
    $('#sel', m).innerHTML = apps.size ? [...apps].map(a => `<span class="chip on" data-rm="${esc(a)}">${esc(a)} <span class="x">✕</span></span>`).join('') : '<span class="muted" style="font-size:12.5px">Nenhum aplicativo — perfil só muda manualmente.</span>';
    $('#det', m).innerHTML = detected.filter(a => !apps.has(a)).map(a => `<span class="chip" data-add="${esc(a)}">+ ${esc(a)}</span>`).join('');
    $$('[data-rm]', m).forEach(c => c.onclick = () => { apps.delete(c.dataset.rm); draw(); });
    $$('[data-add]', m).forEach(c => c.onclick = () => { apps.add(c.dataset.add); draw(); });
  };
  draw();
  const addTyped = () => { let v = $('#addApp', m).value.trim().toLowerCase(); if (!v) return; if (!v.endsWith('.exe')) v += '.exe'; apps.add(v); $('#addApp', m).value = ''; draw(); };
  $('#addBtn', m).onclick = addTyped;
  $('#addApp', m).onkeydown = e => { if (e.key === 'Enter') addTyped(); };
  $('#detect', m).onclick = async () => { detected = await api.detect_apps(); $('#detect', m).innerHTML = `${svg('eye')} Atualizar`; draw(); };
  $('#ok', m).onclick = async () => { await api.update_profile(pid, $('#pn', m).value, [...apps], $('#sb', m).checked, readPadBank(m)); m.close(); };
  $('#del', m).onclick = async () => {
    if (!await confirmBox(`Excluir o perfil “${p.name}” e todas as suas macros?`, 'Excluir')) return;
    const r = await api.delete_profile(pid);
    if (!r.ok) toast(r.error, 'error'); else m.close();
  };
}

/* SMC-PAD Pad Bank linked to a profile */
function padBankSection(p) {
  const pb = p.pad_bank || {};
  const devs = [...new Set([...Object.keys(S.runtime.devices || {}).filter(isSmcPad), ...(pb.device ? [pb.device] : [])])];
  if (!devs.length) return '';
  return `<div class="section-title" style="margin-top:18px">SMC-PAD: Pad Bank deste perfil</div>
    <div class="help">Ao ativar este perfil, o aparelho troca para este Pad Bank (com as cores dele). Os pads passam a enviar as notas desse banco, então atribua as macros deste perfil com ele ativo.</div>
    <div class="row3">
      <div class="field"><label>Pad Bank</label><select id="pbBank"><option value="">Não alterar</option>${Array.from({ length: 7 }, (_, i) => opt(i, `Pad Bank ${i + 1}`, pb.bank)).join('')}</select></div>
      <div class="field"><label>No preset</label><select id="pbPreset">${[0, 1, 2, 3].map(i => opt(i, `Preset ${i + 1}`, pb.preset ?? 0)).join('')}${opt('all', 'Todos os presets', pb.preset)}</select></div>
      <div class="field"><label>Dispositivo</label><select id="pbDev">${devs.map(d => opt(d, devName(d), pb.device || devs[0])).join('')}</select></div>
    </div>`;
}
function readPadBank(m) {
  const b = $('#pbBank', m);
  if (!b || b.value === '') return null;
  const pr = $('#pbPreset', m).value;
  return { device: $('#pbDev', m).value, preset: pr === 'all' ? 'all' : +pr, bank: +b.value };
}

/* ------------------------------------------------------------------ settings */
function openSettings() {
  const st = clone(S.config.settings);
  const m = openModal(`<div class="modal-head"><h3>Configurações</h3><span class="badge">v${esc(S.version || '')}</span></div>
    <div class="modal-body">
      <div class="section-title">Geral</div>
      ${settingRow('launch_at_login', 'Iniciar com o Windows', 'Abre minimizado na bandeja ao fazer login.', st.launch_at_login)}
      ${settingRow('minimize_to_tray', 'Minimizar para a bandeja', 'Fechar a janela mantém o MIDIMapper rodando ao lado do relógio.', st.minimize_to_tray)}
      ${settingRow('start_minimized', 'Iniciar minimizado', 'Abre direto na bandeja.', st.start_minimized)}
      ${settingRow('hide_disabled_devices', 'Ocultar dispositivos desativados', '', st.hide_disabled_devices)}
      <div class="section-title" style="margin-top:20px">OBS Studio (WebSocket)</div>
      <div class="help">No OBS: Ferramentas → Configurações do servidor WebSocket → Ativar. Use a porta e senha mostradas lá.</div>
      ${settingRow('obs.enabled', 'Conectar ao OBS', '', st.obs.enabled)}
      <div class="row3">
        ${F('Host', `<input type="text" id="oh" value="${esc(st.obs.host)}">`)}
        ${F('Porta', `<input type="number" id="op" value="${esc(st.obs.port)}">`)}
        ${F('Senha', `<input type="password" id="ow" value="${esc(st.obs.password)}">`)}
      </div>
      <div class="inline"><span class="status-dot ${S.runtime.obs?.status === 'connected' ? 'on' : S.runtime.obs?.status === 'error' ? 'err' : ''}" id="obsDot"></span><span id="obsStat" class="muted">${obsStatusText()}</span></div>
      <div class="section-title" style="margin-top:20px">Dados</div>
      <div class="inline"><button class="btn" id="folderBtn">Abrir pasta de dados</button><span class="muted" style="font-size:12px">macros.json fica em %APPDATA%\\MIDIMapper</span></div>
    </div>
    <div class="modal-foot"><div class="spacer"></div><button class="btn" data-close>Cancelar</button><button class="btn primary" id="ok">Salvar</button></div>`);
  $('#folderBtn', m).onclick = () => api.open_config_folder();
  $('#ok', m).onclick = async () => {
    $$('[data-set]', m).forEach(c => {
      const path = c.dataset.set.split('.');
      if (path.length === 2) st[path[0]][path[1]] = c.checked; else st[path[0]] = c.checked;
    });
    st.obs.host = $('#oh', m).value.trim() || 'localhost';
    st.obs.port = parseInt($('#op', m).value) || 4455;
    st.obs.password = $('#ow', m).value;
    await api.save_settings(st);
    m.close();
    toast('Configurações salvas.', 'ok', 1800);
  };
}
function obsStatusText() {
  const o = S.runtime.obs || {};
  return { connected: 'Conectado ao OBS', connecting: 'Conectando…', disabled: 'Desativado', error: 'Erro: ' + (o.error || '') }[o.status] || '';
}
function settingRow(k, title, d, val) {
  // the whole row is a <label>, so clicking the text or the switch toggles the hidden checkbox
  return `<label class="setting-row"><div><div>${title}</div>${d ? `<div class="d">${d}</div>` : ''}</div><span class="switch"><input type="checkbox" data-set="${k}" ${val ? 'checked' : ''}><span></span></span></label>`;
}

/* ------------------------------------------------------------------ manage macros */
function openManage() {
  let pid = S.config.active_profile;
  const m = openModal(`<div class="modal-head"><h3>Gerenciar macros</h3></div>
    <div class="modal-body">
      <div class="inline" style="margin-bottom:12px"><span class="lbl">Perfil</span><select id="mp" style="max-width:260px"></select><div class="spacer"></div>
        <button class="btn" id="imp">Importar…</button><button class="btn" id="exp">Exportar…</button></div>
      <div id="tbl"></div>
    </div>
    <div class="modal-foot"><span class="muted" id="cnt"></span><div class="spacer"></div><button class="btn" data-close>Fechar</button></div>`, 'wide');
  const draw = () => {
    const sel = $('#mp', m);
    sel.innerHTML = S.config.profiles.map(p => opt(p.id, p.name, pid)).join('');
    const p = profileById(pid) || activeProfile(); pid = p.id;
    const rows = [];
    Object.entries(p.macros).forEach(([d, ms]) => sortKeys(Object.keys(ms)).forEach(k => rows.push([d, k, ms[k]])));
    $('#tbl', m).innerHTML = rows.length ? `<table class="list"><tr><th>Dispositivo</th><th>Controle</th><th>Macro</th><th>Passos</th><th></th></tr>
      ${rows.map(([d, k, mc]) => `<tr data-d="${esc(d)}" data-k="${k}"><td>${esc(devName(d))}</td><td class="k">${esc(keyInfo(k).label)}</td><td>${esc(macroTitle(mc))}${mc.disabled ? ' <span class="pill">off</span>' : ''}</td><td>${(mc.steps?.length || 0) + (mc.steps_down?.length || 0)}</td>
        <td class="acts"><button class="btn small" data-a="edit">Editar</button> <button class="btn small" data-a="dup">Duplicar</button> <button class="btn small danger" data-a="del">Excluir</button></td></tr>`).join('')}</table>`
      : '<div class="steps-empty">Nenhuma macro neste perfil.</div>';
    $('#cnt', m).textContent = `${rows.length} macro(s) neste perfil · ${S.config.profiles.reduce((a, p) => a + Object.values(p.macros).reduce((b, x) => b + Object.keys(x).length, 0), 0)} no total`;
    $$('tr[data-k]', m).forEach(tr => tr.onclick = e => {
      const a = e.target.closest('[data-a]')?.dataset.a; if (!a) return;
      const d = tr.dataset.d, k = tr.dataset.k;
      if (a === 'edit') openEditor(d, k, profileById(pid).macros[d][k], pid);
      if (a === 'dup') duplicateMacro(pid, d, k);
      if (a === 'del') deleteMacro(pid, d, k);
    });
  };
  $('#mp', m).onchange = e => { pid = e.target.value; draw(); };
  $('#exp', m).onclick = doExport;
  $('#imp', m).onclick = doImport;
  m.redraw = draw;
  manageModal = m;
  m.onclose = () => { manageModal = null; };
  draw();
}
let manageModal = null;

async function doExport() {
  const r = await api.export_macros();
  if (r) toast('Macros exportadas para ' + r, 'ok', 4000);
}
function doImport() {
  const m = openModal(`<div class="modal-head"><h3>Importar macros</h3></div>
    <div class="modal-body">
      <label class="check"><input type="radio" name="mode" value="merge" checked> <span><b>Mesclar</b> — adiciona perfis novos; em perfis com o mesmo nome, substitui só as macros dos mesmos controles.</span></label>
      <label class="check"><input type="radio" name="mode" value="replace"> <span><b>Substituir tudo</b> — apaga todos os perfis e macros atuais.</span></label>
    </div>
    <div class="modal-foot"><div class="spacer"></div><button class="btn" data-close>Cancelar</button><button class="btn primary" id="ok">Escolher arquivo…</button></div>`, 'small');
  $('#ok', m).onclick = async () => {
    const mode = $('input[name=mode]:checked', m).value;
    const r = await api.import_macros(mode);
    if (r.cancel) return;
    if (!r.ok) { toast(r.error, 'error', 5000); return; }
    toast('Macros importadas.', 'ok'); m.close();
  };
}

/* ------------------------------------------------------------------ SMC-PAD pad colours */
const PAD_PALETTE = ['#ff0000', '#ff5000', '#ffaa00', '#ffff00', '#80ff00', '#00ff00', '#00ff80', '#00ffff', '#0080ff', '#0000ff', '#8000ff', '#ff00ff', '#ff0080', '#ffffff', '#ff8080', '#000000'];
const hex2 = v => v.toString(16).padStart(2, '0');
const rgbHex = c => '#' + c.map(hex2).join('');
const hexRgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));

function openPadColors(device) {
  let data = null, preset = 0, bank = 2, sel = 0, dirty = false, allPresets = false;
  // the device's PAD 1 is bottom-left and PAD 13 top-left
  const ORDER = [12, 13, 14, 15, 8, 9, 10, 11, 4, 5, 6, 7, 0, 1, 2, 3];
  const m = openModal(`<div class="modal-head"><h3>Cores dos pads</h3><span class="badge" id="pcName">${esc(devName(device))}</span></div>
    <div class="modal-body" id="pcBody"><div class="capture-box">Lendo as cores do aparelho…</div></div>
    <div class="modal-foot"><span class="muted" id="pcState" style="font-size:12.5px"></span><div class="spacer"></div>
      <button class="btn" id="pcReload">Recarregar</button>
      <button class="btn primary" id="pcSave" disabled>${svg('save')} Salvar no aparelho</button></div>`, 'wide');
  const state = t => { $('#pcState', m).textContent = t; };

  const load = async () => {
    $('#pcBody', m).innerHTML = '<div class="capture-box">Lendo as cores do aparelho…</div>';
    const r = await api.pads_load(device);
    if (!r.ok) {
      $('#pcBody', m).innerHTML = `<div class="capture-box" style="border-color:var(--err)"><b>Não foi possível ler o SMC-PAD.</b><div class="muted" style="margin-top:6px">${esc(r.error)}</div>
        <div class="muted" style="margin-top:6px;font-size:12.5px">Feche o MidiSuite (ele usa a mesma porta USB) e verifique se o dispositivo está ativo aqui no MIDIMapper.</div></div>`;
      return;
    }
    data = r;
    preset = Math.min(r.active_guess || 0, r.presets.length - 1);
    // open on the bank the device is actually using in this preset
    const act = r.meta?.[preset]?.bank;
    bank = act != null ? act : Math.min(2, r.presets[preset].length - 1);
    $('#pcName', m).textContent = r.name;
    draw();
  };

  // every pad at the same position in the chosen scope (this preset, or all presets)
  const targets = (bankIdx, padIdx) => (allPresets ? data.presets : [data.presets[preset]])
    .map(pr => pr[bankIdx] && pr[bankIdx][padIdx]).filter(Boolean);

  const draw = () => {
    const banks = data.presets[preset] || [];
    const pads = banks[bank] || [];
    const cur = pads[sel];
    const activeBank = data.meta?.[preset]?.bank;
    $('#pcBody', m).innerHTML = `
      <div class="row2" style="margin-bottom:4px">
        <div class="field"><label>Preset</label><div class="tabs">${data.presets.map((_, i) => `<button data-p="${i}" class="${i === preset ? 'on' : ''}">${i + 1}</button>`).join('')}</div></div>
        <div class="field"><label>Pad Bank <span class="muted" style="font-weight:400">(● = ativo no aparelho)</span></label><div class="tabs">${banks.map((_, i) => `<button data-b="${i}" class="${i === bank ? 'on' : ''}" title="${i === activeBank ? 'Banco ativo no aparelho' : ''}">${i + 1}${i === activeBank ? ' ●' : ''}</button>`).join('')}</div></div>
      </div>
      ${activeBank != null && activeBank !== bank ? `<div class="banner" style="margin:0 0 12px">${svg('pads')}<span>O aparelho está usando o <b>Pad Bank ${activeBank + 1}</b> no Preset ${preset + 1}. As cores deste banco só aparecem quando ele estiver ativo.</span><div class="spacer"></div><button class="btn small" id="pcUseBank">Ativar Pad Bank ${bank + 1} no aparelho</button></div>` : ''}
      <div class="help">Mesma numeração do MidiSuite. Pressione um pad no controlador para selecioná-lo. A cor muda na hora no aparelho; clique em <b>Salvar no aparelho</b> para manter depois de desligar.</div>
      <div class="pc-wrap">
        <div class="pc-grid">${ORDER.map(i => { const p = pads[i]; return p ? `<button class="pc-pad ${i === sel ? 'sel' : ''}" data-i="${i}" style="--c:${rgbHex(p.rgb)}"><span class="n">PAD ${i + 1}</span><span class="nn">${p.note} · ${esc(keyInfo('note:' + p.note).label)}</span></button>` : ''; }).join('')}</div>
        <div class="pc-side">
          ${cur ? `<div class="section-title">PAD ${sel + 1} · nota ${cur.note} (${esc(keyInfo('note:' + cur.note).label)})</div>
          <div class="inline"><input type="color" id="pcColor" value="${rgbHex(cur.rgb)}"><input type="text" id="pcHex" value="${rgbHex(cur.rgb)}" style="font-family:Consolas,monospace"></div>
          <div class="pc-palette">${PAD_PALETTE.map(c => `<button data-c="${c}" style="background:${c}" title="${c}"></button>`).join('')}</div>
          <div class="field" style="margin-top:14px"><label>Brilho (Led): <span id="pcLedV">${cur.led ?? 255}</span></label><input type="range" id="pcLed" min="0" max="255" value="${cur.led ?? 255}"></div>
          <label class="check"><input type="checkbox" id="pcAllP" ${allPresets ? 'checked' : ''}> Aplicar também nos outros presets (mesmo pad)</label>
          <div class="inline"><button class="btn" id="pcAll">Pintar o Pad Bank ${bank + 1} inteiro com esta cor</button></div>` : ''}
        </div>
      </div>`;
    $$('[data-p]', m).forEach(b => b.onclick = () => { preset = +b.dataset.p; bank = Math.min(bank, data.presets[preset].length - 1); draw(); });
    $$('[data-b]', m).forEach(b => b.onclick = () => { bank = +b.dataset.b; draw(); });
    $$('.pc-pad', m).forEach(b => b.onclick = () => { sel = +b.dataset.i; draw(); });
    const ub = $('#pcUseBank', m);
    if (ub) ub.onclick = async () => {
      ub.disabled = true;
      const r = await api.pads_set_bank(device, preset, bank);
      if (!r.ok) { toast(r.error, 'error', 5000); ub.disabled = false; return; }
      data.meta[preset].bank = bank;
      dirty = true; $('#pcSave', m).disabled = false; state('Alterações não salvas no aparelho');
      toast(`Pad Bank ${bank + 1} ativado no Preset ${preset + 1}.`, 'ok');
      draw();
    };
    if (!cur) return;
    const apply = (hex, fromText) => {
      const rgb = hexRgb(hex);
      const ts = targets(bank, sel);
      ts.forEach(p => p.rgb = [...rgb]);
      $(`.pc-pad[data-i="${sel}"]`, m).style.setProperty('--c', hex);
      $('#pcColor', m).value = hex; if (!fromText) $('#pcHex', m).value = hex;
      queue('color', ts.map(p => p.addr), rgb);
    };
    $('#pcColor', m).oninput = e => apply(e.target.value);
    $('#pcHex', m).onchange = e => { const v = e.target.value.trim(); if (/^#?[0-9a-f]{6}$/i.test(v)) apply(v.startsWith('#') ? v : '#' + v, true); };
    $$('[data-c]', m).forEach(b => b.onclick = () => apply(b.dataset.c));
    $('#pcLed', m).oninput = e => {
      const v = +e.target.value; $('#pcLedV', m).textContent = v;
      const ts = targets(bank, sel); ts.forEach(p => p.led = v);
      queue('led', ts.map(p => p.addr), v);
    };
    $('#pcAllP', m).onchange = e => { allPresets = e.target.checked; };
    $('#pcAll', m).onclick = () => {
      const ts = pads.flatMap((_, i) => targets(bank, i));
      ts.forEach(p => p.rgb = [...cur.rgb]);
      queue('color', ts.map(p => p.addr), cur.rgb);
      draw();
    };
  };

  // writes: coalesce while a slider/picker is dragged, one request in flight
  const pending = new Map();
  let busy = false;
  const queue = (kind, addrs, value) => {
    pending.set(kind + ':' + addrs.join(','), { kind, addrs, value: Array.isArray(value) ? [...value] : value });
    dirty = true; $('#pcSave', m).disabled = false; state('Alterações não salvas no aparelho');
    if (!busy) flush();
  };
  const flush = async () => {
    const next = pending.entries().next();
    if (next.done) { busy = false; return; }
    busy = true;
    const [key, job] = next.value; pending.delete(key);
    const r = job.kind === 'led' ? await api.pads_set_led(device, job.addrs, job.value) : await api.pads_set(device, job.addrs, job.value);
    if (!r.ok) toast(r.error, 'error', 5000);
    setTimeout(flush, 30);
  };

  $('#pcSave', m).onclick = async () => {
    $('#pcSave', m).disabled = true; state('Salvando…');
    const r = await api.pads_save(device);
    if (!r.ok) { toast(r.error, 'error', 5000); $('#pcSave', m).disabled = false; state('Falha ao salvar'); return; }
    dirty = false; state('Salvo no aparelho ✓'); toast('Cores salvas no SMC-PAD.', 'ok');
  };
  $('#pcReload', m).onclick = load;

  // press a pad on the controller to select it (current preset first)
  const listener = ev => {
    if (!data || ev.device !== device || ev.event !== 'press' || !ev.key.startsWith('note:')) return;
    const note = +ev.key.split(':')[1];
    const order = [preset, ...data.presets.map((_, i) => i).filter(i => i !== preset)];
    for (const pi of order) {
      const banks = data.presets[pi];
      const bOrder = [bank, ...banks.map((_, i) => i).filter(i => i !== bank)];
      for (const bi of bOrder) {
        const idx = banks[bi].findIndex(p => p.note === note);
        if (idx >= 0) { preset = pi; bank = bi; sel = idx; draw(); return; }
      }
    }
  };
  midiListeners.add(listener);
  m.onclose = async () => {
    midiListeners.delete(listener);
    if (dirty && await confirmBox('As cores foram alteradas mas não foram salvas no aparelho. Elas podem se perder ao desligar o SMC-PAD. Salvar agora?', 'Salvar no aparelho', false)) {
      const r = await api.pads_save(device);
      toast(r.ok ? 'Cores salvas no SMC-PAD.' : r.error, r.ok ? 'ok' : 'error');
    }
  };
  load();
}

/* ------------------------------------------------------------------ backend events */
window.onBackend = batch => {
  let needRender = false, devRender = false;
  for (const { kind, data } of batch) {
    if (kind === 'config') { S.config = data; needRender = true; }
    else if (kind === 'status') { const seenBefore = S.runtime.seen; S.runtime = { ...data }; if (JSON.stringify(Object.keys(seenBefore || {})) !== JSON.stringify(Object.keys(data.seen || {}))) devRender = true; needRender = true; }
    else if (kind === 'midi') onMidi(data) && (devRender = true);
    else if (kind === 'triggered') { S.runtime.last = [data, ...(S.runtime.last || [])].slice(0, 12); renderLast(); flash(data.device, data.key, 'hit'); }
    else if (kind === 'toast') toast(data.text, data.type === 'error' ? 'error' : 'info', data.type === 'error' ? 5000 : 2500);
  }
  if (needRender) { render(); if (manageModal) manageModal.redraw(); }
  else if (devRender) renderDevices();
};

function onMidi(ev) {
  const seen = (S.runtime.seen[ev.device] ||= {});
  const isNew = !(ev.key in seen);
  seen[ev.key] = ev.value;
  const ki = keyInfo(ev.key);
  const mon = $('#monitor');
  mon.textContent = `${devName(ev.device)} · ${ki.label}${ki.type === 'note' ? ` (${ki.num})` : ''} = ${ev.value} · canal ${ev.channel}`;
  mon.classList.add('live'); clearTimeout(mon._t); mon._t = setTimeout(() => mon.classList.remove('live'), 600);
  midiListeners.forEach(fn => fn(ev));
  if (isNew) return true;
  const tile = tileEl(ev.device, ev.key);
  if (tile) {
    if (ki.cont) {
      const bar = $('.bar', tile), val = $('.val', tile);
      if (bar) bar.style.width = (ev.value / 127 * 100) + '%'; else return true;
      if (val) val.textContent = ev.value;
    }
    if (ev.event === 'press') flash(ev.device, ev.key, 'touch');
  }
  return false;
}
function tileEl(device, key) {
  const sec = $$('.device').find(s => s.dataset.device === device);
  return sec && $(`.tile[data-key="${key}"]`, sec);
}
function flash(device, key, cls) {
  const t = tileEl(device, key);
  if (!t) return;
  t.classList.remove('hit', 'touch'); void t.offsetWidth; t.classList.add(cls);
}

/* ------------------------------------------------------------------ boot */
function bindTopbar() {
  $('#profileBtn').onclick = e => { e.stopPropagation(); toggleProfileMenu(); };
  $('#fileBtn').onclick = e => { e.stopPropagation(); $('#profileMenu').classList.add('hidden'); $('#fileMenu').classList.toggle('hidden'); };
  $('#settingsBtn').onclick = openSettings;
  $$('#fileMenu button').forEach(b => b.onclick = () => {
    $('#fileMenu').classList.add('hidden');
    ({ settings: openSettings, manage: openManage, padcolors: () => {
      const d = Object.keys(S.runtime.devices || {}).find(x => isSmcPad(x) && S.runtime.devices[x].connected && !devInfo(x).disabled);
      if (d) openPadColors(d); else toast('Nenhum SMC-PAD conectado e ativo.', 'error');
    }, import: doImport, export: doExport, folder: () => api.open_config_folder(), quit: () => api.quit_app() })[b.dataset.act]();
  });
  document.addEventListener('click', e => {
    if (!e.target.closest('.profile-wrap')) $('#profileMenu').classList.add('hidden');
    if (!e.target.closest('.menu-wrap')) $('#fileMenu').classList.add('hidden');
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'F5' || (e.ctrlKey && e.key.toLowerCase() === 'r')) e.preventDefault();
    if (e.key === 'Escape' && !recorder) { const ov = $$('#modals .overlay').pop(); if (ov) ov.firstElementChild.close(); }
  });
  document.addEventListener('contextmenu', e => { if (!e.target.closest('input,textarea')) e.preventDefault(); });
}

async function boot() {
  api = window.pywebview.api;
  bindTopbar();
  const st = await api.get_state();
  S = { config: st.config, runtime: st.runtime, version: st.version };
  render();
  api.output_devices().then(o => outputDevices = o);
}
if (window.pywebview && window.pywebview.api) boot();
else window.addEventListener('pywebviewready', boot);
