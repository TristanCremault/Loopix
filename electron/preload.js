const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('loopix', {
  version: '0.13.0',
  api: (method, route, body) => ipcRenderer.invoke('api', { method, route, body }),
  loadSettings: () => ipcRenderer.invoke('settings:load'),
  saveSettings: (data) => ipcRenderer.invoke('settings:save', data),
  minimizeApp: () => ipcRenderer.invoke('app:minimize'),
  focusApp: () => ipcRenderer.invoke('app:focus')
});
