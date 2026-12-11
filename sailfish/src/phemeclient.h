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
    Q_PROPERTY(bool loggedIn READ loggedIn NOTIFY loggedInChanged)

public:
    explicit PhemeClient(QObject *parent = nullptr);

    QString serverUrl() const;
    void setServerUrl(const QString &url);
    QString username() const;
    void setUsername(const QString &name);
    bool loggedIn() const;

    // Each method emits finished(result, error) when the request completes.
    // result is a QVariantMap (object) or QVariantList (array).
    Q_INVOKABLE void login(const QString &username, const QString &password);
    Q_INVOKABLE void logout();
    Q_INVOKABLE void fetchMe();
    Q_INVOKABLE void fetchReviews(int limit, int offset, const QString &scope, const QString &q);
    Q_INVOKABLE void fetchReview(int id);
    Q_INVOKABLE void createReview(const QVariantMap &payload);
    Q_INVOKABLE void deleteReview(int id);
    Q_INVOKABLE void geocode(const QString &query);

signals:
    void serverUrlChanged();
    void usernameChanged();
    void loggedInChanged();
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

    QNetworkAccessManager m_nam;
    QSettings m_settings;
    QString m_serverUrl;
    QString m_username;
    // Session cookie values (without the "name=" part). The QNetworkCookieJar
    // is unreliable on Qt 5.6 for 303 responses (drops Set-Cookie / crashes on
    // empty-domain cookies), so we set the Cookie header explicitly instead.
    QString m_sessionValue;
    QString m_csrfValue;
    bool m_loggedIn = false;
};

#endif // PHEMECLIENT_H
