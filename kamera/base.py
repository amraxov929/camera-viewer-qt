"""Kamera arka uçları için ortak sözleşme.

Endüstriyel kamera backend'leri (HikRobot, Daheng, Basler, GenTL) camera_sdk
paketindedir; fabrika.py içindeki uyarlayıcı onları bu sözleşmeye bağlar.

Kural: grab() daima HxW (mono) veya HxWx3 BGR uint8 numpy dizisi döndürür.
Arayüz katmanı hangi markanın bağlı olduğunu bilmez.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass

import numpy as np


@dataclass
class CihazBilgisi:
    """Numaralandırma sonucu tek bir kamera."""

    index: int
    uretici: str
    model: str
    seri_no: str
    arayuz: str  # "USB", "GigE", "Simülasyon" ...

    def __str__(self) -> str:
        return f"[{self.index}] {self.uretici} {self.model} ({self.arayuz})"


class KameraHatasi(RuntimeError):
    """Kamera çağrısı başarısız olduğunda fırlatılır."""


class Kamera(abc.ABC):
    """Tüm arka uçların uyguladığı minimum sözleşme."""

    #: Alt sınıf doldurur; arayüzde ve loglarda görünür.
    ad: str = "?"

    @staticmethod
    @abc.abstractmethod
    def listele() -> list[CihazBilgisi]:
        """Bağlı kameraları listeler. Sürücü/SDK yoksa KameraHatasi fırlatır."""

    @abc.abstractmethod
    def ac(self, index: int = 0) -> None:
        """Verilen sıradaki kamerayı açar."""

    @abc.abstractmethod
    def kapat(self) -> None:
        """Akışı durdurur, kaynakları bırakır. İki kez çağrılabilir olmalı."""

    @abc.abstractmethod
    def baslat(self) -> None:
        """Görüntü akışını başlatır."""

    @abc.abstractmethod
    def durdur(self) -> None:
        """Görüntü akışını durdurur."""

    @abc.abstractmethod
    def kare_al(self, zaman_asimi_ms: int = 1000) -> np.ndarray:
        """Tek kare alır. Zaman aşımında KameraHatasi fırlatır."""

    # --- İsteğe bağlı ayarlar: desteklemeyen arka uç sessizce yok sayar ---

    def pozlama_ayarla(self, mikrosaniye: float) -> None:
        """Pozlama süresi (µs)."""

    def kazanc_ayarla(self, db: float) -> None:
        """Analog kazanç (dB)."""

    @property
    def cozunurluk(self) -> tuple[int, int]:
        """(genişlik, yükseklik). Bilinmiyorsa (0, 0)."""
        return (0, 0)

    def __enter__(self) -> "Kamera":
        return self

    def __exit__(self, *exc) -> None:
        self.kapat()
