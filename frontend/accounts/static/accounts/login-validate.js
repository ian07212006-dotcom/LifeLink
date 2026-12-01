(function () {
    'use strict';

    var form = document.getElementById('login-form');
    if (!form) { return; }

    var username = form.elements.username;
    var password = form.elements.password;
    var authMsg = document.getElementById('auth-msg');
    var submitBtn = document.getElementById('btn-login');

    function setInvalid(input) {
        if (input) {
            input.classList.add('is-invalid');
            input.setAttribute('aria-invalid', 'true');
        }
    }

    function clearInvalid(input) {
        if (input) {
            input.classList.remove('is-invalid');
            input.removeAttribute('aria-invalid');
        }
    }

    function clearAuthMsg() {
        if (authMsg) {
            authMsg.classList.remove('is-visible');
        }
    }

    form.addEventListener('submit', function (event) {
        var hasEmpty = false;
        var firstInvalid = null;

        // Reset previous empty highlights
        clearInvalid(username);
        clearInvalid(password);

        // Required fields validation: highlight empty field with red border only
        if (!username.value.trim()) {
            setInvalid(username);
            hasEmpty = true;
            firstInvalid = username;
        }

        if (!password.value) {
            setInvalid(password);
            hasEmpty = true;
            firstInvalid = firstInvalid || password;
        }

        if (hasEmpty) {
            event.preventDefault();
            clearAuthMsg();
            if (firstInvalid) {
                firstInvalid.focus();
            }
            if (submitBtn) {
                submitBtn.classList.remove('is-loading');
                submitBtn.disabled = false;
            }
        } else {
            if (submitBtn) {
                submitBtn.classList.add('is-loading');
            }
        }
    });

    // As soon as the user starts typing or corrects the input, remove the red border immediately once the field becomes valid
    if (username) {
        username.addEventListener('input', function () {
            if (username.value.trim()) {
                clearInvalid(username);
            }
            clearAuthMsg();
        });
    }

    if (password) {
        password.addEventListener('input', function () {
            if (password.value) {
                clearInvalid(password);
            }
            clearAuthMsg();
        });
    }

    if (window.history.replaceState) {
        window.history.replaceState(null, '', window.location.href);
    }
})();
