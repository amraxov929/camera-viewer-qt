"""OpenCV üzerinden dahili/USB webcam arka ucu.

Endüstriyel kamera gelene kadar uygulamayı gerçek bir görüntüyle test etmek için.
Aynı Kamera sözleşmesini uyguladığı için arayüz tarafında hiçbir fark yaratmaz.
"""

from __future__ import annotations

import sys

import cv2
import numpy as np

from .base import CihazBilgisi, Kamera, KameraHatasi

# Windows'ta DirectShow, MSMF'e göre belirgin hızlı açılıyor.
_ARKA_UC = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY


class WebcamKamera(Kamera):
    ad = "webcam"

    def __init__(self, genislik: int = 1280, yukseklik: int = 720) -> None:
        self._istenen = (genislik, yukseklik)
        self._cap: cv2.VideoCapture | None = None
        self._akiyor = False

    @staticmethod
    def listele() -> list[CihazBilgisi]:
        """İlk 5 indeksi deneyerek açılabilen kameraları bulur.

        OpenCV'de cihaz numaralandırma API'si yok; tek yol açmayı denemek.
        """
        bulunan: list[CihazBilgisi] = []
        for i in range(5):
            cap = cv2.VideoCapture(i, _ARKA_UC)
            if cap.isOpened():
                g = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                y = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                bulunan.append(CihazBilgisi(i, "OpenCV", f"Webcam {i} ({g}x{y})",
                                            f"CAM{i}", "USB"))
            cap.release()
        return bulunan

    def ac(self, index: int = 0) -> None:
        cap = cv2.VideoCapture(index, _ARKA_UC)
        if not cap.isOpened():
            raise KameraHatasi(f"{index} numaralı webcam açılamadı.")
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._istenen[0])
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._istenen[1])
        # Tampon 1'e çekilmezse görüntü gerçek zamanın gerisinde kalır.
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self._cap = cap

    def baslat(self) -> None:
        if self._cap is None:
            raise KameraHatasi("Önce kamerayı açın.")
        self._akiyor = True

    def durdur(self) -> None:
        self._akiyor = False

    def kare_al(self, zaman_asimi_ms: int = 1000) -> np.ndarray:
        if self._cap is None or not self._akiyor:
            raise KameraHatasi("Akış başlatılmadı.")
        ok, kare = self._cap.read()
        if not ok or kare is None:
            raise KameraHatasi("Kare okunamadı (kamera çıkarılmış olabilir).")
        return kare  # OpenCV zaten BGR veriyor

    def pozlama_ayarla(self, mikrosaniye: float) -> None:
        """UVC webcam'lerde pozlama log2(saniye) ölçeğinde ve sürücüye bağlı."""
        if self._cap is None:
            return
        self._cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)  # manuel mod (DSHOW)
        saniye = max(mikrosaniye, 1.0) / 1_000_000.0
        self._cap.set(cv2.CAP_PROP_EXPOSURE, float(np.log2(saniye)))

    def kazanc_ayarla(self, db: float) -> None:
        if self._cap is not None:
            self._cap.set(cv2.CAP_PROP_GAIN, float(db))

    @property
    def cozunurluk(self) -> tuple[int, int]:
        if self._cap is None:
            return (0, 0)
        return (int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))

    def kapat(self) -> None:
        self.durdur()
        if self._cap is not None:
            self._cap.release()
            self._cap = None
