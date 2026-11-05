with open('frontend/admin_portal/templates/admin_portal/dashboard.html', 'r', encoding='utf-8') as f:
    text = f.read()

# Update pending card
old_card = """                        <article class="adm-record-card">
                            <div class="adm-card-left">
                                <div class="adm-avatar adm-avatar-blue" aria-hidden="true">
                                    <svg viewBox="0 0 24 24"><path d="M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z"/></svg>
                                </div>
                                <div class="adm-card-info">
                                    <span class="adm-record-name">{{ app.full_name }}</span>
                                    <span class="adm-record-meta">Blood Type: {{ app.blood_type.code|default:"O-" }}</span>
                                    <span class="adm-record-meta">{{ app.barangay }}, {{ app.city }}</span>
                                </div>
                            </div>
                            <button type="button" class="adm-btn-pill js-app-details" data-app-id="{{ app.id }}">
                                Details...
                            </button>
                        </article>"""

new_card = """                        <article class="adm-record-card">
                            <div class="adm-card-left">
                                <div class="adm-avatar" style="overflow: hidden; padding: 0;">
                                    <img src="{% static 'admin_portal/img/donor-avatar.svg' %}" alt="Avatar" style="width: 100%; height: 100%; object-fit: cover;">
                                </div>
                                <div class="adm-card-info">
                                    <span class="adm-record-name">{{ app.full_name }}</span>
                                    <span class="adm-record-meta">Blood Type: {{ app.blood_type.code|default:"O"|slice:":1" }}</span>
                                </div>
                            </div>
                            <button type="button" class="adm-btn-pill js-app-details" data-app-id="{{ app.id }}">
                                See Details &rarr;
                            </button>
                        </article>"""

if old_card in text:
    text = text.replace(old_card, new_card)
    print("Updated pending application card in dashboard.html")
else:
    print("Warning: old_card not matched")

old_modal = """    <!-- 4. Universal Modal Dialog Backdrop -->
    <div class="adm-modal-backdrop" id="admin-modal-backdrop" role="dialog" aria-modal="true">
        <div class="adm-modal">
            <div class="adm-modal-header">
                <h3 class="adm-modal-title" id="modal-title">Details</h3>
                <button type="button" class="adm-modal-close" id="modal-close-btn" aria-label="Close modal">&times;</button>
            </div>
            <div class="adm-modal-body" id="modal-body">
                <!-- Injected via JavaScript -->
            </div>
            <div class="adm-modal-footer" id="modal-footer">
                <!-- Action buttons -->
            </div>
        </div>
    </div>"""

new_modal = """    <!-- 4. Universal Modal Dialog Backdrop -->
    <div class="adm-modal-backdrop" id="admin-modal-backdrop" role="dialog" aria-modal="true">
        <div id="admin-modal-container">
            <!-- Dynamic modal content injected via JavaScript -->
        </div>
    </div>"""

if old_modal in text:
    text = text.replace(old_modal, new_modal)
    print("Updated modal container in dashboard.html")
else:
    print("Warning: old_modal not matched")

with open('frontend/admin_portal/templates/admin_portal/dashboard.html', 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("Saved dashboard.html successfully.")

