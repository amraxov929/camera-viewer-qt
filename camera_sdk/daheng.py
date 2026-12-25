"""Daheng Imaging Galaxy SDK backend (gxipy).

Kurulum:
    1) Galaxy Windows SDK (V2) kurun — GxIAPI.dll ve sürücüleri getirir.
    2) Python API'yi kurun:
           pip install iai-gxipy          (PyPI'daki resmî olmayan paket)
       veya SDK ile gelen klasörden:
           C:\\Program Files\\Daheng Imaging\\GalaxySDK\\Development\\Samples\\Python\\gxipy

Üç SDK içinde Python tarafı en temiz olanı: nesne yönelimli, hata kodu yerine
istisna fırlatıyor, `get_numpy_array()` doğrudan numpy veriyor.
"""

from __future__ import annotations

import numpy as np

from .base import Camera, CameraError, DeviceInfo


def _load_sdk():
    try:
        import gxipy as gx  # type: ignore
    except ImportError as exc:  # pragma: no cover - SDK yoksa
        raise CameraError(
            "gxipy bulunamadı. Galaxy SDK'yı kurun ve `pip install iai-gxipy` çalıştırın."
        ) from exc
    return gx


class DahengCamera(Camera):
    backend_name = "daheng-galaxy"

    def __init__(self) -> None:
        self._gx = _load_sdk()
        self._dm = self._gx.DeviceManager()
        self._cam = None
        self._streaming = False

    @staticmethod
    def enumerate() -> list[DeviceInfo]:
        gx = _load_sdk()
        dm = gx.DeviceManager()
        count, info_list = dm.update_device_list()
        out: list[DeviceInfo] = []
        for i in range(count):
            info = info_list[i]
            out.append(
                DeviceInfo(
                    index=i,
                    vendor=info.get("vendor_name", "Daheng"),
                    model=info.get("model_name", ""),
                    serial=info.get("sn", ""),
                    # device_class örn. GxDeviceClassList.USB2 / .GEV / .U3V
                    interface=str(info.get("device_class", "")),
                )
            )
        return out

    def open(self, index: int = 0) -> None:
        count, _ = self._dm.update_device_list()
        if count == 0:
            raise CameraError("Daheng kamera bulunamadı.")
        if index >= count:
            raise CameraError(f"{index}. kamera yok (bulunan: {count})")
        # gxipy indeksleri 1'den başlar.
        self._cam = self._dm.open_device_by_index(index + 1)
        # Sürekli akış: tetik kapalı.
        self._cam.TriggerMode.set(self._gx.GxSwitchEntry.OFF)

    def start(self) -> None:
        self._cam.stream_on()
        self._streaming = True

    def stop(self) -> None:
        if self._streaming:
            self._cam.stream_off()
            self._streaming = False

    def grab(self, timeout_ms: int = 1000) -> np.ndarray:
        raw = self._cam.data_stream[0].get_image(timeout=timeout_ms)
        if raw is None:
            raise CameraError(f"Kare alınamadı ({timeout_ms} ms zaman aşımı).")
        if raw.get_status() != self._gx.GxFrameStatusList.SUCCESS:
            raise CameraError(f"Bozuk kare, durum={raw.get_status()}")

        # Renkli sensörde ham veri Bayer; convert() debayer yapar.
        rgb = raw.convert("RGB")
        if rgb is None:
            return raw.get_numpy_array().copy()  # mono sensör
        arr = rgb.get_numpy_array()
        return np.ascontiguousarray(arr[:, :, ::-1])  # RGB -> BGR

    def set_exposure(self, microseconds: float) -> None:
        self._cam.ExposureAuto.set(self._gx.GxAutoEntry.OFF)
        self._cam.ExposureTime.set(float(microseconds))

    def set_gain(self, gain_db: float) -> None:
        self._cam.GainAuto.set(self._gx.GxAutoEntry.OFF)
        self._cam.Gain.set(float(gain_db))

    def close(self) -> None:
        if self._cam is None:
            return
        self.stop()
        self._cam.close_device()
        self._cam = None
