"""Pencereyi simülasyon kamerasıyla, ekran gerektirmeden sınar.

Çalıştırma (proje kökünde):  py -3 -m unittest discover -s tests -v
"""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
from PySide6.QtWidgets import QApplication

from arayuz import ana_pencere
from arayuz.goruntu_alani import numpy_to_qimage
from camera_sdk.base import CameraError
from kamera import fabrika
from kamera.base import KameraHatasi

uygulama = QApplication.instance() or QApplication([])


def bekle(kosul, sure=5.0):
    bitis = time.monotonic() + sure
    while time.monotonic() < bitis:
        uygulama.processEvents()
        if kosul():
            return True
        time.sleep(0.01)
    return False


class SdksizKamera:
    """SDK'sı kurulu olmayan bir marka gibi davranır."""

    @staticmethod
    def enumerate():
        raise CameraError("SDK kurulu değil")


class DonusumTesti(unittest.TestCase):

    def test_bgr_renkler_dogru(self):
        kare = np.zeros((4, 5, 3), np.uint8)
        kare[:] = (10, 20, 200)
        renk = numpy_to_qimage(kare).pixelColor(2, 2)
        self.assertEqual((renk.red(), renk.green(), renk.blue()), (200, 20, 10))

    def test_mono_ve_dilimlenmis_dizi(self):
        kare = np.arange(48, dtype=np.uint8).reshape(6, 8)[:, ::2]
        goruntu = numpy_to_qimage(kare)
        self.assertEqual((goruntu.width(), goruntu.height()), (4, 6))
        self.assertEqual(goruntu.pixelColor(1, 1).red(), kare[1, 1])

    def test_turkce_karakterli_yola_kaydeder(self):
        kare = np.full((3, 3, 3), 77, np.uint8)
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "İğüş" / "kare.png"
            ana_pencere.goruntu_kaydet(yol, kare)
            okunan = cv2.imdecode(np.frombuffer(yol.read_bytes(), np.uint8), 1)
        np.testing.assert_array_equal(okunan, kare)


class PencereTesti(unittest.TestCase):

    def setUp(self):
        yama = mock.patch.object(ana_pencere, "QMessageBox")
        self.kutu = yama.start()
        self.addCleanup(yama.stop)
        self.p = ana_pencere.AnaPencere()
        self.addCleanup(self.p.close)

    def akis_baslat(self):
        self.p._ac_kapat()
        self.p._akis_baslat_durdur()
        self.assertTrue(bekle(lambda: self.p._son_kare is not None))

    def test_akis_ve_fotograf(self):
        self.akis_baslat()
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(ana_pencere, "FOTOGRAF_KLASORU", Path(d)):
            self.p._fotograf_cek()
            self.assertEqual(len(list(Path(d).glob("simulasyon_*.png"))), 1)
        self.assertTrue(bekle(lambda: self.p._toplam_kare > 5))

    def test_kapattiktan_sonra_kuyruktaki_kare_gorunmez(self):
        self.akis_baslat()
        time.sleep(0.2)          # olay döngüsü çalışmadan kareler kuyrukta birikir
        self.p._ac_kapat()
        uygulama.processEvents()
        self.assertIsNone(self.p._son_kare)
        self.assertIsNone(self.p.goruntu._goruntu)

    def test_kamera_koparsa_akis_durur(self):
        self.akis_baslat()
        with mock.patch.object(self.p._kamera, "kare_al",
                               side_effect=KameraHatasi("koptu")):
            self.assertTrue(bekle(lambda: self.p._isparcacigi is None))
        self.kutu.critical.assert_called_once()

    def test_sdk_yoksa_arayuz_bildirir(self):
        with mock.patch.object(fabrika, "_sdk_sinifi", return_value=SdksizKamera):
            self.p.arka_uc_kutusu.setCurrentIndex(self.p.arka_uc_kutusu.findData("hik"))
        self.assertIn("kullanılamıyor", self.p.cihaz_kutusu.currentText())
        self.assertIn("SDK kurulu değil", self.p.statusBar().currentMessage())


class SdkModulleriTesti(unittest.TestCase):

    def test_backend_modulleri_sdk_olmadan_yuklenir(self):
        for modul, sinif in (("hik", "HikCamera"), ("daheng", "DahengCamera"),
                             ("basler", "BaslerCamera"), ("gentl", "GenTLCamera")):
            with self.subTest(modul=modul):
                self.assertTrue(callable(fabrika._sdk_sinifi(modul, sinif).enumerate))


if __name__ == "__main__":
    unittest.main()
