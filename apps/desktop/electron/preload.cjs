const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('eewhDesktop', {
  selectFolder: (title) => ipcRenderer.invoke('dialog:selectFolder', title),
});
