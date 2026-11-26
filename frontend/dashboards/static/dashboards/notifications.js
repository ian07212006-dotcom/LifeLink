/* LifeLink notification bell: opens the list, clears it, closes on X / outside click / Esc.
   The cards are sample data until the backend is connected. */
(function () {
    'use strict';

    var toggle = document.getElementById('bell-toggle');
    var panel = document.getElementById('bell-panel');
    if (!toggle || !panel) { return; }

    var list = document.getElementById('bell-list');
    var empty = document.getElementById('bell-empty');
    var dot = document.getElementById('bell-dot');
    var footer = document.getElementById('bell-footer');
    var clearBtn = document.getElementById('bell-clear');
    var confirmBox = document.getElementById('bell-confirm');

    // Sample data: kind picks the icon (see ICON_FILES in toast.js)
    var notifications = [
        { kind: 'success', text: 'An SMS notification has been sent to the requester' },
        { kind: 'request', text: '"Name" requested for a blood' },
        { kind: 'complete', text: 'Blood donation has been completed' },
        { kind: 'declined', text: '"Name" declined your request' }
    ];
    var hasUnread = notifications.length > 0;

    // Draws the cards, the empty message and the red dot
    function render() {
        list.textContent = '';
        notifications.forEach(function (item) {
            var li = document.createElement('li');
            var card = document.createElement('button');
            card.type = 'button';
            card.className = 'bell-card';

            var url = window.LifeLinkToast ? window.LifeLinkToast.icon(item.kind) : '';
            if (url) {
                var icon = document.createElement('img');
                icon.src = url;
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

    // Swaps the footer for the Yes / No question (or back)
    function showConfirm(on) {
        confirmBox.hidden = !on;
        footer.hidden = on;
    }

    // Opens or closes the panel; opening marks everything as read
    function setOpen(open) {
        panel.hidden = !open;
        toggle.classList.toggle('is-active', open);
        toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        if (open) {
            hasUnread = false;
            dot.hidden = true;
        } else {
            showConfirm(false);
        }
    }

    toggle.addEventListener('click', function () { setOpen(panel.hidden); });
    document.getElementById('bell-close').addEventListener('click', function () { setOpen(false); });
    clearBtn.addEventListener('click', function () { showConfirm(true); });
    document.getElementById('bell-no').addEventListener('click', function () { showConfirm(false); });
    document.getElementById('bell-yes').addEventListener('click', function () {
        notifications = [];
        hasUnread = false;
        showConfirm(false);
        render();
    });

    document.addEventListener('click', function (event) {
        if (!panel.hidden && !toggle.parentNode.contains(event.target)) { setOpen(false); }
    });
    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && !panel.hidden) { setOpen(false); }
    });

    render();
})();