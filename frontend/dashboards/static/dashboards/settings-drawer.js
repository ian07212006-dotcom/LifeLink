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
                if (window.LifeLinkNotify) window.LifeLinkNotify('Notifications ' + (enabled ? 'enabled' : 'disabled') + '.', 'success');
            })
            .catch(function (err) {
                console.error('Push notification toggle error:', err);
                notifBtn.disabled = false;
                if (window.LifeLinkNotify) window.LifeLinkNotify('Could not update notification settings. Please try again.', 'error');
            });
        });
    }
    function getCsrfToken() {
        var drawerToken = document.querySelector('#drawer-csrf-holder input[name="csrfmiddlewaretoken"]');
        if (drawerToken && drawerToken.value) return drawerToken.value;
        var cookieToken = getCookie('csrftoken');
        if (cookieToken) return cookieToken;
        var anyToken = document.querySelector('input[name="csrfmiddlewaretoken"]');
        return anyToken ? anyToken.value : '';
    }

    // Availability toggle persistence via AJAX (new card design)
    var availToggle = document.getElementById('availability-toggle');
    var availPill   = document.getElementById('drawer-availability-status');
    var availLabel  = document.getElementById('avail-label');
    var availError  = document.getElementById('avail-error-msg');
    var isAvailUpdating = false;

    if (availToggle) {
        availToggle.addEventListener('change', function () {
            if (isAvailUpdating) {
                availToggle.checked = !availToggle.checked;
                return;
            }
            isAvailUpdating = true;

            var csrfToken = getCsrfToken();
            var isOnline = availToggle.checked;

            if (availError) availError.hidden = true;

            // Instantly update UI before server confirms
            _applyAvailUI(isOnline);

            availToggle.disabled = true;
            fetch('/profile/toggle-availability/', {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                    'X-CSRFToken': csrfToken,
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: 'status=' + encodeURIComponent(isOnline ? 'available' : 'unavailable')
            })
            .then(function (res) {
                if (!res.ok) throw new Error('Availability toggle failed: ' + res.status);
                return res.json();
            })
            .then(function (data) {
                if (!data || !data.success) {
                    throw new Error((data && data.error) || 'Availability toggle failed');
                }
                var online = Boolean(data.is_online);
                // Sync with server truth
                availToggle.checked = online;
                _applyAvailUI(online);
            })
            .catch(function (err) {
                console.error('Availability toggle error:', err);
                // Revert to previous state on error
                availToggle.checked = !isOnline;
                _applyAvailUI(!isOnline);
                if (availError) {
                    availError.textContent = 'Unable to update availability. Please try again.';
                    availError.hidden = false;
                }
                if (typeof window.showToast === 'function') {
                    window.showToast('Unable to update availability. Please try again.', 'error');
                }
            })
            .finally(function () {
                isAvailUpdating = false;
                availToggle.disabled = false;
            });
        });
    }

    function _applyAvailUI(online) {
        if (!availPill) return;
        if (online) {
            availPill.className = 'avail-status-pill avail-online';
            if (availLabel) availLabel.textContent = 'Online';
        } else {
            availPill.className = 'avail-status-pill avail-offline';
            if (availLabel) availLabel.textContent = 'Offline';
        }
    }
})();
