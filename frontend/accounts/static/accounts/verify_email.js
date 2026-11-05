/* LifeLink Email Verification:
   Handles 4-digit auto-advancing inputs, paste support, resend countdown timer, and submission. */
(function () {
    'use strict';

    var form = document.getElementById('verify-form');
    var digits = Array.from(document.querySelectorAll('.verify-digit'));
    var hiddenCode = document.getElementById('hidden-code');
    var errorBox = document.getElementById('verify-error');
    var successBox = document.getElementById('verify-success');
    var resendBtn = document.getElementById('resend-code-btn');
    var countdownText = document.getElementById('countdown-text');

    function showError(msg) {
        if (successBox) successBox.hidden = true;
        if (errorBox) {
            errorBox.textContent = msg;
            errorBox.hidden = false;
        } else {
            alert(msg);
        }
    }

    function showSuccess(msg) {
        if (errorBox) errorBox.hidden = true;
        if (successBox) {
            successBox.textContent = msg;
            successBox.hidden = false;
        }
    }

    // 1. Auto-advance, backspace, and arrow navigation
    digits.forEach(function (input, idx) {
        input.addEventListener('input', function () {
            // Keep only the first numeric character
            var val = input.value.replace(/\D/g, '');
            input.value = val ? val[0] : '';

            if (input.value && idx < digits.length - 1) {
                digits[idx + 1].focus();
                digits[idx + 1].select();
            }
        });

        input.addEventListener('keydown', function (e) {
            if (e.key === 'Backspace' && !input.value && idx > 0) {
                digits[idx - 1].focus();
                digits[idx - 1].value = '';
            } else if (e.key === 'ArrowLeft' && idx > 0) {
                digits[idx - 1].focus();
            } else if (e.key === 'ArrowRight' && idx < digits.length - 1) {
                digits[idx + 1].focus();
            }
        });

        // 2. Paste complete 4-digit code
        input.addEventListener('paste', function (e) {
            e.preventDefault();
            var pasteData = (e.clipboardData || window.clipboardData).getData('text');
            var clean = pasteData.replace(/\D/g, '');
            if (!clean) return;

            for (var i = 0; i < digits.length; i++) {
                if (i < clean.length) {
                    digits[i].value = clean[i];
                }
            }

            var nextIndex = Math.min(clean.length, digits.length - 1);
            digits[nextIndex].focus();
        });
    });

    // 3. Countdown timer for Resend button
    var timerInterval = null;
    function startCountdown(seconds) {
        if (timerInterval) clearInterval(timerInterval);
        var remaining = seconds;

        if (remaining > 0) {
            resendBtn.disabled = true;
            resendBtn.classList.remove('is-active');
            countdownText.textContent = remaining + 's ';
        } else {
            resendBtn.disabled = false;
            resendBtn.classList.add('is-active');
            countdownText.textContent = '';
            return;
        }

        timerInterval = setInterval(function () {
            remaining--;
            if (remaining > 0) {
                countdownText.textContent = remaining + 's ';
            } else {
                clearInterval(timerInterval);
                timerInterval = null;
                resendBtn.disabled = false;
                resendBtn.classList.add('is-active');
                countdownText.textContent = '';
            }
        }, 1000);
    }

    var initialCooldown = parseInt(resendBtn ? (resendBtn.getAttribute('data-cooldown') || '0') : '0', 10);
    startCountdown(isNaN(initialCooldown) ? 0 : initialCooldown);

    // 4. Resend button action
    if (resendBtn) {
        resendBtn.addEventListener('click', function (e) {
            e.preventDefault();
            if (resendBtn.disabled) return;

            resendBtn.disabled = true;
            countdownText.textContent = 'Sending… ';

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

            var csrfToken = getCookie('csrftoken') || (document.querySelector('input[name="csrfmiddlewaretoken"]') ? document.querySelector('input[name="csrfmiddlewaretoken"]').value : '');

            fetch('/api/resend-signup-code/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken,
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: JSON.stringify({})
            })
            .then(function (res) {
                return res.json().then(function (data) {
                    return { status: res.status, data: data };
                });
            })
            .then(function (result) {
                if (result.status === 200 && result.data.success) {
                    showSuccess(result.data.message || 'A new verification code was sent to your email.');
                    // Clear inputs and refocus
                    digits.forEach(function (d) { d.value = ''; });
                    if (digits[0]) digits[0].focus();
                    startCountdown(result.data.cooldown || 60);
                } else {
                    showError(result.data.error || 'Failed to resend verification code. Please try again.');
                    if (result.data.cooldown) {
                        startCountdown(result.data.cooldown);
                    } else {
                        resendBtn.disabled = false;
                        resendBtn.classList.add('is-active');
                        countdownText.textContent = '';
                    }
                }
            })
            .catch(function () {
                showError('Network error. Could not reach server to resend code.');
                resendBtn.disabled = false;
                resendBtn.classList.add('is-active');
                countdownText.textContent = '';
            });
        });
    }

    // 5. Form submission
    if (form) {
        form.addEventListener('submit', function (e) {
            var code = digits.map(function (d) { return d.value.trim(); }).join('');
            if (code.length !== 4) {
                e.preventDefault();
                showError('Please enter all 4 digits of the verification code.');
                // Focus first empty input
                var emptyInput = digits.find(function (d) { return !d.value.trim(); });
                if (emptyInput) emptyInput.focus();
                return false;
            }
            hiddenCode.value = code;
        });
    }
})();

