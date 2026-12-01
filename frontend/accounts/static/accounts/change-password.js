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
    var instructionText = document.getElementById('instruction-text');
    var pwdRequirements = document.getElementById('pwd-requirements');
    var submitBtn = document.getElementById('btn-save');

    var INITIAL_HELPER_TEXT = "We'll send a verification code to your email.";
    var SUCCESS_HELPER_TEXT = "✓ Verification code sent to your email.";
    var ERROR_SEND_FAILED_TEXT = "✕ Unable to send the verification code. Please try again.";
    var ERROR_NOT_FOUND_TEXT = "✕ No account was found with this email address.";

    var countdownInterval = null;
    var hasRequestedCode = false;

    // Helper text updater with smooth fade transition
    function updateHelperText(text, state) {
        if (!instructionText) return;
        instructionText.classList.add('is-fading');
        setTimeout(function () {
            instructionText.textContent = text;
            instructionText.classList.remove('success-state', 'error-state');
            if (state === 'success') {
                instructionText.classList.add('success-state');
            } else if (state === 'error') {
                instructionText.classList.add('error-state');
            }
            instructionText.classList.remove('is-fading');
        }, 150);
    }

    // Countdown timer:
    // Changes button to "Resend (60s)", updates each second to "Resend (59s)"...
    // Disables button during countdown.
    // When reaching zero, permanently changes button to "Resend Code" and re-enables.
    function startCooldown(seconds) {
        if (!getCodeBtn) return;
        var remaining = (typeof seconds === 'number' && seconds > 0) ? seconds : 60;
        getCodeBtn.disabled = true;
        getCodeBtn.classList.add('is-disabled');
        getCodeBtn.textContent = 'Resend (' + remaining + 's)';

        clearInterval(countdownInterval);
        countdownInterval = setInterval(function () {
            remaining--;
            if (remaining <= 0) {
                clearInterval(countdownInterval);
                getCodeBtn.disabled = false;
                getCodeBtn.classList.remove('is-disabled');
                getCodeBtn.textContent = 'Resend Code';
            } else {
                getCodeBtn.textContent = 'Resend (' + remaining + 's)';
            }
        }, 1000);
    }

    // Dynamic password requirements while typing
    if (newPwdInput && pwdRequirements) {
        newPwdInput.addEventListener('input', function () {
            var val = newPwdInput.value;
            if (!val) {
                pwdRequirements.textContent = 'Must be at least 8 characters long';
                pwdRequirements.className = 'pwd-requirements';
            } else if (val.length < 8) {
                pwdRequirements.textContent = 'Must be at least 8 characters long (' + val.length + '/8)';
                pwdRequirements.className = 'pwd-requirements invalid';
            } else {
                pwdRequirements.textContent = '✓ Meets password requirement (8+ characters)';
                pwdRequirements.className = 'pwd-requirements valid';
            }
        });
    }

    // Automatic verification code validation when 4 digits entered
    if (codeInput) {
        codeInput.addEventListener('input', function () {
            var code = codeInput.value.replace(/\D/g, '').slice(0, 4);
            codeInput.value = code;

            if (code.length === 4) {
                var email = emailInput ? emailInput.value.trim() : '';
                if (!email) {
                    updateHelperText('✕ Please enter your registered email address first.', 'error');
                    if (emailInput) emailInput.focus();
                    return;
                }

                var csrfToken = getCookie('csrftoken') || (form ? (form.querySelector('input[name="csrfmiddlewaretoken"]') || {}).value : '');

                fetch('/api/validate-reset-code/', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/x-www-form-urlencoded',
                        'X-CSRFToken': csrfToken
                    },
                    body: 'email=' + encodeURIComponent(email) + '&code=' + encodeURIComponent(code)
                })
                .then(function (res) { return res.json(); })
                .then(function (data) {
                    if (data.success) {
                        codeInput.classList.remove('is-invalid');
                        codeInput.classList.add('is-valid');
                        updateHelperText('✓ ' + (data.message || 'Verification code verified successfully!'), 'success');
                    } else {
                        codeInput.classList.remove('is-valid');
                        codeInput.classList.add('is-invalid');
                        updateHelperText('✕ ' + (data.error || 'Invalid verification code.'), 'error');
                    }
                })
                .catch(function () {
                    // Fail gracefully on network glitch
                });
            } else {
                codeInput.classList.remove('is-valid', 'is-invalid');
                if (instructionText && !hasRequestedCode) {
                    updateHelperText(INITIAL_HELPER_TEXT, 'neutral');
                } else if (instructionText && hasRequestedCode) {
                    updateHelperText(SUCCESS_HELPER_TEXT, 'success');
                }
            }
        });
    }

    // Send Code button action
    if (getCodeBtn && emailInput) {
        getCodeBtn.addEventListener('click', function () {
            var email = emailInput.value.trim();
            if (!email) {
                updateHelperText('✕ Please enter your registered email address first.', 'error');
                emailInput.focus();
                return;
            }
            var emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
            if (!emailPattern.test(email)) {
                updateHelperText('✕ Please enter a valid email address.', 'error');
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
                if (result.ok && result.data && result.data.success) {
                    hasRequestedCode = true;
                    // Successful send:
                    // 1. Replace helper text with "✓ Verification code sent to your email." (soft green, smooth fade)
                    updateHelperText(SUCCESS_HELPER_TEXT, 'success');

                    // 2. Immediately change button text to "Resend (60s)" and start countdown
                    var cd = (typeof result.data.cooldown === 'number') ? result.data.cooldown : 60;
                    startCooldown(cd);
                } else {
                    // Check if email does not exist in the database (404 status)
                    if (result.status === 404 || (result.data && result.data.error_type === 'not_found')) {
                        // Display helper text: ✕ No account was found with this email address. (soft error red)
                        updateHelperText(ERROR_NOT_FOUND_TEXT, 'error');
                        // Do not start countdown. Re-enable button with appropriate label.
                        getCodeBtn.disabled = false;
                        getCodeBtn.classList.remove('is-disabled');
                        getCodeBtn.textContent = hasRequestedCode ? 'Resend Code' : 'Send Code';
                    } else if (result.status === 429 && result.data && result.data.cooldown) {
                        // Rate limit: display wait message and run remaining countdown
                        updateHelperText('✕ ' + (result.data.error || 'Please wait before requesting another code.'), 'error');
                        startCooldown(result.data.cooldown);
                    } else {
                        // SMTP or server failure:
                        // Display helper text: ✕ Unable to send the verification code. Please try again. (soft error red)
                        updateHelperText(ERROR_SEND_FAILED_TEXT, 'error');
                        // Keep button as "Send Code" (or "Resend Code" if previously requested), no countdown
                        getCodeBtn.disabled = false;
                        getCodeBtn.classList.remove('is-disabled');
                        getCodeBtn.textContent = hasRequestedCode ? 'Resend Code' : 'Send Code';
                    }
                }
            })
            .catch(function () {
                // Network glitch
                updateHelperText(ERROR_SEND_FAILED_TEXT, 'error');
                getCodeBtn.disabled = false;
                getCodeBtn.classList.remove('is-disabled');
                getCodeBtn.textContent = hasRequestedCode ? 'Resend Code' : 'Send Code';
            });
        });
    }

    // Form submission validation
    if (form) {
        form.addEventListener('submit', function (e) {
            var newPwd = newPwdInput ? newPwdInput.value : '';
            var confirmPwd = confirmPwdInput ? confirmPwdInput.value : '';
            var code = codeInput ? codeInput.value.trim() : '';
            var email = emailInput ? emailInput.value.trim() : '';

            if (!email) {
                e.preventDefault();
                updateHelperText('✕ Please enter your registered email address.', 'error');
                if (emailInput) {
                    emailInput.classList.add('is-invalid');
                    emailInput.focus();
                }
                return;
            } else if (emailInput) {
                emailInput.classList.remove('is-invalid');
            }

            if (!code || !/^\d{4}$/.test(code)) {
                e.preventDefault();
                updateHelperText('✕ Please enter the 4-digit verification code received in your email.', 'error');
                if (codeInput) {
                    codeInput.classList.add('is-invalid');
                    codeInput.focus();
                }
                return;
            } else if (codeInput) {
                codeInput.classList.remove('is-invalid');
            }

            if (!newPwd) {
                e.preventDefault();
                if (newPwdInput) {
                    newPwdInput.classList.add('is-invalid');
                    newPwdInput.focus();
                }
                return;
            }

            if (newPwd.length < 8) {
                e.preventDefault();
                if (newPwdInput) {
                    newPwdInput.classList.add('is-invalid');
                    newPwdInput.focus();
                }
                return;
            } else if (newPwdInput) {
                newPwdInput.classList.remove('is-invalid');
            }

            if (newPwd !== confirmPwd) {
                e.preventDefault();
                if (confirmPwdInput) {
                    confirmPwdInput.classList.add('is-invalid');
                    confirmPwdInput.focus();
                }
                return;
            } else if (confirmPwdInput) {
                confirmPwdInput.classList.remove('is-invalid');
            }

            if (submitBtn) {
                submitBtn.classList.add('is-loading');
                submitBtn.disabled = true;
            }
        });
    }
})();
