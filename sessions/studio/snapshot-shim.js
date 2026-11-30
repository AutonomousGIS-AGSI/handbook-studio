// snapshot-shim.js: answers Handbook Studio's /api/ requests from bundled
// files, so the real Studio front end can show a session with no server.
//   /api/handbook-studio-sessions/<id>                 -> ../data/<id>.json
//   /api/handbook-studio-sessions/<id>/output-preview  -> previews/<id>/...
// Anything that would change data is refused: this is a read-only snapshot.
(function () {
    var params = new URLSearchParams(location.search);
    // A session's own page (<site>/<id>/) sets the id; the shared page reads ?id=.
    window.__SNAPSHOT_ID__ = window.__SNAPSHOT_ID__ || params.get('id') || '';

    var nativeFetch = window.fetch.bind(window);
    var manifests = {};

    function json(obj, status) {
        return new Response(JSON.stringify(obj), {
            status: status || 200,
            headers: { 'Content-Type': 'application/json' },
        });
    }

    function manifest(sid) {
        if (!manifests[sid]) {
            manifests[sid] = nativeFetch('previews/' + encodeURIComponent(sid) + '/manifest.json')
                .then(function (r) { return r.ok ? r.json() : {}; })
                .catch(function () { return {}; });
        }
        return manifests[sid];
    }

    function session(sid) {
        return nativeFetch('../data/' + encodeURIComponent(sid) + '.json').then(function (r) {
            if (!r.ok) return json({ success: false, error: 'Session not found' }, 404);
            return r.json().then(function (s) {
                delete s._group; delete s._mechanism; delete s._previews;
                return json({ success: true, session: s, is_owner: false, shared_view: true });
            });
        });
    }

    function preview(sid, q) {
        var mode = ['raw', 'pixels', 'attributes', 'download'].filter(function (k) {
            return q.get(k) === '1';
        })[0] || 'preview';
        var ref = (q.get('ref') || '').replace(/\\/g, '/');
        var ident = ref || ('name:' + (q.get('name') || '') + ':' + (q.get('size') || '-1'));
        return manifest(sid).then(function (m) {
            var entry = m[ident];
            if (!entry && !ref) {
                // A request by name only: match on the file name alone.
                var name = q.get('name') || '';
                Object.keys(m).some(function (k) {
                    if (k.split('/').pop() === name || k.indexOf('name:' + name + ':') === 0) { entry = m[k]; return true; }
                    return false;
                });
            }
            var part = entry && entry[mode];
            if (!part) {
                var msg = mode === 'download'
                    ? 'This file is too large to include in the snapshot.'
                    : 'Output file is not included in this snapshot.';
                return json({ success: false, error: msg }, 404);
            }
            var url = 'previews/' + encodeURIComponent(sid) + '/' + part.file;
            if (mode === 'preview' || mode === 'attributes') {
                return nativeFetch(url).then(function (r) {
                    return r.text().then(function (t) {
                        return new Response(t, { status: part.status || 200, headers: { 'Content-Type': 'application/json' } });
                    });
                });
            }
            return nativeFetch(url).then(function (r) { return r.blob(); }).then(function (b) {
                var type = (part.type || '').split(';')[0] || 'application/octet-stream';
                return new Response(b.slice(0, b.size, type), { status: 200, headers: { 'Content-Type': type } });
            });
        });
    }

    window.fetch = function (input, init) {
        var url = typeof input === 'string' ? input : (input && input.url) || '';
        if (url.indexOf('/api/') === -1) return nativeFetch(input, init);
        var u;
        try { u = new URL(url, location.href); } catch (_) { return Promise.resolve(json({ success: false }, 400)); }
        var path = u.pathname.slice(u.pathname.indexOf('/api/'));
        var method = ((init && init.method) || (input && input.method) || 'GET').toUpperCase();

        var m = path.match(/^\/api\/handbook-studio-sessions\/([^/]+)(\/.*)?$/);
        if (m && method === 'GET') {
            var sid = decodeURIComponent(m[1]);
            if (!m[2]) return session(sid);
            if (m[2] === '/output-preview') return preview(sid, u.searchParams);
        }
        if (method !== 'GET' && method !== 'HEAD') {
            return Promise.resolve(json({ success: false, error: 'This is a read-only snapshot.' }, 403));
        }
        if (path === '/api/health') return Promise.resolve(json({ status: 'ok' }));
        return Promise.resolve(json({ success: false, error: 'Not available in this snapshot.' }, 404));
    };

    // Requests made with EventSource (live run streams) have nothing to stream.
    if (window.EventSource) {
        window.EventSource = function () {
            return { close: function () {}, addEventListener: function () {}, readyState: 2 };
        };
    }
})();
