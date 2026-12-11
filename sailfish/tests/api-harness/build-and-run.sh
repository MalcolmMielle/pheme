#!/bin/bash
set -e
cd "$(dirname "$0")"
SRC="$(cd "$(dirname "$0")/../.." && pwd)/src"
T=SailfishOS-5.1.0.11-i486
sb2 -t $T -R moc "$SRC/phemeclient.h" -o moc_phemeclient.cpp
sb2 -t $T -R g++ -fPIC -std=c++11 -o harness harness.cpp "$SRC/phemeclient.cpp" moc_phemeclient.cpp \
    -I"$SRC" -I/usr/include/qt5 -I/usr/include/qt5/QtCore -I/usr/include/qt5/QtNetwork \
    -lQt5Core -lQt5Network
echo BUILD-OK
timeout 60 env QT_QPA_PLATFORM=offscreen ./harness "http://${1:-172.17.0.1}:8000" "${2:-alice}" "${3:-sailfish-test-1}"
echo "exit=$?"
