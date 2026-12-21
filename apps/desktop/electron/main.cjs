const { app, BrowserWindow, dialog, ipcMain } = require('electron');
const path = require('path');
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

function startPythonEngine(port) {
  const pythonBin = process.env.EEWH_PYTHON || 'python';
  const engineDir = path.resolve(__dirname, '../../../packages/engine');
  engineProcess = spawn(pythonBin, ['-m', 'eewh_bers', '--host', '127.0.0.1', '--port', String(port)], {
    cwd: engineDir,
    env: { ...process.env, PYTHONPATH: engineDir },
    stdio: 'pipe',
  });
  engineProcess.stdout?.on('data', (d) => process.stdout.write(`[engine] ${d}`));
  engineProcess.stderr?.on('data', (d) => process.stderr.write(`[engine] ${d}`));
}

async function createWindow() {
  enginePort = await findFreePort(8788);
  startPythonEngine(enginePort);

  mainWindow = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1024,
    minHeight: 680,
    title: 'EEWH-BERS Studio',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
    },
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

app.whenReady().then(createWindow);

app.on('window-all-closed', () => {
  if (engineProcess) {
    engineProcess.kill();
    engineProcess = null;
  }
  if (process.platform !== 'darwin') app.quit();
});
