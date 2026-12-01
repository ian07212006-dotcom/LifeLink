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

                    const roleLabel = data.application_role === 'requester' ? 'Requester' : 'Donor';

                    const bloodTypeRow = data.application_role !== 'requester'

                        ? `<div class="adm-modal-field" style="margin-bottom: 0;">

                                            <span class="adm-modal-field-label">Blood Type:</span>

                                            <span class="adm-modal-field-val">${data.blood_type || 'N/A'}</span>

                                        </div>` : '';

                    const rejectionSection = (data.status === 'rejected' && data.rejection_reason)

                        ? `<div class="adm-modal-rejection-reason">

                               <span class="adm-modal-field-label">Rejection Reason:</span>

                               <span class="adm-modal-field-val" style="color:#d14d72;">${data.rejection_reason}</span>

                           </div>` : '';

                    const html = `

                        <div class="adm-figma-modal-outer">

                            <button type="button" class="adm-figma-modal-close" onclick="closeAllModals();" aria-label="Close modal">&times;</button>

                            <div class="adm-figma-modal-card">

                                <div class="adm-modal-role-header">

                                    <span class="ra-role-badge ra-role-badge--${data.application_role || 'donor'}" style="font-size:13px;padding:4px 12px;">${roleLabel} Application</span>

                                    <span class="ra-status-badge ra-status--${data.status}" style="font-size:13px;padding:4px 12px;">${data.status.charAt(0).toUpperCase() + data.status.slice(1)}</span>

                                </div>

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

                                        ${data.application_role !== 'requester' ? `<div class="adm-modal-field" style="margin-bottom: 0;">

                                            <span class="adm-modal-field-label">Blood Type:</span>

                                            <span class="adm-modal-field-val">${data.blood_type || 'N/A'}</span>

                                        </div>` : ''}

                                    </div>



                                    <!-- Column 2 -->

                                    <div>

                                        <div class="adm-modal-field">

                                            <span class="adm-modal-field-label">Barangay Area</span>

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

                                            <img src="/static/admin_portal/img/donor-avatar.svg" alt="applicant avatar">

                                        </div>

                                    </div>



                                    ${(data.status === 'rejected' && data.rejection_reason) ? `

                                    <div class="adm-modal-rejection-reason">

                                        <span class="adm-modal-field-label">Rejection Reason:</span>

                                        <span class="adm-modal-field-val">${data.rejection_reason}</span>

                                    </div>` : ''}



                                    <!-- Actions: conditional on application status -->

                                    ${(data.status === 'approved' || data.status === 'rejected')

                            ? `<div class="adm-donor-modal-actions">

                                           <button type="button" class="adm-btn-modal-close" onclick="closeAllModals();">Close</button>

                                         </div>`

                            : `<div id="ra-inline-action-panel" style="grid-column:1/-1; margin-top:8px;">

                                           <!-- Default action buttons -->

                                           <div id="ra-action-btns" class="adm-donor-modal-actions">

                                               <button type="button" class="adm-btn-reject-red"

                                                   onclick="document.getElementById('ra-action-btns').style.display='none'; document.getElementById('ra-reject-inline').style.display='block';">

                                                   Reject

                                               </button>

                                               <form method="POST" action="/admin-portal/?tab=applications" style="display:inline; margin:0;">

                                                   <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">

                                                   <input type="hidden" name="action" value="approve_application">

                                                   <input type="hidden" name="application_id" value="${data.id}">

                                                   <button type="submit" class="adm-btn-approve-green">Approve</button>

                                               </form>

                                           </div>

                                           <!-- Inline reject form (hidden until Reject is clicked) -->

                                           <div id="ra-reject-inline" style="display:none; padding:16px; background:#fff5f7; border-radius:10px; border:1px solid #f2c4cd;">

                                               <p style="margin:0 0 12px; font-size:14px; font-weight:700; color:#2b2b2b;">

                                                   Reject Application

                                               </p>

                                               <form method="POST" action="/admin-portal/?tab=applications" id="ra-inline-reject-form">

                                                   <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">

                                                   <input type="hidden" name="action" value="reject_application">

                                                   <input type="hidden" name="application_id" value="${data.id}">

                                                   <div style="margin-bottom:10px;">

                                                       <label for="ra-inline-reason-select" style="display:block; font-size:13px; font-weight:700; color:#2b2b2b; margin-bottom:6px;">

                                                           Reason <span style="color:#c62828;">*</span>

                                                       </label>

                                                       <select id="ra-inline-reason-select" name="rejection_reason_choice" class="ra-modal-select">

                                                           <option value="" disabled selected>Select a reason…</option>

                                                           <option value="Incomplete or missing registration information">Incomplete or missing registration information</option>

                                                           <option value="Submitted information could not be verified">Submitted information could not be verified</option>

                                                           <option value="Applicant does not meet eligibility requirements">Applicant does not meet eligibility requirements</option>

                                                           <option value="Duplicate or existing account detected">Duplicate or existing account detected</option>

                                                           <option value="Suspicious or fraudulent registration activity">Suspicious or fraudulent registration activity</option>

                                                           <option value="Other">Other (please specify below)</option>

                                                       </select>

                                                       <p id="ra-inline-reason-err" style="display:none; color:#c62828; font-size:12px; margin:4px 0 0;">Please select a reason.</p>

                                                   </div>

                                                   <div style="margin-bottom:14px;">

                                                       <label for="ra-inline-details" style="display:block; font-size:13px; font-weight:700; color:#2b2b2b; margin-bottom:6px;">

                                                           Reason Details

                                                           <span id="ra-inline-details-req" style="color:#c62828; display:none;"> *</span>

                                                           <span id="ra-inline-details-opt" style="font-weight:400; color:#888; font-size:12px;"> (optional)</span>

                                                       </label>

                                                       <textarea id="ra-inline-details" name="rejection_reason_details" rows="3"

                                                           style="width:100%; box-sizing:border-box; padding:9px 12px; border:1.5px solid #e0c8cc; border-radius:8px; font-family:inherit; font-size:13px; resize:vertical;"

                                                           placeholder="Add any additional details…"></textarea>

                                                       <p id="ra-inline-details-err" style="display:none; color:#c62828; font-size:12px; margin:4px 0 0;">Please add details when selecting "Other".</p>

                                                   </div>

                                                   <div style="display:flex; gap:8px; justify-content:flex-end;">

                                                       <button type="button" class="ra-modal-btn ra-modal-btn--cancel"

                                                           onclick="document.getElementById('ra-reject-inline').style.display='none'; document.getElementById('ra-action-btns').style.display='flex';">

                                                           Cancel

                                                       </button>

                                                       <button type="submit" class="ra-modal-btn ra-modal-btn--confirm-reject">

                                                           Confirm Rejection

                                                       </button>

                                                   </div>

                                               </form>

                                           </div>

                                         </div>`

                        }

                                </div>

                            </div>

                        </div>

                    `;

                    showModalContent(html);

                    // Attach inline reject form validation after content is injected into DOM

                    var inlineForm = document.getElementById('ra-inline-reject-form');

                    if (inlineForm) {

                        // Toggle required mark when "Other" is selected

                        var inlineSelect = document.getElementById('ra-inline-reason-select');

                        if (inlineSelect) {

                            inlineSelect.addEventListener('change', function() {

                                var isOther = this.value === 'Other';

                                var reqSpan = document.getElementById('ra-inline-details-req');

                                var optSpan = document.getElementById('ra-inline-details-opt');

                                var ta = document.getElementById('ra-inline-details');

                                if (reqSpan) reqSpan.style.display = isOther ? 'inline' : 'none';

                                if (optSpan) optSpan.style.display = isOther ? 'none' : 'inline';

                                if (ta) ta.placeholder = isOther ? 'Please describe the reason in detail…' : 'Add any additional details…';

                            });

                        }

                        // Validate before submit

                        inlineForm.addEventListener('submit', function(e) {

                            var sel = document.getElementById('ra-inline-reason-select');

                            var ta = document.getElementById('ra-inline-details');

                            var rErr = document.getElementById('ra-inline-reason-err');

                            var dErr = document.getElementById('ra-inline-details-err');

                            var chosen = sel ? sel.value.trim() : '';

                            if (!chosen) {

                                e.preventDefault();

                                if (rErr) rErr.style.display = 'block';

                                if (sel) sel.focus();

                                return;

                            }

                            if (rErr) rErr.style.display = 'none';

                            if (chosen === 'Other' && ta && !ta.value.trim()) {

                                e.preventDefault();

                                if (dErr) dErr.style.display = 'block';

                                if (ta) ta.focus();

                                return;

                            }

                            if (dErr) dErr.style.display = 'none';

                        });

                    }

                })

                .catch(err => {

                    console.error('Failed to load application details', err);

                });

        });

    });



    // -------------------------------------------------------------------------

    // Reject Application Modal (dropdown + optional details)

    // All DOM lookups are deferred to call-time so the dialog is found even

    // when the applications tab was not active on first page load.

    // -------------------------------------------------------------------------



    window.openRejectModal = function (appId, appName) {

        // Always look up the dialog fresh — it only exists when the applications tab is active.

        var modal = document.getElementById('ra-reject-modal');

        if (!modal) return;



        var appIdInput = document.getElementById('ra-reject-app-id');

        var nameEl = document.getElementById('ra-reject-name');

        var select = document.getElementById('ra-reject-reason-select');

        var details = document.getElementById('ra-reject-details');

        var reasonErr = document.getElementById('ra-reject-reason-error');

        var detailsErr = document.getElementById('ra-reject-details-error');

        var reqMark = document.getElementById('ra-details-required-mark');

        var optMark = document.getElementById('ra-details-optional-mark');



        if (appIdInput) appIdInput.value = appId;

        if (nameEl) nameEl.textContent = appName;

        if (select) select.value = '';

        if (details) { details.value = ''; details.placeholder = 'Add any additional details…'; }

        if (reasonErr) reasonErr.hidden = true;

        if (detailsErr) detailsErr.hidden = true;

        if (reqMark) reqMark.hidden = true;

        if (optMark) optMark.hidden = false;



        modal.showModal();

    };



    // All reject-modal event listeners use live getElementById so they work

    // regardless of which tab was active when the page first loaded.

    document.addEventListener('change', function (e) {

        if (e.target && e.target.id === 'ra-reject-reason-select') {

            var isOther = e.target.value === 'Other';

            var reqMark = document.getElementById('ra-details-required-mark');

            var optMark = document.getElementById('ra-details-optional-mark');

            var detailsTextarea = document.getElementById('ra-reject-details');

            var reasonErr = document.getElementById('ra-reject-reason-error');

            if (reqMark) reqMark.hidden = !isOther;

            if (optMark) optMark.hidden = isOther;

            if (detailsTextarea) {

                detailsTextarea.placeholder = isOther

                    ? 'Please describe the reason in detail…'

                    : 'Add any additional details…';

            }

            if (reasonErr) reasonErr.hidden = true;

        }

    });



    document.addEventListener('click', function (e) {

        if (e.target && e.target.id === 'ra-reject-cancel') {

            var modal = document.getElementById('ra-reject-modal');

            if (modal) modal.close();

        }

    });



    document.addEventListener('submit', function (e) {

        if (e.target && e.target.id === 'ra-reject-form') {

            var select = document.getElementById('ra-reject-reason-select');

            var detailsTextarea = document.getElementById('ra-reject-details');

            var reasonErr = document.getElementById('ra-reject-reason-error');

            var detailsErr = document.getElementById('ra-reject-details-error');

            var chosenReason = select ? select.value.trim() : '';



            var valid = true;



            if (!chosenReason) {

                e.preventDefault();

                valid = false;

                if (reasonErr) reasonErr.hidden = false;

                if (select) select.focus();

            } else {

                if (reasonErr) reasonErr.hidden = true;

            }



            var detailsVal = detailsTextarea ? detailsTextarea.value.trim() : '';

            if (chosenReason === 'Other' && !detailsVal) {

                e.preventDefault();

                valid = false;

                if (detailsErr) detailsErr.hidden = false;

                if (detailsTextarea) detailsTextarea.focus();

            } else {

                if (detailsErr) detailsErr.hidden = true;

            }

        }

    });



    // Close dialog when clicking the backdrop area

    document.addEventListener('click', function (e) {

        var modal = document.getElementById('ra-reject-modal');

        if (modal && e.target === modal) modal.close();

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

