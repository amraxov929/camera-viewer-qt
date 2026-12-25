"""Satıcıdan bağımsız GenTL backend (harvesters).

Üç markanın da GenICam/GenTL uyumlu ".cti" üreticileri var. Harvesters bu
üreticileri yükleyip aynı API ile kamerayı sürer — yani tek kod, üç marka.
Bedeli: satıcıya özel özellikler (HikRobot'un ISP'si, pylon'un chunk API'si)
erişilemez ve kurulum yolları elle verilmelidir.

Kurulum:
    pip install harvesters
    Ardından ilgili SDK runtime'ını kurun; .cti dosyaları buralarda olur:
      HikRobot: C:\\Program Files (x86)\\MVS\\Runtime\\Win64_x64\\MvProducerU3V.cti
                                                            \\MvProducerGEV.cti
      Daheng  : C:\\Program Files\\Daheng Imaging\\GalaxySDK\\GenTL\\Win64\\GxU3VTL.cti
                                                                     \\GxGVTL.cti
      Basler  : C:\\Program Files\\Basler\\pylon 8\\Runtime\\x64\\ProducerU3V.cti
                                                             \\ProducerGEV.cti
    (Sürüm numarası klasör adını değiştirir; GENICAM_GENTL64_PATH ortam
     değişkeni kuruluysa CTI_PATHS boş bırakılıp otomatik tarama kullanılabilir.)

Kullanım: GENTL_CTI ortam değişkenine ";" ile ayrılmış .cti yolları verin.
"""

from __future__ import annotations

import glob
import os

import numpy as np

from .base import Camera, CameraError, DeviceInfo

_SEARCH_GLOBS = [
    r"C:\Program Files (x86)\MVS\Runtime\Win64_x64\*.cti",
    r"C:\Program Files\Daheng Imaging\GalaxySDK\GenTL\Win64\*.cti",
    r"C:\Program Files\Basler\pylon *\Runtime\x64\*.cti",
    # IRayple / Huaray
    r"C:\Program Files\IRayple\MVP\Application\win64\*.cti",
    r"C:\Program Files\HuarayTech\MV Viewer\Runtime\x64\*.cti",
]


def find_cti_files() -> list[str]:
    """GENTL_CTI verilmişse onu, yoksa bilinen kurulum yollarını tarar.

    CXP üreticileri varsayılan olarak elenir: frame grabber kartı yoksa yüklenmeleri
    konsolu PCIe hatalarıyla doldurur. GENTL_INCLUDE_CXP=1 ile dahil edilebilir.
    """
    env = os.environ.get("GENTL_CTI")
    if env:
        found = [p for p in env.split(";") if p]
    else:
        found = []
        for pattern in _SEARCH_GLOBS:
            found.extend(glob.glob(pattern))
        for root in os.environ.get("GENICAM_GENTL64_PATH", "").split(";"):
            if root:
                found.extend(glob.glob(os.path.join(root, "*.cti")))

    if os.environ.get("GENTL_INCLUDE_CXP") != "1":
        found = [p for p in found if "cxp" not in os.path.basename(p).lower()]
    return sorted(set(found))


def _new_harvester():
    try:
        from harvesters.core import Harvester  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise CameraError("harvesters bulunamadı. `pip install harvesters` çalıştırın.") from exc

    cti = find_cti_files()
    if not cti:
        raise CameraError(
            "Hiç .cti GenTL üreticisi bulunamadı. GENTL_CTI ortam değişkeniyle yol verin."
        )
    h = Harvester()
    for path in cti:
        h.add_file(path)
    h.update()
    return h


class GenTLCamera(Camera):
    backend_name = "gentl-harvesters"

    def __init__(self) -> None:
        self._h = _new_harvester()
        self._ia = None

    @staticmethod
    def enumerate() -> list[DeviceInfo]:
        h = _new_harvester()
        try:
            return [
                DeviceInfo(
                    index=i,
                    vendor=d.vendor,
                    model=d.model,
                    serial=d.serial_number,
                    interface=d.tl_type,  # "U3V" | "GEV" | ...
                )
                for i, d in enumerate(h.device_info_list)
            ]
        finally:
            h.reset()

    def open(self, index: int = 0) -> None:
        if index >= len(self._h.device_info_list):
            raise CameraError(
                f"{index}. kamera yok (bulunan: {len(self._h.device_info_list)})"
            )
        self._ia = self._h.create(index)
        node_map = self._ia.remote_device.node_map
        try:
            node_map.TriggerMode.value = "Off"
        except Exception:
            pass  # düğüm yoksa sorun değil

    def start(self) -> None:
        self._ia.start()

    def stop(self) -> None:
        if self._ia is not None and self._ia.is_acquiring():
            self._ia.stop()

    def grab(self, timeout_ms: int = 1000) -> np.ndarray:
        try:
            with self._ia.fetch(timeout=timeout_ms / 1000.0) as buffer:
                comp = buffer.payload.components[0]
                h, w = comp.height, comp.width
                channels = int(comp.num_components_per_pixel)
                data = comp.data.reshape(h, w) if channels == 1 else comp.data.reshape(h, w, channels)
                return np.array(data, copy=True)  # tampon geri verilmeden önce kopyala
        except Exception as exc:
            raise CameraError(f"Kare alınamadı: {exc}") from exc

    def _node(self, *names):
        node_map = self._ia.remote_device.node_map
        for name in names:
            if hasattr(node_map, name):
                return getattr(node_map, name)
        return None

    def set_exposure(self, microseconds: float) -> None:
        auto = self._node("ExposureAuto")
        if auto is not None:
            auto.value = "Off"
        node = self._node("ExposureTime", "ExposureTimeAbs")
        if node is None:
            raise CameraError("Pozlama düğümü bulunamadı.")
        node.value = float(microseconds)

    def set_gain(self, gain_db: float) -> None:
        auto = self._node("GainAuto")
        if auto is not None:
            auto.value = "Off"
        node = self._node("Gain", "GainRaw")
        if node is None:
            raise CameraError("Kazanç düğümü bulunamadı.")
        node.value = float(gain_db)

    def close(self) -> None:
        if self._ia is not None:
            self.stop()
            self._ia.destroy()
            self._ia = None
        if self._h is not None:
            self._h.reset()
            self._h = None
