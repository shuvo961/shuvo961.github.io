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

// ---- Google Scholar nightly sync -------------------------------------------
// Google Scholar blocks GitHub's servers, so the citation numbers are fetched
// here, from Google's own servers, and saved to data/metrics.json. Saving that
// file makes the site rebuild by itself. Run "scheduleScholar" once to turn on
// the nightly run (about 4 AM). Run "scholarSync" any time to update right away.
const SCHOLAR_ID = 'EXq6ingAAAAJ';

function scholarSync() {
  const r = UrlFetchApp.fetch('https://scholar.google.com/citations?hl=en&user=' + SCHOLAR_ID, {
    muteHttpExceptions: true, headers: {'Accept-Language': 'en-US,en;q=0.9'}
  });
  if (r.getResponseCode() !== 200) { Logger.log('Scholar said ' + r.getResponseCode() + '; keeping the last numbers.'); return; }
  const html = r.getContentText();
  const nums = (html.match(/class="gsc_rsb_std">(\d+)</g) || []).map(s => +s.replace(/\D/g, ''));
  if (nums.length < 6 || !nums[0]) { Logger.log('Could not read the numbers (maybe a CAPTCHA); keeping the last numbers.'); return; }
  const years = (html.match(/class="gsc_g_t"[^>]*>(\d{4})</g) || []).map(s => +s.match(/(\d{4})</)[1]);
  const bars = [];
  (html.match(/<a[^>]*class="gsc_g_a"[^>]*>.*?<\/a>/g) || []).forEach(a => {
    const z = a.match(/z-index:\s*(\d+)/), v = a.match(/class="gsc_g_al">(\d+)</);
    if (z && v) bars.push([+z[1], +v[1]]);
  });
  // Scholar draws bars right-to-left with a z-index counting back from the latest year
  const perYear = years.map((y, i) => [y, 0]);
  bars.forEach(([z, v]) => { const i = years.length - z; if (perYear[i]) perYear[i][1] = v; });

  const f = gh('GET', '/contents/data/metrics.json?ref=main');
  if (f.status !== 200) throw new Error('GitHub said ' + f.status);
  const file = JSON.parse(f.text);
  const m = JSON.parse(Utilities.newBlob(Utilities.base64Decode(file.content.replace(/\n/g, ''))).getDataAsString('UTF-8'));
  const old = m.scholar || {};
  const s = {citations: nums[0], h: nums[2], i10: nums[4], per_year: perYear.length ? perYear : old.per_year,
             updated: Utilities.formatDate(new Date(), 'America/Chicago', 'yyyy-MM-dd')};
  if (old.citations === s.citations && old.h === s.h && old.i10 === s.i10 && JSON.stringify(old.per_year) === JSON.stringify(s.per_year)) {
    Logger.log('No change: ' + s.citations + ' citations.'); return;
  }
  m.scholar = Object.assign({}, old, s);
  const body = JSON.stringify({message: 'Update Google Scholar numbers (' + s.citations + ' citations)', branch: 'main', sha: file.sha,
    content: Utilities.base64Encode(JSON.stringify(m, null, 1) + '\n', Utilities.Charset.UTF_8)});
  const w = gh('PUT', '/contents/data/metrics.json', body);
  Logger.log(w.status < 300 ? 'Saved: ' + s.citations + ' citations, h ' + s.h + ', i10 ' + s.i10 : 'GitHub said ' + w.status + ': ' + w.text.slice(0, 200));
}

function scheduleScholar() {
  ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'scholarSync').forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('scholarSync').timeBased().everyDays(1).atHour(4).inTimezone('America/Chicago').create();
  Logger.log('Nightly Scholar update is on (about 4 AM Chicago time).');
  scholarSync();
}
