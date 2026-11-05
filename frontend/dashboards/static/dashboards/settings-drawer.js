/* ==========================================================================
   LifeLink — Settings Drawer, Dynamic Navigation & Push Notification Toggle
   ========================================================================== */
(function () {
    'use strict';

    function getCookie(name) {
        var cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            var cookies = document.cookie.split(';');
            for (var i = 0; i < cookies.length; i++) {
                var cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }

    var drawer = document.getElementById('settings-drawer');
    var scrim = document.getElementById('settings-scrim');
    var openBtn = document.getElementById('drawer-open') || document.getElementById('menu-toggle');
    var closeBtn = document.getElementById('settings-close');
    var notifBtn = document.getElementById('push-notif-toggle');
    var navBtn = document.getElementById('drawer-nav-btn');

    // Dynamic Navigation Button sync based on current URL path
    if (navBtn) {
        var isProfile = window.location.pathname.indexOf('/profile') !== -1;
        if (isProfile) {
            navBtn.textContent = 'Dashboard';
            var isDonor = document.title && document.title.toLowerCase().indexOf('donor') !== -1;
            navBtn.href = isDonor ? '/donor/' : '/requester/';
        } else {
            navBtn.textContent = 'Account Details';
            navBtn.href = '/profile/';
        }
    }

    function setDrawerOpen(isOpen) {
        if (!drawer || !scrim) return;
        drawer.classList.toggle('is-open', isOpen);
        scrim.classList.toggle('is-open', isOpen);
        if (openBtn) {
            openBtn.setAttribute('aria-expanded', String(isOpen));
        }
        document.body.style.overflow = isOpen ? 'hidden' : '';
    }

    if (openBtn) {
        openBtn.addEventListener('click', function (e) {
            e.preventDefault();
            e.stopPropagation();
            setDrawerOpen(true);
        });
    }

    if (closeBtn) {
        closeBtn.addEventListener('click', function (e) {
            e.preventDefault();
            setDrawerOpen(false);
        });
    }

    if (scrim) {
        scrim.addEventListener('click', function () {
            setDrawerOpen(false);
        });
    }

    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && drawer && drawer.classList.contains('is-open')) {
            setDrawerOpen(false);
        }
    });

    // Push notification toggle persistence via AJAX
    if (notifBtn) {
        notifBtn.addEventListener('click', function () {
            var csrfToken = getCookie('csrftoken') || (document.querySelector('input[name="csrfmiddlewaretoken"]') ? document.querySelector('input[name="csrfmiddlewaretoken"]').value : '');
            
            notifBtn.disabled = true;
            fetch('/profile/toggle-notification/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken,
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: JSON.stringify({})
            })
            .then(function (res) {
                if (!res.ok) throw new Error('Toggle request failed');
                return res.json();
            })
            .then(function (data) {
                notifBtn.disabled = false;
                var enabled = Boolean(data.enabled);
                notifBtn.textContent = enabled ? 'Enabled' : 'Disabled';
                notifBtn.classList.toggle('is-enabled', enabled);
                notifBtn.classList.toggle('is-disabled', !enabled);
                notifBtn.setAttribute('data-enabled', String(enabled));
            })
            .catch(function (err) {
                console.error('Push notification toggle error:', err);
                notifBtn.disabled = false;
            });
        });
    }
})();
