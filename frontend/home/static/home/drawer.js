// Settings drawer on the home page: open/close, plus the push notification toggle.
(function () {
    'use strict';

    var drawer = document.getElementById('home-drawer');
    var scrim = document.getElementById('drawer-scrim');
    var openBtn = document.getElementById('drawer-open');
    var closeBtn = document.getElementById('drawer-close');
    var notifBtn = document.getElementById('home-notif-btn');

    if (!drawer || !scrim || !openBtn || !closeBtn) { return; }

    function setOpen(isOpen) {
        drawer.classList.toggle('is-open', isOpen);
        scrim.classList.toggle('is-open', isOpen);
        openBtn.setAttribute('aria-expanded', String(isOpen));
    }

    openBtn.addEventListener('click', function () { setOpen(true); });
    closeBtn.addEventListener('click', function () { setOpen(false); });
    scrim.addEventListener('click', function () { setOpen(false); });
    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape') { setOpen(false); }
    });

    // Push notification toggle
    function getCookie(name) {
        var cookies = document.cookie.split(';');
        for (var i = 0; i < cookies.length; i++) {
            var cookie = cookies[i].trim();
            if (cookie.indexOf(name + '=') === 0) {
                return decodeURIComponent(cookie.substring(name.length + 1));
            }
        }
        return '';
    }

    if (notifBtn) {
        notifBtn.addEventListener('click', function () {
            notifBtn.disabled = true;

            fetch('/profile/toggle-notification/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCookie('csrftoken'),
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: JSON.stringify({})
            })
            .then(function (res) {
                if (!res.ok) { throw new Error('Toggle request failed'); }
                return res.json();
            })
            .then(function (data) {
                var enabled = Boolean(data.enabled);
                notifBtn.textContent = enabled ? 'Enabled' : 'Disabled';
                notifBtn.classList.toggle('is-enabled', enabled);
                notifBtn.classList.toggle('is-disabled', !enabled);
            })
            .catch(function (err) {
                console.error('Push notification toggle error:', err);
            })
            .then(function () {
                notifBtn.disabled = false;
            });
        });
    }
})();