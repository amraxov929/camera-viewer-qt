"""Kare yakalama iş parçacığı.

Neden ayrı bir thread: kamera okuma bloklayıcı bir işlem. GUI thread'inde
çağrılırsa arayüz her karede donar, pencere sürüklenemez, butonlar tepki vermez.
Qt'de kural nettir — uzun süren iş asla GUI thread'inde yapılmaz; sonuç sinyal
ile ana thread'e taşınır.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QThread, Signal

from kamera.base import Kamera, KameraHatasi


class YakalamaIsParcacigi(QThread):
    """Kamerayı sürekli okuyup her kareyi sinyalle arayüze gönderir."""

    #: numpy dizisi taşır (Signal[object] tip kaydı gerektirmez)
    kare_geldi = Signal(object)
    hata_olustu = Signal(str)
    #: (yakalama_fps, toplam_kare)
    istatistik = Signal(float, int)

    def __init__(self, kamera: Kamera, zaman_asimi_ms: int = 2000) -> None:
        super().__init__()
        self._kamera = kamera
        self._zaman_asimi = zaman_asimi_ms
        self._devam = False
        self._toplam_kare = 0
        self._fps = 0.0

    @property
    def fps(self) -> float:
        return self._fps

    @property
    def toplam_kare(self) -> int:
        return self._toplam_kare

    def run(self) -> None:  # QThread bunu yeni thread'de çağırır
        self._devam = True
        self._toplam_kare = 0
        onceki = time.perf_counter()
        son_bildirim = onceki

        while self._devam and not self.isInterruptionRequested():
            try:
                kare = self._kamera.kare_al(self._zaman_asimi)
            except KameraHatasi as exc:
                self.hata_olustu.emit(str(exc))
                break
            except Exception as exc:  # sürücü kaynaklı beklenmedik hata
                self.hata_olustu.emit(f"Beklenmeyen hata: {exc}")
                break

            simdi = time.perf_counter()
            aralik = simdi - onceki
            onceki = simdi
            if aralik > 0:
                anlik = 1.0 / aralik
                # Üstel hareketli ortalama: sayı zıplamadan gerçek değeri izler.
                self._fps = anlik if self._fps == 0 else self._fps * 0.9 + anlik * 0.1

            self._toplam_kare += 1
            self.kare_geldi.emit(kare)

            # İstatistik sinyalini her karede göndermek gereksiz yük; 4 Hz yeter.
            if simdi - son_bildirim >= 0.25:
                son_bildirim = simdi
                self.istatistik.emit(self._fps, self._toplam_kare)

    def durdur(self, bekleme_ms: int = 3000) -> None:
        """Döngüyü sonlandırır ve thread'in gerçekten bitmesini bekler."""
        self._devam = False
        self.requestInterruption()
        if not self.wait(bekleme_ms):
            self.terminate()  # son çare: sürücü kare_al() içinde takıldıysa
            self.wait()
