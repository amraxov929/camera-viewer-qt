"""Arka uç kaydı — arayüz katmanı kameraları yalnızca isimleriyle tanır.

Endüstriyel kameralar camera_sdk paketindeki backend'lerden gelir. Onlar
İngilizce metot adları kullandığı için (open/start/grab/...) araya ince bir
uyarlayıcı konur. SDK'lar yalnızca ilgili arka uç seçilince yüklenir.
"""

from __future__ import annotations

import importlib
from contextlib import contextmanager

import numpy as np

from .base import CihazBilgisi, Kamera, KameraHatasi
from .sahte import SahteKamera
from .webcam import WebcamKamera


def _sdk_sinifi(modul_adi: str, sinif_adi: str):
    """camera_sdk içindeki backend sınıfını getirir (gecikmeli import)."""
    return getattr(importlib.import_module(f"camera_sdk.{modul_adi}"), sinif_adi)


@contextmanager
def _sdk_hatalarini_cevir():
    """Her SDK kendi istisna türünü fırlatır; arayüz yalnızca KameraHatasi görür."""
    try:
        yield
    except KameraHatasi:
        raise
    except Exception as exc:
        raise KameraHatasi(str(exc)) from exc


class EndustriyelAdaptor(Kamera):
    """camera_sdk backend'lerini bu projenin Kamera arayüzüne uyarlar."""

    def __init__(self, modul_adi: str, sinif_adi: str, ad: str) -> None:
        self.ad = ad
        with _sdk_hatalarini_cevir():
            self._sinif = _sdk_sinifi(modul_adi, sinif_adi)
            self._cam = self._sinif()
        self._son_boyut = (0, 0)

    @staticmethod
    def listeleyici(modul_adi: str, sinif_adi: str):
        """Sınıfa özel listele() üretir — statik metot imzasını korumak için."""
        def listele() -> list[CihazBilgisi]:
            with _sdk_hatalarini_cevir():
                sinif = _sdk_sinifi(modul_adi, sinif_adi)
                return [
                    CihazBilgisi(d.index, d.vendor, d.model, d.serial, d.interface)
                    for d in sinif.enumerate()
                ]
        return listele

    def listele(self) -> list[CihazBilgisi]:  # type: ignore[override]
        with _sdk_hatalarini_cevir():
            return [CihazBilgisi(d.index, d.vendor, d.model, d.serial, d.interface)
                    for d in self._sinif.enumerate()]

    def ac(self, index: int = 0) -> None:
        with _sdk_hatalarini_cevir():
            self._cam.open(index)

    def baslat(self) -> None:
        with _sdk_hatalarini_cevir():
            self._cam.start()

    def durdur(self) -> None:
        self._cam.stop()

    def kare_al(self, zaman_asimi_ms: int = 1000) -> np.ndarray:
        with _sdk_hatalarini_cevir():
            kare = self._cam.grab(zaman_asimi_ms)
        self._son_boyut = (kare.shape[1], kare.shape[0])
        return kare

    def pozlama_ayarla(self, mikrosaniye: float) -> None:
        self._cam.set_exposure(mikrosaniye)

    def kazanc_ayarla(self, db: float) -> None:
        self._cam.set_gain(db)

    @property
    def cozunurluk(self) -> tuple[int, int]:
        return self._son_boyut

    def kapat(self) -> None:
        self._cam.close()


# Arayüzdeki açılır listede bu sırayla görünür.
ARKA_UCLAR: dict[str, dict] = {
    "simulasyon": {
        "etiket": "Simülasyon (donanım gerekmez)",
        "olustur": SahteKamera,
        "listele": SahteKamera.listele,
    },
    "webcam": {
        "etiket": "Webcam (OpenCV)",
        "olustur": WebcamKamera,
        "listele": WebcamKamera.listele,
    },
    "hik": {
        "etiket": "HikRobot MVS",
        "olustur": lambda: EndustriyelAdaptor("hik", "HikCamera", "hik"),
        "listele": EndustriyelAdaptor.listeleyici("hik", "HikCamera"),
    },
    "daheng": {
        "etiket": "Daheng Galaxy",
        "olustur": lambda: EndustriyelAdaptor("daheng", "DahengCamera", "daheng"),
        "listele": EndustriyelAdaptor.listeleyici("daheng", "DahengCamera"),
    },
    "basler": {
        "etiket": "Basler pylon",
        "olustur": lambda: EndustriyelAdaptor("basler", "BaslerCamera", "basler"),
        "listele": EndustriyelAdaptor.listeleyici("basler", "BaslerCamera"),
    },
    "gentl": {
        "etiket": "GenTL (satıcıdan bağımsız)",
        "olustur": lambda: EndustriyelAdaptor("gentl", "GenTLCamera", "gentl"),
        "listele": EndustriyelAdaptor.listeleyici("gentl", "GenTLCamera"),
    },
}


def kamera_olustur(anahtar: str) -> Kamera:
    if anahtar not in ARKA_UCLAR:
        raise KameraHatasi(f"Bilinmeyen arka uç: {anahtar}")
    return ARKA_UCLAR[anahtar]["olustur"]()


def cihazlari_listele(anahtar: str) -> list[CihazBilgisi]:
    if anahtar not in ARKA_UCLAR:
        raise KameraHatasi(f"Bilinmeyen arka uç: {anahtar}")
    return ARKA_UCLAR[anahtar]["listele"]()
