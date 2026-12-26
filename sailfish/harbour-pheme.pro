TARGET = harbour-pheme

CONFIG += sailfishapp

QT += network positioning

SOURCES += src/main.cpp \
    src/phemeclient.cpp

HEADERS += src/phemeclient.h

OTHER_FILES += qml/harbour-pheme.qml \
    qml/js/api.js \
    qml/pages/LoginPage.qml \
    qml/pages/ReviewsPage.qml \
    qml/pages/MapPage.qml \
    qml/pages/MapStylePage.qml \
    qml/pages/SearchResultsPage.qml \
    qml/pages/PlacePage.qml \
    qml/pages/ProfilePage.qml \
    qml/pages/AdminPage.qml \
    qml/pages/ReviewDetailPage.qml \
    qml/pages/NewReviewPage.qml \
    qml/components/ReviewCard.qml \
    qml/components/RatingStars.qml \
    rpm/harbour-pheme.spec \
    rpm/harbour-pheme.yaml \
    harbour-pheme.desktop

SAILFISHAPP_ICONS = 86x86 108x108 128x128 172x172

DISTFILES += \
    qml/harbour-pheme.qml \
    qml/js/api.js \
    qml/pages/*.qml \
    qml/components/*.qml
