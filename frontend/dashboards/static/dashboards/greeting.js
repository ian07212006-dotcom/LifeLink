/**
 * Replaces "Good Morning" in any element marked with data-greeting
 * with Morning / Afternoon / Evening, based on the visitor's own clock.
 */
document.addEventListener('DOMContentLoaded', function () {
    var hour = new Date().getHours();
    var part = 'Evening';
    if (hour >= 5 && hour < 12) {
        part = 'Morning';
    } else if (hour >= 12 && hour < 18) {
        part = 'Afternoon';
    }

    document.querySelectorAll('[data-greeting]').forEach(function (heading) {
        heading.childNodes.forEach(function (node) {
            if (node.nodeType === Node.TEXT_NODE) {
                node.nodeValue = node.nodeValue.replace(/Good (Morning|Afternoon|Evening)/, 'Good ' + part);
            }
        });
    });
});