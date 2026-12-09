# Audit Recovery Plan & Paket Eksekusi Konten — Channel @kimiabill

Dokumen ini disiapkan sebagai paket eksekusi langsung untuk memperbaiki metadata video yang sudah tayang serta menyiapkan **2 skrip Shorts baru berretensi tinggi** sebagai corong trafik menuju seri **Daily Science**, mematuhi seluruh guardrail baru pada [execution_rules.md](execution_rules.md).

---

## BAGIAN 1: REVISI METADATA 4 VIDEO TAYANG

### 1. Shorts: *"Rahasia Material Terringan Di Bumi"* (`BM01__Part1` — `770idMu_yjQ`)
- **Temuan Audit:** Typo `"Terringan"` (huruf `r` ganda), judul terlalu abstrak/generik tanpa kontras visual konkret, dan belum menonjolkan data ekstrem (`99% udara` vs `api 1.000°C`).
- **Perbaikan Wajib:** Hapus typo `Terringan` → `Teringan` di seluruh judul & deskripsi.
- **3 Opsi Judul Visual (Maks 45 Karakter):**
  1. `99% Udara Ini Kebal Api 1.000°C!` *(32 karakter)*
  2. `Benda 99% Udara Tahan Api 1.000°C!` *(34 karakter)*
  3. `99% Udara Tapi Kebal Semburan 1.000°C` *(37 karakter)*

---

### 2. Shorts: *"Rahasia Tersembunyi Material Paling Ringan"* (`BM01__Part2` — `sfP8kGn3TIw`)
- **Temuan Audit:** Judul kembar dengan Part 1 di sudut pandang *"material paling ringan"* (berisiko kanibalisasi CTR) dan berpotensi tayang berdekatan.
- **Perbaikan Wajib:** Ganti sudut pandang ke paradoks **harga produksi mahal + sifat rapuh seperti biskuit kaca**.
- **3 Opsi Judul Berbeda Total (Maks 45 Karakter):**
  1. `Seringan Udara, Serapuh Biskuit Kaca!` *(37 karakter)*
  2. `Jaket NASA Ini Hancur Sekali Remas?` *(35 karakter)*
  3. `Kenapa Benda Mahal Ini Mudah Remuk?` *(35 karakter)*

---

### 3. Long-Form: *"Material Paling Enteng di Bumi, Kenapa Nggak Jadi Jaket? | Bedah Material #2"* (`WyVXFe7p85Q`)
- **Temuan Audit:** Judul kepanjangan (`77` karakter > batas `60` karakter) karena suffix `| Bedah Material #2`, serta penomoran seri di YouTube (`#2`) tidak sinkron dengan arsip kode Drive **`BM01`** (episode perdana *Bedah Material*, sementara *Kaca Pangeran Rupert* adalah `BM02`).
- **5 Opsi Judul Baru (Maks 60 Karakter, Zero Series Suffix):**
  1. `99% Udara Kebal Api 1.000°C, Kok Tak Jadi Jaket?` *(48 karakter)*
  2. `Material Teringan di Bumi Ini Ternyata Super Rapuh!` *(51 karakter)*
  3. `Bisa Tahan Panas NASA, Kenapa Aerogel Masih Mahal?` *(50 karakter)*
  4. `Aerogel 99% Udara: Kebal Api Tapi Remuk Diremas!` *(48 karakter)*
  5. `Misteri Aerogel: Tahan 1.000°C, Hancur Sekali Remas` *(51 karakter)*
- **Penyelarasan Deskripsi & Penomoran (`BM01` / Episode #1):**
  ```text
  Seri: Bedah Material — Episode #1 (Kode Produksi: BM01)
  Playlist Resmi: Bedah Material | Kimiabill

  Silica aerogel adalah material padat dengan 99,8% volume berupa pori nano berisi udara, sehingga mampu menahan semburan panas hingga 1.000°C dengan konduktivitas termal ultra-rendah (0,015 W/m·K). Lalu, kenapa jaket aerogel murni tetap belum dipakai sebagai jaket harian? Simak bedah fisika pori Knudsen, kerapuhan strukturnya, hingga inovasi komposit tekstilnya di video ini!

  Video Shorts terkait episode ini wajib menautkan Video Terkait ke URL ini:
  https://www.youtube.com/watch?v=WyVXFe7p85Q (Kode: BM01)
  ```

---

### 4. Long-Form: *"Baru 3 Teguk Kopi Langsung Sakit Perut? Ini yang Terjadi di Ususmu! | Daily Science #2"* (`a9pG-Z8J3YE`)
- **Temuan Audit:** Judul terlalu panjang (`84` karakter > `60` karakter) karena memakai `| Daily Science #2`, dan frasa *"sakit perut"* kurang natural dibanding diksi pencarian audiens Indonesia (*kebelet BAB / mules*).
- **5 Opsi Judul Baru (Maks 60 Karakter, Zero Series Suffix):**
  1. `Baru 3 Teguk Kopi Langsung Mules & Kebelet BAB?` *(47 karakter)*
  2. `Kenapa Minum Kopi Pagi Bikin Cepat Kebelet BAB?` *(47 karakter)*
  3. `3 Teguk Kopi Langsung Mules? Ini Reaksi Ususmu!` *(47 karakter)*
  4. `Bukan Kafein! Ini Penyebab Kopi Bikin Kebelet BAB` *(49 karakter)*
  5. `Rahasia Ilmiah Kenapa Kopi Bikin Perut Mules Pagi` *(49 karakter)*
- **Penyelarasan Deskripsi (`DS02` / Episode #2):**
  ```text
  Seri: Daily Science — Episode #2 (Kode Produksi: DS02)
  Playlist Resmi: Daily Science | Kimiabill
  URL Resmi: https://www.youtube.com/watch?v=a9pG-Z8J3YE
  ```

---

## BAGIAN 2: 2 SKRIP SHORTS BARU SIAP PRODUKSI (CORONG DAILY SCIENCE)

### SHORTS 1 — Dari *Daily Science #1* (`DS01`: Minyak Panas & Air)
- **Judul Shorts (36 karakter, <= 45):** `Siram Air ke Minyak? Meledak 1.700x!`
- **Target Long-Form (Video Terkait):** `DS01` (`https://www.youtube.com/watch?v=v6z-nXiOVpM`)
- **Fokus 1 Mekanisme Tuntas:** Ekspansi volume uap air **1.700x** seketika (*flash boiling*) di bawah lapisan minyak goreng panas (`180°C`).
- **Jumlah Kata:** `109` kata *(target: 90–115 kata | estimasi durasi: ~43 detik)*.

#### Breakdown 4 Bagian + Dual-Script + Visual Cue Tiap 3–4 Detik

| Waktu | Bagian | `ONSCREEN_TEXT` | `VISUAL_CUE` (3–4 dtk) | `TTS_SCRIPT` (Fonetik ArdiNeural) |
|---|---|---|---|---|
| **0–3 dtk** | **Hook Konkret** | `180°C vs AIR = BOM!` | `[0-3s]` Close-up wajan minyak berasap disiram sedikit air langsung menyala api besar | Jangan pernah menyiram air ke wajan minyak yang terbakar, karena apinya langsung meledak raksasa! |
| **3–14 dtk** | **Mekanisme (1/2)** | `AIR 1.000 kg/m³ > MINYAK 920` | `[3-7s]` Gelas ukur air & minyak berpisah dua lapis; `[7-11s]` Tetes air tenggelam cepat ke dasar wajan panas; `[11-14s]` Termometer menunjukkan angka 180 derajat | Penyebabnya bukan reaksi kimia aneh, melainkan massa jenis air lebih berat dari minyak goreng. Saat air masuk, tetesannya langsung tenggelam ke dasar wajan yang suhunya seratus delapan puluh derajat Celsius. |
| **14–28 dtk** | **Mekanisme + Analogi** | `FLASH BOILING: 1.700x VOLUME!` | `[14-18s]` Gelembung uap meledak dari bawah minyak; `[18-23s]` Analogi 1 kelereng mekar memenuhi seluruh kamar; `[23-28s]` Percikan butiran minyak kecil berpendar | Padahal titik didih air cuma seratus derajat Celsius. Akibatnya terjadi flesh bo-iling, air menguap mendadak dan mengembang seribu tujuh ratus kali lipat! Bayangkan satu kelereng tiba-tiba mengembang memenuhi satu kamar tidur. |
| **28–40 dtk** | **Payoff Tuntas** | `KABUT MINYAK + API` | `[28-34s]` Bola api meluas di udara dari kabut minyak halus; `[34-40s]` Tutup panci logam diletakkan di atas wajan memadamkan api | Ledakan uap itu melempar ribuan butiran minyak menjadi kabut halus yang menyambar oksigen dan menciptakan bola api raksasa! Jadi selalu matikan api dengan tutup logam rapat. |
| **40–42 dtk** | **Soft Bridge (8 kata)** | `Trik aman lengkap → Video Terkait` | `[40-42s]` Panah tipis menunjuk area Video Terkait | Cara aman padamkan wajan ada di Video Terkait. |

- **Audit QC 5 Gerbang (Shorts 1):**
  - **GATE 1 (Akurasi Sains):** `PASS` — Massa jenis air (`~1.000 kg/m³`) > minyak nabati (`~920 kg/m³`), titik didih `100°C` vs wajan `180°C`, ekspansi cair-ke-uap `~1.700x` (*flash boiling*) akurat.
  - **GATE 2 (Visual & Layout):** `PASS` — Pergantian visual konkret setiap 3–4 detik, maksimal 1 visual utama + teks kontras tanpa tumpang-tindih maskot.
  - **GATE 3 (Kelancaran TTS):** `PASS` — `"flash boiling"` ditulis `"flesh bo-iling"`, `"180°C"` / `"1.700x"` dieja natural (`"seratus delapan puluh derajat Celsius"`, `"seribu tujuh ratus kali lipat"`).
  - **GATE 4 (Retensi & Durasi):** `PASS` — `109` kata (`~43` detik < `50` detik), 1 mekanisme tuntas sampai solusi tutup panci logam (anti-cliffhanger), soft bridge `8` kata (`<= 8` kata / `<= 2` detik).
  - **GATE 5 (Packaging & Typo):** `PASS` — Judul `36` karakter (`<= 45`), bebas suffix seri, nol typo, siap dijadwalkan minimal 2 hari terpisah dari Short `DS01` lain & selang-seling seri.

---

### SHORTS 2 — Dari *Daily Science #2* (`DS02`: Kopi & Usus)
- **Judul Shorts (36 karakter, <= 45):** `Kopi Tanpa Kafein Tetap Bikin Mules?`
- **Target Long-Form (Video Terkait):** `DS02` (`https://www.youtube.com/watch?v=a9pG-Z8J3YE`)
- **Fokus 1 Plot Twist Tuntas:** Kenapa kopi *decaf* (tanpa kafein) tetap memicu kebelet BAB lewat hormon **gastrin** dan **refleks gastrokolik**.
- **Jumlah Kata:** `93` kata *(target: 90–115 kata | estimasi durasi: ~38 detik)*.

#### Breakdown 4 Bagian + Dual-Script + Visual Cue Tiap 3–4 Detik

| Waktu | Bagian | `ONSCREEN_TEXT` | `VISUAL_CUE` (3–4 dtk) | `TTS_SCRIPT` (Fonetik ArdiNeural) |
|---|---|---|---|---|
| **0–3 dtk** | **Hook Paradoks** | `KOPI DECAF = TETAP KEBELET BAB?` | `[0-3s]` Orang minum kopi hitam pagi hari lalu kaget memegangi perut buru-buru | Baru tiga teguk kopi tanpa kafein, kenapa perutmu tetap langsung mules dan kebelet B-A-B? |
| **3–14 dtk** | **Plot Twist (1/2)** | `BUKAN CUMA KAFEIN!` | `[3-7s]` Biji kopi label Decaf diseduh; `[7-11s]` Air putih dibandingkan dengan kopi di gelas; `[11-14s]` Ilustrasi lambung menerima cairan kopi asam | Banyak orang mengira biang keladinya adalah ka-fe-in. Faktanya, kopi dikaf tanpa ka-fe-in pun terbukti memicu dorongan usus sama kuatnya dengan kopi biasa! |
| **14–29 dtk** | **Mekanisme + Analogi** | `GASTRIN + REFLEKS GASTROKOLIK` | `[14-18s]` Asam klorogenat & melanoidin kopi menyentuh dinding lambung; `[18-23s]` Sinyal hormon gastrin meluncur ke usus besar; `[23-29s]` Analogi tombol alarm jalur kereta bergerak bersamaan | Senyawa asam di biji kopi langsung merangsang lambung melepas hormon gas-trin dan ko-le-sis-to-ki-nin. Hormon ini memicu refleks gas-tro-ko-lik, seperti menekan satu tombol alarm yang langsung menggerakkan seluruh gerbong usus besarmu serempak! |
| **29–40 dtk** | **Payoff Tuntas** | `KONTRAKSI USUS +23%` | `[29-35s]` Gelombang gerak peristaltik usus meningkat cepat; `[35-40s]` Grafik bersih refleks pagi hari selesai bekerja | Gelombang kontraksi usus melonjak drastis hanya dalam empat menit setelah kopi diminum, jauh lebih cepat daripada air putih. |
| **40–42 dtk** | **Soft Bridge (8 kata)** | `Trik aman ngopi → Video Terkait` | `[40-42s]` Panah halus menuju tautan Video Terkait | Trik lengkap aman ngopi ada di Video Terkait. |

- **Audit QC 5 Gerbang (Shorts 2):**
  - **GATE 1 (Akurasi Sains):** `PASS` — Kopi *decaf* tetap merangsang sekresi gastrin & kolesistokinin serta *gastrocolic reflex* dalam ~4 menit dibanding air putih.
  - **GATE 2 (Visual & Layout):** `PASS` — Pergantian visual konkret setiap 3–4 detik, maksimal 1 animasi/visual utama + teks layar bersih tanpa tumpukan badge/maskot.
  - **GATE 3 (Kelancaran TTS):** `PASS` — `decaf` -> `"dikaf"`, `kafein` -> `"ka-fe-in"`, `BAB` -> `"B-A-B"`, `gastrin` -> `"gas-trin"`, `kolesistokinin` -> `"ko-le-sis-to-ki-nin"`, `gastrokolik` -> `"gas-tro-ko-lik"`.
  - **GATE 4 (Retensi & Durasi):** `PASS` — `93` kata (`~38` detik < `50` detik), plot twist terjawab tuntas (anti-cliffhanger), soft bridge `8` kata (`<= 8` kata / `<= 2` detik).
  - **GATE 5 (Packaging & Typo):** `PASS` — Judul `36` karakter (`<= 45`), bebas suffix seri, diksi pencarian alami (`mules / kebelet BAB`), nol typo.
