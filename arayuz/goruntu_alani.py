"""Canlı görüntünün çizildiği alan.

QLabel + setPixmap yerine özel bir QWidget kullanılıyor: en-boy oranını koruyarak
ölçekleme, FPS bindirmesi ve boş durum yazısı tek yerde toplanıyor.
"""

from __future__ import annotations

import time

import numpy as np
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget


def numpy_to_qimage(kare: np.ndarray) -> QImage:
    """BGR/mono numpy dizisini QImage'e çevirir.

    .copy() şart: QImage veriyi sahiplenmez, numpy tamponuna işaret eder. Kopya
    alınmazsa dizi çöpe gittiği anda görüntü bozulur veya uygulama çöker.
    """
    if not kare.flags["C_CONTIGUOUS"]:
        kare = np.ascontiguousarray(kare)

    if kare.ndim == 2:
        y, g = kare.shape
        return QImage(kare.data, g, y, g, QImage.Format.Format_Grayscale8).copy()

    y, g, kanal = kare.shape
    if kanal == 3:
        return QImage(kare.data, g, y, 3 * g, QImage.Format.Format_BGR888).copy()
    if kanal == 4:
        return QImage(kare.data, g, y, 4 * g, QImage.Format.Format_ARGB32).copy()
    raise ValueError(f"Desteklenmeyen kanal sayısı: {kanal}")


class GoruntuAlani(QWidget):
    """Kareyi en-boy oranını koruyarak çizer, üstüne FPS bilgisini bindirir."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(480, 360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAutoFillBackground(False)

        self._goruntu: QImage | None = None
        self._bindirme = ""
        self._bindirme_goster = True

        # Ekrana gerçekten kaç kare çizildiği — yakalama FPS'inden farklı olabilir.
        self._ekran_fps = 0.0
        self._son_cizim = 0.0

    @property
    def ekran_fps(self) -> float:
        return self._ekran_fps

    def kareyi_ayarla(self, kare: np.ndarray) -> None:
        self._goruntu = numpy_to_qimage(kare)
        self.update()  # paintEvent'i tetikler (hemen değil, Qt uygun anda çağırır)

    def bindirmeyi_ayarla(self, metin: str) -> None:
        self._bindirme = metin

    def bindirme_gorunurlugu(self, acik: bool) -> None:
        self._bindirme_goster = acik
        self.update()

    def temizle(self) -> None:
        self._goruntu = None
        self._ekran_fps = 0.0
        self.update()

    def paintEvent(self, olay) -> None:
        boyaci = QPainter(self)
        boyaci.fillRect(self.rect(), QColor("#14171a"))

        if self._goruntu is None or self._goruntu.isNull():
            self._bos_durum_ciz(boyaci)
            boyaci.end()
            return

        # --- en-boy oranını koruyarak ortala ---
        alan = self.rect()
        gor = self._goruntu.size()
        olcek = min(alan.width() / gor.width(), alan.height() / gor.height())
        g = int(gor.width() * olcek)
        y = int(gor.height() * olcek)
        hedef = QRect((alan.width() - g) // 2, (alan.height() - y) // 2, g, y)

        boyaci.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        boyaci.drawImage(hedef, self._goruntu)

        # Görüntü çerçevesi
        boyaci.setPen(QPen(QColor("#2c343d"), 1))
        boyaci.drawRect(hedef.adjusted(0, 0, -1, -1))

        if self._bindirme_goster and self._bindirme:
            self._bindirme_ciz(boyaci, hedef)

        # Ekran FPS'i çizim anlarından hesaplanır.
        simdi = time.perf_counter()
        if self._son_cizim:
            aralik = simdi - self._son_cizim
            if aralik > 0:
                anlik = 1.0 / aralik
                self._ekran_fps = (anlik if self._ekran_fps == 0
                                   else self._ekran_fps * 0.9 + anlik * 0.1)
        self._son_cizim = simdi
        boyaci.end()

    def _bos_durum_ciz(self, boyaci: QPainter) -> None:
        boyaci.setPen(QColor("#5c6672"))
        yazi = QFont()
        yazi.setPointSize(12)
        boyaci.setFont(yazi)
        boyaci.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                        "Kamera kapalı\n\nArka uç seçip “Kamerayı Aç” düğmesine basın")

    def _bindirme_ciz(self, boyaci: QPainter, hedef: QRect) -> None:
        yazi = QFont("Consolas")
        yazi.setPointSize(11)
        yazi.setBold(True)
        boyaci.setFont(yazi)

        metrik = boyaci.fontMetrics()
        satirlar = self._bindirme.split("\n")
        gen = max(metrik.horizontalAdvance(s) for s in satirlar) + 20
        yuk = metrik.height() * len(satirlar) + 14
        # Sağ üst köşe: kameraların çoğu kendi bindirmesini sol üste basıyor.
        kutu = QRect(hedef.right() - gen - 12, hedef.top() + 12, gen, yuk)

        boyaci.fillRect(kutu, QColor(0, 0, 0, 150))
        boyaci.setPen(QColor("#4ade80"))
        boyaci.drawText(kutu.adjusted(10, 7, -10, -7),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                        self._bindirme)
