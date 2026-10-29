/* LifeLink account pages: the eye icon on the login and create-password cards
   switches the password fields between hidden and visible. */
(function () {
    'use strict';

    var HIDDEN_LABEL = 'Show password';
    var VISIBLE_LABEL = 'Hide password';

    function toggle(eye, fields) {
        var show = !eye.classList.contains('is-visible');
        fields.forEach(function (field) {
            field.type = show ? 'text' : 'password';
        });
        eye.classList.toggle('is-visible', show);
        eye.setAttribute('aria-pressed', show ? 'true' : 'false');
        eye.setAttribute('aria-label', show ? VISIBLE_LABEL : HIDDEN_LABEL);
    }

    document.querySelectorAll('.eye').forEach(function (eye) {
        var form = eye.closest('form');
        if (!form) { return; }

        // The fields are tagged because a field stops matching
        // input[type="password"] once it is shown as text.
        var fields = Array.prototype.slice.call(
            form.querySelectorAll('input[type="password"]')
        );
        if (!fields.length) { return; }
        fields.forEach(function (field) {
            field.setAttribute('data-password-field', '');
        });

        eye.setAttribute('role', 'button');
        eye.setAttribute('tabindex', '0');
        eye.setAttribute('aria-pressed', 'false');
        eye.setAttribute('aria-label', HIDDEN_LABEL);

        eye.addEventListener('click', function () {
            toggle(eye, fields);
        });
        eye.addEventListener('keydown', function (event) {
            if (event.key === 'Enter' || event.key === ' ' || event.key === 'Spacebar') {
                event.preventDefault();
                toggle(eye, fields);
            }
        });
    });
})();
