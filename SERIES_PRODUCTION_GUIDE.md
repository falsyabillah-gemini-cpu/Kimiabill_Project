# Panduan Standar Produksi Agent Long-Form & Shorts Series (@kimiabill)

Dokumen ini adalah SOP dan **prompt siap pakai** untuk agent produksi **Long-Form (`DS` / `BM` / `SJ`)** dan **Shorts Series (2 Shorts per episode)** agar ritme, durasi, tipografi (gaya Raymond Chin & Ferry Irwandi), transisi, proporsi footage real, zona aman subtitle, dan packaging 100% seragam dengan pipeline GitHub `@kimiabill` (`execution_rules.md` & `config/brand.yaml`).

---

## 1. Masalah Utama yang Diperbaiki
1. **Shorts Series Terlalu Panjang & Lambat:** Potongan langsung dari Long-Form membuat durasi > 50 detik, tempo lambat, dan cliffhanger menggantung.
2. **Subtitle / Animasi Tertutup UI YouTube Shorts:** Peletakan terlalu bawah atau terlalu ke kanan tertutup judul, deskripsi, kolom komentar, dan tombol Like/Share.
3. **Tulisan Pojok Kiri/Kanan Atas ("Style Gemini"):** Pill/badge generik di sudut atas merusak estetika kreator.
4. **Terlalu Banyak Animasi / Foto Mati:** Rasio footage asli kurang dominan dan gambar foto ditampilkan statis tanpa gerak sehingga audiens bosan/mengantuk.
5. **Style Long-Form Kurang Tajam:** Font, peletakan teks, dan transisi belum sekelas video-essay modern (Raymond Chin / Ferry Irwandi).

---

## 2. Aturan Visual Universal (Berlaku di GitHub Agent & Agent Manual)
- **Zero Tulisan/Badge Pojok Kiri & Kanan Atas ("Style Gemini"):**
  DILARANG menempelkan pill, label kategori, atau watermark teks di pojok kiri atas dan kanan atas video (baik Shorts maupun Long-Form). Biarkan bingkai bersih tanpa frame AI.
- **Minimal 85% Real Footage (`>= 85% Video Nyata`):**
  Utamakan video nyata/B-roll laboratorium/dokumentasi asli minimal **85% dari durasi video**. Animasi diagram/grafis (`<= 15%`) hanya dipakai saat menjelaskan mekanisme mikroskopis yang tidak bisa direkam kamera.
- **Wajib Animasi Pada Setiap Foto (Zero Static Photo):**
  Jika memakai foto arsip/gambar diam sebagai footage, **WAJIB** beri gerakan kamera aktif sepanjang klip agar audiens tidak mengantuk:
  - *Dynamic Ken Burns*: Zoom-in cepat terarah (`1.02 -> 1.22`), pull-out reveal (`1.22 -> 1.02`), atau *horizontal/diagonal pan* (`3–4 detik` per shot, rotasi arah tiap klip).
  - Tambahkan *subtle highlight* (kotak sorot/garis stabilo kuning `#FFD633` atau merah `#EE425C` beranimasi pada angka/fakta penting di foto tersebut).

---

## 3. Aturan Khusus Shorts Series (`1080×1920`, 9:16, `30 fps`)

### A. Durasi, Kata & Tempo
- **Durasi final wajib `35–48 detik`** (**HARD CAP <= 50 detik**).
- **Naskah wajib `90–115 kata`** Bahasa Indonesia baku (**auto-reject > 125 kata**).
- **Anti-Potong Mentah:** Tulis ulang khusus Shorts (kecepatan **`140–165 WPM`**), tanpa salam pembuka, basa-basi, jeda lambat `> 0.3s`, atau tawa teks (`"hehe"`, `"wkwk"`).
- **Pergantian visual tiap `3–4 detik`** dengan potongan cepat (*hard cut* / *5-frame snap zoom*) agar retensi tetap tinggi.

### B. Struktur 4 Bagian & Anti-Cliffhanger
1. **`[0–3 dtk]` Hook Konkret / Paradoks**
2. **`[3–28 dtk]` 1 Mekanisme + 1 Analogi Kuat**
3. **`[28–40 dtk]` Payoff Tuntas** *(jawab tuntas sampai puas — dilarang menggantung jawaban!)*
4. **`[40–43 dtk]` Soft Bridge (Opsional, Maks 8 Kata / <= 2 Detik)** ke Video Terkait (mis. *"Cara aman padamkan wajan ada di Video Terkait."*). Dilarang CTA panjang.

### C. Strict YouTube Shorts Safe Zone (Anti-Terpotong UI)
Agar subtitle, kartu fakta, dan diagram mekanistik **tidak pernah tertutup judul, komentar, atau tombol YouTube**:
- **Bawah (`bottom >= 24%` / `>= 460 px`):** Semua subtitle WAJIB berada di atas garis `y = 1460 px` (area judul, channel, audio, & komentar di 24% terbawah harus bersih total).
- **Kanan (`right >= 14%` / `>= 148 px`):** Jauhkan subtitle, diagram, dan angka dari 148 px paling kanan (zona ikon Like, Dislike, Komentar, Share, Remix).
- **Atas (`top >= 12%` / `>= 230 px`):** Area 12% teratas dibiarkan bersih.
- **Anti-Clutter:** Maksimal **1 visual utama + 1 blok subtitle** kontras (`Montserrat` / `Plus Jakarta Sans` ExtraBold putih `#FFFFFF` + sorotan kata kunci `#FFD633`), **maskot NONAKTIF**.

---

## 4. Upgrade Style Visual Long-Form (`1920×1080`, 16:9, `30 fps`)
Mengadopsi ritme & estetika visual video-essay modern ala **Raymond Chin** dan **Ferry Irwandi**:

### A. Style Font & Peletakan Teks
- **Font Utama:** Modern geometric sans-serif tegas (**Montserrat Bold/ExtraBold**, **Plus Jakarta Sans ExtraBold**, atau **Inter Black**) — dilarang font kartun/komik atau outline warna-warni ramai.
- **Kinetic Big Keywords (Gaya Raymond Chin):** Saat menyebut angka/fakta kunci, tampilkan **1–3 kata besar (`80–120 px`)** di **tengah bersih atau rule-of-thirds kiri/kanan** (bukan di pojok atas!) dengan warna putih `#FFFFFF` + aksen kuning `#FFD633` / merah `#EE425C` dan *soft drop shadow* (`rgba(0,0,0,0.6)`), muncul dengan *spring/pop* cepat (`0.2 dtk`).
- **Chapter Title Full-Screen/Minimalis (Gaya Ferry Irwandi):** Penanda perpindahan topik muncul sebagai judul bab bersih di tengah layar selama `1.5–2 detik` di latar gelap/blurred B-roll, bukan stiker pojok permanen.
- **Subtitle / Lower Third Opsional:** Bila memakai subtitle narasi di Long-Form, gunakan `Montserrat SemiBold 38–42 px` putih bersih dengan bayangan tipis di `bottom 8%–10%` layar **tanpa kotak background besar**, atau gunakan *kinetic keyword highlights* saja agar sinematik.

### B. Transisi, Tempo & Treatment Visual
- **Transisi Cepat & Audio-Driven:** Gunakan **Hard Cut + J-Cut / L-Cut**, *whip pan / fast slide wipe* (`0.15–0.25 dtk`), atau *dip-to-black* singkat saat ganti bab ditemani SFX `whoosh` / `riser` halus (`-10 dB`). **Dilarang crossfade lambat.**
- **Dominan Real Footage (`>= 85%`) & Foto Dinamis:** Minimal 85% klip memakai video nyata; setiap foto sejarah/artikel/infografis WAJIB memakai **Ken Burns Zoom-Pan (`1.00 -> 1.22` + geser horizontal/diagonal)** + animasi *highlighter* pada poin yang dibaca.
- **Spoken Engagement Trigger (10 Detik Terakhir):** Pertanyaan pemantik komentar/voting wajib **diucapkan lisan** di 10 detik terakhir video Long-Form.

---

## 5. Audio, Dual-Script & Penamaan File Drive
- **Voice Terkunci:** `id-ID-ArdiNeural` (`rate: +4%`, `pitch: +4Hz`, `-15.0 LUFS`, BGM `-24.0 dB`).
- **Dual-Script Wajib:** Pisahkan `TTS_SCRIPT` (ejaan fonetik Indonesia, mis. `styrofoam` → `stirofom`, `decaf` → `dikaf`, `Knudsen` → `Knud-sen`, `aerogel` → `a-e-ro-gel`, `nitinol` → `ni-ti-nol`, `W/m·K` → `watt per meter kelvin`) vs `ONSCREEN_TEXT` (ejaan baku KBBI/SI).
- **Drive & Penamaan File:**
  - Long-Form → `My Drive/Kimiabill_Studio/Long_Form_Ready`: `<SERI><EP>__<Judul_Maks_60_Karakter>.mp4`
  - Shorts Series → `My Drive/Kimiabill_Studio/Related_Shorts_Queue`: `<SERI><EP>__Part1__<Judul_Maks_45_Karakter>.mp4` & `<SERI><EP>__Part2__<Judul_Maks_45_Karakter>.mp4`
  - **DILARANG suffix seri** (`| Bedah Material #X`, `| Daily Science #X`, `| Sejarah Sains #X`) di judul!
