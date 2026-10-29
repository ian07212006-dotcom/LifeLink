/* Shared Leaflet controller for the hospital map on the requester page.
 *
 * The map mirrors two pieces of state: the selected hospital and the donors
 * returned by the matching endpoint. It only ever centres on real coordinates
 * coming from the backend, so a hospital without coordinates simply shows a
 * message instead of a made-up location. */
(function (global) {
    'use strict';

    // Esri's public basemap service instead of OSM's own tile server: the
    // volunteer-run tile.openstreetmap.org rejects application traffic with a
    // 403 block, while Esri allows free non-commercial use with attribution.
    var TILE_URL =
        'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}';
    var TILE_ATTRIBUTION =
        'Tiles &copy; <a href="https://www.esri.com/">Esri</a> &mdash; Source: Esri, HERE, Garmin, ' +
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
    var HOSPITAL_ZOOM = 15;
    var DONOR_STYLE = { radius: 9, color: '#0077b6', fillColor: '#00b4d8', fillOpacity: 1, weight: 3 };

    function hasCoordinates(latitude, longitude) {
        return typeof latitude === 'number' && isFinite(latitude) &&
            typeof longitude === 'number' && isFinite(longitude);
    }

    function HospitalMap(container) {
        this.container = container;
        this.canvas = container.querySelector('.rqm-map-canvas');
        this.empty = container.querySelector('.rqm-map-empty');
        this.map = null;
        this.hospitalMarker = null;
        this.donorMarkers = [];
        this.hospital = null;
        this.donors = [];
    }

    HospitalMap.prototype.message = function (text) {
        if (!this.empty) { return; }
        this.empty.textContent = text || '';
        this.empty.hidden = !text;
    };

    HospitalMap.prototype.teardown = function () {
        if (this.map) { this.map.remove(); }
        this.map = null;
        this.hospitalMarker = null;
        this.donorMarkers = [];
    };

    HospitalMap.prototype.setHospital = function (hospital) {
        this.hospital = hospital || null;
        this.draw();
    };

    HospitalMap.prototype.setDonors = function (donors) {
        this.donors = donors || [];
        this.draw();
    };

    HospitalMap.prototype.hospitalPopup = function (hospital) {
        var popup = document.createElement('div');
        var name = document.createElement('strong');
        name.textContent = hospital.name || 'Hospital';
        popup.appendChild(name);
        if (hospital.address) {
            var address = document.createElement('div');
            address.textContent = hospital.address;
            popup.appendChild(address);
        }
        return popup;
    };

    HospitalMap.prototype.donorPopup = function (donor, index) {
        var popup = document.createElement('div');
        var name = document.createElement('strong');
        name.textContent = (index + 1) + '. ' + donor.name;
        var details = document.createElement('div');
        details.textContent = [donor.blood_type, donor.barangay].filter(Boolean).join(' \u00b7 ');
        popup.appendChild(name);
        if (details.textContent) { popup.appendChild(details); }
        return popup;
    };

    HospitalMap.prototype.draw = function () {
        var hospital = this.hospital;

        if (!hospital || !hasCoordinates(hospital.latitude, hospital.longitude)) {
            // No coordinates: keep the map empty rather than inventing a centre.
            this.teardown();
            if (hospital && hospital.pending) {
                this.message('Locating ' + hospital.name + '\u2026');
            } else if (hospital && hospital.name) {
                this.message('No map location is available for ' + hospital.name + '.');
            } else {
                this.message('Select a hospital to see its location.');
            }
            return;
        }
        if (typeof global.L === 'undefined') {
            this.teardown();
            this.message('The map could not be loaded.');
            return;
        }

        this.message('');
        if (!this.map) {
            this.map = global.L.map(this.canvas, { scrollWheelZoom: false });
            global.L.tileLayer(TILE_URL, {
                maxZoom: 19,
                attribution: TILE_ATTRIBUTION
            }).addTo(this.map);
        }
        // Dialogs are hidden while Leaflet measures them, so the size has to be
        // recalculated every time the modal becomes visible.
        this.map.invalidateSize();

        var centre = [hospital.latitude, hospital.longitude];
        if (this.hospitalMarker) { this.hospitalMarker.remove(); }
        this.hospitalMarker = global.L.marker(centre)
            .addTo(this.map)
            .bindPopup(this.hospitalPopup(hospital));

        var points = [centre];
        var self = this;
        this.donorMarkers.forEach(function (marker) { marker.remove(); });
        this.donorMarkers = [];
        this.donors.forEach(function (donor, index) {
            if (!hasCoordinates(donor.latitude, donor.longitude)) { return; }
            var point = [donor.latitude, donor.longitude];
            var marker = global.L.circleMarker(point, DONOR_STYLE).addTo(self.map);
            marker.bindPopup(self.donorPopup(donor, index));
            self.donorMarkers.push(marker);
            points.push(point);
        });

        if (points.length > 1) {
            this.map.fitBounds(points, { padding: [40, 40], maxZoom: HOSPITAL_ZOOM });
        } else {
            this.map.setView(centre, HOSPITAL_ZOOM);
        }
    };

    global.LifeLinkHospitalMap = {
        create: function (container) {
            return container ? new HospitalMap(container) : null;
        }
    };
})(window);
