"""Hospital geocoding through OpenStreetMap's Nominatim search service.

Nominatim's usage policy asks callers to identify themselves with a real
User-Agent and to cache results instead of repeating the same lookup, so
successful lookups are kept in a small in-process cache and the browser layer
only asks for a hospital once it has actually been selected.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

NOMINATIM_SEARCH_URL = 'https://nominatim.openstreetmap.org/search'
USER_AGENT = 'LifeLink-IPT2/1.0 (blood donation matching, Quezon City PH)'
TIMEOUT_SECONDS = 6

# Successful lookups only: a failed request should be retried later rather than
# remembered as "this hospital has no coordinates".
_cache = {}

# Coordinates for the hospitals offered in the Search for Donor form, so the
# map still works when Nominatim is unreachable, rate-limited or blocked.
KNOWN_HOSPITALS = {
    'quezon city general hospital': (14.66092, 121.01869, 'Seminary Road, Barangay Bahay Toro, Project 8, Quezon City'),
    'novaliches district hospital': (14.70054, 121.03438, '683 Quirino Highway, Barangay San Bartolome, Novaliches, Quezon City'),
    'rosario maclang bautista general hospital': (14.6861, 121.0891, 'IBP Road, Batasan Hills, Quezon City'),
    'quirino memorial medical center': (14.62221, 121.0722, 'Project 4, Quezon City'),
    'east avenue medical center': (14.64191, 121.04792, 'East Avenue, Diliman, Quezon City'),
    'national kidney and transplant institute': (14.64725, 121.04725, 'East Avenue, Diliman, Quezon City'),
    'philippine heart center': (14.64392, 121.04842, 'East Avenue, Diliman, Quezon City'),
    'lung center of the philippines': (14.64747, 121.04574, 'Quezon Avenue, Barangay Central, Diliman, Quezon City'),
    "philippine children's medical center": (14.64759, 121.04144, 'Quezon Avenue, Quezon City'),
    'veterans memorial medical center': (14.65651, 121.04005, 'North Avenue, Diliman, Quezon City'),
}


def _known_key(name):
    return ' '.join(name.replace('\u2019', "'").lower().split())


def geocode_hospital(name):
    """Return (latitude, longitude, display_name) for a hospital, else None.

    Never raises. Network failures, timeouts and unusable payloads all come
    back as None so the caller keeps working without a map pin instead of
    falling back to an invented default location.
    """
    query = (name or '').strip()
    if not query:
        return None

    known = KNOWN_HOSPITALS.get(_known_key(query))
    if known is not None:
        return known

    key = query.lower()
    if key in _cache:
        return _cache[key]

    params = urllib.parse.urlencode({
        'q': f'{query}, Philippines',
        'format': 'jsonv2',
        'limit': 1,
        'countrycodes': 'ph',
    })
    http_request = urllib.request.Request(
        f'{NOMINATIM_SEARCH_URL}?{params}',
        headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'},
    )

    payload = None
    try:
        with urllib.request.urlopen(http_request, timeout=TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode('utf-8'))
    except (urllib.error.URLError, OSError, ValueError):
        payload = None

    result = None
    if isinstance(payload, list) and payload:
        first = payload[0]
        try:
            result = (
                float(first['lat']),
                float(first['lon']),
                (first.get('display_name') or '').strip(),
            )
        except (KeyError, TypeError, ValueError):
            result = None

    if result is not None:
        _cache[key] = result
    return result
