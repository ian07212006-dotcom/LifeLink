(function () {
    'use strict';

    function getStack() {
        var stack = document.getElementById('lifelink-notifications');
        var isHomePage = Boolean(document.querySelector('.home-main'));
        var isLandingPage = Boolean(document.querySelector('.hero'));
        if (!stack) {
            stack = document.createElement('div');
            stack.id = 'lifelink-notifications';
            stack.className = isHomePage ? 'home-alerts' : (isLandingPage ? 'landing-alerts' : 'flash-stack');
            stack.setAttribute('role', 'status');
            stack.setAttribute('aria-live', 'polite');
            document.body.appendChild(stack);
        }
        if (isHomePage || stack.classList.contains('home-alerts')) {
            stack.classList.add('home-alerts');
            Object.assign(stack.style, {
                position: 'fixed', top: '84px', right: '20px', zIndex: '2000',
                display: 'flex', flexDirection: 'column', gap: '8px', width: 'min(360px, 88vw)'
            });
        }
        return stack;
    }

    function dismiss(element) {
        if (!element || element.dataset.dismissing === 'true') return;
        element.dataset.dismissing = 'true';
        element.style.transition = 'opacity 250ms ease, transform 250ms ease';
        element.style.opacity = '0';
        element.style.transform = 'translateY(-6px)';
        window.setTimeout(function () { element.remove(); }, 260);
    }

    function scheduleDismiss(element) {
        window.setTimeout(function () { dismiss(element); }, 4500);
    }

    document.addEventListener('DOMContentLoaded', function () {
        var stack = document.querySelector('.home-alerts');
        if (stack) getStack();
        document.querySelectorAll('[data-autohide-notification]').forEach(scheduleDismiss);
    });

    window.LifeLinkNotify = function (message, kind) {
        var stack = getStack();
        var item = document.createElement('div');
        item.className = stack.classList.contains('home-alerts') ? 'home-alert' :
            (stack.classList.contains('landing-alerts') ? 'landing-alert' : 'flash flash-' + (kind || 'info'));
        item.setAttribute('role', 'status');
        item.textContent = message;
        item.dataset.autohideNotification = 'true';
        stack.appendChild(item);
        scheduleDismiss(item);
    };
})();
