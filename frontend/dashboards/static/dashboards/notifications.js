/* Loads saved LifeLink alerts for the signed-in user. */
(function () {
    'use strict';

    var toggle = document.getElementById('bell-toggle');
    var panel = document.getElementById('bell-panel');
    if (!toggle || !panel) return;

    var list = document.getElementById('bell-list');
    var empty = document.getElementById('bell-empty');
    var dot = document.getElementById('bell-dot');
    var footer = document.getElementById('bell-footer');
    var clearBtn = document.getElementById('bell-clear');
    var confirmBox = document.getElementById('bell-confirm');
    var notifications = [];
    var hasUnread = false;
    var feedUrl = toggle.dataset.feedUrl;
    var clearUrl = toggle.dataset.clearUrl;

    function csrfToken() {
        var meta = document.querySelector('meta[name="csrf-token"]');
        if (meta && meta.content) return meta.content;
        var match = document.cookie.match(/(?:^|; )csrftoken=([^;]*)/);
        return match ? decodeURIComponent(match[1]) : '';
    }

    function render() {
        list.textContent = '';
        notifications.forEach(function (item) {
            var li = document.createElement('li');
            var card = document.createElement('div');
            card.className = 'bell-card';
            var iconUrl = window.LifeLinkToast ? window.LifeLinkToast.icon(item.kind) : '';
            if (iconUrl) {
                var icon = document.createElement('img');
                icon.src = iconUrl;
                icon.alt = '';
                card.appendChild(icon);
            }
            var text = document.createElement('span');
            text.textContent = item.text;
            card.appendChild(text);
            li.appendChild(card);
            list.appendChild(li);
        });
        empty.hidden = notifications.length > 0;
        clearBtn.hidden = notifications.length === 0;
        dot.hidden = !hasUnread;
    }

    function loadNotifications(markRead) {
        var url = feedUrl + (markRead ? '?mark_read=1' : '');
        return fetch(url, { credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
            .then(function (response) {
                if (!response.ok) throw new Error('Could not load notifications.');
                return response.json();
            })
            .then(function (data) {
                notifications = data.notifications || [];
                hasUnread = markRead ? false : Boolean(data.has_unread);
                render();
            });
    }

    function showConfirm(on) {
        confirmBox.hidden = !on;
        footer.hidden = on;
    }

    function setOpen(open) {
        panel.hidden = !open;
        toggle.classList.toggle('is-active', open);
        toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        if (open) {
            loadNotifications(true).catch(function () {
                empty.textContent = 'Notifications could not be loaded. Please try again.';
                empty.hidden = false;
            });
        } else {
            showConfirm(false);
        }
    }

    toggle.addEventListener('click', function () { setOpen(panel.hidden); });
    document.getElementById('bell-close').addEventListener('click', function () { setOpen(false); });
    clearBtn.addEventListener('click', function () { showConfirm(true); });
    document.getElementById('bell-no').addEventListener('click', function () { showConfirm(false); });
    document.getElementById('bell-yes').addEventListener('click', function () {
        fetch(clearUrl, {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'X-CSRFToken': csrfToken(), 'Accept': 'application/json' }
        }).then(function (response) {
            if (!response.ok) throw new Error('Could not clear notifications.');
            notifications = [];
            hasUnread = false;
            showConfirm(false);
            render();
        }).catch(function () {
            showConfirm(false);
            empty.textContent = 'Notifications could not be cleared. Please try again.';
            empty.hidden = false;
        });
    });

    document.addEventListener('click', function (event) {
        if (!panel.hidden && !toggle.parentNode.contains(event.target)) setOpen(false);
    });
    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && !panel.hidden) setOpen(false);
    });

    render();
    loadNotifications(false).catch(function () { /* Keep the bell usable if the feed is unavailable. */ });
})();
