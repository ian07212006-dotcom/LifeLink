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

    var form = document.getElementById('change-password-form');
    var emailInput = document.getElementById('id_email');
    var newPwdInput = document.getElementById('id_new_password');
    var confirmPwdInput = document.getElementById('id_confirm_password');
    var codeInput = document.getElementById('id_code');
    var getCodeBtn = document.getElementById('btn-get-code');
    var clientError = document.getElementById('client-error');
    var clientSuccess = document.getElementById('client-success');
    var instructionText = document.getElementById('instruction-text');

    function showError(msg) {
        if (clientError) {
            clientError.textContent = msg;
            clientError.style.display = 'block';
        }
        if (clientSuccess) {
            clientSuccess.style.display = 'none';
        }
    }

    function showSuccess(msg) {
        if (clientSuccess) {
            clientSuccess.textContent = msg;
            clientSuccess.style.display = 'block';
        }
        if (clientError) {
            clientError.style.display = 'none';
        }
    }

    var countdownInterval = null;

    function startCooldown(seconds) {
        if (!getCodeBtn) return;
        var remaining = seconds;
        getCodeBtn.disabled = true;
        getCodeBtn.classList.add('is-disabled');
        getCodeBtn.textContent = 'Resend in ' + remaining + 's';

        clearInterval(countdownInterval);
        countdownInterval = setInterval(function () {
            remaining--;
            if (remaining <= 0) {
                clearInterval(countdownInterval);
                getCodeBtn.disabled = false;
                getCodeBtn.classList.remove('is-disabled');
                getCodeBtn.textContent = 'Get Code';
            } else {
                getCodeBtn.textContent = 'Resend in ' + remaining + 's';
            }
        }, 1000);
    }

    if (getCodeBtn && emailInput) {
        getCodeBtn.addEventListener('click', function () {
            var email = emailInput.value.trim();
            if (!email) {
                showError('Please enter your email address first.');
                emailInput.focus();
                return;
            }
            // Basic email validation regex
            var emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
            if (!emailPattern.test(email)) {
                showError('Please enter a valid email address.');
                emailInput.focus();
                return;
            }

            getCodeBtn.disabled = true;
            getCodeBtn.textContent = 'Sending...';

            var csrfToken = getCookie('csrftoken') || (form ? (form.querySelector('input[name="csrfmiddlewaretoken"]') || {}).value : '');

            fetch('/api/send-reset-code/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                    'X-CSRFToken': csrfToken
                },
                body: 'email=' + encodeURIComponent(email)
            })
            .then(function (res) {
                return res.json().then(function (data) {
                    return { status: res.status, ok: res.ok, data: data };
                });
            })
            .then(function (result) {
                if (result.ok && result.data.success) {
                    showSuccess(result.data.message || "We've sent a 4-digit verification code to your email.");
                    if (instructionText) {
                        instructionText.classList.add('highlight');
                    }
                    startCooldown(60);
                } else {
                    var errMsg = (result.data && result.data.error) ? result.data.error : 'Failed to send verification code.';
                    showError(errMsg);
                    if (result.data && result.data.cooldown) {
                        startCooldown(result.data.cooldown);
                    } else {
                        getCodeBtn.disabled = false;
                        getCodeBtn.textContent = 'Get Code';
                    }
                }
            })
            .catch(function (err) {
                showError('Network error while requesting code. Please check your connection.');
                getCodeBtn.disabled = false;
                getCodeBtn.textContent = 'Get Code';
            });
        });
    }

    if (form) {
        form.addEventListener('submit', function (e) {
            var newPwd = newPwdInput ? newPwdInput.value : '';
            var confirmPwd = confirmPwdInput ? confirmPwdInput.value : '';
            var code = codeInput ? codeInput.value.trim() : '';
            var email = emailInput ? emailInput.value.trim() : '';

            if (!email) {
                e.preventDefault();
                showError('Please enter your email address.');
                return;
            }

            if (!newPwd) {
                e.preventDefault();
                showError('Please enter a new password.');
                return;
            }

            if (newPwd.length < 8) {
                e.preventDefault();
                showError('Password must be at least 8 characters.');
                return;
            }

            if (newPwd !== confirmPwd) {
                e.preventDefault();
                showError('Passwords do not match.');
                return;
            }

            if (!code || !/^\d{4}$/.test(code)) {
                e.preventDefault();
                showError('Please enter the 4-digit verification code received in your email.');
                return;
            }
        });
    }
})();

