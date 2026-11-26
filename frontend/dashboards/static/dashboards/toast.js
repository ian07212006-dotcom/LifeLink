/* LifeLink: small notice cards (like "SMS notification has been sent to possible donor/s").

   What the person sees:
     - A white card with an icon and a short message, top-right under the header.
     - A thin bar along the bottom fills over 3 seconds, then the card fades away.

   Two ways a card appears:
     1. Messages from the server (Django) are already on the page. This file dresses them up
        and removes them after 3 seconds.
     2. Other scripts can call LifeLinkToast.show('text', 'success') for an instant card,
        or LifeLinkToast.showAfterReload('text', 'success') to show a card after the page reloads.
   The kind can be: success, error, warning, info. */
(function () {
    'use strict';

        var SHOW_FOR = 3000;   // how long a card stays (ms)
    var FADE_TIME = 300;   // fade-out length (ms)
    var SAVED_KEY = 'lifelink-toast';

    // The img/ folder, found from this script's own address (no Django tag needed)
    var IMG_PATH = document.currentScript.src.replace(/[^/]*$/, '') + 'img/';

    // Your icon files, one per kind
        var ICON_FILES = {
        success: 'accept.png',
        declined: 'declined.png',
        request: 'BloodRequest.png',
        complete: 'DonationComplete.png'
    };

    // Simple drawings for kinds without an icon file
    var ICONS = {
        error: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.5h.01"/>',
        warning: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.5h.01"/>',
        info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 7.5h.01"/>'
    };

    // Finds the box that holds the cards, or creates it
    function getStack() {
        var stack = document.querySelector('.flash-stack');
        if (!stack) {
            stack = document.createElement('div');
            stack.className = 'flash-stack';
            stack.setAttribute('role', 'status');
            stack.setAttribute('aria-live', 'polite');
            document.body.appendChild(stack);
        }
        return stack;
    }

        // Fills a card with its icon and text
    function fill(card, kind, text) {
        var type = (ICON_FILES[kind] || ICONS[kind]) ? kind : 'info';
        card.className = 'flash flash-' + type;
        card.textContent = '';

        var icon = document.createElement('span');
        icon.className = 'flash-icon';
        icon.setAttribute('aria-hidden', 'true');
        icon.innerHTML = ICON_FILES[type]
            ? '<img src="' + IMG_PATH + ICON_FILES[type] + '" alt="">'
            : '<svg viewBox="0 0 24 24">' + ICONS[type] + '</svg>';

        var label = document.createElement('span');
        label.className = 'flash-text';
        label.textContent = text;

        card.appendChild(icon);
        card.appendChild(label);
    }

    // Fades the card away after 3 seconds
    function removeLater(card) {
        setTimeout(function () {
            card.classList.add('is-leaving');
            setTimeout(function () { card.remove(); }, FADE_TIME);
        }, SHOW_FOR);
    }

    function show(text, kind) {
        var card = document.createElement('p');
        fill(card, kind, text);
        getStack().appendChild(card);
        removeLater(card);
    }

    // Remembers a card for the next page load (used right before a reload)
    function showAfterReload(text, kind) {
        try {
            sessionStorage.setItem(SAVED_KEY, JSON.stringify({ text: text, kind: kind }));
        } catch (error) { /* storage unavailable: the card is simply skipped */ }
    }

        // Address of the icon file for a kind ('' if it has none)
    function iconUrl(kind) {
        return ICON_FILES[kind] ? IMG_PATH + ICON_FILES[kind] : '';
    }

    window.LifeLinkToast = { show: show, showAfterReload: showAfterReload, icon: iconUrl };

    // 1. Messages that came from the server
    document.querySelectorAll('.flash-stack .flash').forEach(function (card) {
        var match = card.className.match(/flash-(success|error|warning|info)/);
        fill(card, match ? match[1] : 'info', card.textContent.trim());
        removeLater(card);
    });

    // 2. A card saved before the last reload
    try {
        var saved = sessionStorage.getItem(SAVED_KEY);
        if (saved) {
            sessionStorage.removeItem(SAVED_KEY);
            var note = JSON.parse(saved);
            show(note.text, note.kind);
        }
    } catch (error) { /* nothing saved */ }
})();