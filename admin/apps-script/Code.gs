// sashuvo.com admin, running in Google Apps Script.
// Deploy as a Web app with "Execute as: Me" and "Who has access: Only myself",
// so Google asks for your password and phone code before anyone can open it.
// Your GitHub key goes in Project Settings -> Script properties as GH_TOKEN.
const REPO = 'shuvo961/shuvo961.github.io';

// The admin page is loaded fresh from GitHub (admin/index.html) each time you
// open it, so design updates appear without pasting anything here. If GitHub
// can't be reached, the copy saved in Index.html is used instead.
function doGet() {
  let page = null;
  try {
    const r = gh('GET', '/contents/admin/index.html?ref=main');
    if (r.status === 200) {
      const b = Utilities.base64Decode(JSON.parse(r.text).content.replace(/\n/g, ''));
      page = HtmlService.createHtmlOutput(Utilities.newBlob(b).getDataAsString('UTF-8'));
    }
  } catch (e) { console.warn('Using saved Index.html: ' + e); }
  return (page || HtmlService.createHtmlOutputFromFile('Index'))
    .setTitle('sashuvo.com admin')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

function gh(method, path, body) {
  if (!/^(\/(contents|actions)\/[\w./%?=&-]*)?$/.test(path) || path.indexOf('..') >= 0) throw new Error('Not allowed.');
  const token = PropertiesService.getScriptProperties().getProperty('GH_TOKEN');
  if (!token) throw new Error('Add your GitHub key as GH_TOKEN in Project Settings → Script properties.');
  const opt = {
    method: String(method || 'GET').toLowerCase(),
    headers: {Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json'},
    muteHttpExceptions: true
  };
  if (body) { opt.payload = body; opt.contentType = 'application/json'; }
  let r;
  for (let i = 0; i < 3 && !r; i++) {  // Google's network sometimes fails once; try again
    try { r = UrlFetchApp.fetch('https://api.github.com/repos/' + REPO + path, opt); }
    catch (e) { if (i === 2) throw e; Utilities.sleep(1500); }
  }
  return {status: r.getResponseCode(), text: r.getContentText()};
}

// Run this once from the editor (select "test", click Run) to approve access
// and check the GitHub key. The result appears in the Execution log.
function test() {
  const r = gh('GET', '');
  Logger.log(r.status === 200 ? 'OK: GitHub key works.' : 'GitHub said ' + r.status + ': ' + r.text.slice(0, 200));
}
