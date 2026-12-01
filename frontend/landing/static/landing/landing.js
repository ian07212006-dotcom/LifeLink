/* LifeLink landing page: menu, scroll effects, the How It Works tour,
   and the glow on the six points. */
(function () {
    'use strict';

    var header = document.querySelector('.nav');
    var toggle = document.getElementById('nav-toggle');
    var links = document.getElementById('nav-links');
    var toTop = document.getElementById('to-top');
    var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    // 1. Mobile menu
    function setMenu(open) {
        links.classList.toggle('is-open', open);
        toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        toggle.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
    }

    toggle.addEventListener('click', function () {
        setMenu(!links.classList.contains('is-open'));
    });

    links.addEventListener('click', function (event) {
        if (event.target.tagName === 'A') { setMenu(false); }
    });

    document.addEventListener('click', function (event) {
        if (!header.contains(event.target)) { setMenu(false); }
    });

    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape') { setMenu(false); }
    });

    // 2. Header and back-to-top button
    function onScroll() {
        var y = window.scrollY;
        header.classList.toggle('is-scrolled', y > 8);
        // 0 at the very top, 1 after 140px of scrolling. The header styles follow this number.
        header.style.setProperty('--p', Math.min(y / 140, 1).toFixed(3));
        toTop.hidden = y < 600;
    }

    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();

    toTop.addEventListener('click', function () {
        window.scrollTo({ top: 0, behavior: reduceMotion ? 'auto' : 'smooth' });
    });

    // 3. Highlight the menu link of the section on screen
    var navAnchors = Array.prototype.slice.call(links.querySelectorAll('a'));
    var spiedSections = navAnchors
        .map(function (anchor) { return document.querySelector(anchor.getAttribute('href')); })
        .filter(Boolean);
    var hero = document.getElementById('home');
    if (hero) { spiedSections.push(hero); }

    if ('IntersectionObserver' in window) {
        var spy = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (!entry.isIntersecting) { return; }
                navAnchors.forEach(function (anchor) {
                    anchor.classList.toggle(
                        'is-active',
                        anchor.getAttribute('href') === '#' + entry.target.id
                    );
                });
            });
        }, { rootMargin: '-45% 0px -50% 0px' });

        spiedSections.forEach(function (section) { spy.observe(section); });
    }

    // 4. Fade elements in as they scroll into view
    var revealEls = document.querySelectorAll('[data-reveal]');
    if ('IntersectionObserver' in window && !reduceMotion) {
        var reveal = new IntersectionObserver(function (entries, observer) {
            entries.forEach(function (entry) {
                if (entry.isIntersecting) {
                    entry.target.classList.add('is-visible');
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.15 });

        revealEls.forEach(function (el) { reveal.observe(el); });
    } else {
        revealEls.forEach(function (el) { el.classList.add('is-visible'); });
    }

    // 5. Tabs helper, used by the How It Works steps.
    // Clicking a tab or using the arrow keys opens it; only the open tab is in the tab order.
    function setupTabs(tabs) {
        function select(tab, moveFocus) {
            tabs.forEach(function (item) {
                var selected = item === tab;
                item.setAttribute('aria-selected', selected ? 'true' : 'false');
                item.tabIndex = selected ? 0 : -1;
                document.getElementById(item.getAttribute('aria-controls')).hidden = !selected;
            });
            if (moveFocus) { tab.focus(); }
        }

        tabs.forEach(function (tab, index) {
            tab.addEventListener('click', function () {
                select(tab, false);
            });

            tab.addEventListener('keydown', function (event) {
                var next = null;
                if (event.key === 'ArrowRight' || event.key === 'ArrowDown') { next = tabs[(index + 1) % tabs.length]; }
                if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') { next = tabs[(index - 1 + tabs.length) % tabs.length]; }
                if (event.key === 'Home') { next = tabs[0]; }
                if (event.key === 'End') { next = tabs[tabs.length - 1]; }
                if (next) {
                    event.preventDefault();
                    select(next, true);
                }
            });
        });

        return select;
    }

    // 6. How it works: the steps move on by themselves every 4 seconds.
    // The progress bar is a CSS animation. When it ends, the next step opens.
    // Clicking a step opens it and restarts the bar from zero.
    var flow = document.getElementById('flow');
    if (flow) {
        var flowTabs = Array.prototype.slice.call(flow.querySelectorAll('[role="tab"]'));
        var selectFlow = setupTabs(flowTabs);

        if (!reduceMotion) {
            flow.classList.add('is-autoplay');

            flow.addEventListener('animationend', function (event) {
                if (event.animationName !== 'flow-fill') { return; }
                var current = flowTabs.filter(function (tab) {
                    return tab.getAttribute('aria-selected') === 'true';
                })[0];
                selectFlow(flowTabs[(flowTabs.indexOf(current) + 1) % flowTabs.length], false);
            });

            // Pause the bar while this section is off screen
            if ('IntersectionObserver' in window) {
                new IntersectionObserver(function (entries) {
                    flow.classList.toggle('is-offscreen', !entries[0].isIntersecting);
                }, { threshold: 0.35 }).observe(flow);
            }
        }
    }

    // 7. Role details use the same accessible tab behavior as the How It Works tour.
    var roleTabs = Array.prototype.slice.call(document.querySelectorAll('.role-tabs [role="tab"]'));
    if (roleTabs.length) {
        setupTabs(roleTabs);
    }

    // 8. Six points: the soft glow follows the cursor inside each point
    document.querySelectorAll('.feature').forEach(function (point) {
        point.addEventListener('pointermove', function (event) {
            var box = point.getBoundingClientRect();
            point.style.setProperty('--mx', (event.clientX - box.left) + 'px');
            point.style.setProperty('--my', (event.clientY - box.top) + 'px');
        });
    });
})();
