/* LifeLink account pages: fills the donor dropdowns from GET /api/lookups/ and
   submits the signup + password steps to POST /api/register/. */
(function () {
    'use strict';

    // Displays registration validation messages in #form-error on either step.
    function showError(message) {
        var box = document.getElementById('form-error');
        if (!box) {
            window.alert(message);
            return;
        }
        box.textContent = message;
        box.hidden = false;
    }

    function describeError(body) {
        if (!body || !body.error) {
            return 'Registration failed. Please try again.';
        }
        if (body.error.fields) {
            return Object.keys(body.error.fields).map(function (field) {
                return field + ': ' + body.error.fields[field].join(' ');
            }).join(' ');
        }
        return body.error.message || 'Registration failed. Please try again.';
    }

    function currentValue(form, name) {
        var checked = form.querySelector('input[name="' + name + '"]:checked');
        return checked ? checked.value : '';
    }

    // Populates the blood-type select rendered on the signup template.
    function fillSelect(select, items, label) {
        items.forEach(function (item) {
            var option = document.createElement('option');
            option.value = item.id;
            option.textContent = label(item);
            select.appendChild(option);
        });
    }

    // Step 1: pick the fields shown for the chosen role and load the lookup lists.
    var signupForm = document.getElementById('signup-form');
    if (signupForm) {
        var bloodTypeField = document.getElementById('blood-type-field');
        var bloodTypeSelect = document.getElementById('id_blood_type');
        var lookupsReady = false;

        function isRequester() {
            return currentValue(signupForm, 'role') === 'requester';
        }

        function syncRoleFields() {
            var requester = isRequester();
            bloodTypeField.hidden = requester;
            // Hidden fields must not stay required, or the browser blocks submit.
            bloodTypeSelect.required = !requester;
        }

        signupForm.querySelectorAll('input[name="role"]').forEach(function (radio) {
            radio.addEventListener('change', syncRoleFields);
        });
        syncRoleFields();

        // Step 1: load the lookup lists.
        fetch('/api/lookups/', { headers: { Accept: 'application/json' } })
            .then(function (response) { return response.json(); })
            .then(function (data) {
                fillSelect(bloodTypeSelect, data.blood_types, function (bloodType) {
                    return bloodType.code;
                });
                lookupsReady = true;
            })
            .catch(function () {
                showError('Could not load the blood type list from /api/lookups/.');
            });
    }

    // Step 2: validate the password form and post its signup fields to the API.
    var passwordForm = document.getElementById('password-form');
    if (passwordForm) {
        passwordForm.addEventListener('submit', function (event) {
            event.preventDefault();

            var payload = {};
            new FormData(passwordForm).forEach(function (value, key) {
                if (key !== 'csrfmiddlewaretoken' && key !== 'confirm_password') {
                    payload[key] = value;
                }
            });

            var confirmation = passwordForm.querySelector('input[name="confirm_password"]').value;
            if (payload.password !== confirmation) {
                showError('The two passwords do not match.');
                return;
            }

            var csrfInput = passwordForm.querySelector('input[name="csrfmiddlewaretoken"]');
            fetch('/api/register/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfInput ? csrfInput.value : '',
                },
                body: JSON.stringify(payload),
            })
                .then(function (response) {
                    return response.json().then(function (body) {
                        return { status: response.status, body: body };
                    });
                })
                .then(function (result) {
                    if (result.status === 201) {
                        window.location.href = '/login/?registered=1';
                        return;
                    }
                    showError(describeError(result.body));
                })
                .catch(function () {
                    showError('Could not reach the registration API. Is the server still running?');
                });
        });
    }
})();
