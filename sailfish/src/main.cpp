#include <QGuiApplication>
#include <QQmlContext>
#include <QQuickView>
#include <QtQml>
#include <sailfishapp.h>

#include "phemeclient.h"

int main(int argc, char *argv[])
{
    QScopedPointer<QGuiApplication> app(SailfishApp::application(argc, argv));
    app->setApplicationName(QStringLiteral("harbour-pheme"));
    app->setOrganizationName(QStringLiteral("harbour-pheme"));

    PhemeClient client;
    qmlRegisterUncreatableType<PhemeClient>("harbour.pheme", 1, 0, "PhemeClient",
                                            QStringLiteral("Provided as context property"));

    // sailfishapp installs the QML tree as files under
    // /usr/share/harbour-pheme/qml — resolve via SailfishApp::pathTo,
    // not a qrc URL.
    QScopedPointer<QQuickView> view(SailfishApp::createView());
    view->engine()->rootContext()->setContextProperty(QStringLiteral("phemeClient"), &client);
    view->setSource(SailfishApp::pathTo(QStringLiteral("qml/harbour-pheme.qml")));
    if (view->status() == QQuickView::Error)
        return 1;
    view->showFullScreen();

    return app->exec();
}
