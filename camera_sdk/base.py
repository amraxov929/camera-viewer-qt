"""Üç kamera SDK'sı için ortak arayüz.

Amaç: uygulama kodunun hangi markanın kamerası takılı olduğunu bilmemesi.
Her backend bu arayüzü uygular ve `grab()` çağrısında daima
HxW (mono) veya HxWx3 BGR (renkli) uint8 numpy dizisi döndürür.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass

import numpy as np


@dataclass
class DeviceInfo:
    """Numaralandırma sonucu tek bir kamera."""

    index: int
    vendor: str
    model: str
    serial: str
    interface: str  # "GigE" | "USB3" | bilinmiyorsa ""

    def __str__(self) -> str:
        return f"[{self.index}] {self.vendor} {self.model} SN={self.serial} ({self.interface})"


class CameraError(RuntimeError):
    """SDK çağrısı hata koduyla döndüğünde fırlatılır."""


class Camera(abc.ABC):
    """Tüm backend'lerin uyguladığı minimum sözleşme."""

    #: Alt sınıf doldurur; log ve hata mesajlarında kullanılır.
    backend_name: str = "?"

    @staticmethod
    @abc.abstractmethod
    def enumerate() -> list[DeviceInfo]:
        """Bağlı kameraları listeler. SDK yüklü değilse CameraError fırlatır."""

    @abc.abstractmethod
    def open(self, index: int = 0) -> None:
        """Verilen sıradaki kamerayı açar ve akışa hazırlar."""

    @abc.abstractmethod
    def close(self) -> None:
        """Akışı durdurur, handle'ı serbest bırakır. İki kez çağrılabilir."""

    @abc.abstractmethod
    def start(self) -> None:
        """Görüntü akışını başlatır."""

    @abc.abstractmethod
    def stop(self) -> None:
        """Görüntü akışını durdurur."""

    @abc.abstractmethod
    def grab(self, timeout_ms: int = 1000) -> np.ndarray:
        """Tek kare alır. Zaman aşımında CameraError fırlatır."""

    @abc.abstractmethod
    def set_exposure(self, microseconds: float) -> None:
        """Pozlama süresi (µs). Otomatik pozlama varsa kapatılır."""

    @abc.abstractmethod
    def set_gain(self, gain_db: float) -> None:
        """Analog kazanç (dB). Otomatik kazanç varsa kapatılır."""

    # Bağlam yöneticisi olarak kullanım: `with HikCamera() as cam:`
    def __enter__(self) -> "Camera":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
