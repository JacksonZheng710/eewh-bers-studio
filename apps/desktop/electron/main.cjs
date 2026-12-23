const { app, BrowserWindow, dialog, ipcMain, shell } = require('electron');
const path = require('path');
const fs = require('fs');
const http = require('http');
const https = require('https');
const { spawn } = require('child_process');
const net = require('net');

let mainWindow = null;
let splashWindow = null;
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

function updateSplash(pct, msg) {
  if (!splashWindow || splashWindow.isDestroyed()) return;
  const safeMsg = JSON.stringify(String(msg || ''));
  splashWindow.webContents.executeJavaScript(`window.__setSplashProgress && window.__setSplashProgress(${Number(pct)}, ${safeMsg});`).catch(() => {});
}

function waitForEngineHealth(port, timeoutMs = 20000) {
  const started = Date.now();
  return new Promise((resolve) => {
    const ping = () => {
      const req = http.get(`http://127.0.0.1:${port}/health`, (res) => {
        res.resume();
        if (res.statusCode === 200) return resolve(true);
        retry();
      });
      req.on('error', retry);
      req.setTimeout(800, () => { req.destroy(); retry(); });
    };
    const retry = () => {
      if (Date.now() - started >= timeoutMs) return resolve(false);
      setTimeout(ping, 250);
    };
    ping();
  });
}

function createSplashWindow(windowIcon) {
  splashWindow = new BrowserWindow({
    width: 640,
    height: 380,
    frame: false,
    resizable: false,
    movable: false,
    minimizable: false,
    maximizable: false,
    alwaysOnTop: true,
    center: true,
    show: false,
    backgroundColor: '#071318',
    ...(windowIcon ? { icon: windowIcon } : {}),
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  splashWindow.loadFile(path.join(__dirname, 'splash.html')).catch(() => {});
  splashWindow.once('ready-to-show', () => {
    if (splashWindow && !splashWindow.isDestroyed()) splashWindow.show();
  });
  splashWindow.on('closed', () => {
    splashWindow = null;
  });
}

async function createWindow() {
  const splashStart = Date.now();
  const iconCandidates = [
    path.join(__dirname, '../build/icon.ico'),
    path.join(__dirname, '../build/icon.png'),
    path.join(__dirname, '../dist/icon.png'),
  ];
  const windowIcon = iconCandidates.find((p) => fs.existsSync(p));

  if (!splashWindow) {
    createSplashWindow(windowIcon);
  }

  if (!engineProcess) {
    enginePort = await findFreePort(8788);
    updateSplash(28, '正在啟動本機計算引擎（EEWH / BERS）…');
    startPythonEngine(enginePort);
  }

  mainWindow = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1024,
    minHeight: 680,
    show: false,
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

  // Smooth intermediate progress while Python engine cold-starts
  const t1 = setTimeout(() => updateSplash(56, '正在載入 EEWH-2023 / 2019 與 BERS 法規基準庫…'), 450);
  const t2 = setTimeout(() => updateSplash(80, '正在驗證 6 份官方原版報表母版與工作區…'), 950);

  const engineOk = await waitForEngineHealth(enginePort, 20000);
  clearTimeout(t1);
  clearTimeout(t2);
  updateSplash(94, engineOk ? '引擎就緒，正在載入評估工作區…' : '正在開啟工作區…');

  const readyPromise = new Promise((resolve) => {
    mainWindow.once('ready-to-show', resolve);
    setTimeout(resolve, 4000);
  });

  const devUrl = process.env.VITE_DEV_URL;
  if (devUrl) {
    await mainWindow.loadURL(`${devUrl}?enginePort=${enginePort}`);
  } else {
    await mainWindow.loadFile(path.join(__dirname, '../dist/index.html'), {
      query: { enginePort: String(enginePort) },
    });
  }

  await readyPromise;
  updateSplash(100, '準備就緒，歡迎使用 EEWH-BERS Studio');

  // Keep splash visible for at least 1.5s total so transition feels crisp & intentional
  const elapsed = Date.now() - splashStart;
  const remain = Math.max(220, 1500 - elapsed);
  setTimeout(() => {
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.show();
      mainWindow.focus();
    }
    if (splashWindow && !splashWindow.isDestroyed()) {
      splashWindow.close();
    }
  }, remain);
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
    title: '開啟 EEWH-BERS 專案檔（支援相容舊版 .eewh）',
    properties: ['openFile'],
    filters: [
      { name: 'EEWH-BERS / 舊版專案檔 (*.eewh.json, *.eewh, *.json)', extensions: ['json', 'eewh'] },
      { name: '所有檔案', extensions: ['*'] },
    ],
  });
  if (res.canceled || !res.filePaths || !res.filePaths[0]) return null;
  const filePath = res.filePaths[0];
  const content = fs.readFileSync(filePath, 'utf-8');
  return { filePath, content };
});

ipcMain.handle('dialog:openFolderInExplorer', async (_evt, folderPath) => {
  if (!folderPath) return false;
  const err = await shell.openPath(folderPath);
  return !err;
});

ipcMain.handle('dialog:readProjectFileByPath', async (_evt, filePath) => {
  if (!filePath || !fs.existsSync(filePath)) return null;
  return { filePath, content: fs.readFileSync(filePath, 'utf-8') };
});

function parseSemver(v) {
  return String(v || '0.0.0').replace(/^v/i, '').split('.').map((n) => parseInt(n, 10) || 0);
}
function isNewerSemver(a, b) {
  const pa = parseSemver(a), pb = parseSemver(b);
  for (let i = 0; i < 3; i++) {
    if ((pa[i] || 0) > (pb[i] || 0)) return true;
    if ((pa[i] || 0) < (pb[i] || 0)) return false;
  }
  return false;
}

ipcMain.handle('app:checkForUpdates', async () => {
  const currentVersion = app.getVersion() || '0.1.0';
  return new Promise((resolve) => {
    const req = https.get(
      'https://api.github.com/repos/JacksonZheng710/eewh-bers-studio/releases',
      { headers: { 'User-Agent': 'EEWH-BERS-Studio' }, timeout: 5000 },
      (res) => {
        if (res.statusCode !== 200) {
          res.resume();
          return resolve({ hasUpdate: false, currentVersion, latestVersion: currentVersion, releases: [], offlineOrPrivate: true });
        }
        let body = '';
        res.on('data', (c) => { body += c; });
        res.on('end', () => {
          try {
            const list = JSON.parse(body);
            if (!Array.isArray(list) || !list.length) return resolve({ hasUpdate: false, currentVersion, latestVersion: currentVersion, releases: [] });
            const newer = list.filter((r) => !r.draft && isNewerSemver(r.tag_name, currentVersion));
            if (!newer.length) return resolve({ hasUpdate: false, currentVersion, latestVersion: list[0].tag_name || currentVersion, releases: [] });
            resolve({
              hasUpdate: true,
              currentVersion,
              latestVersion: newer[0].tag_name,
              releaseUrl: newer[0].html_url,
              releases: newer.map((r) => ({ tag: r.tag_name, name: r.name || r.tag_name, body: r.body || '', date: r.published_at || '' })),
            });
          } catch {
            resolve({ hasUpdate: false, currentVersion, latestVersion: currentVersion, releases: [] });
          }
        });
      },
    );
    req.on('error', () => resolve({ hasUpdate: false, currentVersion, latestVersion: currentVersion, releases: [], offlineOrPrivate: true }));
    req.on('timeout', () => { req.destroy(); resolve({ hasUpdate: false, currentVersion, latestVersion: currentVersion, releases: [], offlineOrPrivate: true }); });
  });
});

ipcMain.handle('shell:openExternal', async (_evt, url) => {
  if (typeof url === 'string' && /^https?:\/\//i.test(url)) await shell.openExternal(url);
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
