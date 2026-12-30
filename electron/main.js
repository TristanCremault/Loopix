const { app, BrowserWindow, ipcMain } = require('electron');
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

// Même dossier de données en développement et une fois installé : %APPDATA%\Loopix
app.setPath('userData', path.join(app.getPath('appData'), 'Loopix'));

const PORT = 5057;
const BASE = `http://127.0.0.1:${PORT}`;
let backend = null;

// --- Backend Python -------------------------------------------------------
// Installé : on lance loopix-backend.exe (créé par PyInstaller, copié dans resources/backend).
// En développement : on lance server.py avec Python.
function backendCandidates() {
  if (app.isPackaged) {
    const exe = path.join(process.resourcesPath, 'backend', 'loopix-backend.exe');
    return [{ cmd: exe, args: [String(PORT)] }];
  }
  const script = path.join(__dirname, '..', 'python', 'server.py');
  const names = process.platform === 'win32' ? ['python', 'py'] : ['python3', 'python'];
  return names.map((cmd) => ({ cmd, args: [script, String(PORT)] }));
}

function startBackend(candidates) {
  const [next, ...rest] = candidates;
  if (!next) {
    console.error('Backend introuvable : en développement, installe Python et ajoute-le au PATH.');
    return;
  }
  backend = spawn(next.cmd, next.args, {
    stdio: 'inherit',
    windowsHide: true,
    env: { ...process.env, LOOPIX_DATA: app.getPath('userData') } // où le backend retient le tracé
  });
  backend.on('error', () => startBackend(rest)); // essaie la commande suivante
}

function stopBackend() {
  if (backend && !backend.killed) backend.kill();
  backend = null;
}

// L'interface passe par ce pont : pas de CORS, pas de réseau ouvert côté page.
// --- Réglages enregistrés (touches, intervalle, fenêtre...) -----------------------
const MAX_SETTINGS_CHARS = 64 * 1024;
const settingsFile = () => path.join(app.getPath('userData'), 'settings.json');

ipcMain.handle('settings:load', () => {
  try {
    const data = JSON.parse(fs.readFileSync(settingsFile(), 'utf8'));
    return data && typeof data === 'object' && !Array.isArray(data) ? data : null;
  } catch {
    return null; // pas de fichier, ou fichier abîmé : on repart des réglages par défaut
  }
});

ipcMain.handle('settings:save', (_event, data) => {
  try {
    if (!data || typeof data !== 'object' || Array.isArray(data)) return false;
    const text = JSON.stringify(data, null, 2);
    if (text.length > MAX_SETTINGS_CHARS) return false;
    const file = settingsFile();
    fs.mkdirSync(path.dirname(file), { recursive: true });
    const tmp = `${file}.tmp`;
    fs.writeFileSync(tmp, text, 'utf8'); // on écrit à côté puis on remplace : jamais de fichier à moitié écrit
    fs.renameSync(tmp, file);
    return true;
  } catch {
    return false;
  }
});

// Pendant l'enregistrement d'un tracé, Loopix se réduit pour libérer l'écran, puis revient.
const mainWindow = () => BrowserWindow.getAllWindows()[0];

ipcMain.handle('app:minimize', () => {
  const win = mainWindow();
  if (win && !win.isMinimized()) win.minimize();
  return !!win;
});

ipcMain.handle('app:focus', () => {
  const win = mainWindow();
  if (!win) return false;
  if (win.isMinimized()) win.restore();
  win.setAlwaysOnTop(true); // Windows refuse parfois de passer devant : on force un instant
  win.show();
  win.focus();
  win.setAlwaysOnTop(false);
  return true;
});

ipcMain.handle('api', async (_event, { method = 'GET', route, body }) => {
  if (typeof route !== 'string' || !route.startsWith('/')) {
    return { ok: false, error: 'Route invalide.' };
  }
  try {
    const res = await fetch(BASE + route, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined
    });
    const data = await res.json();
    return res.ok ? { ok: true, data } : { ok: false, error: data.error || 'Erreur.' };
  } catch {
    return { ok: false, offline: true, error: 'Le moteur Python ne répond pas.' };
  }
});

// --- Fenêtre ---------------------------------------------------------------
function createWindow() {
  const win = new BrowserWindow({
    width: 1040,
    height: 760,
    minWidth: 820,
    minHeight: 640,
    backgroundColor: '#070b1a',
    title: 'Loopix',
    icon: path.join(__dirname, '..', 'assets', 'icon.ico'),
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false
    }
  });
  win.loadFile(path.join(__dirname, 'ui', 'index.html'));
}

app.whenReady().then(() => {
  startBackend(backendCandidates());
  createWindow();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('before-quit', stopBackend);
app.on('window-all-closed', () => {
  stopBackend();
  if (process.platform !== 'darwin') app.quit();
});
