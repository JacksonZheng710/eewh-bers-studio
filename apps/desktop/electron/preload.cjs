const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('eewhDesktop', {
  selectFolder: (title) => ipcRenderer.invoke('dialog:selectFolder', title),
  saveProjectFile: (opts) => ipcRenderer.invoke('dialog:saveProjectFile', opts),
  openProjectFile: () => ipcRenderer.invoke('dialog:openProjectFile'),
});
