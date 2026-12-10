// Cabinet Preview Renderer: serves published 3D viewers at https://<domain>/renders/<id>
//
// Each viewer is one self-contained HTML file (three.js and the job are inside it), stored in Workers KV
// under the key "<id>" by `cpr.py publish <job>`. This Worker only answers on its route
// (<domain>/renders/*), so the rest of the website is untouched.
//
// Bindings: RENDERS = the KV namespace that `cpr.py publish` writes to.
//
// Pages are unlisted, not private: anyone with the link can open one, nobody can list them, and
// search engines are told not to index them.

// link ids: 8 characters from cpr.py's LINK_ALPHABET (lowercase letters and digits without 0, 1, i, l, o)
const ID = /^[2-9a-hjkmnp-z]{8}$/;

const COMMON = {
  'X-Robots-Tag': 'noindex, nofollow, noarchive',
  'Referrer-Policy': 'no-referrer',
  'X-Content-Type-Options': 'nosniff',
};

function notFound() {
  const body = '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<title>Render not found</title><body style="font-family:system-ui,sans-serif;max-width:32rem;margin:15vh auto;padding:0 1rem;color:#333">' +
    '<h1 style="font-weight:600">Render not found</h1><p>This link is wrong, or the render has been taken down. ' +
    'Please ask Avalon Cabinets for a new link.</p></body>';
  return new Response(body, {
    status: 404,
    headers: { ...COMMON, 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' },
  });
}

export default {
  async fetch(request, env) {
    if (request.method !== 'GET' && request.method !== 'HEAD') {
      return new Response('Method not allowed', { status: 405, headers: { ...COMMON, Allow: 'GET, HEAD' } });
    }
    const url = new URL(request.url);
    // /renders/<id> or /renders/<id>/ ; nothing else (no listing at /renders/)
    const m = url.pathname.match(/^\/renders\/([^/]+)\/?$/);
    if (!m) return notFound();
    const id = m[1].toLowerCase();
    if (!ID.test(id)) return notFound();

    const page = await env.RENDERS.get(id, { type: 'stream', cacheTtl: 60 });
    if (page === null) return notFound();

    return new Response(request.method === 'HEAD' ? null : page, {
      headers: {
        ...COMMON,
        'Content-Type': 'text/html; charset=utf-8',
        // short cache: a republished render shows up within a few minutes
        'Cache-Control': 'public, max-age=120',
      },
    });
  },
};
