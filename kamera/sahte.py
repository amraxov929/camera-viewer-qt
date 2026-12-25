"""Simülasyon kamerası — donanım olmadan tüm uygulamayı test etmek için.

Hareketli bir test deseni üretir: kayan renk bandı, dönen çubuk, kare sayacı ve
zaman damgası. Gerçek kamera gibi hedef FPS'e göre bekler, böylece FPS sayacının
doğru çalıştığı da görülebilir.
"""

from __future__ import annotations

import time

import cv2
import numpy as np

from .base import CihazBilgisi, Kamera, KameraHatasi


class SahteKamera(Kamera):
    ad = "simulasyon"

    def __init__(self, genislik: int = 1280, yukseklik: int = 720,
                 hedef_fps: float = 30.0) -> None:
        self._g = genislik
        self._y = yukseklik
        self._hedef_fps = hedef_fps
        self._acik = False
        self._akiyor = False
        self._sayac = 0
        self._son_kare_zamani = 0.0
        # Arka plan gradyanı bir kez üretilir; her karede yeniden hesaplanmaz.
        self._arka_plan = self._gradyan_uret()

    def _gradyan_uret(self) -> np.ndarray:
        x = np.linspace(0, 255, self._g, dtype=np.uint8)
        y = np.linspace(0, 255, self._y, dtype=np.uint8)
        gx, gy = np.meshgrid(x, y)
        arka = np.zeros((self._y, self._g, 3), dtype=np.uint8)
        arka[:, :, 0] = gx // 3          # B
        arka[:, :, 1] = gy // 3          # G
        arka[:, :, 2] = (gx // 6 + gy // 6)  # R
        return arka

    @staticmethod
    def listele() -> list[CihazBilgisi]:
        return [CihazBilgisi(0, "Yerel", "Simülasyon Kamerası", "SIM-0001",
                             "Simülasyon")]

    def ac(self, index: int = 0) -> None:
        self._acik = True
        self._sayac = 0

    def baslat(self) -> None:
        if not self._acik:
            raise KameraHatasi("Önce kamerayı açın.")
        self._akiyor = True
        self._son_kare_zamani = time.perf_counter()

    def durdur(self) -> None:
        self._akiyor = False

    def kare_al(self, zaman_asimi_ms: int = 1000) -> np.ndarray:
        if not self._akiyor:
            raise KameraHatasi("Akış başlatılmadı.")

        # Gerçek kamera gibi kare periyodu kadar bekle.
        periyot = 1.0 / self._hedef_fps
        gecen = time.perf_counter() - self._son_kare_zamani
        if gecen < periyot:
            time.sleep(periyot - gecen)
        self._son_kare_zamani = time.perf_counter()

        kare = self._arka_plan.copy()
        self._sayac += 1

        # Soldan sağa kayan parlak bant — hareket olduğunu gösterir.
        bant_x = int((self._sayac * 8) % self._g)
        cv2.rectangle(kare, (bant_x, 0), (bant_x + 60, self._y), (255, 255, 255), -1)

        # Merkez etrafında dönen çubuk — kare atlamalarını gözle yakalamak için.
        aci = (self._sayac * 4) % 360
        merkez = (self._g // 2, self._y // 2)
        uzunluk = min(self._g, self._y) // 3
        uc = (int(merkez[0] + uzunluk * np.cos(np.radians(aci))),
              int(merkez[1] + uzunluk * np.sin(np.radians(aci))))
        cv2.line(kare, merkez, uc, (0, 255, 255), 6)
        cv2.circle(kare, merkez, 10, (0, 0, 255), -1)

        cv2.putText(kare, f"SIMULASYON  kare #{self._sayac}", (24, 48),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(kare, time.strftime("%H:%M:%S"), (24, self._y - 28),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
        return kare

    @property
    def cozunurluk(self) -> tuple[int, int]:
        return (self._g, self._y)

    def kapat(self) -> None:
        self.durdur()
        self._acik = False
