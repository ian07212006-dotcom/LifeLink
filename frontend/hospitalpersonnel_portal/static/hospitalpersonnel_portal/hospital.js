/**
 * Hospital portal behaviour:
 * 1. Opens a transaction card (a native <dialog>) from its See Details button.
 * 2. Shows a separate confirmation card (pop up card yep)before verifying a donation.
 */
document.addEventListener('DOMContentLoaded', function () {
    const confirmCard = document.getElementById('hp-confirm');
    const confirmTitle = confirmCard.querySelector('.hp-confirm-title');
    const confirmText = confirmCard.querySelector('.hp-confirm-text');
    const confirmOk = confirmCard.querySelector('.hp-confirm-ok');
    const confirmCancel = confirmCard.querySelector('.hp-confirm-cancel');

    const MESSAGES = {
        success: { title: 'Confirm Success', result: 'completed' },
        failed: { title: 'Confirm Failure', result: 'failed' },
    };

    let pendingForm = null;
    let pendingAction = '';

    // 1. Open a transaction card
    document.querySelectorAll('[data-open]').forEach(function (button) {
        button.addEventListener('click', function () {
            document.getElementById(button.dataset.open).showModal();
        });
    });

    document.querySelectorAll('dialog.hp-detail').forEach(function (dialog) {
        // Close with the arrow button, or by clicking the dark area outside the card.
        dialog.querySelector('.hp-back').addEventListener('click', function () {
            dialog.close();
        });
        dialog.addEventListener('click', function (event) {
            if (event.target === dialog) {
                dialog.close();
            }
        });

        const reasonGroup = dialog.querySelector('.hp-reason-group');
        const reason = dialog.querySelector('.hp-reason');
        dialog.addEventListener('close', function () {
            if (reason) reason.classList.remove('is-invalid');
        });

        // 2. Verify buttons only exist on pending transactions.
        dialog.querySelectorAll('[data-verify]').forEach(function (button) {
            button.addEventListener('click', function () {
                const kind = button.dataset.verify;

                if (kind === 'failed') {
                    if (reason && !reason.value.trim()) {
                        reason.classList.add('is-invalid');
                        reason.focus();
                        return;
                    }
                    if (reason) {
                        reason.disabled = false;
                    }
                } else if (kind === 'success') {
                    if (reason) {
                        reason.classList.remove('is-invalid');
                        reason.disabled = true;
                    }
                }

                pendingForm = dialog.querySelector('form');
                pendingAction = kind;

                confirmCard.dataset.kind = kind;
                confirmTitle.textContent = MESSAGES[kind].title;
                confirmText.textContent = 'Mark ' + dialog.dataset.txn + ' as '
                    + MESSAGES[kind].result + '? This can\u2019t be undone.';
                confirmCard.showModal();
            });
        });

        if (reason) {
            reason.addEventListener('change', function () {
                reason.classList.remove('is-invalid');
            });
            reason.addEventListener('input', function () {
                reason.classList.remove('is-invalid');
            });
        }
    });

    // Confirmation card
    confirmOk.addEventListener('click', function () {
        if (!pendingForm) {
            return;
        }
        pendingForm.querySelector('.hp-action').value = pendingAction;
        confirmOk.disabled = true;
        pendingForm.submit();
    });

    confirmCancel.addEventListener('click', function () {
        confirmCard.close();
    });

    confirmCard.addEventListener('click', function (event) {
        if (event.target === confirmCard) {
            confirmCard.close();
        }
    });

    confirmCard.addEventListener('close', function () {
        confirmOk.disabled = false;
        if (pendingForm) {
            const r = pendingForm.querySelector('.hp-reason');
            if (r) r.disabled = false;
        }
    });
});