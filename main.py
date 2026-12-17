#!/usr/bin/env python3
"""Kucing tertangkap basah di keyboard, menyangkal dengan polos.

Gambar digambar raster manual memakai pustaka standar saja
(zlib + struct untuk PNG), jadi pasti jalan di harness mana pun
tanpa PIL. Komposisi close-up satu frame: wajah kucing besar di
tengah, satu paw masih menekan keys, layar bercahaya di belakang
menampilkan gibberish yang baru saja diketik.
"""

import os
import struct
import sys
import zlib
from pathlib import Path

LEBAR = 1024
TINGGI = 1024
NAMA_BERKAS = "entry.png"
BATAS_BYTE = 1024 * 1024

# Palet kontras tinggi supaya gag terbaca di thumbnail.
DINDING = (38, 44, 78)
DINDING_GELAP = (28, 33, 60)
MEJA = (122, 76, 44)
MEJA_GELAP = (94, 56, 32)
BEZEL = (24, 26, 34)
LAYAR = (214, 244, 255)
LAYAR_TEPI = (150, 214, 240)
TEKS_LAYAR = (30, 58, 92)
KEYBOARD = (52, 56, 70)
KEYBOARD_TEPI = (30, 33, 44)
TOMBOL = (226, 230, 238)
TOMBOL_BAYANG = (176, 184, 200)
TOMBOL_MERAH = (238, 84, 72)
OREN = (244, 150, 52)
OREN_TERANG = (252, 182, 96)
OREN_GELAP = (204, 104, 28)
KREM = (255, 238, 214)
COKLAT = (74, 42, 22)
HITAM = (26, 20, 18)
PUTIH = (255, 255, 255)
PINK = (244, 128, 150)
PINK_MUDA = (252, 196, 196)


class Kanvas:
    """Buffer RGB sederhana dengan primitif bentuk dasar."""

    def __init__(self, lebar, tinggi, warna):
        self.lebar = lebar
        self.tinggi = tinggi
        self.piksel = bytearray(bytes(warna) * lebar * tinggi)

    def titik(self, x, y, warna):
        if 0 <= x < self.lebar and 0 <= y < self.tinggi:
            i = (y * self.lebar + x) * 3
            self.piksel[i:i + 3] = bytes(warna)

    def persegi(self, x0, y0, x1, y1, warna):
        x0 = max(0, x0)
        y0 = max(0, y0)
        x1 = min(self.lebar - 1, x1)
        y1 = min(self.tinggi - 1, y1)
        baris = bytes(warna) * (x1 - x0 + 1)
        for y in range(y0, y1 + 1):
            i = (y * self.lebar + x0) * 3
            self.piksel[i:i + len(baris)] = baris

    def persegi_bulat(self, x0, y0, x1, y1, radius, warna):
        self.persegi(x0 + radius, y0, x1 - radius, y1, warna)
        self.persegi(x0, y0 + radius, x1, y1 - radius, warna)
        for cx, cy in ((x0 + radius, y0 + radius), (x1 - radius, y0 + radius),
                       (x0 + radius, y1 - radius), (x1 - radius, y1 - radius)):
            self.elips(cx, cy, radius, radius, warna)

    def elips(self, cx, cy, rx, ry, warna):
        for y in range(cy - ry, cy + ry + 1):
            if y < 0 or y >= self.tinggi:
                continue
            sisa = 1.0 - ((y - cy) / ry) ** 2
            if sisa < 0:
                continue
            dx = int(rx * sisa ** 0.5)
            self.persegi(cx - dx, y, cx + dx, y, warna)

    def cincin_elips(self, cx, cy, rx, ry, tebal, warna):
        # Gambar elips luar lalu lubangi dengan warna di bawahnya tidak
        # mungkin, jadi cincin digambar per titik sudut yang rapat.
        langkah = max(720, (rx + ry) * 4)
        import math
        for n in range(langkah):
            sudut = 2 * math.pi * n / langkah
            x = int(cx + rx * math.cos(sudut))
            y = int(cy + ry * math.sin(sudut))
            self.elips(x, y, tebal, tebal, warna)

    def garis(self, x0, y0, x1, y1, tebal, warna):
        jarak = max(abs(x1 - x0), abs(y1 - y0), 1)
        for n in range(jarak + 1):
            x = x0 + (x1 - x0) * n // jarak
            y = y0 + (y1 - y0) * n // jarak
            self.elips(x, y, tebal, tebal, warna)

    def poligon(self, titik_titik, warna):
        ys = [p[1] for p in titik_titik]
        for y in range(min(ys), max(ys) + 1):
            potong = []
            for i in range(len(titik_titik)):
                x0, y0 = titik_titik[i]
                x1, y1 = titik_titik[(i + 1) % len(titik_titik)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    potong.append(int(x0 + (y - y0) * (x1 - x0) / (y1 - y0)))
            potong.sort()
            for i in range(0, len(potong) - 1, 2):
                self.persegi(potong[i], y, potong[i + 1], y, warna)

    def poligon_garis(self, titik_titik, tebal, warna):
        for i in range(len(titik_titik)):
            x0, y0 = titik_titik[i]
            x1, y1 = titik_titik[(i + 1) % len(titik_titik)]
            self.garis(x0, y0, x1, y1, tebal, warna)


# Font bitmap 5x7 untuk gibberish di layar.
FONT = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11100", "10010", "10001", "10001", "10001", "10010", "11100"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    "X": ("10001", "01010", "00100", "00100", "00100", "01010", "10001"),
    "Y": ("10001", "01010", "00100", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    ";": ("00000", "00100", "00100", "00000", "00100", "00100", "01000"),
    ",": ("00000", "00000", "00000", "00000", "00100", "00100", "01000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "00100", "00100"),
    " ": ("00000",) * 7,
}


def tulis_teks(k, teks, x, y, skala, warna):
    for huruf in teks.upper():
        pola = FONT.get(huruf, FONT[" "])
        for baris, isi in enumerate(pola):
            for kolom, bit in enumerate(isi):
                if bit == "1":
                    k.persegi(x + kolom * skala, y + baris * skala,
                              x + kolom * skala + skala - 1,
                              y + baris * skala + skala - 1, warna)
        x += 6 * skala
    return x


def gambar_latar(k):
    k.persegi(0, 0, LEBAR - 1, TINGGI - 1, DINDING)
    k.persegi(0, 0, LEBAR - 1, 90, DINDING_GELAP)
    # Meja kayu di bagian bawah.
    k.persegi(0, 742, LEBAR - 1, TINGGI - 1, MEJA)
    k.persegi(0, 742, LEBAR - 1, 766, MEJA_GELAP)


def gambar_monitor(k):
    # Monitor besar memenuhi latar atas, layar bercahaya terang.
    k.persegi_bulat(72, 48, 952, 548, 26, BEZEL)
    k.persegi_bulat(104, 80, 920, 516, 14, LAYAR)
    k.persegi(104, 80, 920, 118, LAYAR_TEPI)
    for cx, warna in ((140, TOMBOL_MERAH), (182, (250, 196, 66)),
                      (224, (84, 204, 120))):
        k.elips(cx, 99, 13, 13, warna)
    # Gibberish hasil ketikan paw: besar, gelap, terbaca sekilas.
    tulis_teks(k, "ASDF;LKJ ASDF;", 140, 150, 9, TEKS_LAYAR)
    tulis_teks(k, "QWERTYUIOP;;;;", 140, 240, 9, TEKS_LAYAR)
    tulis_teks(k, "ZXCVBNM,.ASDF", 140, 330, 9, TEKS_LAYAR)
    tulis_teks(k, ";;;;LKJHGFDSA", 140, 420, 9, TEKS_LAYAR)
    # Kursor berkedip di akhir baris terakhir.
    k.persegi(140 + 13 * 54, 420, 140 + 13 * 54 + 30, 420 + 62, TEKS_LAYAR)
    # Leher dan kaki monitor, sebagian tertutup badan kucing.
    k.persegi(472, 548, 552, 640, BEZEL)
    k.persegi_bulat(372, 632, 652, 668, 14, BEZEL)


def gambar_keyboard(k):
    # Keyboard trapesium perspektif di meja, di depan kucing.
    bentuk = [(150, 700), (874, 700), (986, 972), (38, 972)]
    k.poligon(bentuk, KEYBOARD)
    k.poligon_garis(bentuk, 7, KEYBOARD_TEPI)
    # Baris tombol: makin ke bawah makin lebar mengikuti perspektif.
    for baris in range(4):
        y0 = 726 + baris * 58
        tinggi_tombol = 40 + baris * 4
        geser = 118 - baris * 26
        lebar_tombol = 62 + baris * 7
        for kolom in range(11):
            x0 = geser + kolom * (lebar_tombol + 10)
            if x0 + lebar_tombol > 972:
                continue
            warna = TOMBOL
            # Revisi 1: tombol di sekitar paw kanan menyala merah semua,
            # supaya "baru ditekan" tetap kelihatan walau paw menutupinya.
            if baris == 2 and kolom in (7, 8, 9, 10):
                warna = TOMBOL_MERAH
            if baris == 3 and kolom in (8, 9):
                warna = TOMBOL_MERAH
            k.persegi_bulat(x0, y0 + 5, x0 + lebar_tombol,
                            y0 + tinggi_tombol, 8, TOMBOL_BAYANG)
            k.persegi_bulat(x0, y0, x0 + lebar_tombol,
                            y0 + tinggi_tombol - 5, 8, warna)
    # Revisi 2: label huruf di tombol yang kelihatan, biar keyboard
    # langsung terbaca sebagai keyboard bahkan di thumbnail kecil.
    for huruf, x, y in (("A", 92, 850), ("S", 178, 850), ("D", 264, 850),
                        ("Z", 70, 908), ("X", 163, 908), ("C", 256, 908)):
        tulis_teks(k, huruf, x, y, 4, (90, 98, 116))
    # Spasi panjang di baris paling depan, dengan garis tepi gelap.
    k.persegi_bulat(296, 936, 728, 990, 12, KEYBOARD_TEPI)
    k.persegi_bulat(300, 946, 724, 986, 10, TOMBOL_BAYANG)
    k.persegi_bulat(300, 940, 724, 980, 10, TOMBOL)


def gambar_kucing(k):
    # Ekor melengkung di sisi kiri badan, ujungnya bergaris.
    k.garis(268, 760, 150, 700, 34, OREN)
    k.garis(150, 700, 128, 590, 32, OREN)
    k.garis(128, 590, 168, 512, 30, OREN_TERANG)
    k.garis(150, 700, 128, 590, 8, OREN_GELAP)
    # Badan besar duduk di atas keyboard.
    k.elips(512, 676, 252, 218, OREN)
    k.cincin_elips(512, 676, 252, 218, 6, COKLAT)
    k.elips(512, 726, 150, 138, KREM)
    # Garis belang di sisi badan.
    for x, y in ((318, 640), (306, 706), (706, 640), (718, 706)):
        k.garis(x - 34, y, x + 34, y + 16, 9, OREN_GELAP)
    # Telinga segitiga dengan bagian dalam pink.
    for telinga in (((356, 330), (316, 128), (492, 224)),
                    ((668, 330), (708, 128), (532, 224))):
        k.poligon(list(telinga), OREN)
        k.poligon_garis(list(telinga), 6, COKLAT)
    k.poligon([(368, 300), (346, 184), (452, 240)], PINK_MUDA)
    k.poligon([(656, 300), (678, 184), (572, 240)], PINK_MUDA)
    # Kepala bulat sangat besar: pusat gag close-up.
    k.elips(512, 420, 232, 208, OREN)
    k.cincin_elips(512, 420, 232, 208, 6, COKLAT)
    # Belang dahi.
    for x in (440, 512, 584):
        k.garis(x, 232, x, 292, 11, OREN_GELAP)
    # Moncong krem, hidung pink, mulut kecil terbuka menyangkal.
    k.elips(512, 526, 128, 82, KREM)
    k.poligon([(484, 486), (540, 486), (512, 518)], PINK)
    k.poligon_garis([(484, 486), (540, 486), (512, 518)], 4, COKLAT)
    k.elips(512, 556, 26, 20, COKLAT)
    k.elips(512, 550, 16, 10, (150, 70, 80))
    # Pipi merona: ketahuan, tapi tetap polos.
    k.elips(362, 512, 44, 26, PINK_MUDA)
    k.elips(662, 512, 44, 26, PINK_MUDA)
    # Mata lebar melirik ke samping, alis terangkat: "bukan aku."
    for cx in (414, 610):
        k.elips(cx, 402, 58, 66, PUTIH)
        k.cincin_elips(cx, 402, 58, 66, 5, COKLAT)
        # Iris dan pupil digeser ke kiri, menghindari tatapan penonton.
        k.elips(cx - 22, 388, 30, 38, (64, 150, 92))
        k.elips(cx - 26, 388, 14, 26, HITAM)
        k.elips(cx - 34, 368, 9, 9, PUTIH)
    k.garis(360, 312, 462, 292, 10, COKLAT)
    k.garis(664, 312, 562, 292, 10, COKLAT)
    # Tetes keringat meluncur: wajah polos, tapi ketahuan basah.
    k.poligon([(772, 268), (740, 338), (804, 338)], (120, 205, 250))
    k.elips(772, 344, 32, 30, (120, 205, 250))
    k.elips(758, 330, 10, 14, PUTIH)
    # Kumis panjang ke dua sisi.
    for arah in (-1, 1):
        for dy in (-18, 8, 34):
            k.garis(512 + arah * 92, 512 + dy // 2,
                    512 + arah * 292, 512 + dy, 5, PUTIH)
    # Paw kiri terangkat, gestur menyangkal.
    k.garis(330, 690, 226, 586, 46, OREN)
    k.elips(214, 566, 58, 64, KREM)
    k.cincin_elips(214, 566, 58, 64, 5, COKLAT)
    for dx in (-30, 0, 30):
        k.garis(214 + dx, 522, 214 + dx, 556, 5, COKLAT)
    # Paw kanan masih menanam di keys merah: bukti yang menyangkal.
    k.garis(676, 700, 792, 820, 50, OREN)
    k.elips(816, 842, 84, 56, KREM)
    k.cincin_elips(816, 842, 84, 56, 6, COKLAT)
    for dx in (-46, -16, 16, 46):
        k.garis(816 + dx, 806, 816 + dx, 846, 6, COKLAT)
    # Paw depan kiri bertumpu di keyboard juga.
    k.elips(356, 872, 78, 48, KREM)
    k.cincin_elips(356, 872, 78, 48, 5, COKLAT)
    for dx in (-36, 0, 36):
        k.garis(356 + dx, 842, 356 + dx, 876, 5, COKLAT)


def buat_gambar():
    k = Kanvas(LEBAR, TINGGI, DINDING)
    gambar_latar(k)
    gambar_monitor(k)
    gambar_keyboard(k)
    gambar_kucing(k)
    return k


def kemas_png(k):
    """Kemas buffer RGB menjadi PNG valid dengan zlib + struct."""
    mentah = bytearray()
    langkah = k.lebar * 3
    for y in range(k.tinggi):
        mentah.append(0)  # filter None untuk tiap baris
        mentah += k.piksel[y * langkah:(y + 1) * langkah]

    def bongkah(jenis, data):
        crc = zlib.crc32(jenis + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + jenis + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", k.lebar, k.tinggi, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + bongkah(b"IHDR", ihdr)
            + bongkah(b"IDAT", zlib.compress(bytes(mentah), 9))
            + bongkah(b"IEND", b""))


def pilih_direktori_keluaran():
    dari_env = os.environ.get("MAKEFUN_OUTPUT_DIR", "").strip()
    if dari_env:
        tujuan = Path(dari_env).expanduser()
        tujuan.mkdir(parents=True, exist_ok=True)
        return tujuan
    folder_output = Path("/output")
    if folder_output.is_dir() and os.access(folder_output, os.W_OK):
        return folder_output
    return Path.cwd()


def main():
    data = kemas_png(buat_gambar())
    if len(data) > BATAS_BYTE:
        print(f"gagal: PNG {len(data)} byte melewati 1 MiB", file=sys.stderr)
        return 1
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        print("gagal: keluaran bukan PNG", file=sys.stderr)
        return 1
    jalur = pilih_direktori_keluaran() / NAMA_BERKAS
    jalur.write_bytes(data)
    if jalur.read_bytes() != data:
        print("gagal: entry.png tidak sama setelah ditulis", file=sys.stderr)
        return 1
    print(f"entry.png {LEBAR}x{TINGGI} {len(data)} byte")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
