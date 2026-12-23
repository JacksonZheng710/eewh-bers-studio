/**
 * EEWH-BERS Studio 專屬 Google Apps Script 回報與統計接收端點
 * 開發單位：國立高雄師範大學（NKNU）｜國立勤益科技大學（NCUT）｜A.C.E Lab
 *
 * 部署方式（詳見同資料夾 README.md）：
 * 1. 新建一份 Google 試算表 → 擴充功能 → Apps Script
 * 2. 貼上本檔全部內容並儲存
 * 3. （選填）將下方 APP_TOKEN 改成你們團隊自訂的簡短密鑰（防止路人亂灌資料）
 * 4. 右上角「部署 → 新增部署作業 → 網頁應用程式」
 *    - 執行身分：我
 *    - 誰可以存取：所有人
 * 5. 複製部署後的 `/exec` 網址，貼進 EEWH-BERS Studio 的「回報／除錯 → 端點設定」即可！
 */

const APP_TOKEN = ''; // 留空表示不驗密鑰；建議填入自訂字串（如 'acelab-eewh-2026'）
const MAX_BODY_CHARS = 30000;

function doPost(e) {
  try {
    const raw = (e && e.postData && e.postData.contents) ? String(e.postData.contents) : '';
    if (!raw || raw.length > MAX_BODY_CHARS) {
      return _json({ ok: false, error: 'Payload empty or too large' });
    }
    const data = JSON.parse(raw);
    if (APP_TOKEN && String(data.token || '') !== APP_TOKEN) {
      return _json({ ok: false, error: 'Invalid token' });
    }

    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const now = Utilities.formatDate(new Date(), 'Asia/Taipei', 'yyyy-MM-dd HH:mm:ss');
    const kind = String(data.type || 'report');
    const installId = String(data.installId || '').slice(0, 40);
    const version = String(data.version || '').slice(0, 32);
    const osName = String(data.os || '').slice(0, 80);

    if (kind === 'ping' || kind === 'usage') {
      const sh = _ensureSheet(ss, '使用統計', ['時間', '匿名裝置ID', '版本', '作業系統', '事件']);
      sh.appendRow([now, installId, version, osName, String(data.event || '啟動').slice(0, 40)]);
    } else if (kind === 'error') {
      const sh = _ensureSheet(ss, '錯誤日誌', ['時間', '匿名裝置ID', '版本', '作業系統', '位置', '錯誤訊息', '堆疊摘要']);
      sh.appendRow([
        now, installId, version, osName,
        String(data.context || '').slice(0, 120),
        String(data.message || '').slice(0, 500),
        String(data.stack || '').slice(0, 4000),
      ]);
    } else {
      const sh = _ensureSheet(ss, '問題回報', ['時間', '匿名裝置ID', '版本', '作業系統', '分類', '聯絡方式(選填)', '問題描述', '附帶錯誤日誌']);
      sh.appendRow([
        now, installId, version, osName,
        String(data.category || '問題回報').slice(0, 40),
        String(data.contact || '').slice(0, 120),
        String(data.description || '').slice(0, 3000),
        String(data.crashTail || '').slice(0, 4000),
      ]);
    }

    return _json({ ok: true, receivedAt: now });
  } catch (err) {
    return _json({ ok: false, error: String(err) });
  }
}

function doGet() {
  return _json({ ok: true, service: 'EEWH-BERS Studio Feedback Collector' });
}

function _ensureSheet(ss, name, headers) {
  let sh = ss.getSheetByName(name);
  if (!sh) {
    sh = ss.insertSheet(name);
    sh.appendRow(headers);
    sh.setFrozenRows(1);
    sh.getRange(1, 1, 1, headers.length).setFontWeight('bold').setBackground('#e8f0f7');
  }
  return sh;
}

function _json(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
