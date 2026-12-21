const { app, BrowserWindow, dialog, ipcMain } = require('electron');
const path = require('path');
const fs = require('fs');
const { spawn } = require('child_process');
const net = require('net');

let mainWindow = null;
let engineProcess = null;
let enginePort = 8788;

function findFreePort(preferred) {
  return new Promise((resolve) => {
    const srv = net.createServer();
    srv.once('error', () => {
      const srv2 = net.createServer();
      srv2.listen(0, '127.0.0.1', () => {
        const port = srv2.address().port;
        srv2.close(() => resolve(port));
      });
    });
    srv.listen(preferred, '127.0.0.1', () => {
      srv.close(() => resolve(preferred));
    });
  });
}

function resolveBundledEngineBinary() {
  const exeName = process.platform === 'win32' ? 'eewh-bers-engine.exe' : 'eewh-bers-engine';
  const candidates = [
    path.join(process.resourcesPath || '', 'engine-bin', exeName),
    path.join(process.resourcesPath || '', 'engine-bin', 'eewh-bers-engine', exeName),
  ];
  return candidates.find((p) => p && fs.existsSync(p)) || null;
}

function resolveDevPythonCommand() {
  if (process.env.EEWH_PYTHON) return process.env.EEWH_PYTHON;
  return process.platform === 'win32' ? 'python' : 'python3';
}

function startPythonEngine(port) {
  if (engineProcess) return;
  const bundledBin = app.isPackaged ? resolveBundledEngineBinary() : null;

  if (bundledBin) {
    engineProcess = spawn(bundledBin, ['--host', '127.0.0.1', '--port', String(port)], {
      cwd: path.dirname(bundledBin),
      stdio: 'pipe',
    });
  } else {
    const pythonBin = resolveDevPythonCommand();
    const engineDir = path.resolve(__dirname, '../../../packages/engine');
    engineProcess = spawn(pythonBin, ['-m', 'eewh_bers', '--host', '127.0.0.1', '--port', String(port)], {
      cwd: engineDir,
      env: { ...process.env, PYTHONPATH: engineDir },
      stdio: 'pipe',
    });
  }

  engineProcess.stdout?.on('data', (d) => process.stdout.write(`[engine] ${d}`));
  engineProcess.stderr?.on('data', (d) => process.stderr.write(`[engine] ${d}`));
  engineProcess.on('exit', () => {
    engineProcess = null;
  });
}

function stopPythonEngine() {
  if (engineProcess) {
    engineProcess.kill();
    engineProcess = null;
  }
}

async function createWindow() {
  if (!engineProcess) {
    enginePort = await findFreePort(8788);
    startPythonEngine(enginePort);
  }

  const iconCandidates = [
    path.join(__dirname, '../build/icon.ico'),
    path.join(__dirname, '../build/icon.png'),
    path.join(__dirname, '../dist/icon.png'),
  ];
  const windowIcon = iconCandidates.find((p) => fs.existsSync(p));

  mainWindow = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1024,
    minHeight: 680,
    title: 'EEWH-BERS Studio',
    ...(windowIcon ? { icon: windowIcon } : {}),
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });

  const devUrl = process.env.VITE_DEV_URL;
  if (devUrl) {
    await mainWindow.loadURL(`${devUrl}?enginePort=${enginePort}`);
  } else {
    await mainWindow.loadFile(path.join(__dirname, '../dist/index.html'), {
      query: { enginePort: String(enginePort) },
    });
  }
}

ipcMain.handle('dialog:selectFolder', async (_evt, title) => {
  const res = await dialog.showOpenDialog(mainWindow, {
    title: title || '選擇資料夾',
    properties: ['openDirectory', 'createDirectory'],
  });
  return res.canceled ? null : res.filePaths[0];
});

ipcMain.handle('dialog:saveProjectFile', async (_evt, opts) => {
  const { defaultName, content, currentPath, saveAs } = opts || {};
  let targetPath = (!saveAs && currentPath) ? currentPath : null;
  if (!targetPath) {
    const res = await dialog.showSaveDialog(mainWindow, {
      title: saveAs ? '另存專案檔' : '儲存專案檔',
      defaultPath: defaultName || 'EEWH_BERS_專案.eewh.json',
      filters: [
        { name: 'EEWH-BERS 專案檔 (*.eewh.json)', extensions: ['eewh.json', 'json'] },
        { name: '所有檔案', extensions: ['*'] },
      ],
    });
    if (res.canceled || !res.filePath) return null;
    targetPath = res.filePath;
  }
  fs.writeFileSync(targetPath, content, 'utf-8');
  return { filePath: targetPath };
});

ipcMain.handle('dialog:openProjectFile', async () => {
  const res = await dialog.showOpenDialog(mainWindow, {
    title: '開啟 EEWH-BERS 專案檔',
    properties: ['openFile'],
    filters: [
      { name: 'EEWH-BERS 專案檔 (*.eewh.json, *.json)', extensions: ['json'] },
      { name: '所有檔案', extensions: ['*'] },
    ],
  });
  if (res.canceled || !res.filePaths || !res.filePaths[0]) return null;
  const filePath = res.filePaths[0];
  const content = fs.readFileSync(filePath, 'utf-8');
  return { filePath, content };
});

app.whenReady().then(createWindow);

// macOS: re-create window when Dock icon is clicked and no windows are open
app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) {
    createWindow();
  }
});

app.on('before-quit', () => {
  stopPythonEngine();
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    stopPythonEngine();
    app.quit();
  }
});
