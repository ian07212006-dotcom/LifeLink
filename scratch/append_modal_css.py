css_to_add = """

/* --------------------------------------------------------------------------
   Figma Exact Donor Application Details Modal (Screen 2 of user image)
   -------------------------------------------------------------------------- */
.adm-figma-modal-outer {
    background: var(--adm-peach);
    border: 1px solid var(--adm-card-border);
    border-radius: 18px;
    padding: 24px;
    width: min(94%, 780px);
    box-shadow: 0 16px 44px rgba(0, 0, 0, 0.28);
    position: relative;
    animation: adm-scale-in 0.22s ease backwards;
}

.adm-figma-modal-close {
    position: absolute;
    top: 8px;
    right: 14px;
    background: none;
    border: none;
    font-size: 26px;
    font-weight: 700;
    color: var(--adm-pink);
    cursor: pointer;
    line-height: 1;
    z-index: 10;
}

.adm-figma-modal-card {
    background: #ffffff;
    border-radius: 14px;
    padding: 32px 36px 26px;
    box-shadow: 0 2px 10px rgba(0, 0, 0, 0.05);
}

.adm-donor-modal-grid {
    display: grid;
    grid-template-columns: 1.15fr 1.15fr 170px;
    gap: 14px 28px;
    align-items: start;
}

.adm-modal-field {
    display: flex;
    flex-direction: column;
    margin-bottom: 16px;
}

.adm-modal-field-label {
    font-size: 15px;
    font-weight: 700;
    color: #222222;
    margin: 0 0 2px 0;
}

.adm-modal-field-val {
    font-size: 16px;
    font-weight: 400;
    color: #444444;
    margin: 0;
}

.adm-donor-modal-avatar-col {
    display: flex;
    flex-direction: column;
    align-items: center;
    grid-column: 3;
    grid-row: 1 / span 3;
}

.adm-donor-modal-avatar {
    width: 156px;
    height: 156px;
    border-radius: 50%;
    overflow: hidden;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
}

.adm-donor-modal-avatar img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
}

.adm-donor-modal-actions {
    grid-column: 2 / span 2;
    display: flex;
    justify-content: flex-end;
    align-items: center;
    gap: 14px;
    margin-top: 14px;
}

.adm-btn-decline {
    background: #ff9ea2;
    color: #ffffff;
    border: none;
    border-radius: 20px;
    padding: 8px 24px;
    font-family: inherit;
    font-size: 14px;
    font-weight: 700;
    cursor: pointer;
    box-shadow: 0 2px 6px rgba(255, 158, 162, 0.4);
    transition: all 0.15s ease;
}

.adm-btn-decline:hover {
    background: #f88b90;
    transform: translateY(-1px);
}

.adm-btn-approve {
    background: var(--adm-pink);
    color: #ffffff;
    border: none;
    border-radius: 20px;
    padding: 8px 26px;
    font-family: inherit;
    font-size: 14px;
    font-weight: 700;
    cursor: pointer;
    box-shadow: 0 2px 6px rgba(209, 77, 114, 0.4);
    transition: all 0.15s ease;
}

.adm-btn-approve:hover {
    background: var(--adm-pink-hover);
    transform: translateY(-1px);
}

@media (max-width: 640px) {
    .adm-donor-modal-grid {
        grid-template-columns: 1fr;
    }
    .adm-donor-modal-avatar-col {
        grid-column: 1;
        grid-row: auto;
        order: -1;
        margin-bottom: 16px;
    }
    .adm-donor-modal-actions {
        grid-column: 1;
        justify-content: center;
    }
}
"""

with open('frontend/admin_portal/static/admin_portal/style.css', 'a', encoding='utf-8', newline='\r\n') as f:
    f.write(css_to_add)

print("Appended Figma modal CSS successfully.")

