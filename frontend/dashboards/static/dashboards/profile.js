/* ==========================================================================
   LifeLink — Profile Page Interaction (Edit, Avatar, Password, Deactivate)
   ========================================================================== */
(function () {
    'use strict';

    var editToggleBtn = document.getElementById('pf-toggle-edit');
    var editActions = document.getElementById('pf-edit-actions');
    var staticActions = document.getElementById('pf-static-actions');
    var cancelBtn = document.getElementById('pf-cancel-btn');
    var form = document.getElementById('pf-form');
    var inputs = form ? form.querySelectorAll('.pf-input') : [];

    // Store original values for cancel restoration
    var originalValues = {};
    function recordOriginals() {
        inputs.forEach(function (inp) {
            originalValues[inp.name] = inp.value;
        });
    }
    recordOriginals();

    function setEditing(isEditing) {
        inputs.forEach(function (inp) {
            inp.disabled = !isEditing;
        });
        if (editActions) editActions.style.display = isEditing ? 'flex' : 'none';
        if (staticActions) staticActions.style.display = isEditing ? 'none' : 'flex';
        if (editToggleBtn) editToggleBtn.style.display = isEditing ? 'none' : 'block';
        if (isEditing) {
            var firstInput = document.getElementById('id_first_name');
            if (firstInput) firstInput.focus();
        }
    }

    if (editToggleBtn) {
        editToggleBtn.addEventListener('click', function () {
            setEditing(true);
        });
    }

    if (cancelBtn) {
        cancelBtn.addEventListener('click', function () {
            // Restore original values
            inputs.forEach(function (inp) {
                if (originalValues[inp.name] !== undefined) {
                    inp.value = originalValues[inp.name];
                }
            });
            setEditing(false);
        });
    }

    // Avatar upload & preview handling
    var photoInput = document.getElementById('pf-photo-input');
    var avatarImg = document.getElementById('pf-avatar-img');
    var pictureDataInput = document.getElementById('pf-picture-data');

    if (photoInput) {
        photoInput.addEventListener('change', function (e) {
            var file = e.target.files && e.target.files[0];
            if (!file) return;

            if (file.size > 5 * 1024 * 1024) {
                alert('Please select an image smaller than 5MB.');
                return;
            }

            var reader = new FileReader();
            reader.onload = function (evt) {
                var dataUrl = evt.target.result;
                // If the current element is a <div> placeholder, replace it with an <img>
                var current = document.getElementById('pf-avatar-img');
                if (current && current.tagName.toLowerCase() !== 'img') {
                    var img = document.createElement('img');
                    img.id = 'pf-avatar-img';
                    img.alt = current.getAttribute('aria-label') || 'Profile photo';
                    img.src = dataUrl;
                    current.parentNode.replaceChild(img, current);
                    avatarImg = img;
                } else if (avatarImg) {
                    avatarImg.src = dataUrl;
                }
                if (pictureDataInput) pictureDataInput.value = dataUrl;
                setEditing(true); // Automatically allow saving the new photo
            };
            reader.readAsDataURL(file);
        });
    }

    // Change Password Modal Handling
    var openPwdBtn = document.getElementById('open-pwd-modal');
    var pwdModal = document.getElementById('change-password-modal');
    var pwdCancelBtn = document.getElementById('pwd-cancel-btn');
    var pwdForm = document.getElementById('change-pwd-form');
    var pwdErrorMsg = document.getElementById('pwd-error-msg');

    if (openPwdBtn && pwdModal) {
        openPwdBtn.addEventListener('click', function () {
            if (pwdErrorMsg) pwdErrorMsg.style.display = 'none';
            if (pwdForm) pwdForm.reset();
            pwdModal.showModal();
        });
    }

    if (pwdCancelBtn && pwdModal) {
        pwdCancelBtn.addEventListener('click', function () {
            pwdModal.close();
        });
    }

    if (pwdForm) {
        pwdForm.addEventListener('submit', function (e) {
            var newPwd = pwdForm.querySelector('input[name="new_password"]').value;
            var confirmPwd = pwdForm.querySelector('input[name="confirm_password"]').value;

            if (newPwd !== confirmPwd) {
                e.preventDefault();
                if (pwdErrorMsg) {
                    pwdErrorMsg.textContent = 'New passwords do not match.';
                    pwdErrorMsg.style.display = 'block';
                }
                return;
            }
            if (newPwd.length < 8) {
                e.preventDefault();
                if (pwdErrorMsg) {
                    pwdErrorMsg.textContent = 'Password must be at least 8 characters long.';
                    pwdErrorMsg.style.display = 'block';
                }
                return;
            }
        });
    }

    // Deactivate Modal Handling
    var openDeactivateBtn = document.getElementById('open-deactivate-modal');
    var deactivateModal = document.getElementById('deactivate-modal');
    var deactivateCancelBtn = document.getElementById('deactivate-cancel-btn');

    if (openDeactivateBtn && deactivateModal) {
        openDeactivateBtn.addEventListener('click', function () {
            deactivateModal.showModal();
        });
    }

    if (deactivateCancelBtn && deactivateModal) {
        deactivateCancelBtn.addEventListener('click', function () {
            deactivateModal.close();
        });
    }

    // ==========================================================================
    // Close password & deactivate modals when clicking backdrop
    [pwdModal, deactivateModal].forEach(function (modal) {
        if (!modal) return;
        modal.addEventListener('click', function (e) {
            if (e.target === modal) {
                modal.close();
            }
        });
    });
})();
