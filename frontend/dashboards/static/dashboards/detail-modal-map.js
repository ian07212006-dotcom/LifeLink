(function () {
    'use strict';

    /**
     * Shows the blood request's hospital on the map inside each Blood Request
     * Details modal. Reuses the shared LifeLinkHospitalMap controller (same
     * tiles, marker and zoom controls as the Search for Donor map) and keeps
     * one map instance per modal.
     */
    var detailMaps = {};
    var lookups = {};

    function parseCoordinate(value) {
        if (value === undefined || value === null || String(value).trim() === '') { return null; }
        var number = parseFloat(value);
        return isFinite(number) ? number : null;
    }

    // Older requests were saved before geocoding existed. For those the same
    // endpoint the Search for Donor map uses resolves the hospital once.
    function lookupHospital(name) {
        if (!lookups[name]) {
            lookups[name] = fetch('/api/hospital-coordinates/?name=' + encodeURIComponent(name),
                { headers: { Accept: 'application/json' }, credentials: 'same-origin' })
                .then(function (response) { return response.ok ? response.json() : {}; })
                .catch(function () { return {}; });
        }
        return lookups[name];
    }

    function refresh(map) {
        // The dialog only has a size once it is open, so Leaflet is
        // re-measured after the browser has laid it out.
        window.requestAnimationFrame(function () {
            map.draw();
            setTimeout(function () {
                if (map.map) { map.map.invalidateSize(); }
            }, 200);
        });
    }

    function showDetailMap(modal) {
        var content = modal && modal.querySelector('.rqm-inner');
        if (content) {
            content.scrollTop = 0;
            window.requestAnimationFrame(function () { content.scrollTop = 0; });
        }

        var frame = modal && modal.querySelector('.detail-map');
        if (!frame || !window.LifeLinkHospitalMap) { return; }

        var map = detailMaps[modal.id];
        if (!map) {
            map = detailMaps[modal.id] = window.LifeLinkHospitalMap.create(frame);
            var name = frame.dataset.name || '';
            var hospital = {
                name: name,
                address: frame.dataset.address || '',
                latitude: parseCoordinate(frame.dataset.lat),
                longitude: parseCoordinate(frame.dataset.lng)
            };

            if (hospital.latitude === null || hospital.longitude === null) {
                map.hospital = { name: name, pending: true };
                lookupHospital(name).then(function (body) {
                    if (typeof body.latitude === 'number' && typeof body.longitude === 'number') {
                        hospital.latitude = body.latitude;
                        hospital.longitude = body.longitude;
                    }
                    map.hospital = hospital;
                    if (modal.open) { refresh(map); }
                });
            } else {
                map.hospital = hospital;
            }
        }
        refresh(map);
    }

    function init() {
        // "See Details" buttons call showModal() inline; the modal is the
        // detail dialog in the same history row.
        document.addEventListener('click', function (event) {
            var trigger = event.target.closest('.rq-row-btn');
            if (!trigger) { return; }
            var row = trigger.closest('.rq-row');
            var modal = row && row.querySelector('dialog.rqm-modal-detail');
            if (modal) { showDetailMap(modal); }
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
