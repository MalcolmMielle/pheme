#ifndef PHEMECLIENT_H
#define PHEMECLIENT_H

#include <QNetworkAccessManager>
#include <QNetworkCookieJar>
#include <QNetworkReply>
#include <QObject>
#include <QSettings>
#include <QVariantMap>

// Thin JSON API client for a Pheme server.
//
// Owns a QNetworkAccessManager with a persistent cookie jar, so the
// session cookie and the csrftoken cookie (double-submit CSRF) are
// stored and replayed automatically. On every unsafe request (POST /
// PUT / DELETE) the csrftoken cookie value is sent back as the
// X-CSRFToken header, as required by the server.
class PhemeClient : public QObject
{
    Q_OBJECT
    Q_PROPERTY(QString serverUrl READ serverUrl WRITE setServerUrl NOTIFY serverUrlChanged)
    Q_PROPERTY(QString username READ username WRITE setUsername NOTIFY usernameChanged)
    Q_PROPERTY(QString password READ password WRITE setPassword NOTIFY passwordChanged)
    Q_PROPERTY(bool loggedIn READ loggedIn NOTIFY loggedInChanged)
    // OpenFreeMap basemap style id ("liberty", "bright", "positron", "dark",
    // "fiord") — persisted like the other settings.
    Q_PROPERTY(QString mapStyle READ mapStyle WRITE setMapStyle NOTIFY mapStyleChanged)

public:
    explicit PhemeClient(QObject *parent = nullptr);

    QString serverUrl() const;
    void setServerUrl(const QString &url);
    QString username() const;
    void setUsername(const QString &name);
    QString password() const;
    void setPassword(const QString &password);
    bool loggedIn() const;
    QString mapStyle() const;
    void setMapStyle(const QString &style);

    // Each method emits finished(result, error) when the request completes.
    // result is a QVariantMap (object) or QVariantList (array).
    Q_INVOKABLE void login(const QString &username, const QString &password);
    Q_INVOKABLE void logout();
    Q_INVOKABLE void fetchMe();
    Q_INVOKABLE void fetchReviews(int limit, int offset, const QString &scope, const QString &q);
    Q_INVOKABLE void fetchReview(int id);
    // GET /api/me/following → { following: [ { actor_uri, username, display_name } ] }
    Q_INVOKABLE void fetchFollowing();
    // GET /api/users/{id} → identity + review_count + reviews
    Q_INVOKABLE void fetchUserProfile(int id);
    // POST /api/follow, /api/unfollow (form field "target")
    Q_INVOKABLE void follow(const QString &target);
    Q_INVOKABLE void unfollow(const QString &target);
    // Admin API (server enforces admin-only; 403 otherwise).
    Q_INVOKABLE void fetchAdminUsers();    // GET /api/admin/users
    Q_INVOKABLE void fetchAdminInvites();  // GET /api/admin/invites
    Q_INVOKABLE void createUser(const QString &username, const QString &displayName,
                                const QString &password, bool isAdmin);
    Q_INVOKABLE void setUserAdmin(int id, bool makeAdmin);       // promote/demote
    Q_INVOKABLE void setUserSuspended(int id, bool suspended);   // suspend/unsuspend
    Q_INVOKABLE void deleteUser(int id);
    Q_INVOKABLE void createInvite(int expiresInDays);            // -1 = never expires
    Q_INVOKABLE void deleteInvite(int id);
    Q_INVOKABLE void createReview(const QVariantMap &payload);
    // PUT /api/reviews/{id} — author only (server enforces).
    Q_INVOKABLE void updateReview(int id, const QVariantMap &payload);
    Q_INVOKABLE void deleteReview(int id);
    Q_INVOKABLE void geocode(const QString &query);
    // Place search restricted to a map viewport: GET /api/geocode with
    // min_lat/max_lat/min_lng/max_lng (server maps them to Nominatim's
    // viewbox + bounded=1). Emits the same "geocode" tag.
    Q_INVOKABLE void geocodeInBounds(const QString &query, double minLat, double maxLat,
                                     double minLng, double maxLng);
    // Reverse geocode a point server-side (POI-prioritised): GET
    // /api/reverse-geocode?lat=..&lon=.. — result carries display_name,
    // address and a distance-sorted `candidates` list of reviewable places.
    Q_INVOKABLE void reverseGeocode(double lat, double lon);
    // Download one OSM tile with a policy-compliant User-Agent into the
    // on-disk cache and emit finished("tile:z:x:y", cacheFilePath, error).
    Q_INVOKABLE void fetchTile(int z, int x, int y);
    // Local cache path for a tile if it has already been downloaded, else "".
    Q_INVOKABLE QString tileCachePath(int z, int x, int y) const;

signals:
    void serverUrlChanged();
    void usernameChanged();
    void passwordChanged();
    void loggedInChanged();
    void mapStyleChanged();
    // Generic completion signal: tag identifies the request, result holds
    // the decoded JSON body (object or array), error is empty on success.
    void finished(const QString &tag, const QVariant &result, const QString &error);

private:
    void send(const QString &tag, const QString &method, const QString &path,
              const QByteArray &body = QByteArray(),
              const QString &contentType = QStringLiteral("application/x-www-form-urlencoded"));
    void handleReply(const QString &tag, QNetworkReply *reply);
    QString csrfToken() const;
    void persistSettings();
    void restoreSettings();
    QString tileCacheDir() const;

    QNetworkAccessManager m_nam;
    QSettings m_settings;
    QString m_serverUrl;
    QString m_username;
    // Saved password for silent re-login when the session cookie expires.
    // Stored obfuscated (XOR+base64) — Sailfish OS has no keychain, so this
    // is NOT encryption, just avoids plaintext on disk.
    QString m_password;
    // Session cookie values (without the "name=" part). The QNetworkCookieJar
    // is unreliable on Qt 5.6 for 303 responses (drops Set-Cookie / crashes on
    // empty-domain cookies), so we set the Cookie header explicitly instead.
    QString m_sessionValue;
    QString m_csrfValue;
    bool m_loggedIn = false;
    QString m_mapStyle = QStringLiteral("liberty");
};

#endif // PHEMECLIENT_H
