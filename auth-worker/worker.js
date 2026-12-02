// Login helper for sashuvo.com/admin (Cloudflare Worker, free plan).
//
// The admin page signs you in with Google (password + the code Google sends to
// your phone). This helper checks that Google sign-in is really yours, then
// makes the website changes on GitHub with a key that only it knows.
//
// Settings in Cloudflare → this Worker → Settings → Variables and Secrets:
//   GOOGLE_CLIENT_ID  (text)   – the Google OAuth client ID
//   ALLOWED_EMAIL     (secret) – the only Google account allowed in
//   GH_TOKEN          (secret) – GitHub fine-grained key for the website repository only
//   SESSION_SECRET    (secret) – any long random text
const REPO = 'shuvo961/shuvo961.github.io';
const ORIGINS = ['https://sashuvo.com', 'https://www.sashuvo.com', 'https://shuvo961.github.io'];
const HOURS = 12;

export default {
  async fetch(req, env) {
    const origin = req.headers.get('Origin') || '';
    const cors = {
      'Access-Control-Allow-Origin': ORIGINS.includes(origin) ? origin : ORIGINS[0],
      'Access-Control-Allow-Headers': 'Authorization, Content-Type',
      'Access-Control-Allow-Methods': 'GET, POST, PUT, DELETE, OPTIONS',
      'Access-Control-Max-Age': '86400', Vary: 'Origin'};
    const json = (o, status = 200) => new Response(JSON.stringify(o), {status, headers: {...cors, 'Content-Type': 'application/json', 'Cache-Control': 'no-store'}});
    if (req.method === 'OPTIONS') return new Response(null, {status: 204, headers: cors});
    const url = new URL(req.url);

    // 1) Google sign-in → 12-hour session
    if (url.pathname === '/session' && req.method === 'POST') {
      const {credential} = await req.json().catch(() => ({}));
      if (!credential) return json({message: 'Missing Google sign-in.'}, 400);
      const r = await fetch('https://oauth2.googleapis.com/tokeninfo?id_token=' + encodeURIComponent(credential));
      const g = await r.json();
      const ok = r.ok && g.aud === env.GOOGLE_CLIENT_ID && String(g.email_verified) === 'true' &&
        (g.email || '').toLowerCase() === String(env.ALLOWED_EMAIL).toLowerCase().trim() &&
        ['accounts.google.com', 'https://accounts.google.com'].includes(g.iss);
      if (!ok) return json({message: 'This Google account is not allowed to edit the site.'}, 403);
      const exp = Math.floor(Date.now() / 1000) + HOURS * 3600;
      return json({session: `${exp}.${await sign(String(exp), env.SESSION_SECRET)}`, exp, name: g.name || ''});
    }

    // 2) GitHub requests for the website repository, with a valid session only
    if (url.pathname.startsWith('/gh')) {
      const [exp, sig] = (req.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '').split('.');
      if (!exp || !sig || +exp < Date.now() / 1000 || sig !== await sign(exp, env.SESSION_SECRET))
        return json({message: 'Please sign in again.'}, 401);
      const sub = url.pathname.slice(3);
      if (!/^(\/(contents|actions)\/[\w./%-]*)?$/.test(sub) || sub.includes('..')) return json({message: 'Not allowed.'}, 403);
      const r = await fetch(`https://api.github.com/repos/${REPO}${sub}${url.search}`, {
        method: req.method,
        headers: {Authorization: 'Bearer ' + env.GH_TOKEN, Accept: 'application/vnd.github+json', 'User-Agent': 'sashuvo-admin', 'Content-Type': 'application/json'},
        body: ['GET', 'HEAD'].includes(req.method) ? undefined : await req.text()});
      return new Response(r.status === 204 ? null : await r.text(), {status: r.status, headers: {...cors, 'Content-Type': 'application/json', 'Cache-Control': 'no-store'}});
    }

    return new Response('sashuvo.com admin helper is running.', {headers: {...cors, 'Content-Type': 'text/plain'}});
  }
};

async function sign(text, secret) {
  const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(secret), {name: 'HMAC', hash: 'SHA-256'}, false, ['sign']);
  const mac = await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(text));
  return btoa(String.fromCharCode(...new Uint8Array(mac))).replace(/[+/=]/g, c => ({'+': '-', '/': '_', '=': ''}[c]));
}
