"""HikRobot MVS SDK backend.

Kurulum:
    MVS Runtime + SDK'yı Hikrobot sitesinden indirip kurun (Windows: MVS_STD_*.exe).
    Python sarmalayıcı pip'te DEĞİL; kurulumla gelen MvImport klasörü sys.path'e eklenir:
        C:\\Program Files (x86)\\MVS\\Development\\Samples\\Python\\MvImport
    Farklı bir yola kurduysanız MVS_PYTHON_PATH ortam değişkenini set edin.

Not: Bu sarmalayıcı ctypes tabanlıdır, her çağrı 0 (MV_OK) dönmelidir.
"""

from __future__ import annotations

import ctypes
import os
import sys

import numpy as np

from .base import Camera, CameraError, DeviceInfo

_DEFAULT_MVIMPORT = r"C:\Program Files (x86)\MVS\Development\Samples\Python\MvImport"


def _load_sdk():
    """MvImport'u sys.path'e ekleyip modülü döndürür."""
    path = os.environ.get("MVS_PYTHON_PATH", _DEFAULT_MVIMPORT)
    if path not in sys.path:
        sys.path.append(path)
    try:
        import MvCameraControl_class as mvs  # type: ignore
    except ImportError as exc:  # pragma: no cover - SDK yoksa
        raise CameraError(
            f"MVS Python sarmalayıcısı bulunamadı ({path}). "
            "MVS SDK kurulu mu? Yol farklıysa MVS_PYTHON_PATH ile belirtin."
        ) from exc
    return mvs


def _check(ret: int, what: str) -> None:
    if ret != 0:
        raise CameraError(f"MVS {what} başarısız: 0x{ret & 0xFFFFFFFF:08x}")


def _c_str(arr) -> str:
    """SDK'nın ctypes byte dizilerini Python string'e çevirir."""
    return bytes(arr).split(b"\x00", 1)[0].decode("utf-8", "replace")


class HikCamera(Camera):
    backend_name = "hikrobot-mvs"

    def __init__(self) -> None:
        self._mvs = _load_sdk()
        self._cam = None
        self._grabbing = False
        self._payload_size = 0

    @staticmethod
    def enumerate() -> list[DeviceInfo]:
        mvs = _load_sdk()
        dev_list = mvs.MV_CC_DEVICE_INFO_LIST()
        layer = mvs.MV_GIGE_DEVICE | mvs.MV_USB_DEVICE
        _check(mvs.MvCamera.MV_CC_EnumDevices(layer, dev_list), "EnumDevices")

        out: list[DeviceInfo] = []
        for i in range(dev_list.nDeviceNum):
            info = ctypes.cast(
                dev_list.pDeviceInfo[i], ctypes.POINTER(mvs.MV_CC_DEVICE_INFO)
            ).contents
            if info.nTLayerType == mvs.MV_GIGE_DEVICE:
                spec = info.SpecialInfo.stGigEInfo
                iface = "GigE"
            else:
                spec = info.SpecialInfo.stUsb3VInfo
                iface = "USB3"
            out.append(
                DeviceInfo(
                    index=i,
                    vendor=_c_str(spec.chManufacturerName) or "HikRobot",
                    model=_c_str(spec.chModelName),
                    serial=_c_str(spec.chSerialNumber),
                    interface=iface,
                )
            )
        return out

    def open(self, index: int = 0) -> None:
        mvs = self._mvs
        dev_list = mvs.MV_CC_DEVICE_INFO_LIST()
        layer = mvs.MV_GIGE_DEVICE | mvs.MV_USB_DEVICE
        _check(mvs.MvCamera.MV_CC_EnumDevices(layer, dev_list), "EnumDevices")
        if index >= dev_list.nDeviceNum:
            raise CameraError(f"{index}. kamera yok (bulunan: {dev_list.nDeviceNum})")

        info = ctypes.cast(
            dev_list.pDeviceInfo[index], ctypes.POINTER(mvs.MV_CC_DEVICE_INFO)
        ).contents

        cam = mvs.MvCamera()
        _check(cam.MV_CC_CreateHandle(info), "CreateHandle")
        _check(cam.MV_CC_OpenDevice(mvs.MV_ACCESS_Exclusive, 0), "OpenDevice")
        self._cam = cam

        # GigE'de paket boyutu varsayılanı düşük kalırsa kare düşer.
        if info.nTLayerType == mvs.MV_GIGE_DEVICE:
            packet = cam.MV_CC_GetOptimalPacketSize()
            if packet > 0:
                _check(
                    cam.MV_CC_SetIntValue("GevSCPSPacketSize", packet),
                    "SetIntValue(GevSCPSPacketSize)",
                )

        # Sürekli akış: tetik kapalı.
        _check(cam.MV_CC_SetEnumValue("TriggerMode", 0), "SetEnumValue(TriggerMode)")

        payload = mvs.MVCC_INTVALUE()
        _check(cam.MV_CC_GetIntValue("PayloadSize", payload), "GetIntValue(PayloadSize)")
        self._payload_size = int(payload.nCurValue)

    def start(self) -> None:
        _check(self._cam.MV_CC_StartGrabbing(), "StartGrabbing")
        self._grabbing = True

    def stop(self) -> None:
        if self._grabbing:
            self._cam.MV_CC_StopGrabbing()
            self._grabbing = False

    def grab(self, timeout_ms: int = 1000) -> np.ndarray:
        mvs = self._mvs
        frame = mvs.MV_FRAME_OUT()
        ctypes.memset(ctypes.byref(frame), 0, ctypes.sizeof(frame))
        _check(self._cam.MV_CC_GetImageBuffer(frame, timeout_ms), "GetImageBuffer")
        try:
            return self._to_numpy(frame)
        finally:
            self._cam.MV_CC_FreeImageBuffer(frame)

    def _to_numpy(self, frame) -> np.ndarray:
        """Ham tamponu numpy'a çevirir; renkli formatları BGR8'e dönüştürür."""
        mvs = self._mvs
        info = frame.stFrameInfo
        w, h = info.nWidth, info.nHeight
        mono_types = {
            mvs.PixelType_Gvsp_Mono8,
        }

        if info.enPixelType in mono_types:
            buf = (ctypes.c_ubyte * (w * h)).from_address(
                ctypes.addressof(frame.pBufAddr.contents)
            )
            return np.frombuffer(buf, dtype=np.uint8).reshape(h, w).copy()

        # Bayer / YUV / RGB -> BGR8 dönüşümü SDK'ya yaptırılır.
        dst = (ctypes.c_ubyte * (w * h * 3))()
        conv = mvs.MV_CC_PIXEL_CONVERT_PARAM()
        ctypes.memset(ctypes.byref(conv), 0, ctypes.sizeof(conv))
        conv.nWidth = w
        conv.nHeight = h
        conv.pSrcData = frame.pBufAddr
        conv.nSrcDataLen = info.nFrameLen
        conv.enSrcPixelType = info.enPixelType
        conv.enDstPixelType = mvs.PixelType_Gvsp_BGR8_Packed
        conv.pDstBuffer = ctypes.cast(dst, ctypes.POINTER(ctypes.c_ubyte))
        conv.nDstBufferSize = w * h * 3
        _check(self._cam.MV_CC_ConvertPixelType(conv), "ConvertPixelType")
        return np.frombuffer(dst, dtype=np.uint8).reshape(h, w, 3).copy()

    def set_exposure(self, microseconds: float) -> None:
        _check(self._cam.MV_CC_SetEnumValue("ExposureAuto", 0), "SetEnumValue(ExposureAuto)")
        _check(
            self._cam.MV_CC_SetFloatValue("ExposureTime", float(microseconds)),
            "SetFloatValue(ExposureTime)",
        )

    def set_gain(self, gain_db: float) -> None:
        _check(self._cam.MV_CC_SetEnumValue("GainAuto", 0), "SetEnumValue(GainAuto)")
        _check(self._cam.MV_CC_SetFloatValue("Gain", float(gain_db)), "SetFloatValue(Gain)")

    def close(self) -> None:
        if self._cam is None:
            return
        self.stop()
        self._cam.MV_CC_CloseDevice()
        self._cam.MV_CC_DestroyHandle()
        self._cam = None
