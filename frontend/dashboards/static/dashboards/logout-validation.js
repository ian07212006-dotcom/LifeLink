/* LifeLink: shows an "Are you logging out?" card before anyone is logged out.

   What the person sees:
     - A white card with a small illustration, a question, and two buttons:
         Cancel   -> closes the card and keeps them signed in
         Log out  -> signs them out
     - The page behind the card is dimmed and blurred.
     - Pressing Esc, the X, or the dimmed area also closes the card.
   "Cancel" is selected by default, so pressing Enter by accident does not log anyone out.

   Any link or button that points to the logout page opens this card first.
   The card styles are inside this file, so every page that loads it looks the same. */
(function () {
    'use strict';

        // The img/ folder, found from this script's own address (must be read while the script loads)
    var IMG_PATH = document.currentScript.src.replace(/[^/]*$/, '') + 'img/';

    if (window.__llLogoutConfirm) { return; }
    window.__llLogoutConfirm = true;

    // 1. Card styles (kept here so no other stylesheet is needed)
    var style = document.createElement('style');
    style.textContent = [
        '.ll-logout{width:min(92vw,400px);padding:0;border:0;background:transparent;overflow:visible;font-family:inherit;color:#535353}',
        '.ll-logout[open]{animation:ll-pop .22s ease-out}',
        '@keyframes ll-pop{from{opacity:0;transform:translateY(10px) scale(.97)}to{opacity:1;transform:none}}',
        '.ll-logout::backdrop{background:rgba(20,10,14,.45);backdrop-filter:blur(6px)}',
        /* the tilted outline sitting behind the card */
        '.ll-logout::before{content:"";position:absolute;inset:0;z-index:-1;border:2px solid rgba(255,255,255,.85);border-radius:30px;transform:rotate(-4deg) scale(1.01);pointer-events:none}',
        '.ll-logout-card{position:relative;padding:34px 28px 26px;border-radius:28px;background:#fff;text-align:center;box-shadow:0 20px 50px rgba(0,0,0,.3)}',
        '.ll-logout-x{position:absolute;top:14px;right:14px;display:grid;place-items:center;width:30px;height:30px;padding:0;border:0;border-radius:50%;background:transparent;color:#8e8e93;cursor:pointer;transition:background-color .15s,color .15s}',
        '.ll-logout-x:hover{background:#fff5f7;color:#d14d72}',
        '.ll-logout-art{display:block;width:132px;height:auto;margin:0 auto 14px}',
        '.ll-logout h2{margin:0;font-size:24px;font-weight:700;line-height:1.2;color:#1f1f1f}',
        '.ll-logout p{margin:10px 0 24px;font-size:15px;line-height:1.55;color:#6b6b6b}',
        '.ll-logout-actions{display:flex;gap:12px}',
        '.ll-logout-actions button{flex:1;min-height:44px;padding:10px 16px;border-radius:999px;font-family:inherit;font-size:16px;font-weight:700;cursor:pointer;transition:transform .15s,background-color .15s,box-shadow .15s}',
        '.ll-logout-actions button:hover{transform:translateY(-2px)}',
        '.ll-logout-cancel{background:#fff;border:2px solid #d14d72;color:#d14d72}',
        '.ll-logout-cancel:hover{background:#fff5f7}',
        '.ll-logout-yes{background:#d14d72;border:2px solid #d14d72;color:#fff;box-shadow:0 6px 14px rgba(209,77,114,.35)}',
        '.ll-logout-yes:hover{background:#b03a52;border-color:#b03a52}',
        '.ll-logout button:focus-visible{outline:3px solid #5b5bd6;outline-offset:3px}',
        '@media (prefers-reduced-motion:reduce){.ll-logout[open]{animation:none}}'
    ].join('\n');
    document.head.appendChild(style);

    // 2.     // The card itself: the img icon
    var art = '<img class="ll-logout-art" src="' + IMG_PATH + 'exitdoor.png" alt="">';

    var dialog = document.createElement('dialog');
    dialog.className = 'll-logout';
    dialog.setAttribute('aria-labelledby', 'll-logout-title');
    dialog.innerHTML =
        '<div class="ll-logout-card">' +
            '<button type="button" class="ll-logout-x" aria-label="Close">' +
                '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>' +
            '</button>' +
            art +
            '<h2 id="ll-logout-title">Are you logging out?</h2>' +
            '<p>Everything stays saved, and you can sign back in any time.</p>' +
            '<div class="ll-logout-actions">' +
                '<button type="button" class="ll-logout-cancel" autofocus>Cancel</button>' +
                '<button type="button" class="ll-logout-yes">Log out</button>' +
            '</div>' +
        '</div>';
    document.body.appendChild(dialog);

    // 3. What to do if the person confirms (set when the card opens)
    var pending = null;

    function ask(action) {
        pending = action;
        dialog.showModal();
    }

    // A logout link opens the card instead of logging out straight away
    document.addEventListener('click', function (event) {
        var link = event.target.closest('a[href*="logout"]');
        if (!link) { return; }
        event.preventDefault();
        ask(function () { window.location.href = link.href; });
    });

    // A logout form button does the same
    document.addEventListener('submit', function (event) {
        var form = event.target;
        var action = form.getAttribute('action') || '';
        if (action.indexOf('logout') === -1) { return; }
        event.preventDefault();
        ask(function () { form.submit(); });
    });

    // 4. Buttons and ways to close the card
    dialog.querySelector('.ll-logout-cancel').addEventListener('click', function () {
        dialog.close();
    });

    dialog.querySelector('.ll-logout-x').addEventListener('click', function () {
        dialog.close();
    });

    dialog.querySelector('.ll-logout-yes').addEventListener('click', function () {
        var run = pending;
        dialog.close();
        if (run) { run(); }
    });

    // Clicking the dimmed area closes it (Esc is handled by the browser)
    dialog.addEventListener('click', function (event) {
        if (event.target === dialog) { dialog.close(); }
    });

    dialog.addEventListener('close', function () { pending = null; });
})();