"""Ana pencere — dört görevin tamamı burada birleşiyor:
kamerayı aç, canlı görüntü göster, fotoğraf çek, FPS göster.
"""

from __future__ import annotations

import time
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer, Slot
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton,
    QStatusBar, QToolBar, QVBoxLayout, QWidget,
)

from arayuz.goruntu_alani import GoruntuAlani
from arayuz.yakalama import YakalamaIsParcacigi
from kamera.base import Kamera, KameraHatasi
from kamera.fabrika import ARKA_UCLAR, cihazlari_listele, kamera_olustur

FOTOGRAF_KLASORU = Path(__file__).resolve().parents[1] / "fotograflar"


def goruntu_kaydet(yol: Path, kare: np.ndarray) -> None:
    """Görüntüyü diske yazar.

    cv2.imwrite doğrudan kullanılmıyor: Windows'ta yol içinde ASCII dışı karakter
    (ör. kullanıcı adındaki 'İ') olduğunda sessizce False dönüp hiçbir şey yazmıyor.
    imencode ile bellekte kodlayıp dosyaya Python tarafından yazmak bu sorunu çözer.
    """
    uzanti = yol.suffix or ".png"
    ok, tampon = cv2.imencode(uzanti, kare)
    if not ok:
        raise OSError(f"Görüntü {uzanti} olarak kodlanamadı.")
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_bytes(tampon.tobytes())


class AnaPencere(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Kamera Entegrasyonu — Qt / PySide6")
        self.resize(1100, 760)

        self._kamera: Kamera | None = None
        self._isparcacigi: YakalamaIsParcacigi | None = None
        self._son_kare: np.ndarray | None = None
        self._yakalama_fps = 0.0
        self._toplam_kare = 0
        self._cekilen_foto = 0

        self._arayuzu_kur()
        self._arka_uclari_yukle()

        # Etiketleri sürekli değil, saniyede 4 kez güncellemek yeterli ve ucuz.
        self._sayac_zamanlayici = QTimer(self)
        self._sayac_zamanlayici.timeout.connect(self._gostergeleri_guncelle)
        self._sayac_zamanlayici.start(250)

    # ------------------------------------------------------------ arayüz
    def _arayuzu_kur(self) -> None:
        arac = QToolBar("Denetimler")
        arac.setMovable(False)
        self.addToolBar(arac)

        arac.addWidget(QLabel("  Arka uç: "))
        self.arka_uc_kutusu = QComboBox()
        self.arka_uc_kutusu.setMinimumWidth(170)
        self.arka_uc_kutusu.currentIndexChanged.connect(self._cihazlari_yenile)
        arac.addWidget(self.arka_uc_kutusu)

        arac.addWidget(QLabel("   Cihaz: "))
        self.cihaz_kutusu = QComboBox()
        self.cihaz_kutusu.setMinimumWidth(230)
        # Uzun cihaz adları araç çubuğunu taşırmasın; ortadan kısaltılır.
        self.cihaz_kutusu.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        arac.addWidget(self.cihaz_kutusu)

        self.dgm_yenile = QPushButton("Yenile")
        self.dgm_yenile.clicked.connect(self._cihazlari_yenile)
        arac.addWidget(self.dgm_yenile)

        arac.addSeparator()

        self.dgm_ac = QPushButton("Kamerayı Aç")
        self.dgm_ac.clicked.connect(self._ac_kapat)
        arac.addWidget(self.dgm_ac)

        self.dgm_akis = QPushButton("Canlı Görüntü")
        self.dgm_akis.setEnabled(False)
        self.dgm_akis.clicked.connect(self._akis_baslat_durdur)
        arac.addWidget(self.dgm_akis)

        self.dgm_foto = QPushButton("Fotoğraf Çek")
        self.dgm_foto.setToolTip("Boşluk tuşuyla da çekilir")
        self.dgm_foto.setEnabled(False)
        self.dgm_foto.clicked.connect(self._fotograf_cek)
        arac.addWidget(self.dgm_foto)

        # Boşluk tuşu kısayolu — endüstriyel uygulamalarda fare olmadan çalışılır.
        cekim = QAction(self)
        cekim.setShortcut(QKeySequence(Qt.Key.Key_Space))
        cekim.triggered.connect(self._fotograf_cek)
        self.addAction(cekim)

        self.goruntu = GoruntuAlani()

        # Alt bilgi şeridi: FPS ve sayaçlar
        self.et_yakalama_fps = self._rozet("Yakalama FPS", "—")
        self.et_ekran_fps = self._rozet("Ekran FPS", "—")
        self.et_cozunurluk = self._rozet("Çözünürlük", "—")
        self.et_kare = self._rozet("Toplam kare", "0")
        self.et_foto = self._rozet("Çekilen fotoğraf", "0")

        serit = QHBoxLayout()
        serit.setContentsMargins(8, 6, 8, 6)
        serit.setSpacing(10)
        for kutu in (self.et_yakalama_fps, self.et_ekran_fps, self.et_cozunurluk,
                     self.et_kare, self.et_foto):
            serit.addWidget(kutu["kap"])
        serit.addStretch(1)

        serit_kap = QWidget()
        serit_kap.setLayout(serit)
        serit_kap.setStyleSheet("background:#1b1f24;")

        duzen = QVBoxLayout()
        duzen.setContentsMargins(0, 0, 0, 0)
        duzen.setSpacing(0)
        duzen.addWidget(self.goruntu, 1)
        duzen.addWidget(serit_kap)

        merkez = QWidget()
        merkez.setLayout(duzen)
        self.setCentralWidget(merkez)

        self.setStatusBar(QStatusBar())
        self._durum("Hazır. Arka uç seçip kamerayı açın.")

    def _rozet(self, baslik: str, deger: str) -> dict:
        """Alt şeritteki tek bir gösterge kutusu."""
        et_baslik = QLabel(baslik.upper())
        et_baslik.setStyleSheet("color:#7b8794; font-size:9px; letter-spacing:1px;")
        et_deger = QLabel(deger)
        et_deger.setStyleSheet("color:#e6edf3; font-size:16px; font-weight:600;")

        ic = QVBoxLayout()
        ic.setContentsMargins(10, 2, 14, 2)
        ic.setSpacing(0)
        ic.addWidget(et_baslik)
        ic.addWidget(et_deger)

        kap = QWidget()
        kap.setLayout(ic)
        return {"kap": kap, "deger": et_deger}

    def _durum(self, metin: str) -> None:
        self.statusBar().showMessage(metin)

    # ------------------------------------------------------------ cihazlar
    def _arka_uclari_yukle(self) -> None:
        for anahtar, bilgi in ARKA_UCLAR.items():
            self.arka_uc_kutusu.addItem(bilgi["etiket"], anahtar)
        self._cihazlari_yenile()

    @Slot()
    def _cihazlari_yenile(self) -> None:
        self.cihaz_kutusu.clear()
        anahtar = self.arka_uc_kutusu.currentData()
        if anahtar is None:
            return
        try:
            cihazlar = cihazlari_listele(anahtar)
        except KameraHatasi as exc:
            self.cihaz_kutusu.addItem("— kullanılamıyor —", None)
            self._durum(f"{anahtar}: {exc}")
            return

        if not cihazlar:
            self.cihaz_kutusu.addItem("— kamera bulunamadı —", None)
            self._durum(f"{anahtar}: bağlı kamera yok.")
            return

        for c in cihazlar:
            self.cihaz_kutusu.addItem(str(c), c.index)
        self._durum(f"{anahtar}: {len(cihazlar)} kamera bulundu.")

    # ------------------------------------------------------------ aç / kapat
    @Slot()
    def _ac_kapat(self) -> None:
        if self._kamera is None:
            self._kamerayi_ac()
        else:
            self._kamerayi_kapat()

    def _kamerayi_ac(self) -> None:
        anahtar = self.arka_uc_kutusu.currentData()
        index = self.cihaz_kutusu.currentData()
        if index is None:
            QMessageBox.warning(self, "Kamera yok",
                                "Seçili arka uçta açılabilecek kamera bulunamadı.")
            return
        kamera: Kamera | None = None
        try:
            kamera = kamera_olustur(anahtar)
            kamera.ac(int(index))
        except Exception as exc:
            if kamera is not None:
                try:
                    kamera.kapat()  # yarım açılan SDK kaynaklarını bırak
                except Exception:
                    pass
            QMessageBox.critical(self, "Kamera açılamadı", str(exc))
            return

        self._kamera = kamera
        self.dgm_ac.setText("Kamerayı Kapat")
        self.dgm_akis.setEnabled(True)
        self.arka_uc_kutusu.setEnabled(False)
        self.cihaz_kutusu.setEnabled(False)
        self.dgm_yenile.setEnabled(False)
        self._durum(f"{anahtar} açıldı. Canlı görüntüyü başlatabilirsiniz.")

    def _kamerayi_kapat(self) -> None:
        self._akisi_durdur()
        if self._kamera is not None:
            try:
                self._kamera.kapat()
            except Exception as exc:
                self._durum(f"Kapatmada uyarı: {exc}")
            self._kamera = None

        self._son_kare = None
        self.goruntu.temizle()
        self.dgm_ac.setText("Kamerayı Aç")
        self.dgm_akis.setEnabled(False)
        self.dgm_akis.setText("Canlı Görüntü")
        self.dgm_foto.setEnabled(False)
        self.arka_uc_kutusu.setEnabled(True)
        self.cihaz_kutusu.setEnabled(True)
        self.dgm_yenile.setEnabled(True)
        self._yakalama_fps = 0.0
        self._durum("Kamera kapatıldı.")

    # ------------------------------------------------------------ akış
    @Slot()
    def _akis_baslat_durdur(self) -> None:
        if self._isparcacigi is None:
            self._akisi_baslat()
        else:
            self._akisi_durdur()
            self._durum("Canlı görüntü durduruldu.")

    def _akisi_baslat(self) -> None:
        if self._kamera is None:
            return
        try:
            self._kamera.baslat()
        except Exception as exc:
            QMessageBox.critical(self, "Akış başlatılamadı", str(exc))
            return

        self._toplam_kare = 0
        isp = YakalamaIsParcacigi(self._kamera)
        isp.kare_geldi.connect(self._kare_geldi)
        isp.hata_olustu.connect(self._yakalama_hatasi)
        isp.istatistik.connect(self._istatistik_geldi)
        isp.start()
        self._isparcacigi = isp

        self.dgm_akis.setText("Görüntüyü Durdur")
        self.dgm_foto.setEnabled(True)
        self._durum("Canlı görüntü akıyor.")

    def _akisi_durdur(self) -> None:
        if self._isparcacigi is not None:
            self._isparcacigi.durdur()
            self._isparcacigi = None
        if self._kamera is not None:
            try:
                self._kamera.durdur()
            except Exception:
                pass
        self.dgm_akis.setText("Canlı Görüntü")
        self.dgm_foto.setEnabled(self._son_kare is not None)

    # ------------------------------------------------------------ sinyaller
    @Slot(object)
    def _kare_geldi(self, kare: np.ndarray) -> None:
        """Yakalama thread'inden gelen kare — burası ana (GUI) thread'i."""
        # Akış durdurulmadan önce kuyruğa girmiş kare sonradan da ulaşabilir;
        # yok sayılmazsa kapatılmış kameranın son görüntüsü ekranda kalır.
        if self._isparcacigi is None:
            return
        self._son_kare = kare
        self.goruntu.kareyi_ayarla(kare)

    @Slot(float, int)
    def _istatistik_geldi(self, fps: float, toplam: int) -> None:
        if self._isparcacigi is None:
            return
        self._yakalama_fps = fps
        self._toplam_kare = toplam

    @Slot(str)
    def _yakalama_hatasi(self, mesaj: str) -> None:
        if self._isparcacigi is None:
            return  # kullanıcı zaten durdurdu
        self._akisi_durdur()
        self._durum(f"Yakalama hatası: {mesaj}")
        QMessageBox.critical(self, "Yakalama hatası", mesaj)

    # ------------------------------------------------------------ fotoğraf
    @Slot()
    def _fotograf_cek(self) -> None:
        if self._son_kare is None:
            self._durum("Önce canlı görüntüyü başlatın.")
            return

        # Kaydederken kare değişebilir; anlık kopya alınır.
        kare = self._son_kare.copy()
        ad = (f"{self._kamera.ad if self._kamera else 'kamera'}"
              f"_{time.strftime('%Y%m%d_%H%M%S')}_{self._cekilen_foto + 1:03d}.png")
        yol = FOTOGRAF_KLASORU / ad
        try:
            goruntu_kaydet(yol, kare)
        except Exception as exc:
            QMessageBox.critical(self, "Kaydedilemedi", str(exc))
            return

        self._cekilen_foto += 1
        self.et_foto["deger"].setText(str(self._cekilen_foto))
        self._durum(f"Kaydedildi: {yol}")

    # ------------------------------------------------------------ göstergeler
    def _gostergeleri_guncelle(self) -> None:
        akiyor = self._isparcacigi is not None
        self.et_yakalama_fps["deger"].setText(
            f"{self._yakalama_fps:.1f}" if akiyor else "—")
        self.et_ekran_fps["deger"].setText(
            f"{self.goruntu.ekran_fps:.1f}" if akiyor else "—")
        self.et_kare["deger"].setText(str(self._toplam_kare))

        if self._son_kare is not None:
            y, g = self._son_kare.shape[:2]
            kanal = 1 if self._son_kare.ndim == 2 else self._son_kare.shape[2]
            self.et_cozunurluk["deger"].setText(f"{g}×{y}" + ("  mono" if kanal == 1
                                                              else ""))
        else:
            self.et_cozunurluk["deger"].setText("—")

        if akiyor:
            self.goruntu.bindirmeyi_ayarla(
                f"FPS  {self._yakalama_fps:5.1f}\n"
                f"EKRAN{self.goruntu.ekran_fps:6.1f}\n"
                f"KARE {self._toplam_kare:5d}"
            )
        else:
            self.goruntu.bindirmeyi_ayarla("")

    # ------------------------------------------------------------ kapanış
    def closeEvent(self, olay) -> None:
        """Pencere kapanırken thread ve kamera düzgün bırakılmalı.

        Bırakılmazsa süreç arka planda takılı kalır ve kamera bir daha açılmaz
        (endüstriyel kameralar exclusive modda tutulur).
        """
        self._kamerayi_kapat()
        olay.accept()
