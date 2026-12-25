"""Uygulama giriş noktası.

Çalıştırma:
    py -3 main.py                      # arayüzü aç
    py -3 main.py --arka-uc webcam --otomatik-baslat
    py -3 main.py --otomatik-test --ekran-goruntusu cikti.png   # 3 sn çalış ve çık
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

# Proje kökünü import yoluna ekle — VS Code'dan hangi klasörde çalıştırılırsa
# çalıştırılsın 'kamera' ve 'arayuz' paketleri bulunsun diye.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from arayuz.ana_pencere import AnaPencere  # noqa: E402
from kamera.fabrika import ARKA_UCLAR  # noqa: E402

KOYU_TEMA = """
QMainWindow, QWidget { background: #14171a; color: #e6edf3; }
QToolBar { background: #1b1f24; border: none; padding: 6px; spacing: 6px; }
QLabel { color: #b7c0ca; }
QComboBox {
    background: #232a31; color: #e6edf3; border: 1px solid #303941;
    border-radius: 4px; padding: 5px 8px;
}
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView {
    background: #232a31; color: #e6edf3; selection-background-color: #0f4c81;
}
QPushButton {
    background: #232a31; color: #e6edf3; border: 1px solid #303941;
    border-radius: 4px; padding: 6px 14px;
}
QPushButton:hover:enabled { background: #2c343d; border-color: #3d4650; }
QPushButton:pressed:enabled { background: #0f4c81; }
QPushButton:disabled { color: #5c6672; border-color: #232a31; }
QStatusBar { background: #1b1f24; color: #97a3b0; }
"""


def olustur_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Qt kamera entegrasyonu")
    p.add_argument("--arka-uc", choices=list(ARKA_UCLAR),
                   help="Açılışta seçili gelecek arka uç")
    p.add_argument("--otomatik-baslat", action="store_true",
                   help="Kamerayı açıp canlı görüntüyü kendiliğinden başlat")
    p.add_argument("--otomatik-test", action="store_true",
                   help="Kamerayı aç, akışı başlat, fotoğraf çek, ölçümleri yazdır "
                        "ve çık (duman testi)")
    p.add_argument("--ekran-goruntusu", metavar="PNG",
                   help="--otomatik-test sırasında pencerenin görüntüsünü kaydeder. "
                        "Verilmezse görüntü kaydedilmez, yalnızca ölçüm yazdırılır.")
    p.add_argument("--test-suresi", type=float, default=3.0,
                   help="--otomatik-test için saniye (varsayılan 3)")
    return p


def main() -> int:
    args = olustur_parser().parse_args()

    uygulama = QApplication(sys.argv)
    uygulama.setApplicationName("Kamera Entegrasyonu")
    uygulama.setStyleSheet(KOYU_TEMA)

    pencere = AnaPencere()

    if args.arka_uc:
        i = pencere.arka_uc_kutusu.findData(args.arka_uc)
        if i >= 0:
            pencere.arka_uc_kutusu.setCurrentIndex(i)

    pencere.show()

    if args.otomatik_baslat or args.otomatik_test:
        # Pencere görünür olduktan sonra çalışsın diye olay döngüsüne bırakılır.
        QTimer.singleShot(300, pencere._ac_kapat)
        QTimer.singleShot(700, pencere._akis_baslat_durdur)

    if args.otomatik_test:
        sure_ms = int(args.test_suresi * 1000)

        # Süre dolmadan önce fotoğraf çekme yolunu da sına.
        QTimer.singleShot(int(sure_ms * 0.6), pencere._fotograf_cek)

        def bitir() -> None:
            if args.ekran_goruntusu:
                hedef = Path(args.ekran_goruntusu).resolve()
                hedef.parent.mkdir(parents=True, exist_ok=True)
                pencere.grab().save(str(hedef))
                print(f"Ekran goruntusu: {hedef}")
            print(f"Yakalama FPS : {pencere._yakalama_fps:.1f}")
            print(f"Ekran FPS    : {pencere.goruntu.ekran_fps:.1f}")
            print(f"Toplam kare  : {pencere._toplam_kare}")
            print(f"Cozunurluk   : {pencere.et_cozunurluk['deger'].text()}")
            print(f"Cekilen foto : {pencere._cekilen_foto}")
            basarili = pencere._toplam_kare > 0
            pencere.close()
            uygulama.exit(0 if basarili else 1)

        QTimer.singleShot(sure_ms, bitir)

    return uygulama.exec()


if __name__ == "__main__":
    raise SystemExit(main())
