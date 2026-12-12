// Callback-style wrapper around the C++ PhemeClient context property.
// NOTE: Qt 5.6's QML JS engine has no Promise — use callbacks:
//   Api.reviews(50, 0, "all", "", function(list) { ... }, function(err) { ... })
//
// No ".pragma library" on purpose: pragma-library scripts run in a shared
// scope WITHOUT access to QML context properties like `phemeClient`.

function _call(tag, fn, onOk, onErr) {
    var handler = function(t, result, error) {
        if (t !== tag) return
        phemeClient.finished.disconnect(handler)
        if (error === "") onOk(result)
        else if (onErr) onErr(error)
    }
    phemeClient.finished.connect(handler)
    fn()
}

function login(username, password, onOk, onErr) {
    _call("me", function() { phemeClient.login(username, password) }, onOk, onErr)
}

function logout(onOk, onErr) {
    _call("logout", function() { phemeClient.logout() }, onOk, onErr)
}

function me(onOk, onErr) {
    _call("me", function() { phemeClient.fetchMe() }, onOk, onErr)
}

function reviews(limit, offset, scope, q, onOk, onErr) {
    _call("reviews", function() { phemeClient.fetchReviews(limit, offset, scope, q) }, onOk, onErr)
}

function review(id, onOk, onErr) {
    _call("review", function() { phemeClient.fetchReview(id) }, onOk, onErr)
}

function createReview(payload, onOk, onErr) {
    _call("create", function() { phemeClient.createReview(payload) }, onOk, onErr)
}

function updateReview(id, payload, onOk, onErr) {
    _call("update", function() { phemeClient.updateReview(id, payload) }, onOk, onErr)
}

function deleteReview(id, onOk, onErr) {
    _call("delete", function() { phemeClient.deleteReview(id) }, onOk, onErr)
}

function geocode(query, onOk, onErr) {
    _call("geocode", function() { phemeClient.geocode(query) }, onOk, onErr)
}

// Reverse geocode a point via the server (POI-prioritised): the response
// is an object { display_name, address, candidates: [ { name, type, value,
// lat, lon, distance_m, tags }, ... ] } — the distance-sorted reviewable
// places around the point, for the user to pick from.
function reverseGeocode(lat, lon, onOk, onErr) {
    _call("reverse-geocode", function() { phemeClient.reverseGeocode(lat, lon) }, onOk, onErr)
}

// GET /api/me/following → { following: [ { actor_uri, username, display_name } ] }
function following(onOk, onErr) {
    _call("following", function() { phemeClient.fetchFollowing() }, onOk, onErr)
}

// GET /api/users/{id} → { id, username, display_name, actor_uri, review_count, reviews }
function userProfile(id, onOk, onErr) {
    _call("profile", function() { phemeClient.fetchUserProfile(id) }, onOk, onErr)
}

function follow(target, onOk, onErr) {
    _call("follow", function() { phemeClient.follow(target) }, onOk, onErr)
}

function unfollow(target, onOk, onErr) {
    _call("unfollow", function() { phemeClient.unfollow(target) }, onOk, onErr)
}

// Admin API (server enforces admin-only).
function adminUsers(onOk, onErr) {
    _call("admin-users", function() { phemeClient.fetchAdminUsers() }, onOk, onErr)
}
function adminInvites(onOk, onErr) {
    _call("admin-invites", function() { phemeClient.fetchAdminInvites() }, onOk, onErr)
}
function adminCreateUser(username, displayName, password, isAdmin, onOk, onErr) {
    _call("admin-create-user", function() {
        phemeClient.createUser(username, displayName, password, isAdmin)
    }, onOk, onErr)
}
function adminSetAdmin(id, makeAdmin, onOk, onErr) {
    _call("admin-set-admin", function() { phemeClient.setUserAdmin(id, makeAdmin) }, onOk, onErr)
}
function adminSetSuspended(id, suspended, onOk, onErr) {
    _call("admin-set-suspended", function() { phemeClient.setUserSuspended(id, suspended) }, onOk, onErr)
}
function adminDeleteUser(id, onOk, onErr) {
    _call("admin-delete-user", function() { phemeClient.deleteUser(id) }, onOk, onErr)
}
function adminCreateInvite(expiresInDays, onOk, onErr) {
    _call("admin-create-invite", function() { phemeClient.createInvite(expiresInDays) }, onOk, onErr)
}
function adminDeleteInvite(id, onOk, onErr) {
    _call("admin-delete-invite", function() { phemeClient.deleteInvite(id) }, onOk, onErr)
}

// Place search for the map page's SearchResultsPage.
//
// Primary endpoint: GET /api/geocode?q=... — the server's Nominatim proxy,
// expected to answer with a JSON array of results shaped like
//   [ { "display_name": "...", "lat": "...", "lon": "...",
//       "type": "...", "address": { ... } }, ... ]
// When `bounds` ({ minLat, maxLat, minLng, maxLng }) is given, the search is
// restricted to that map viewport (server maps it to Nominatim viewbox).
//
// Fallback: when the server offers no place-search endpoint (or it errors),
// fetch all reviews and filter client-side on the review's place name,
// collapsing to one entry per distinct place.
function searchPlaces(query, bounds, onOk, onErr) {
    var onSearchErr = function(err) {
        reviews(1000, 0, "all", "", function(items) {
            var needle = query.trim().toLowerCase()
            var seen = {}
            var places = []
            for (var i = 0; i < items.length; i++) {
                var r = items[i]
                var name = (r.place_name || "").trim()
                if (name.length === 0) continue
                if (needle.length > 0 && name.toLowerCase().indexOf(needle) === -1) continue
                var key = name.toLowerCase()
                if (seen[key]) continue
                seen[key] = true
                places.push({
                    display_name: name,
                    lat: String(r.latitude),
                    lon: String(r.longitude),
                    address: r.place_address || ""
                })
            }
            onOk(places)
        }, onErr)
    }
    if (bounds) {
        _call("geocode", function() {
            phemeClient.geocodeInBounds(query, bounds.minLat, bounds.maxLat,
                                        bounds.minLng, bounds.maxLng)
        }, onOk, onSearchErr)
    } else {
        geocode(query, onOk, onSearchErr)
    }
}

// Download one OSM tile into the on-disk cache (identified User-Agent) and
// call onOk with the local file path. The completion tag is "tile:z:x:y".
function tile(z, x, y, onOk, onErr) {
    var tag = "tile:" + z + ":" + x + ":" + y
    var handler = function(t, result, error) {
        if (t !== tag) return
        phemeClient.finished.disconnect(handler)
        if (error === "") onOk(result)
        else if (onErr) onErr(error)
    }
    phemeClient.finished.connect(handler)
    phemeClient.fetchTile(z, x, y)
}
