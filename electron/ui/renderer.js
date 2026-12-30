const views = {
  home: document.getElementById('view-home'),
  'auto-clicker': document.getElementById('view-auto-clicker'),
  'anti-afk': document.getElementById('view-anti-afk'),
  path: document.getElementById('view-path')
};

// Fonctions à lancer quand on ouvre une page (ex. rafraîchir la liste des fenêtres).
const onShow = {};

function show(name) {
  Object.entries(views).forEach(([key, el]) => { el.hidden = key !== name; });
  document.querySelectorAll('[data-nav]').forEach((item) => {
    const current = item.dataset.nav === name;
    item.classList.toggle('current', current);
    if (current) item.setAttribute('aria-current', 'page'); else item.removeAttribute('aria-current');
  });
  const heading = views[name].querySelector('h1');
  heading.setAttribute('tabindex', '-1');
  heading.focus({ preventScroll: true });
  if (onShow[name]) onShow[name]();
}

document.querySelectorAll('[data-module]').forEach((card) => {
  card.addEventListener('click', () => show(card.dataset.module));
});
document.querySelectorAll('[data-back]').forEach((btn) => {
  btn.addEventListener('click', () => show('home'));
});

const api = window.loopix.api;
document.getElementById('version').textContent = window.loopix.version;

/* ---------- Utilitaires ---------- */
function setStatus(el, active, waiting = false, waitingText = 'En attente') {
  el.classList.toggle('active', active && !waiting);
  el.classList.toggle('waiting', active && waiting);
  el.lastChild.textContent = active ? (waiting ? waitingText : 'Actif') : 'Inactif';
  document.querySelectorAll(`[data-nav-status="${el.dataset.status}"]`).forEach((dot) => {
    dot.classList.toggle('active', active && !waiting);
    dot.classList.toggle('waiting', active && waiting);
  });
}

// Affiche la touche réellement choisie sur la carte d'accueil et dans la barre de session.
function showHotkey(card, combo) {
  document.querySelectorAll(`[data-hotkey="${card}"]`).forEach((k) => { k.textContent = pretty(combo); });
}

function hms(seconds) {
  const s = Math.floor(seconds);
  return [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60]
    .map((n) => String(n).padStart(2, '0')).join(':');
}

/* ---------- Capture d'une touche / combinaison ---------- */
const KEY_NAMES = {
  ' ': 'space', Escape: 'esc', Enter: 'enter', Tab: 'tab', Backspace: 'backspace',
  Delete: 'delete', Home: 'home', End: 'end', PageUp: 'page_up', PageDown: 'page_down',
  ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right',
  Insert: 'insert', CapsLock: 'caps_lock'
};

// Pavé numérique (NumLock actif) : reconnu par e.code, car e.key donnerait le même "5" que la rangée du haut.
const NUMPAD_CODES = {
  Numpad0: 'num0', Numpad1: 'num1', Numpad2: 'num2', Numpad3: 'num3', Numpad4: 'num4',
  Numpad5: 'num5', Numpad6: 'num6', Numpad7: 'num7', Numpad8: 'num8', Numpad9: 'num9',
  NumpadAdd: 'num_add', NumpadSubtract: 'num_subtract', NumpadMultiply: 'num_multiply',
  NumpadDivide: 'num_divide', NumpadDecimal: 'num_decimal'
};
const NUMPAD_LABELS = { num_add: '+', num_subtract: '-', num_multiply: '*', num_divide: '/', num_decimal: '.' };

// On lit le caractère réellement tapé (e.key), pas la position physique de la touche (e.code) :
// sur un clavier AZERTY, la touche A a pour code "KeyQ", ce qui enregistrerait un Q.
function mainKey(e) {
  // NumLock éteint, le pavé envoie Home, flèches... (e.key long) : géré plus bas comme des touches nommées.
  if (NUMPAD_CODES[e.code] && e.key.length === 1) return NUMPAD_CODES[e.code];
  if (KEY_NAMES[e.key]) return KEY_NAMES[e.key];
  if (/^F\d{1,2}$/.test(e.key)) return e.key.toLowerCase();
  // Un seul caractère. "+" est exclu : c'est le séparateur des combinaisons.
  if (e.key.length === 1 && e.key !== '+') return e.key.toLowerCase();
  return null; // modificateur seul, touche morte (^, ¨), "+" ou touche non gérée
}

function modifiers(e) {
  return [e.ctrlKey && 'ctrl', e.shiftKey && 'shift', e.altKey && 'alt'].filter(Boolean);
}

function pretty(combo) {
  return combo.split('+').map((t) => {
    if (/^num\d$/.test(t)) return `Num ${t.slice(3)}`;
    if (NUMPAD_LABELS[t]) return `Num ${NUMPAD_LABELS[t]}`;
    if (t.length === 1) return t.toUpperCase();
    const w = t.replace('_', ' ');
    return w.charAt(0).toUpperCase() + w.slice(1);
  }).join('+');
}

// Une touche relue depuis le fichier de réglages n'est acceptée que si elle est connue.
const KNOWN_TOKENS = new Set([
  ...Object.values(KEY_NAMES), ...Object.values(NUMPAD_CODES), 'ctrl', 'shift', 'alt',
  ...Array.from({ length: 20 }, (_, i) => `f${i + 1}`)
]);

function validCombo(combo) {
  if (typeof combo !== 'string' || combo.length === 0 || combo.length > 60) return false;
  return combo.split('+').every((t) => KNOWN_TOKENS.has(t) || (t.length === 1 && t !== '+'));
}

// Clique sur le bouton, puis appuie sur la touche (ou combinaison). Échap annule.
// Pendant la capture, les raccourcis globaux sont suspendus côté Python.
function makeCapture(button, initial, onChange) {
  let value = initial;
  button.textContent = pretty(value);

  button.addEventListener('click', () => {
    button.classList.add('listening');
    button.textContent = 'Appuie sur la touche…';
    api('POST', '/hotkeys/pause');

    const finish = (next) => {
      window.removeEventListener('keydown', onKey, true);
      button.classList.remove('listening');
      api('POST', '/hotkeys/resume');
      if (next) { value = next; onChange(value); }
      button.textContent = pretty(value);
    };

    function onKey(e) {
      e.preventDefault();
      e.stopPropagation();
      const mods = modifiers(e);
      if (e.key === 'Escape' && mods.length === 0) return finish(null);
      const key = mainKey(e);
      if (!key) {
        button.textContent = mods.length ? pretty(mods.join('+')) + '+…' : 'Appuie sur la touche…';
        return;
      }
      finish([...mods, key].join('+'));
    }
    window.addEventListener('keydown', onKey, true);
  });

  return {
    get: () => value,
    set: (v) => { value = v; button.textContent = pretty(v); }
  };
}

/* ---------- Choix de la fenêtre : liste filtrable, applis masquables ---------- */
const hiddenApps = new Set();   // noms de programmes (en minuscules) retirés des suggestions
let showHiddenApps = false;     // afficher aussi les applis masquées (le temps de la session)
const windowViews = [];         // chaque sélecteur s'y inscrit pour se redessiner

const appKey = (w) => String(w.process || '').toLowerCase();
const appName = (w) => (w.process || 'Programme inconnu').replace(/\.exe$/i, '');

function setHiddenApp(key, hide) {
  if (!key) return;
  if (hide) hiddenApps.add(key); else hiddenApps.delete(key);
  if (!hiddenApps.size) showHiddenApps = false;
  windowViews.forEach((v) => v.refresh());
  saveSoon();
}

function setShowHiddenApps(value) {
  showHiddenApps = value;
  windowViews.forEach((v) => v.refresh());
}

// Fenêtres proposées : on retire les applis masquées, sauf celle qui est déjà choisie.
function visibleWindows(all, target) {
  const keep = (w) => target && (w.hwnd === target.hwnd
    || (target.hwnd === 0 && appKey(w) === String(target.process || '').toLowerCase()));
  return all.filter((w) => showHiddenApps || !hiddenApps.has(appKey(w)) || keep(w));
}

// Remplace la liste déroulante native (qui reste en coulisses pour garder la valeur choisie).
function attachWindowMenu(select, getList, onOpen) {
  const wrap = document.createElement('div');
  wrap.className = 'wmenu';

  const trigger = document.createElement('button');
  trigger.type = 'button';
  trigger.className = 'wmenu-trigger';
  trigger.id = `${select.id}-menu`;
  trigger.setAttribute('aria-haspopup', 'listbox');
  trigger.setAttribute('aria-expanded', 'false');
  const triggerText = document.createElement('span');
  triggerText.className = 'wmenu-label';
  trigger.append(triggerText);

  const pop = document.createElement('div');
  pop.className = 'wmenu-pop';
  pop.hidden = true;
  const search = document.createElement('input');
  search.type = 'search';
  search.className = 'wmenu-search';
  search.placeholder = 'Rechercher une fenêtre…';
  search.setAttribute('aria-label', 'Rechercher une fenêtre');
  const list = document.createElement('ul');
  list.className = 'wmenu-list';
  list.setAttribute('role', 'listbox');
  const foot = document.createElement('div');
  foot.className = 'wmenu-foot';
  pop.append(search, list, foot);

  wrap.append(trigger, pop);
  select.after(wrap);
  select.classList.add('wmenu-native');
  select.tabIndex = -1;
  select.setAttribute('aria-hidden', 'true');
  const label = document.querySelector(`label[for="${select.id}"]`);
  if (label) label.setAttribute('for', trigger.id);

  function choose(value) {
    select.value = value;
    select.dispatchEvent(new Event('change'));
    close();
    refresh();
  }

  function item({ title, sub, selected, value, key, dimmed }) {
    const li = document.createElement('li');
    li.className = 'wmenu-item' + (selected ? ' selected' : '') + (dimmed ? ' dimmed' : '');
    li.setAttribute('role', 'option');
    li.setAttribute('aria-selected', String(!!selected));
    const main = document.createElement('button');
    main.type = 'button';
    main.className = 'wmenu-main';
    const t = document.createElement('span');
    t.className = 'wmenu-title';
    t.textContent = title;
    main.append(t);
    if (sub) {
      const a = document.createElement('span');
      a.className = 'wmenu-app';
      a.textContent = sub;
      main.append(a);
    }
    main.addEventListener('click', () => choose(value));
    li.append(main);
    if (key) {
      const act = document.createElement('button');
      act.type = 'button';
      act.className = 'wmenu-act';
      act.textContent = dimmed ? 'Réafficher' : 'Masquer';
      act.title = dimmed ? `Remettre ${sub} dans les suggestions` : `Ne plus proposer ${sub}`;
      act.addEventListener('click', () => setHiddenApp(key, !dimmed));
      li.append(act);
    }
    return li;
  }

  function refresh() {
    const chosen = select.selectedOptions[0];
    triggerText.textContent = chosen ? chosen.textContent : 'Toutes les fenêtres';

    const q = search.value.trim().toLowerCase();
    list.textContent = '';
    if (!q) list.append(item({ title: 'Toutes les fenêtres', selected: select.value === '', value: '' }));
    let shown = 0;
    getList().forEach((w, i) => {
      if (q && !`${w.title} ${w.process}`.toLowerCase().includes(q)) return;
      const key = appKey(w);
      shown += 1;
      list.append(item({
        title: w.title, sub: appName(w), selected: select.value === String(i),
        value: String(i), key, dimmed: !!key && hiddenApps.has(key)
      }));
    });
    const missing = [...select.options].find((o) => o.value === 'missing');
    if (missing && !q) list.append(item({ title: missing.textContent, selected: select.value === 'missing', value: 'missing' }));
    if (!shown && q) {
      const empty = document.createElement('li');
      empty.className = 'wmenu-empty';
      empty.textContent = 'Aucune fenêtre ne correspond.';
      list.append(empty);
    }

    foot.textContent = '';
    if (hiddenApps.size) {
      const lab = document.createElement('label');
      lab.className = 'check';
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.checked = showHiddenApps;
      box.addEventListener('change', () => setShowHiddenApps(box.checked));
      lab.append(box, ` Afficher les applis masquées (${hiddenApps.size})`);
      foot.append(lab);
    } else {
      const tip = document.createElement('span');
      tip.className = 'hint';
      tip.textContent = '« Masquer » retire une appli des suggestions. Tu pourras la réafficher ici.';
      foot.append(tip);
    }
  }

  function open() {
    pop.hidden = false;
    trigger.setAttribute('aria-expanded', 'true');
    const r = trigger.getBoundingClientRect();
    const below = window.innerHeight - r.bottom;
    pop.classList.toggle('up', below < 380 && r.top > below);
    search.value = '';
    refresh();
    search.focus({ preventScroll: true });
    if (onOpen) onOpen(); // liste remise à jour à chaque ouverture
  }

  function close() {
    pop.hidden = true;
    trigger.setAttribute('aria-expanded', 'false');
  }

  trigger.addEventListener('click', () => (pop.hidden ? open() : close()));
  search.addEventListener('input', refresh);
  wrap.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !pop.hidden) { e.stopPropagation(); close(); trigger.focus(); } });
  document.addEventListener('mousedown', (e) => { if (!pop.hidden && !wrap.contains(e.target)) close(); });

  refresh();
  return { refresh };
}

/* ---------- Module (Auto Clicker ou Anti-AFK) ---------- */
// prefix : préfixe des id HTML ; route : nom du module côté Python ; timed : a une durée totale
function createModule({ prefix, route, card, defaults, timed }) {
  const $ = (id) => document.getElementById(`${prefix}-${id}`);
  const el = {
    action: $('action'), keyField: $('key-field'), interval: $('interval'), unit: $('unit'),
    toggle: $('toggle'), status: $('status'), timer: $('timer'), count: $('count'), error: $('error'),
    duration: timed ? $('duration') : null,
    durationUnit: timed ? $('duration-unit') : null,
    remaining: timed ? $('remaining') : null,
    windowField: $('window-field'), window: $('window'), refresh: $('refresh'),
    modeField: $('mode-field'), mode: $('mode'), modeHint: $('mode-hint'),
    target: $('target'),
    show: $('show'), showResult: $('show-result'),
    seqField: $('seq-field'), seqList: $('seq-list'), seqAdd: $('seq-add'),
    keymodeField: $('keymode-field'), keymode: $('keymode'),
    testRow: $('test-row'), test: $('test'), testResult: $('test-result')
  };
  const cardStatus = document.querySelector(`[data-status="${card}"]`);

  const keyCapture = makeCapture($('key'), defaults.target, pushConfig);
  const hotkeyCapture = makeCapture($('hotkey'), defaults.hotkey, pushConfig);
  let active = false;

  function showError(msg) {
    el.error.hidden = !msg;
    el.error.textContent = msg || '';
  }

  /* ----- Fenêtre ciblée ----- */
  let windowList = [];   // fenêtres proposées (applis masquées retirées)
  let allWindows = [];   // toutes les fenêtres trouvées
  let target = null; // {hwnd, process, title} ou null = toutes les fenêtres

  let gameSupported = true; // faux hors Windows

  // Le mode d'envoi n'a de sens que si une fenêtre est choisie.
  function updateModeUI() {
    el.modeField.hidden = !target;
    // « Compatible jeux » ne concerne que l'envoi réel (pas l'envoi direct dans la fenêtre).
    el.keymodeField.hidden = !gameSupported || (!!target && el.mode.value === 'background');
    el.show.hidden = !target;
    if (!target) el.showResult.hidden = true;
    el.testRow.hidden = !target || el.mode.value !== 'background';
    if (el.testRow.hidden) el.testResult.hidden = true;
    const isMouse = el.action.value.startsWith('mouse');
    const roblox = target && /roblox/i.test(`${target.process} ${target.title}`);
    // « Brièvement devant » envoie de vraies touches : il ne sert pas pour les clics.
    const flashOption = [...el.mode.options].find((o) => o.value === 'flash');
    if (flashOption) flashOption.disabled = isMouse;
    if (isMouse && el.mode.value === 'flash') el.mode.value = 'foreground';
    el.modeHint.textContent = el.mode.value === 'background'
      ? (isMouse ? 'Le clic est envoyé au centre de la fenêtre. ' : 'Les touches sont envoyées directement à la fenêtre. ')
        + 'Expérimental : beaucoup de jeux ignorent ces envois et n\'écoutent que le vrai clavier et la vraie souris.'
        + (roblox ? ' Roblox les ignore : choisis plutôt « Brièvement devant, puis retour » ou « Quand la fenêtre est au premier plan ».' : '')
      : el.mode.value === 'flash'
        ? 'Loopix met la fenêtre devant une fraction de seconde, envoie la touche comme au premier plan, puis te ramène où tu étais. '
          + 'Il attend une pause de 1,5 s dans ton activité pour ne pas t\'interrompre en pleine frappe. '
          + 'Intervalle minimum : 5 s. Ne sert pas pour les clics.'
      : (isMouse ? 'Loopix attend que cette fenêtre soit devant et que la souris soit dessus.'
                 : 'Loopix attend que cette fenêtre soit devant.');
  }

  const isRoblox = (w) => /roblox/i.test(`${w.title} ${w.process}`);

  function fillWindows() {
    const sel = el.window;
    sel.textContent = '';
    sel.append(new Option('Toutes les fenêtres', ''));
    // Deux fenêtres de même nom (ex. deux Bloc-notes) : on les numérote pour les distinguer.
    const labels = windowList.map((w) => `${w.title} (${w.process || '?'})`);
    const seen = {};
    labels.forEach((label, i) => {
      const total = labels.filter((l) => l === label).length;
      seen[label] = (seen[label] || 0) + 1;
      sel.append(new Option(total > 1 ? `${label} · n°${seen[label]}` : label, String(i)));
    });
    if (target) {
      let i = windowList.findIndex((w) => w.hwnd === target.hwnd);
      if (i < 0 && target.hwnd === 0) { // réglage relu depuis le disque : on la retrouve par son nom
        const same = (a, b) => String(a).toLowerCase() === String(b).toLowerCase();
        i = windowList.findIndex((w) => same(w.process, target.process) && w.title === target.title);
        if (i < 0) i = windowList.findIndex((w) => same(w.process, target.process));
        if (i >= 0) target = { hwnd: windowList[i].hwnd, process: windowList[i].process, title: windowList[i].title };
      }
      if (i >= 0) {
        sel.value = String(i);
      } else {
        sel.append(new Option(`${target.title} (fermée)`, 'missing'));
        sel.value = 'missing';
      }
    }
    updateModeUI();
    menu.refresh();
  }

  const menu = attachWindowMenu(el.window, () => windowList, () => loadWindows());
  function applyFilter() { windowList = visibleWindows(allWindows, target); fillWindows(); }
  windowViews.push({ refresh: applyFilter });

  async function loadWindows() {
    const res = await api('GET', '/windows');
    if (!res.ok) return;
    if (!res.data.supported) { // pas Windows : la fonction n'existe pas
      el.windowField.hidden = true;
      gameSupported = false;
      target = null;
      updateModeUI();
      return;
    }
    allWindows = res.data.windows.slice().sort((a, b) => isRoblox(b) - isRoblox(a)); // Roblox en premier
    const before = target ? target.hwnd : null;
    applyFilter();
    if (target && target.hwnd !== before) pushConfig(); // fenêtre retrouvée : le moteur doit avoir son numéro actuel
  }

  el.window.addEventListener('change', () => {
    const v = el.window.value;
    if (v === '') target = null;
    else if (v !== 'missing') {
      const w = windowList[Number(v)];
      target = { hwnd: w.hwnd, process: w.process, title: w.title };
    }
    updateModeUI();
    pushConfig();
  });
  el.mode.addEventListener('change', pushConfig);
  el.test.addEventListener('click', async () => {
    el.testResult.hidden = false;
    el.testResult.textContent = 'Envoi en cours…';
    el.test.disabled = true;
    const res = await api('POST', '/windows/test', { window: target });
    el.test.disabled = false;
    el.testResult.textContent = res.ok
      ? `Envoyé à : ${res.data.target} de « ${res.data.window} ». Lettres attendues : a, b, c, d `
        + '(une lettre doublée est normale pour b et d).'
      : res.error;
  });
  el.refresh.addEventListener('click', loadWindows);
  el.show.addEventListener('click', async () => {
    el.showResult.hidden = false;
    el.showResult.textContent = '';
    const res = await api('POST', '/windows/show', { window: target });
    el.showResult.textContent = !res.ok ? res.error
      : res.data.result === 'front' ? `Fenêtre affichée : « ${res.data.window} ». C'est celle-ci qui reçoit les envois.`
      : `Windows n'a pas voulu la mettre devant : cherche « ${res.data.window} » qui clignote dans la barre des tâches.`;
  });

  /* ----- Séquence de touches (Anti-AFK) ----- */
  const MAX_STEPS = 20;
  let steps = [{ keys: 'w', pause_ms: 500 }];

  function renderSteps() {
    if (!el.seqList) return;
    el.seqList.textContent = '';
    steps.forEach((step, i) => {
      const li = document.createElement('li');
      li.className = 'seq-row';

      const num = document.createElement('span');
      num.className = 'seq-num';
      num.textContent = `${i + 1}.`;

      const key = document.createElement('button');
      key.type = 'button';
      key.className = 'capture';
      key.setAttribute('aria-label', `Touche ${i + 1} de la séquence`);
      makeCapture(key, step.keys, (v) => { step.keys = v; pushConfig(); });

      const pause = document.createElement('input');
      pause.type = 'number';
      pause.min = '0';
      pause.max = '60000';
      pause.step = '50';
      pause.value = String(step.pause_ms);
      pause.setAttribute('aria-label', `Pause après la touche ${i + 1}, en millisecondes`);
      pause.addEventListener('input', () => {
        const n = Number(pause.value);
        if (pause.value !== '' && n >= 0 && n <= 60000) { step.pause_ms = Math.round(n); pushConfig(); }
      });

      const unit = document.createElement('span');
      unit.className = 'seq-unit';
      unit.textContent = 'ms';

      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'seq-remove';
      remove.textContent = '×';
      remove.setAttribute('aria-label', `Retirer la touche ${i + 1}`);
      remove.disabled = steps.length === 1;
      remove.addEventListener('click', () => { steps.splice(i, 1); renderSteps(); pushConfig(); });

      li.append(num, key, pause, unit, remove);
      el.seqList.append(li);
    });
    el.seqAdd.disabled = steps.length >= MAX_STEPS;
  }

  if (el.seqAdd) {
    el.seqAdd.addEventListener('click', () => {
      if (steps.length >= MAX_STEPS) return;
      steps.push({ keys: 'space', pause_ms: 500 });
      renderSteps();
      pushConfig();
    });
    renderSteps();
  }

  // Quels réglages afficher selon l'action choisie.
  function updateFields() {
    el.keyField.hidden = el.action.value !== 'key';
    if (el.seqField) el.seqField.hidden = el.action.value !== 'sequence';
    updateModeUI();
  }

  function currentConfig() {
    const kind = el.action.value;
    const cfg = {
      action: kind === 'key' ? 'key' : kind === 'sequence' ? 'sequence' : 'mouse',
      target: kind === 'key' ? keyCapture.get()
        : kind === 'sequence' ? steps.map((s) => ({ keys: s.keys, pause_ms: s.pause_ms }))
        : kind.split(':')[1],
      interval_ms: Number(el.interval.value) * Number(el.unit.value),
      hotkey: hotkeyCapture.get(),
      window: target,
      send_mode: target ? el.mode.value : 'foreground',
      key_mode: el.keymode.value
    };
    if (timed) cfg.duration_s = Number(el.duration.value) * Number(el.durationUnit.value);
    return cfg;
  }

  async function pushConfig() {
    updateFields();
    showHotkey(card, hotkeyCapture.get());
    const res = await api('POST', `/${route}/config`, currentConfig());
    showError(res.ok ? '' : res.error);
    if (res.ok) saveSoon();
    return res.ok;
  }

  const inputs = [el.action, el.interval, el.unit, el.duration, el.durationUnit, el.keymode].filter(Boolean);
  inputs.forEach((i) => i.addEventListener('change', pushConfig));
  [el.interval, el.duration].filter(Boolean).forEach((i) =>
    i.addEventListener('input', () => { if (i.value) pushConfig(); }));

  el.toggle.addEventListener('click', async () => {
    if (active) {
      await api('POST', `/${route}/stop`);
    } else if (await pushConfig()) {
      await api('POST', `/${route}/start`);
    }
    refresh();
  });

  function render(st) {
    active = st.active;
    setStatus(el.status, st.active, st.waiting, 'En attente de la fenêtre');
    if (cardStatus) setStatus(cardStatus, st.active, st.waiting, 'En attente');
    el.timer.textContent = hms(st.elapsed);
    el.count.textContent = `${st.count} action${st.count > 1 ? 's' : ''}`;
    el.toggle.textContent = st.active ? 'Arrêter' : 'Démarrer';
    el.toggle.classList.toggle('running', st.active);
    // Diagnostic : où part réellement l'envoi en arrière-plan.
    const showTarget = st.config && st.config.send_mode === 'background' && st.target_info;
    const problem = st.active && st.last_error;
    const info = st.active && !problem && st.info;
    el.target.hidden = !(showTarget || problem || info);
    if (problem) el.target.textContent = `Problème : ${st.last_error}`;
    else if (info) el.target.textContent = st.info;
    else if (showTarget) el.target.textContent = `${st.active ? 'Envoyé à' : 'Dernier envoi vers'} : ${st.target_info}`;
    if (timed && st.remaining != null) el.remaining.textContent = hms(st.remaining);
  }

  /* ----- Réglages enregistrés ----- */
  function serialize() {
    const s = {
      action: el.action.value,
      key: keyCapture.get(),
      interval: el.interval.value,
      unit: el.unit.value,
      hotkey: hotkeyCapture.get(),
      mode: el.mode.value,
      keyMode: el.keymode.value,
      // pas de numéro de fenêtre : il change à chaque lancement, on retient le programme et le titre
      window: target ? { process: target.process, title: target.title } : null
    };
    if (timed) { s.duration = el.duration.value; s.durationUnit = el.durationUnit.value; }
    if (el.seqField) s.steps = steps.map((st) => ({ keys: st.keys, pause_ms: st.pause_ms }));
    return s;
  }

  const setSelect = (sel, v) => { if (typeof v === 'string' && [...sel.options].some((o) => o.value === v)) sel.value = v; };
  const setNumber = (input, v) => {
    const n = Number(v);
    if (v !== '' && v != null && Number.isFinite(n) && n > 0 && n <= 1e9) input.value = String(v);
  };

  function restore(saved) {
    if (!saved || typeof saved !== 'object') return;
    setSelect(el.action, saved.action);
    if (validCombo(saved.key)) keyCapture.set(saved.key);
    if (validCombo(saved.hotkey)) hotkeyCapture.set(saved.hotkey);
    setNumber(el.interval, saved.interval);
    setSelect(el.unit, saved.unit);
    if (timed) { setNumber(el.duration, saved.duration); setSelect(el.durationUnit, saved.durationUnit); }
    setSelect(el.mode, saved.mode);
    setSelect(el.keymode, saved.keyMode);
    const w = saved.window;
    if (w && typeof w === 'object' && typeof w.process === 'string' && w.process) {
      target = { hwnd: 0, process: w.process.slice(0, 260), title: String(w.title || '').slice(0, 300) };
    }
    if (el.seqField && Array.isArray(saved.steps) && saved.steps.length >= 1 && saved.steps.length <= MAX_STEPS) {
      const clean = saved.steps.filter((st) => st && validCombo(st.keys)
        && Number.isFinite(Number(st.pause_ms)) && st.pause_ms >= 0 && st.pause_ms <= 60000)
        .map((st) => ({ keys: st.keys, pause_ms: Math.round(Number(st.pause_ms)) }));
      if (clean.length === saved.steps.length) { steps = clean; renderSteps(); }
    }
    updateFields();
  }

  return { render, pushConfig, showError, loadWindows, serialize, restore, el };
}

/* ---------- Parcours Auto ---------- */
function setSelectValue(sel, v) { if (typeof v === 'string' && [...sel.options].some((o) => o.value === v)) sel.value = v; }

// Liste des fenêtres ouvertes, choix de la fenêtre ciblée, bouton « Afficher ».
function makeWindowPicker({ field, select, refreshBtn, showBtn, showResult, onChange, onUnsupported }) {
  let list = [];  // fenêtres proposées
  let all = [];   // toutes les fenêtres trouvées
  let target = null; // {hwnd, process, title} ou null = toutes les fenêtres
  const isRoblox = (w) => /roblox/i.test(`${w.title} ${w.process}`);
  const same = (a, b) => String(a).toLowerCase() === String(b).toLowerCase();

  function fill() {
    select.textContent = '';
    select.append(new Option('Toutes les fenêtres', ''));
    const labels = list.map((w) => `${w.title} (${w.process || '?'})`);
    const seen = {};
    labels.forEach((label, i) => {
      const total = labels.filter((l) => l === label).length;
      seen[label] = (seen[label] || 0) + 1;
      select.append(new Option(total > 1 ? `${label} · n°${seen[label]}` : label, String(i)));
    });
    if (target) {
      let i = list.findIndex((w) => w.hwnd === target.hwnd);
      if (i < 0 && target.hwnd === 0) { // réglage relu depuis le disque : on la retrouve par son nom
        i = list.findIndex((w) => same(w.process, target.process) && w.title === target.title);
        if (i < 0) i = list.findIndex((w) => same(w.process, target.process));
        if (i >= 0) target = { hwnd: list[i].hwnd, process: list[i].process, title: list[i].title };
      }
      if (i >= 0) {
        select.value = String(i);
      } else {
        select.append(new Option(`${target.title} (fermée)`, 'missing'));
        select.value = 'missing';
      }
    }
    showBtn.hidden = !target;
    if (!target) showResult.hidden = true;
    menu.refresh();
  }

  const menu = attachWindowMenu(select, () => list, () => load());
  function apply() { list = visibleWindows(all, target); fill(); }
  windowViews.push({ refresh: apply });

  async function load() {
    const res = await api('GET', '/windows');
    if (!res.ok) return;
    if (!res.data.supported) { field.hidden = true; target = null; if (onUnsupported) onUnsupported(); return; }
    all = res.data.windows.slice().sort((a, b) => isRoblox(b) - isRoblox(a)); // Roblox en premier
    const before = target ? target.hwnd : null;
    apply();
    if (target && target.hwnd !== before) onChange();
  }

  select.addEventListener('change', () => {
    const v = select.value;
    if (v === '') target = null;
    else if (v !== 'missing') {
      const w = list[Number(v)];
      target = { hwnd: w.hwnd, process: w.process, title: w.title };
    }
    showBtn.hidden = !target;
    if (!target) showResult.hidden = true;
    onChange();
  });
  refreshBtn.addEventListener('click', load);
  showBtn.addEventListener('click', async () => {
    showResult.hidden = false;
    showResult.textContent = '';
    const res = await api('POST', '/windows/show', { window: target });
    showResult.textContent = !res.ok ? res.error
      : res.data.result === 'front' ? `Fenêtre affichée : « ${res.data.window} ».`
      : `Windows n'a pas voulu la mettre devant : cherche « ${res.data.window} » qui clignote dans la barre des tâches.`;
  });

  return {
    load,
    get: () => target,
    set: (t) => { target = t; showBtn.hidden = !target; }
  };
}

// Dessine le tracé (réduit) dans le cadre d'aperçu.
function drawPath(canvas, preview) {
  const ctx = canvas.getContext('2d');
  const W = canvas.width;
  const H = canvas.height;
  ctx.clearRect(0, 0, W, H);
  const pts = preview.points;
  if (!pts.length) return;
  const xs = pts.map((p) => p[0]);
  const ys = pts.map((p) => p[1]);
  const minX = Math.min(...xs);
  const minY = Math.min(...ys);
  const spanX = Math.max(Math.max(...xs) - minX, 1);
  const spanY = Math.max(Math.max(...ys) - minY, 1);
  const pad = 24;
  const scale = Math.min((W - 2 * pad) / spanX, (H - 2 * pad) / spanY);
  const offX = (W - spanX * scale) / 2;
  const offY = (H - spanY * scale) / 2;
  const map = (p) => [offX + (p[0] - minX) * scale, offY + (p[1] - minY) * scale];

  const grad = ctx.createLinearGradient(0, 0, W, 0);
  grad.addColorStop(0, '#19c8ff');
  grad.addColorStop(1, '#7a45ff');
  ctx.strokeStyle = grad;
  ctx.lineWidth = 3;
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  ctx.beginPath();
  pts.forEach((p, i) => { const [x, y] = map(p); if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); });
  ctx.stroke();

  ctx.lineWidth = 2;
  ctx.strokeStyle = '#eef3ff';
  preview.clicks.forEach((p) => { const [x, y] = map(p); ctx.beginPath(); ctx.arc(x, y, 7, 0, Math.PI * 2); ctx.stroke(); });
  const [sx, sy] = map(pts[0]);
  const [ex, ey] = map(pts[pts.length - 1]);
  ctx.fillStyle = '#3ddc97';
  ctx.beginPath(); ctx.arc(sx, sy, 6, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = '#eef3ff';
  ctx.beginPath(); ctx.arc(ex, ey, 5, 0, Math.PI * 2); ctx.fill();
}

function createPathModule() {
  const $ = (id) => document.getElementById(`path-${id}`);
  const el = {
    canvas: $('canvas'), empty: $('empty'), summary: $('summary'), record: $('record'), clear: $('clear'),
    recordHint: $('record-hint'), clicks: $('clicks'), speed: $('speed'), passes: $('passes'), pause: $('pause'),
    stopMove: $('stop-move'), toggle: $('toggle'), status: $('status'), timer: $('timer'), count: $('count'),
    note: $('note'), error: $('error'),
    holdOn: $('hold-on'), keymodeField: $('keymode-field'), keymode: $('keymode'),
    camera: $('camera'), cameraField: $('camera-field'), stopMoveNote: $('stop-move-note'),
    keys: $('keys'), camMethod: $('cam-method'), camTest: $('cam-test'), camTestHint: $('cam-test-hint')
  };
  const camTestHintDefault = $('cam-test-hint').textContent;
  const cardStatus = document.querySelector('[data-status="path"]');
  const hotkeyCapture = makeCapture($('hotkey'), 'f8', pushConfig);
  const recordCapture = makeCapture($('record-hotkey'), 'f9', pushConfig);
  const holdCapture = makeCapture($('hold-key'), 'z', pushConfig);
  const picker = makeWindowPicker({
    field: $('window-field'), select: $('window'), refreshBtn: $('refresh'),
    showBtn: $('show'), showResult: $('show-result'), onChange: () => pushConfig(),
    onUnsupported: () => { el.keymodeField.hidden = true; el.cameraField.hidden = true; }
  });

  let active = false;
  let recording = 'idle';
  let hasPath = false;
  let drawnVersion = -1;

  function showError(msg) {
    el.error.hidden = !msg;
    el.error.textContent = msg || '';
  }

  function currentConfig() {
    return {
      speed: Number(el.speed.value),
      passes: Number(el.passes.value),
      pause_s: Number(el.pause.value),
      stop_on_move: el.stopMove.checked,
      record_clicks: el.clicks.checked,
      window: picker.get(),
      hotkey: hotkeyCapture.get(),
      record_hotkey: recordCapture.get(),
      hold_keys: el.holdOn.checked ? holdCapture.get() : null,
      key_mode: el.keymode.value,
      camera_mode: el.camera.checked,
      record_keys: el.keys.checked,
      camera_method: el.camMethod.value
    };
  }

  async function pushConfig() {
    showHotkey('path', hotkeyCapture.get());
    const res = await api('POST', '/path/config', currentConfig());
    showError(res.ok ? '' : res.error);
    if (res.ok) saveSoon();
    return res.ok;
  }

  [el.speed, el.stopMove, el.clicks, el.keymode, el.camera, el.keys, el.camMethod].forEach((i) => i.addEventListener('change', pushConfig));
  el.holdOn.addEventListener('change', () => { $('hold-key').hidden = !el.holdOn.checked; pushConfig(); });
  [el.passes, el.pause].forEach((i) => {
    i.addEventListener('input', () => { if (i.value !== '') pushConfig(); }); // champ vide : on attend
  });

  el.toggle.addEventListener('click', async () => {
    if (active) {
      await api('POST', '/path/stop');
    } else if (await pushConfig()) {
      const res = await api('POST', '/path/start');
      if (!res.ok) showError(res.error);
    }
    refresh();
  });

  el.record.addEventListener('click', async () => {
    if (recording === 'idle') {
      if (!(await pushConfig())) return;
      const res = await api('POST', '/path/record/start');
      showError(res.ok ? '' : res.error);
    } else {
      await api('POST', '/path/record/stop');
    }
    refresh();
  });

  let testing = false;
  el.camTest.addEventListener('click', async () => {
    if (testing) {
      await api('POST', '/path/camera-test/stop');
    } else {
      if (!(await pushConfig())) return;
      const res = await api('POST', '/path/camera-test');
      showError(res.ok ? '' : res.error);
    }
    refresh();
  });

  el.clear.addEventListener('click', async () => {
    if (!window.confirm('Effacer le tracé enregistré ?')) return;
    const res = await api('POST', '/path/clear');
    showError(res.ok ? '' : res.error);
    refresh();
  });

  const plural = (n, word) => `${n} ${word}${n > 1 ? 's' : ''}`;

  function render(st) {
    // Loopix se réduit quand l'enregistrement commence vraiment, et revient quand il se termine.
    if (st.recording === 'recording' && recording !== 'recording' && window.loopix.minimizeApp) window.loopix.minimizeApp();
    if (st.recording === 'idle' && recording !== 'idle' && window.loopix.focusApp) window.loopix.focusApp();
    // Test de la caméra : Loopix se réduit pendant les balayages (pour voir le jeu), puis revient.
    const test = st.camera_test || { running: false, step: 0, of: 3 };
    if (test.running && !testing && window.loopix.minimizeApp) window.loopix.minimizeApp();
    if (!test.running && testing && window.loopix.focusApp) window.loopix.focusApp();
    testing = test.running;
    el.camTest.textContent = test.running ? 'Arrêter le test' : 'Tester la caméra';
    el.camTest.disabled = !test.running && (st.active || st.recording !== 'idle');
    el.camTestHint.textContent = test.running
      ? `Test en cours : méthode ${test.step || 1} sur ${test.of} (1 : droite, 2 : gauche, 3 : haut). Regarde la caméra de Roblox.`
      : camTestHintDefault;
    active = st.active;
    recording = st.recording;
    hasPath = st.has_path;
    setStatus(el.status, st.active, st.waiting, 'En attente de la fenêtre');
    if (cardStatus) setStatus(cardStatus, st.active, st.waiting, 'En attente');
    el.timer.textContent = hms(st.elapsed);
    const total = st.config && st.config.passes;
    el.count.textContent = total
      ? `${st.count} / ${plural(total, 'passage')}`
      : `${plural(st.count, 'passage')}${st.active ? ' (en boucle)' : ''}`;
    el.toggle.textContent = st.active ? 'Arrêter' : 'Démarrer';
    el.toggle.classList.toggle('running', st.active);
    el.toggle.disabled = recording !== 'idle' || (!hasPath && !st.active);

    el.record.textContent = recording === 'countdown' ? `Annuler (${st.countdown})`
      : recording === 'recording' ? "Terminer l'enregistrement" : 'Enregistrer un tracé';
    el.record.classList.toggle('recording', recording !== 'idle');
    el.record.disabled = st.active;
    el.clear.disabled = !hasPath || st.active || recording !== 'idle';

    const key = pretty(st.record_hotkey || 'f9');
    el.recordHint.hidden = recording === 'idle';
    const chosen = picker.get();
    el.recordHint.textContent = recording === 'countdown'
      ? `${chosen ? `« ${chosen.title} » passe devant. ` : ''}L'enregistrement commence dans ${st.countdown} s : place la souris au point de départ.`
      : `Enregistrement en cours (${plural(st.rec_events, 'point')}). Fais ton tracé avec la souris, puis appuie sur ${key} pour terminer.`
        + (st.config && st.config.camera_mode ? ' Mode caméra : les mouvements sont enregistrés tels que le jeu les voit.' : '');

    const cameraPath = hasPath && st.mode === 'relative';
    el.summary.textContent = hasPath
      ? `${plural(st.events, 'point')} · ${(st.duration_ms / 1000).toFixed(1).replace('.', ',')} s · ${plural(st.clicks, 'clic')}${st.keys ? ` · ${plural(st.keys, 'touche')}` : ''}${cameraPath ? ' · mode caméra' : ''}`
      : "Aucun tracé pour l'instant.";
    // Un tracé « caméra » pilote la souris en relatif : on ne peut pas détecter qu'on la bouge à la main.
    el.stopMove.disabled = cameraPath;
    el.stopMoveNote.hidden = !cameraPath;
    el.empty.hidden = hasPath;
    if (st.version !== drawnVersion) {
      drawnVersion = st.version;
      drawPath(el.canvas, st.preview || { points: [], clicks: [] });
    }
    el.note.hidden = !st.last_error;
    el.note.textContent = st.last_error || '';
  }

  /* ----- Réglages enregistrés ----- */
  function serialize() {
    const w = picker.get();
    return {
      speed: el.speed.value, passes: el.passes.value, pause: el.pause.value,
      stopMove: el.stopMove.checked, clicks: el.clicks.checked,
      hotkey: hotkeyCapture.get(), recordHotkey: recordCapture.get(),
      holdOn: el.holdOn.checked, holdKey: holdCapture.get(), keyMode: el.keymode.value, camera: el.camera.checked,
      recordKeys: el.keys.checked, camMethod: el.camMethod.value,
      window: w ? { process: w.process, title: w.title } : null
    };
  }

  function restore(saved) {
    if (!saved || typeof saved !== 'object') return;
    setSelectValue(el.speed, saved.speed);
    const passes = Number(saved.passes);
    if (saved.passes !== '' && Number.isInteger(passes) && passes >= 0 && passes <= 100000) el.passes.value = String(passes);
    const pause = Number(saved.pause);
    if (saved.pause !== '' && Number.isFinite(pause) && pause >= 0 && pause <= 3600) el.pause.value = String(pause);
    if (typeof saved.stopMove === 'boolean') el.stopMove.checked = saved.stopMove;
    if (typeof saved.clicks === 'boolean') el.clicks.checked = saved.clicks;
    if (validCombo(saved.hotkey)) hotkeyCapture.set(saved.hotkey);
    if (validCombo(saved.recordHotkey)) recordCapture.set(saved.recordHotkey);
    if (validCombo(saved.holdKey)) holdCapture.set(saved.holdKey);
    if (typeof saved.holdOn === 'boolean') el.holdOn.checked = saved.holdOn;
    if (typeof saved.camera === 'boolean') el.camera.checked = saved.camera;
    if (typeof saved.recordKeys === 'boolean') el.keys.checked = saved.recordKeys;
    setSelectValue(el.camMethod, saved.camMethod);
    $('hold-key').hidden = !el.holdOn.checked;
    setSelectValue(el.keymode, saved.keyMode);
    const w = saved.window;
    if (w && typeof w === 'object' && typeof w.process === 'string' && w.process) {
      picker.set({ hwnd: 0, process: w.process.slice(0, 260), title: String(w.title || '').slice(0, 300) });
    }
  }

  return { render, pushConfig, showError, loadWindows: picker.load, serialize, restore };
}

const autoClicker = createModule({
  prefix: 'ac', route: 'autoclicker', card: 'auto-clicker', timed: false,
  defaults: { target: 'space', hotkey: 'f6' }
});
const antiAfk = createModule({
  prefix: 'afk', route: 'antiafk', card: 'anti-afk', timed: true,
  defaults: { target: 'shift', hotkey: 'f7' }
});
const pathModule = createPathModule();
const modules = { autoclicker: autoClicker, antiafk: antiAfk, path: pathModule };
onShow['auto-clicker'] = autoClicker.loadWindows;
onShow['anti-afk'] = antiAfk.loadWindows;
onShow.path = pathModule.loadWindows;

/* ---------- Mémoire des réglages ---------- */
let settingsReady = false; // évite d'écraser le fichier avec les valeurs par défaut avant de l'avoir relu
let saveTimer = null;

function saveNow() {
  if (!settingsReady || !window.loopix.saveSettings) return;
  window.loopix.saveSettings({
    version: 1,
    hiddenApps: [...hiddenApps],
    modules: { autoclicker: autoClicker.serialize(), antiafk: antiAfk.serialize(), path: pathModule.serialize() }
  });
}

function saveSoon() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => { saveTimer = null; saveNow(); }, 400);
}

// Fermeture de la fenêtre pendant le délai : on enregistre tout de suite.
window.addEventListener('pagehide', () => { if (saveTimer) { clearTimeout(saveTimer); saveTimer = null; saveNow(); } });

async function loadSavedSettings() {
  try {
    const saved = window.loopix.loadSettings ? await window.loopix.loadSettings() : null;
    if (saved && Array.isArray(saved.hiddenApps)) {
      saved.hiddenApps.slice(0, 500).forEach((k) => {
        if (typeof k === 'string' && k && k.length <= 260) hiddenApps.add(k.toLowerCase());
      });
    }
    if (saved && saved.modules && typeof saved.modules === 'object') {
      autoClicker.restore(saved.modules.autoclicker);
      antiAfk.restore(saved.modules.antiafk);
      pathModule.restore(saved.modules.path);
    }
  } catch { /* fichier illisible : réglages par défaut */ }
  settingsReady = true;
}

/* ---------- Synchronisation avec le backend ---------- */
let offline = false;

async function refresh() {
  const res = await api('GET', '/status');
  if (res.ok) {
    Object.entries(modules).forEach(([name, m]) => { if (res.data[name]) m.render(res.data[name]); });
    if (offline) { offline = false; Object.values(modules).forEach((m) => m.showError('')); }
  } else if (res.offline) {
    offline = true;
    Object.values(modules).forEach((m) => m.showError(
      'Le moteur Python ne répond pas. Vérifie que Python est installé et lance : pip install -r python/requirements.txt'));
  }
}

// Le backend peut mettre une seconde à démarrer : on réessaie avant de synchroniser.
async function init() {
  await loadSavedSettings();
  for (let i = 0; i < 20; i++) {
    const res = await api('GET', '/health');
    if (res.ok) break;
    await new Promise((r) => setTimeout(r, 300));
  }
  await Promise.all(Object.values(modules).map((m) => m.loadWindows()));
  await Promise.all(Object.values(modules).map((m) => m.pushConfig()));
  refresh();
  setInterval(refresh, 500);
}
init();

// État initial de la barre latérale (la page d'accueil est affichée au lancement).
document.querySelector('[data-nav="home"]').classList.add('current');
