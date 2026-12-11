// Functional test harness for PhemeClient — runs inside the SDK build
// engine and exercises the same API calls the Sailfish app makes.
// Maps to README test cases TC-01/02/04/05/08/10/12.
#include <QCoreApplication>
#include <QDebug>
#include <QTimer>
#include <QVariantList>
#include <QVariantMap>
#include <QDateTime>
#include "phemeclient.h"

static int failures = 0;

static void check(bool ok, const QString &label)
{
    fprintf(stderr, "%s - %s\n", ok ? "PASS" : "FAIL", label.toUtf8().constData());
    if (!ok)
        ++failures;
}

int main(int argc, char *argv[])
{
    QCoreApplication app(argc, argv);
    if (argc < 4) {
        fprintf(stderr, "usage: harness <server-url> <username> <password>\n");
        return 2;
    }
    PhemeClient client;
    client.setServerUrl(QString::fromUtf8(argv[1]));
    const QString user = QString::fromUtf8(argv[2]);
    const QString pass = QString::fromUtf8(argv[3]);

    // Expected finished-tag per step; other tags (e.g. the "login" emission
    // that precedes the chained "me") are ignored.
    static const char *expected[] = { "me", "login", "login", "me", "reviews", "reviews",
                                      "create", "reviews", "delete", "reviews",
                                      "logout", "me" };
    int step = 0;
    int createdId = -1;
    // Unique token per run so the one-review-per-place rule never trips.
    const QString token = QStringLiteral("harness-%1").arg(QDateTime::currentMSecsSinceEpoch());

    QObject::connect(&client, &PhemeClient::finished, [&](const QString &tag, const QVariant &result, const QString &error) {
        if (step > 11 || tag != QLatin1String(expected[step]))
            return;
        switch (step) {
        case 0: // logged out -> /api/me must be rejected
            check(!error.isEmpty(), "TC-02a logged-out /api/me rejected (401)");
            ++step;
            client.login(user, QStringLiteral("definitely-wrong-password"));
            break;
        case 1: // TC-02: wrong password -> session must not be valid
            check(tag == "login" && !error.isEmpty() && !client.loggedIn(), "TC-02b wrong password rejected");
            ++step;
            client.login(user, pass);
            break;
        case 2: // good login POST accepted (client chains /api/me itself)
            check(tag == "login" && error.isEmpty(), "TC-01a login POST accepted (200 JSON)");
            ++step; // wait for the chained "me"
            break;
        case 3: // TC-01: chained /api/me succeeds
            check(tag == "me" && error.isEmpty(), "TC-01b login session valid (/api/me 200)");
            ++step;
            client.fetchReviews(200, 0, "all", "");
            break;
        case 4: // TC-04: review list comes back as a non-empty JSON array
            check(error.isEmpty() && result.toList().size() > 0, "TC-04 review list non-empty");
            ++step;
            client.fetchReviews(200, 0, "all", QStringLiteral("eiffel"));
            break;
        case 5: { // TC-05: search filter
            bool allMatch = error.isEmpty();
            for (const QVariant &v : result.toList())
                allMatch = allMatch && (v.toMap().value("content").toString().contains("eiffel", Qt::CaseInsensitive)
                                        || v.toMap().value("place_name").toString().contains("eiffel", Qt::CaseInsensitive));
            check(error.isEmpty() && allMatch, "TC-05 q=eiffel filters to matching reviews");
            ++step;
            QVariantMap payload;
            payload["content"] = token.toUtf8() + " smoke review";
            payload["rating"] = 4;
            const double off = (QDateTime::currentMSecsSinceEpoch() % 997) / 100000.0;
            payload["latitude"] = 48.8584 + off;
            payload["longitude"] = 2.2945 + off;
            payload["place_name"] = token + " POI";
            payload["place_address"] = "";
            client.createReview(payload);
            break;
        }
        case 6: // TC-08: create review (client sends X-CSRFToken automatically)
            fprintf(stderr, "  debug TC-08: error='%s'\n", error.toUtf8().constData());
            check(error.isEmpty(), "TC-08 create review accepted");
            createdId = result.toMap().value("review").toMap().value("id").toInt();
            ++step;
            client.fetchReviews(200, 0, "all", token);
            break;
        case 7: { // TC-08b: created review is listed
            bool found = false;
            for (const QVariant &v : result.toList())
                if (v.toMap().value("id").toInt() == createdId)
                    found = true;
            fprintf(stderr, "  debug TC-08b: error='%s' count=%d createdId=%d found=%d\n", error.toUtf8().constData(), (int)result.toList().size(), createdId, (int)found);
            check(error.isEmpty() && found, "TC-08b new review visible in list");
            ++step;
            client.deleteReview(createdId);
            break;
        }
        case 8: // TC-10: delete own review
            fprintf(stderr, "  debug TC-10: error='%s' id=%d\n", error.toUtf8().constData(), createdId);
            check(error.isEmpty(), "TC-10 delete own review accepted");
            ++step;
            client.fetchReviews(200, 0, "all", token);
            break;
        case 9: { // TC-10b: gone from list
            bool found = false;
            for (const QVariant &v : result.toList())
                if (v.toMap().value("id").toInt() == createdId)
                    found = true;
            check(error.isEmpty() && !found, "TC-10b deleted review no longer listed");
            ++step;
            client.logout();
            break;
        }
        case 10: // logout POST settled; now verify the session is gone
            ++step;
            client.fetchMe();
            break;
        case 11: // TC-12: after logout /api/me must fail again
            check(!error.isEmpty(), "TC-12 session cleared after logout");
            fprintf(stderr, "%s\n", failures == 0 ? "ALL TESTS PASSED" : QString("%1 TEST(S) FAILED").arg(failures).toUtf8().constData());
            app.exit(failures == 0 ? 0 : 1);
            return;
        }
    });

    fprintf(stderr, "harness starting, server=%s\n", argv[1]);
    QTimer::singleShot(0, [&]() { client.fetchMe(); });
    return app.exec();
}
