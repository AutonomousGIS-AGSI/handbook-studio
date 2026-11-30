// snapshot-boot.js: open the session named in ?id= the way a
// /handbook-studio/shared/<id> link does on the live site.
(function () {
    var id = window.__SNAPSHOT_ID__;

    function bar() {
        var el = document.createElement('div');
        el.className = 'hbs-snapshot-bar';
        el.innerHTML = 'Read-only snapshot of a Handbook Studio session. '
            + '<a href="../index.html">All sessions</a> · <a href="../../index.html">Project page</a>';
        el.style.cssText = 'position:fixed;left:50%;bottom:12px;transform:translateX(-50%);z-index:10000;'
            + 'background:#142b3c;color:#fff;padding:6px 14px;border-radius:999px;font:13px system-ui,sans-serif;'
            + 'box-shadow:0 2px 10px rgba(0,0,0,.25);max-width:calc(100% - 24px);text-align:center;';
        el.querySelectorAll('a').forEach(function (a) { a.style.color = '#9fe3d6'; });
        document.body.appendChild(el);
    }

    function start() {
        bar();
        if (!/^[0-9a-f-]{36}$/.test(id || '')) {
            location.replace('../index.html');
            return;
        }
        var tries = 0;
        (function open() {
            if (window.HandbookStudioMode && window.HandbookStudioMode.openShared) {
                // Closing Studio would reveal the rest of the app, which has
                // no server behind it here; go back to the session list.
                window.HandbookStudioMode.close = function () { location.href = '../index.html'; };
                window.HandbookStudioMode.openShared(id);
            } else if (tries++ < 50) {
                setTimeout(open, 100);
            }
        })();
    }

    if (document.readyState === 'complete') start();
    else window.addEventListener('load', start);
})();
