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

function deleteReview(id, onOk, onErr) {
    _call("delete", function() { phemeClient.deleteReview(id) }, onOk, onErr)
}

function geocode(query, onOk, onErr) {
    _call("geocode", function() { phemeClient.geocode(query) }, onOk, onErr)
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
