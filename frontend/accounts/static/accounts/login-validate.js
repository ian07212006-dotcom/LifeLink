/* Login form validation: messages appear under the field, the card keeps its size,
   and a refresh after a failed login does not resend the form. */
(function () {
    'use strict';

    var form = document.getElementById('login-form');
    if (!form) { return; }

    var username = form.elements.username;
    var password = form.elements.password;
    var usernameMsg = document.getElementById('username-msg');
    var passwordMsg = document.getElementById('password-msg');

    function setError(input, messageEl, text) {
        messageEl.textContent = text;
        input.classList.add('is-invalid');
        input.setAttribute('aria-invalid', 'true');
    }

    function clearError(input, messageEl) {
        messageEl.textContent = '';
        input.classList.remove('is-invalid');
        input.removeAttribute('aria-invalid');
    }

    function clearAll() {
        clearError(username, usernameMsg);
        clearError(password, passwordMsg);
    }

    form.addEventListener('submit', function (event) {
        clearAll();

        var firstInvalid = null;
        if (!username.value.trim()) {
            setError(username, usernameMsg, 'Enter your email or username');
            firstInvalid = username;
        }
        if (!password.value) {
            setError(password, passwordMsg, 'Enter your password');
            firstInvalid = firstInvalid || password;
        }

        if (firstInvalid) {
            event.preventDefault();
            firstInvalid.focus();
        }
    });

    // Typing clears a field's message. A wrong-login message covers both fields,
    // so it clears both at once.
    [username, password].forEach(function (input) {
        input.addEventListener('input', function () {
            if (form.hasAttribute('data-server-error')) {
                form.removeAttribute('data-server-error');
                clearAll();
            } else {
                clearError(input, input === username ? usernameMsg : passwordMsg);
            }
        });
    });

    if (form.hasAttribute('data-server-error')) {
        password.focus();
    }

    // A failed login is the result of a POST. Replacing the history entry means a
    // refresh loads a clean login page instead of resending the form.
    if (window.history.replaceState) {
        window.history.replaceState(null, '', window.location.href);
    }
})();