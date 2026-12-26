#include "phemeclient.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonArray>
#include <QJsonObject>
#include <QNetworkCookie>
#include <QNetworkRequest>
#include <QStandardPaths>
#include <QTimer>
#include <QUrlQuery>

// Qt 5.6 has no request timeout (QNetworkRequest::setTransferTimeout is
// Qt 5.15+), so stalled requests are aborted manually in send().
static const int kRequestTimeoutMs = 10000;

// Obfuscation for the saved password. NOT encryption — there is no key
// management on Sailfish OS — but keeps the plaintext out of the config file.
static QString obfuscate(const QString &plain)
{
    QByteArray ba = plain.toUtf8();
    for (int i = 0; i < ba.size(); ++i)
        ba[i] = ba[i] ^ char(0x5A);
    return QString::fromLatin1(ba.toBase64());
}

static QString deobfuscate(const QString &encoded)
{
    QByteArray ba = QByteArray::fromBase64(encoded.toLatin1());
    for (int i = 0; i < ba.size(); ++i)
        ba[i] = ba[i] ^ char(0x5A);
    return QString::fromUtf8(ba);
}

PhemeClient::PhemeClient(QObject *parent)
    : QObject(parent), m_settings(QStringLiteral("harbour-pheme"), QStringLiteral("pheme"))
{
    // Keep cookies (session + csrftoken) for the lifetime of the app.
    m_nam.setCookieJar(new QNetworkCookieJar(this));
    restoreSettings();
}

QString PhemeClient::serverUrl() const { return m_serverUrl; }

void PhemeClient::setServerUrl(const QString &url)
{
    QString cleaned = url.trimmed();
    while (cleaned.endsWith(QLatin1Char('/')))
        cleaned.chop(1);
    if (cleaned != m_serverUrl) {
        m_serverUrl = cleaned;
        persistSettings();
        emit serverUrlChanged();
    }
}

QString PhemeClient::username() const { return m_username; }

void PhemeClient::setUsername(const QString &name)
{
    if (name != m_username) {
        m_username = name;
        persistSettings();
        emit usernameChanged();
    }
}

QString PhemeClient::password() const { return m_password; }

void PhemeClient::setPassword(const QString &password)
{
    if (password != m_password) {
        m_password = password;
        persistSettings();
        emit passwordChanged();
    }
}

QString PhemeClient::mapStyle() const { return m_mapStyle; }

void PhemeClient::setMapStyle(const QString &style)
{
    if (style != m_mapStyle) {
        m_mapStyle = style;
        persistSettings();
        emit mapStyleChanged();
    }
}

bool PhemeClient::loggedIn() const { return m_loggedIn; }

QString PhemeClient::csrfToken() const
{
    return m_csrfValue;
}

void PhemeClient::persistSettings()
{
    m_settings.setValue(QStringLiteral("serverUrl"), m_serverUrl);
    m_settings.setValue(QStringLiteral("username"), m_username);
    m_settings.setValue(QStringLiteral("password"), obfuscate(m_password));
    m_settings.setValue(QStringLiteral("sessionCookie"), m_sessionValue);
    m_settings.setValue(QStringLiteral("csrfCookie"), m_csrfValue);
    m_settings.setValue(QStringLiteral("mapStyle"), m_mapStyle);
}

void PhemeClient::restoreSettings()
{
    m_serverUrl = m_settings.value(QStringLiteral("serverUrl"),
                                    QStringLiteral("http://localhost:8000")).toString();
    m_username = m_settings.value(QStringLiteral("username")).toString();
    m_password = deobfuscate(m_settings.value(QStringLiteral("password")).toString());
    m_sessionValue = m_settings.value(QStringLiteral("sessionCookie")).toString();
    m_csrfValue = m_settings.value(QStringLiteral("csrfCookie")).toString();
    m_mapStyle = m_settings.value(QStringLiteral("mapStyle"),
                                  QStringLiteral("liberty")).toString();
}

void PhemeClient::send(const QString &tag, const QString &method, const QString &path,
                       const QByteArray &body, const QString &contentType)
{
    if (m_serverUrl.isEmpty()) {
        emit finished(tag, QVariant(), QStringLiteral("No server URL configured"));
        return;
    }
    QNetworkRequest request(QUrl(m_serverUrl + path));
    request.setHeader(QNetworkRequest::ContentTypeHeader, contentType);
    // Ask the server for a JSON 200 on /login instead of a 303 redirect, so
    // the session cookie lands on the final response (Qt 5.6 follows
    // redirects and drops intermediate Set-Cookie headers).
    if (path == QLatin1String("/login"))
        request.setRawHeader("Accept", "application/json");
    // Explicit Cookie header (see phemeclient.h for why not the jar).
    QString cookieHeader;
    if (!m_sessionValue.isEmpty())
        cookieHeader += "session=" + m_sessionValue;
    if (!m_csrfValue.isEmpty())
        cookieHeader += (cookieHeader.isEmpty() ? QString() : QStringLiteral("; ")) + QStringLiteral("csrftoken=") + m_csrfValue;
    if (!cookieHeader.isEmpty())
        request.setRawHeader("Cookie", cookieHeader.toUtf8());
    // Note: no RedirectPolicyAttribute — that is Qt 5.9+; Sailfish ships
    // Qt 5.6. A 303 from POST /login is treated as success (status < 400)
    // and the session is verified by the chained GET /api/me.

    // Double-submit CSRF: echo the csrftoken cookie as a header on unsafe requests.
    if (method != QLatin1String("GET")) {
        const QString token = csrfToken();
        if (!token.isEmpty())
            request.setRawHeader("X-CSRFToken", token.toUtf8());
    }

    QNetworkReply *reply = nullptr;
    if (method == QLatin1String("GET"))
        reply = m_nam.get(request);
    else if (method == QLatin1String("POST"))
        reply = m_nam.post(request, body);
    else if (method == QLatin1String("PUT"))
        reply = m_nam.put(request, body);
    else if (method == QLatin1String("DELETE"))
        reply = m_nam.deleteResource(request);
    else {
        emit finished(tag, QVariant(), QStringLiteral("Unsupported method: ") + method);
        return;
    }
    const QMetaObject::Connection finishedConnection =
        connect(reply, &QNetworkReply::finished, this, [this, tag, reply]() { handleReply(tag, reply); });

    // A server that accepts the connection but never answers would otherwise
    // leave callers waiting forever: abort stalled requests and report a
    // network error so the UI always settles (boot page falls through to the
    // login screen instead of blocking on "Loading…").
    QTimer *timeoutTimer = new QTimer(reply);
    timeoutTimer->setSingleShot(true);
    connect(timeoutTimer, &QTimer::timeout, this, [this, tag, reply, finishedConnection]() {
        if (reply->isFinished())
            return; // completed normally just before the timeout fired
        QObject::disconnect(finishedConnection);
        reply->abort();
        reply->deleteLater();
        emit finished(tag, QVariant(), QStringLiteral("Cannot reach server: request timed out"));
    });
    timeoutTimer->start(kRequestTimeoutMs);
}

void PhemeClient::handleReply(const QString &tag, QNetworkReply *reply)
{
    reply->deleteLater();
    // Qt 5.6 (Sailfish) does not feed Set-Cookie of a 303 redirect response
    // into the cookie jar, which would lose the session cookie from
    // POST /login. Parse the raw headers and keep the cookies ourselves.
    const QList<QByteArray> rawHeaders = reply->rawHeaderList();
    for (const QByteArray &name : rawHeaders) {
        if (qstricmp(name.constData(), "set-cookie") != 0)
            continue;
        for (const QNetworkCookie &c : QNetworkCookie::parseCookies(reply->rawHeader(name))) {
            const QString value = QString::fromUtf8(c.value());
            if (c.name() == "session")
                m_sessionValue = value;
            else if (c.name() == "csrftoken")
                m_csrfValue = value;
        }
    }
    if (tag == QLatin1String("login") || tag == QLatin1String("logout"))
        persistSettings();
    const QByteArray data = reply->readAll();
    const int status = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();

    if (reply->error() != QNetworkReply::NoError && status == 0) {
        emit finished(tag, QVariant(), QStringLiteral("Cannot reach server: ") + reply->errorString());
        return;
    }

    QVariant result;
    QString error;
    const QJsonDocument doc = QJsonDocument::fromJson(data);
    if (doc.isArray())
        result = doc.array().toVariantList();
    else if (doc.isObject())
        result = doc.object().toVariantMap();

    if (status >= 400) {
        const QVariantMap obj = result.toMap();
        error = obj.value(QStringLiteral("detail")).toString();
        if (error.isEmpty())
            error = QStringLiteral("HTTP %1").arg(status);
    }
    emit finished(tag, result, error);

    // Always chain the session check after a login POST — on failure the
    // /api/me 401 is what tells the UI the sign-in was rejected (otherwise
    // the login promise would never settle and the UI would hang).
    if (tag == QLatin1String("login"))
        fetchMe();
    else if (tag == QLatin1String("me")) {
        const bool ok = error.isEmpty();
        if (ok != m_loggedIn) {
            m_loggedIn = ok;
            emit loggedInChanged();
        }
    }
}

// POST /login is form-encoded; success is a 303 redirect to / which the
// network stack follows, so afterwards we confirm with GET /api/me.
void PhemeClient::login(const QString &username, const QString &password)
{
    setUsername(username);
    QUrlQuery form;
    form.addQueryItem(QStringLiteral("username"), username);
    form.addQueryItem(QStringLiteral("password"), password);
    send(QStringLiteral("login"), QStringLiteral("POST"), QStringLiteral("/login"),
         form.toString(QUrl::FullyEncoded).toUtf8());
    // handleReply() chains GET /api/me once the POST settles, so the
    // session cookie is set before we verify it.
}

void PhemeClient::logout()
{
    send(QStringLiteral("logout"), QStringLiteral("POST"), QStringLiteral("/logout"));
    m_sessionValue.clear();
    m_csrfValue.clear();
    m_password.clear();
    persistSettings();
    m_loggedIn = false;
    emit loggedInChanged();
}

void PhemeClient::fetchMe()
{
    send(QStringLiteral("me"), QStringLiteral("GET"), QStringLiteral("/api/me"));
}

void PhemeClient::fetchReviews(int limit, int offset, const QString &scope, const QString &q)
{
    QUrlQuery query;
    query.addQueryItem(QStringLiteral("limit"), QString::number(limit));
    query.addQueryItem(QStringLiteral("offset"), QString::number(offset));
    if (!scope.isEmpty())
        query.addQueryItem(QStringLiteral("scope"), scope);
    if (!q.isEmpty())
        query.addQueryItem(QStringLiteral("q"), q);
    send(QStringLiteral("reviews"), QStringLiteral("GET"),
         QStringLiteral("/api/reviews?") + query.toString(QUrl::FullyEncoded));
}

void PhemeClient::fetchReview(int id)
{
    send(QStringLiteral("review"), QStringLiteral("GET"),
         QStringLiteral("/api/reviews/%1").arg(id));
}

void PhemeClient::fetchFollowing()
{
    send(QStringLiteral("following"), QStringLiteral("GET"),
         QStringLiteral("/api/me/following"));
}

void PhemeClient::fetchUserProfile(int id)
{
    send(QStringLiteral("profile"), QStringLiteral("GET"),
         QStringLiteral("/api/users/%1").arg(id));
}

void PhemeClient::follow(const QString &target)
{
    QUrlQuery form;
    form.addQueryItem(QStringLiteral("target"), target);
    send(QStringLiteral("follow"), QStringLiteral("POST"), QStringLiteral("/api/follow"),
         form.toString(QUrl::FullyEncoded).toUtf8());
}

void PhemeClient::unfollow(const QString &target)
{
    QUrlQuery form;
    form.addQueryItem(QStringLiteral("target"), target);
    send(QStringLiteral("unfollow"), QStringLiteral("POST"), QStringLiteral("/api/unfollow"),
         form.toString(QUrl::FullyEncoded).toUtf8());
}

// ── Admin API ────────────────────────────────────────────────────────────

void PhemeClient::fetchAdminUsers()
{
    send(QStringLiteral("admin-users"), QStringLiteral("GET"),
         QStringLiteral("/api/admin/users"));
}

void PhemeClient::fetchAdminInvites()
{
    send(QStringLiteral("admin-invites"), QStringLiteral("GET"),
         QStringLiteral("/api/admin/invites"));
}

void PhemeClient::createUser(const QString &username, const QString &displayName,
                             const QString &password, bool isAdmin)
{
    QUrlQuery form;
    form.addQueryItem(QStringLiteral("username"), username);
    form.addQueryItem(QStringLiteral("display_name"), displayName);
    form.addQueryItem(QStringLiteral("password"), password);
    form.addQueryItem(QStringLiteral("is_admin"), isAdmin ? QStringLiteral("true") : QStringLiteral("false"));
    send(QStringLiteral("admin-create-user"), QStringLiteral("POST"),
         QStringLiteral("/api/admin/users"), form.toString(QUrl::FullyEncoded).toUtf8());
}

void PhemeClient::setUserAdmin(int id, bool makeAdmin)
{
    send(QStringLiteral("admin-set-admin"), QStringLiteral("POST"),
         QStringLiteral("/api/admin/users/%1/%2").arg(id).arg(makeAdmin ? "promote" : "demote"));
}

void PhemeClient::setUserSuspended(int id, bool suspended)
{
    send(QStringLiteral("admin-set-suspended"), QStringLiteral("POST"),
         QStringLiteral("/api/admin/users/%1/%2").arg(id).arg(suspended ? "suspend" : "unsuspend"));
}

void PhemeClient::deleteUser(int id)
{
    send(QStringLiteral("admin-delete-user"), QStringLiteral("DELETE"),
         QStringLiteral("/api/admin/users/%1").arg(id));
}

void PhemeClient::createInvite(int expiresInDays)
{
    QUrlQuery form;
    if (expiresInDays >= 0)
        form.addQueryItem(QStringLiteral("expires_in_days"), QString::number(expiresInDays));
    send(QStringLiteral("admin-create-invite"), QStringLiteral("POST"),
         QStringLiteral("/api/admin/invites"), form.toString(QUrl::FullyEncoded).toUtf8());
}

void PhemeClient::deleteInvite(int id)
{
    send(QStringLiteral("admin-delete-invite"), QStringLiteral("DELETE"),
         QStringLiteral("/api/admin/invites/%1").arg(id));
}

void PhemeClient::createReview(const QVariantMap &payload)
{
    const QByteArray body = QJsonDocument::fromVariant(payload).toJson(QJsonDocument::Compact);
    send(QStringLiteral("create"), QStringLiteral("POST"), QStringLiteral("/api/reviews"),
         body, QStringLiteral("application/json"));
}

void PhemeClient::updateReview(int id, const QVariantMap &payload)
{
    const QByteArray body = QJsonDocument::fromVariant(payload).toJson(QJsonDocument::Compact);
    send(QStringLiteral("update"), QStringLiteral("PUT"),
         QStringLiteral("/api/reviews/%1").arg(id), body,
         QStringLiteral("application/json"));
}

void PhemeClient::deleteReview(int id)
{
    send(QStringLiteral("delete"), QStringLiteral("DELETE"),
         QStringLiteral("/api/reviews/%1").arg(id));
}

void PhemeClient::geocode(const QString &query)
{
    QUrlQuery q;
    q.addQueryItem(QStringLiteral("q"), query);
    send(QStringLiteral("geocode"), QStringLiteral("GET"),
         QStringLiteral("/api/geocode?") + q.toString(QUrl::FullyEncoded));
}

void PhemeClient::geocodeInBounds(const QString &query, double minLat, double maxLat,
                                  double minLng, double maxLng)
{
    QUrlQuery q;
    q.addQueryItem(QStringLiteral("q"), query);
    q.addQueryItem(QStringLiteral("min_lat"), QString::number(minLat, 'f', 6));
    q.addQueryItem(QStringLiteral("max_lat"), QString::number(maxLat, 'f', 6));
    q.addQueryItem(QStringLiteral("min_lng"), QString::number(minLng, 'f', 6));
    q.addQueryItem(QStringLiteral("max_lng"), QString::number(maxLng, 'f', 6));
    send(QStringLiteral("geocode"), QStringLiteral("GET"),
         QStringLiteral("/api/geocode?") + q.toString(QUrl::FullyEncoded));
}

void PhemeClient::reverseGeocode(double lat, double lon)
{
    QUrlQuery q;
    q.addQueryItem(QStringLiteral("lat"), QString::number(lat, 'f', 6));
    q.addQueryItem(QStringLiteral("lon"), QString::number(lon, 'f', 6));
    send(QStringLiteral("reverse-geocode"), QStringLiteral("GET"),
         QStringLiteral("/api/reverse-geocode?") + q.toString(QUrl::FullyEncoded));
}

// ── OSM tiles ────────────────────────────────────────────────────────────
// OSM's tile usage policy blocks clients that do not identify themselves,
// so every direct tile request carries a descriptive User-Agent. Tiles are
// immutable, so they are cached on disk under the app's cache dir.

QString PhemeClient::tileCacheDir() const
{
    return QStandardPaths::writableLocation(QStandardPaths::CacheLocation)
           + QStringLiteral("/tiles");
}

QString PhemeClient::tileCachePath(int z, int x, int y) const
{
    const QString path = tileCacheDir() + QStringLiteral("/%1/%2/%3.png")
                             .arg(z).arg(x).arg(y);
    return QFile::exists(path) ? path : QString();
}

void PhemeClient::fetchTile(int z, int x, int y)
{
    const QString tag = QStringLiteral("tile:%1:%2:%3").arg(z).arg(x).arg(y);
    const QString path = tileCacheDir() + QStringLiteral("/%1/%2/%3.png")
                             .arg(z).arg(x).arg(y);
    if (QFile::exists(path)) {
        emit finished(tag, path, QString());
        return;
    }
    QNetworkRequest request(QUrl(QStringLiteral(
        "https://tile.openstreetmap.org/%1/%2/%3.png").arg(z).arg(x).arg(y)));
    // Identify the client as required by the OSM tile usage policy.
    request.setRawHeader("User-Agent",
        "harbour-pheme/0.1 (+https://forge.mielle.dev/MielleLabs/pheme)");
    request.setRawHeader("Referer", m_serverUrl.toUtf8());
    QNetworkReply *reply = m_nam.get(request);
    connect(reply, &QNetworkReply::finished, this, [this, tag, path, reply]() {
        reply->deleteLater();
        const int status = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        if (reply->error() != QNetworkReply::NoError || status >= 400) {
            emit finished(tag, QVariant(), QStringLiteral("HTTP %1").arg(status));
            return;
        }
        const QByteArray data = reply->readAll();
        QDir().mkpath(QFileInfo(path).absolutePath());
        QFile f(path);
        if (f.open(QIODevice::WriteOnly)) {
            f.write(data);
            f.close();
            emit finished(tag, path, QString());
        } else {
            emit finished(tag, QVariant(), QStringLiteral("Cannot write tile cache"));
        }
    });
}
