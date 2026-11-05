/**
 * LifeLink Admin Portal Interactivity
 * Handles drawer sliding, tabs, image previews, and Figma-accurate details modals.
 */

document.addEventListener('DOMContentLoaded', function () {
    // -------------------------------------------------------------------------
    // 1. Right-Side Drawer (Menu Panel)
    // -------------------------------------------------------------------------
    const drawer = document.getElementById('admin-drawer');
    const scrim = document.getElementById('admin-scrim');
    const openBtn = document.getElementById('drawer-open');
    const closeBtn = document.getElementById('drawer-close');

    function openDrawer() {
        if (drawer && scrim) {
            drawer.classList.add('is-open');
            scrim.classList.add('is-open');
            document.body.style.overflow = 'hidden';
        }
    }

    function closeDrawer() {
        if (drawer && scrim) {
            drawer.classList.remove('is-open');
            scrim.classList.remove('is-open');
            document.body.style.overflow = '';
        }
    }

    if (openBtn) openBtn.addEventListener('click', openDrawer);
    if (closeBtn) closeBtn.addEventListener('click', closeDrawer);
    if (scrim) scrim.addEventListener('click', closeDrawer);

    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') {
            closeDrawer();
            closeAllModals();
        }
    });

    // -------------------------------------------------------------------------
    // 2. Register Personnel: Selection, Pre-fill, and Edit Mode Handling
    // -------------------------------------------------------------------------
    const personnelItems = document.querySelectorAll('.js-personnel-item');
    const personnelForm = document.getElementById('personnel-form');
    const formAction = document.getElementById('personnel-form-action');
    const personnelIdInput = document.getElementById('personnel-id');
    const hospitalInput = document.getElementById('hospital_name');
    const nameInput = document.getElementById('personnel_name');
    const roleInput = document.getElementById('staff_role');
    const passwordInput = document.getElementById('password');
    const passwordLabel = document.getElementById('password-label');
    const passwordHint = document.getElementById('password-hint');
    const submitBtn = document.getElementById('btn-submit-personnel');
    const cancelBtn = document.getElementById('btn-cancel-edit');

    function resetPersonnelForm() {
        if (!personnelForm) return;
        personnelForm.reset();
        if (formAction) formAction.value = 'register_personnel';
        if (personnelIdInput) personnelIdInput.value = '';
        if (passwordInput) {
            passwordInput.required = true;
            passwordInput.placeholder = 'Enter password (min 6 characters)';
        }
        if (passwordLabel) passwordLabel.textContent = 'Set Password';
        if (passwordHint) passwordHint.style.display = 'none';
        if (submitBtn) {
            submitBtn.textContent = 'Add';
            submitBtn.classList.remove('adm-btn-save');
        }
        if (cancelBtn) cancelBtn.hidden = true;

        personnelItems.forEach(function (el) {
            el.classList.remove('is-selected');
        });
    }

    if (personnelItems.length > 0) {
        personnelItems.forEach(function (item) {
            item.addEventListener('click', function () {
                const isAlreadySelected = item.classList.contains('is-selected');

                if (isAlreadySelected) {
                    // Clicking the selected item again cancels edit mode
                    resetPersonnelForm();
                    return;
                }

                // Deselect other items
                personnelItems.forEach(function (el) {
                    el.classList.remove('is-selected');
                });
                item.classList.add('is-selected');

                // Read dataset values
                const id = item.getAttribute('data-id');
                const hospital = item.getAttribute('data-hospital') || '';
                const name = item.getAttribute('data-name') || '';
                const role = item.getAttribute('data-role') || '';

                // Switch form to edit mode
                if (formAction) formAction.value = 'edit_personnel';
                if (personnelIdInput) personnelIdInput.value = id;
                if (hospitalInput) hospitalInput.value = hospital;
                if (nameInput) nameInput.value = name;
                if (roleInput) roleInput.value = role;

                // Password is now optional when editing
                if (passwordInput) {
                    passwordInput.value = '';
                    passwordInput.required = false;
                    passwordInput.placeholder = '•••••••• (leave blank to keep)';
                }
                if (passwordLabel) passwordLabel.textContent = 'Change Password';
                if (passwordHint) passwordHint.style.display = 'block';

                if (submitBtn) {
                    submitBtn.textContent = 'Save Changes';
                }
                if (cancelBtn) {
                    cancelBtn.hidden = false;
                }

                if (hospitalInput) {
                    hospitalInput.focus();
                }
            });

            // Keyboard accessibility for Enter or Space
            item.addEventListener('keydown', function (e) {
                if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    item.click();
                }
            });
        });
    }

    if (cancelBtn) {
        cancelBtn.addEventListener('click', function () {
            resetPersonnelForm();
        });
    }

    // -------------------------------------------------------------------------
    // 3. Modals Management (Figma-Exact Donor Modal, Record & Account Modals)
    // -------------------------------------------------------------------------
    const modalBackdrop = document.getElementById('admin-modal-backdrop');
    const modalContainer = document.getElementById('admin-modal-container');

    function showModalContent(html) {
        if (modalContainer && modalBackdrop) {
            modalContainer.innerHTML = html;
            modalBackdrop.classList.add('is-open');
            document.body.style.overflow = 'hidden';
        }
    }

    window.closeAllModals = function () {
        if (modalBackdrop) {
            modalBackdrop.classList.remove('is-open');
            document.body.style.overflow = '';
        }
    };

    if (modalBackdrop) {
        modalBackdrop.addEventListener('click', function (e) {
            if (e.target === modalBackdrop) {
                closeAllModals();
            }
        });
    }

    // Application Details Modal (Exact 1:1 Layout from Figma Reference Screenshot)
    document.querySelectorAll('.js-app-details').forEach(function (btn) {
        btn.addEventListener('click', function () {
            const appId = this.getAttribute('data-app-id');
            const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]')?.value || '';

            fetch(`/admin-portal/api/applications/${appId}/`)
                .then(res => res.json())
                .then(data => {
                    const html = `
                        <div class="adm-figma-modal-outer">
                            <button type="button" class="adm-figma-modal-close" onclick="closeAllModals();" aria-label="Close modal">&times;</button>
                            <div class="adm-figma-modal-card">
                                <div class="adm-donor-modal-grid">
                                    <!-- Column 1 -->
                                    <div>
                                        <div class="adm-modal-field">
                                            <span class="adm-modal-field-label">Name:</span>
                                            <span class="adm-modal-field-val">${data.formatted_name}</span>
                                        </div>
                                        <div class="adm-modal-field">
                                            <span class="adm-modal-field-label">Sex:</span>
                                            <span class="adm-modal-field-val">${data.sex}</span>
                                        </div>
                                        <div class="adm-modal-field">
                                            <span class="adm-modal-field-label">Last Donated:</span>
                                            <span class="adm-modal-field-val">${data.last_donated}</span>
                                        </div>
                                        <div class="adm-modal-field" style="margin-bottom: 0;">
                                            <span class="adm-modal-field-label">Blood Type:</span>
                                            <span class="adm-modal-field-val">${data.blood_type}</span>
                                        </div>
                                    </div>

                                    <!-- Column 2 -->
                                    <div>
                                        <div class="adm-modal-field">
                                            <span class="adm-modal-field-label">Baranggay Area</span>
                                            <span class="adm-modal-field-val">${data.barangay}</span>
                                        </div>
                                        <div class="adm-modal-field">
                                            <span class="adm-modal-field-label">Date Born:</span>
                                            <span class="adm-modal-field-val">${data.date_born}</span>
                                        </div>
                                        <div class="adm-modal-field" style="margin-bottom: 0;">
                                            <span class="adm-modal-field-label">Phone Number:</span>
                                            <span class="adm-modal-field-val">${data.phone_number}</span>
                                        </div>
                                    </div>

                                    <!-- Column 3: Avatar -->
                                    <div class="adm-donor-modal-avatar-col">
                                        <div class="adm-donor-modal-avatar">
                                            <img src="/static/admin_portal/img/donor-avatar.svg" alt="Donor avatar">
                                        </div>
                                    </div>

                                    <!-- Actions: conditional on application status -->
                                    ${(data.status === 'approved' || data.status === 'rejected')
                                      ? `<div class="adm-donor-modal-actions">
                                           <button type="button" class="adm-btn-approve" onclick="closeAllModals();">Close</button>
                                         </div>`
                                      : `<div class="adm-donor-modal-actions">
                                           <form method="POST" action="/admin-portal/" style="display:inline; margin:0;">
                                               <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
                                               <input type="hidden" name="action" value="reject_application">
                                               <input type="hidden" name="application_id" value="${data.id}">
                                               <button type="submit" class="adm-btn-decline">Decline</button>
                                           </form>
                                           <form method="POST" action="/admin-portal/" style="display:inline; margin:0;">
                                               <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
                                               <input type="hidden" name="action" value="approve_application">
                                               <input type="hidden" name="application_id" value="${data.id}">
                                               <button type="submit" class="adm-btn-approve">Approve</button>
                                           </form>
                                         </div>`
                                    }
                                </div>
                            </div>
                        </div>
                    `;
                    showModalContent(html);
                })
                .catch(err => {
                    console.error('Failed to load application details', err);
                });
        });
    });

    // Admin Record Details Modal
    document.querySelectorAll('.js-record-details').forEach(function (btn) {
        btn.addEventListener('click', function () {
            const recordId = this.getAttribute('data-record-id');
            fetch(`/admin-portal/api/records/${recordId}/`)
                .then(res => res.json())
                .then(data => {
                    const html = `
                        <div class="adm-modal" style="margin: auto;">
                            <div class="adm-modal-header">
                                <h3 class="adm-modal-title">Admin Blood Donation Record</h3>
                                <button type="button" class="adm-modal-close" onclick="closeAllModals();">&times;</button>
                            </div>
                            <div class="adm-modal-body">
                                <div class="adm-modal-row"><span>Donor:</span><span>${data.donor_name}</span></div>
                                <div class="adm-modal-row"><span>Requester:</span><span>${data.requester_name}</span></div>
                                <div class="adm-modal-row"><span>Hospital:</span><span>${data.hospital_name}</span></div>
                                <div class="adm-modal-row"><span>Hospital Address:</span><span>${data.hospital_address}</span></div>
                                <div class="adm-modal-row"><span>Blood Type:</span><span>${data.blood_type}</span></div>
                                <div class="adm-modal-row"><span>Urgency:</span><span>${data.urgency}</span></div>
                                <div class="adm-modal-row"><span>Status:</span><span class="adm-record-tag adm-tag-approved">${data.status.toUpperCase()}</span></div>
                                <div class="adm-modal-row"><span>Scheduled Time:</span><span>${data.donation_time}</span></div>
                                <div class="adm-modal-row"><span>Deadline:</span><span>${data.deadline}</span></div>
                                <div style="margin-top: 10px;">
                                    <strong>Record Notes:</strong>
                                    <p style="margin: 6px 0 0; color: #555; font-size: 14px;">${data.note}</p>
                                </div>
                            </div>
                            <div class="adm-modal-footer">
                                <button type="button" class="adm-btn-pill" onclick="closeAllModals();">Close</button>
                            </div>
                        </div>
                    `;
                    showModalContent(html);
                })
                .catch(err => {
                    console.error('Failed to load record details', err);
                });
        });
    });

    // Account Details Button in Drawer
    const accountDetailsBtn = document.getElementById('drawer-account-details');
    if (accountDetailsBtn) {
        accountDetailsBtn.addEventListener('click', function () {
            closeDrawer();
            const html = `
                <div class="adm-modal" style="margin: auto;">
                    <div class="adm-modal-header">
                        <h3 class="adm-modal-title">Administrator Account Details</h3>
                        <button type="button" class="adm-modal-close" onclick="closeAllModals();">&times;</button>
                    </div>
                    <div class="adm-modal-body">
                        <div class="adm-modal-row"><span>Logged In As:</span><span>Administrator</span></div>
                        <div class="adm-modal-row"><span>Username:</span><span>admin</span></div>
                        <div class="adm-modal-row"><span>System Role:</span><span>Superuser / Staff</span></div>
                        <div class="adm-modal-row"><span>Coverage Area:</span><span>Quezon City Operations</span></div>
                        <div class="adm-modal-row"><span>Security Status:</span><span>Hashed Password / Active Session</span></div>
                    </div>
                    <div class="adm-modal-footer">
                        <button type="button" class="adm-btn-pill" onclick="closeAllModals();">Close</button>
                    </div>
                </div>
            `;
            showModalContent(html);
        });
    }
});
