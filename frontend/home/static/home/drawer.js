// Settings drawer on the post-login home page: the burger opens it, and the
// close burger, the dimmed layer, or the Escape key close it.
(function () {
    'use strict';

    var drawer = document.getElementById('home-drawer');
    var scrim = document.getElementById('drawer-scrim');
    var openBtn = document.getElementById('drawer-open');
    var closeBtn = document.getElementById('drawer-close');

    // Stop quietly if the page does not contain the drawer markup.
    if (!drawer || !scrim || !openBtn || !closeBtn) { return; }

    function setOpen(isOpen) {
        drawer.classList.toggle('is-open', isOpen);
        scrim.classList.toggle('is-open', isOpen);
        openBtn.setAttribute('aria-expanded', isOpen);
    }

    openBtn.addEventListener('click', function () { setOpen(true); });
    closeBtn.addEventListener('click', function () { setOpen(false); });
    scrim.addEventListener('click', function () { setOpen(false); });
    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape') { setOpen(false); }
    });
})();