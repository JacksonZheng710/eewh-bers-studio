const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('eewhDesktop', {
  selectFolder: (title) => ipcRenderer.invoke('dialog:selectFolder', title),
  saveProjectFile: (opts) => ipcRenderer.invoke('dialog:saveProjectFile', opts),
  openProjectFile: () => ipcRenderer.invoke('dialog:openProjectFile'),
  readProjectFileByPath: (filePath) => ipcRenderer.invoke('dialog:readProjectFileByPath', filePath),
  openFolderInExplorer: (folderPath) => ipcRenderer.invoke('dialog:openFolderInExplorer', folderPath),
  checkForUpdates: () => ipcRenderer.invoke('app:checkForUpdates'),
  openExternal: (url) => ipcRenderer.invoke('shell:openExternal', url),
});
