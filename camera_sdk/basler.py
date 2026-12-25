"""Basler pylon backend (pypylon).

Kurulum:
    pip install pypylon
    (Tekerlek içinde pylon runtime gömülü gelir; GigE/USB3 sürücüleri için yine de
     pylon Software Suite kurmak önerilir. USB3 kameralarda sürücü şart.)

Not: Parametre adları kamera nesline göre değişir.
    - ace 2 / dart / boost (SFNC 2.x): ExposureTime, Gain
    - ace classic GigE (SFNC 1.x): ExposureTimeAbs, GainRaw
Aşağıda ikisi de denenir.
"""

from __future__ import annotations

import numpy as np

from .base import Camera, CameraError, DeviceInfo


def _load_sdk():
    try:
        from pypylon import pylon  # type: ignore
    except ImportError as exc:  # pragma: no cover - SDK yoksa
        raise CameraError("pypylon bulunamadı. `pip install pypylon` çalıştırın.") from exc
    return pylon


class BaslerCamera(Camera):
    backend_name = "basler-pylon"

    def __init__(self) -> None:
        self._pylon = _load_sdk()
        self._cam = None
        self._converter = None

    @staticmethod
    def enumerate() -> list[DeviceInfo]:
        pylon = _load_sdk()
        devices = pylon.TlFactory.GetInstance().EnumerateDevices()
        return [
            DeviceInfo(
                index=i,
                vendor=d.GetVendorName(),
                model=d.GetModelName(),
                serial=d.GetSerialNumber(),
                interface=d.GetDeviceClass(),  # örn. BaslerGigE, BaslerUsb
            )
            for i, d in enumerate(devices)
        ]

    def open(self, index: int = 0) -> None:
        pylon = self._pylon
        factory = pylon.TlFactory.GetInstance()
        devices = factory.EnumerateDevices()
        if not devices:
            raise CameraError("Basler kamera bulunamadı.")
        if index >= len(devices):
            raise CameraError(f"{index}. kamera yok (bulunan: {len(devices)})")

        self._cam = pylon.InstantCamera(factory.CreateDevice(devices[index]))
        self._cam.Open()
        self._set_node("TriggerMode", "Off")

        # Ham çıktıyı her koşulda BGR8'e çeviren dönüştürücü.
        conv = pylon.ImageFormatConverter()
        conv.OutputPixelFormat = pylon.PixelType_BGR8packed
        conv.OutputBitAlignment = pylon.OutputBitAlignment_MsbAligned
        self._converter = conv

    def _set_node(self, name: str, value) -> bool:
        """Düğüm varsa yazar; yoksa sessizce False döner (nesil farkları için)."""
        node = getattr(self._cam, name, None)
        if node is None:
            return False
        try:
            node.Value = value
        except Exception:
            return False
        return True

    def start(self) -> None:
        # LatestImageOnly: canlı görüntüde gecikme birikmez.
        self._cam.StartGrabbing(self._pylon.GrabStrategy_LatestImageOnly)

    def stop(self) -> None:
        if self._cam is not None and self._cam.IsGrabbing():
            self._cam.StopGrabbing()

    def grab(self, timeout_ms: int = 1000) -> np.ndarray:
        pylon = self._pylon
        result = self._cam.RetrieveResult(timeout_ms, pylon.TimeoutHandling_ThrowException)
        try:
            if not result.GrabSucceeded():
                raise CameraError(f"Kare alınamadı: {result.ErrorCode} {result.ErrorDescription}")
            if result.PixelTypeValue == pylon.PixelType_Mono8:
                return result.Array.copy()
            return self._converter.Convert(result).GetArray().copy()
        finally:
            result.Release()

    def set_exposure(self, microseconds: float) -> None:
        self._set_node("ExposureAuto", "Off")
        if not self._set_node("ExposureTime", float(microseconds)):
            if not self._set_node("ExposureTimeAbs", float(microseconds)):
                raise CameraError("Pozlama düğümü bulunamadı (ExposureTime/ExposureTimeAbs).")

    def set_gain(self, gain_db: float) -> None:
        self._set_node("GainAuto", "Off")
        if not self._set_node("Gain", float(gain_db)):
            if not self._set_node("GainRaw", int(gain_db)):
                raise CameraError("Kazanç düğümü bulunamadı (Gain/GainRaw).")

    def close(self) -> None:
        if self._cam is None:
            return
        self.stop()
        if self._cam.IsOpen():
            self._cam.Close()
        self._cam = None
