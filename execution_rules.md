# Aturan Eksekusi Global Pipeline Kimiabill (`execution_rules.md`)

Dokumen ini adalah **konstitusi produksi permanen** untuk seluruh sub-agent, scriptwriter, video renderer, packager, scheduler, dan QC Gatekeeper channel **@kimiabill** (Shorts & Long-form).

---

## A. Aturan Clipper & Scriptwriter Shorts
1. **Durasi & Panjang Naskah Ketat:**
   - Durasi final video Shorts wajib **35–48 detik** (`90–115` kata Bahasa Indonesia baku).
   - **Auto-Reject** jika estimasi durasi **> 50 detik** atau > 125 kata.
2. **Anti-Potong Mentah:**
   - Dilarang mengambil segmen Long-form mentah-mentah. Wajib ditulis ulang dengan ritme cepat tanpa basa-basi, jeda lambat, salam pembuka, atau tawa teks (`"hehe"`, `"wkwk"`).
3. **1 Fakta Tuntas (Anti-Cliffhanger):**
   - Setiap Shorts wajib menuntaskan **1 mekanisme/fakta sains** secara utuh sampai penonton puas (mendorong *Like* dan retensi penuh).
   - Dilarang menggantung jawaban demi memaksa penonton pindah ke video panjang.
4. **Anti-CTA Panjang & Soft Bridge Maks 2 Detik:**
   - Dilarang menutup video dengan ajakan panjang (*"tulis di komentar lalu klik subscribe sekarang"*).
   - Jika terhubung ke video Long-form, cukup gunakan **1 kalimat soft bridge** bernilai bonus maksimal **8 kata / <= 2 detik** di bagian paling akhir (contoh: *"Trik lengkap aman ngopi ada di Video Terkait."*).
5. **Struktur 4 Bagian Wajib:**
   - `[0–3 dtk]` **Hook Konkret / Paradoks**
   - `[3–28 dtk]` **Mekanisme + 1 Analogi Kuat**
   - `[28–40 dtk]` **Payoff Tuntas**
   - `[40–43 dtk]` **Soft Bridge (opsional, maks 8 kata)**
6. **Dual-Script Output Wajib:**
   - `TTS_SCRIPT`: Naskah khusus *voiceover* dengan penyesuaian ejaan fonetik (`styrofoam` -> `stirofom`, `Knudsen` -> `Knud-sen`, `W/m·K` -> `watt per meter kelvin`, `decaf` -> `dikaf`).
   - `ONSCREEN_TEXT`: Teks ilmiah baku (angka, satuan, istilah penting) untuk tipografi layar yang bersih & kontras.
   - `VISUAL_CUE`: Pergantian visual spesifik tiap **3–4 detik** yang 100% sinkron dengan objek narasi (dilarang B-roll/grafis generik yang tidak nyambung).

---

## B. Aturan Scriptwriter & Visual Long-Form (Gaya Raymond Chin & Ferry Irwandi)
1. **Spoken Engagement Trigger:**
   - Pertanyaan pemantik komentar (voting topik episode berikutnya atau pertanyaan pengalaman penonton) **wajib diucapkan di 10 detik terakhir naskah lisan**, bukan hanya ditaruh di deskripsi.
2. **Dual-Script TTS:**
   - Seluruh naskah Long-form wajib menerapkan sanitasi ejaan fonetik `TTS_SCRIPT` dan penandaan `ONSCREEN_TEXT` untuk istilah teknis & satuan.
3. **Style Font, Peletakkan, Transisi & Footage Long-Form (`1920×1080`, 16:9):**
   - **Tipografi Gaya Raymond Chin / Ferry Irwandi:** Gunakan geometric sans-serif modern tegas (**Montserrat / Plus Jakarta Sans Bold–ExtraBold**). Tampilkan **kinetic big keyword** (`1–3` kata kunci besar `80–120px` putih + aksen kuning `#FFD633` / merah `#EE425C` di sepertiga layar atau tengah bersih, BUKAN di pojok kiri/kanan atas). Subtitle/lower-third opsional diletakkan bersih di bawah (`8–10%` margin bawah) tanpa kotak raksasa.
   - **Zero Tulisan Pojok Kiri/Kanan Atas Bergaya Template AI ("style gemini"):** DILARANG menaruh badge/pill teks permanen di pojok kiri atas atau pojok kanan atas! Penanda bab/konteks hanya muncul sebagai *kinetic chapter card* singkat (`1.5–2 dtk`) saat transisi bab lalu bersih kembali.
   - **Rasio Footage Real >= 85% + Transisi Cepat:** Minimal **85%** visual berasal dari **video footage nyata / dokumentasi lab / B-roll asli** (maksimal `<= 15%` animasi diagram mikroskopis). Gunakan **hard cut / J-cut / L-cut / whip-slide cepat (`0.15–0.25 dtk`)** dengan SFX whoosh/riser, hindari *crossfade* lambat yang bikin mengantuk.
   - **Wajib Animasi Pada Setiap Foto:** DILARANG menampilkan foto statis/diam! Setiap foto yang dipakai sebagai footage wajib diberi **dynamic Ken Burns motion (zoom in/out + pan horizontal/diagonal + highlight animasi)** agar selalu bergerak dan menjaga atensi.

---

## C. Aturan Visual, Safe Zone & Layout Shorts (`1080×1920`, 9:16)
- **Strict YouTube Shorts Safe Zone:** Subtitle, diagram mekanistik, dan kartu hook DILARANG berada di zona UI YouTube Shorts (bawah `< 24%` / `< 460px` area judul-komentar, kanan `< 14%` / `< 148px` area tombol Like-Komentar-Share, dan atas `< 12%` / `< 230px`).
- **Zero Badge Pojok Kiri/Kanan Atas:** Frame Shorts bebas dari pill/badge sudut kiri-atas dan kanan-atas bergaya template AI.
- **Anti-Clutter Layout & >= 85% Real Footage:** Maksimal **1 visual/animasi utama** yang bersih + subtitle kontras per frame (`bottom: 460px`, `right: 148px`). Prioritaskan video real nyaris penuh (`>= 85%`) + foto wajib beranimasi **Ken Burns multi-gerak**; maskot dinonaktifkan (`enabled: false`).

---

## D. Aturan Packaging, Metadata & Scheduler
1. **Panjang & Format Judul:**
   - **Long-form:** maksimal **60 karakter**.
   - **Shorts:** maksimal **45 karakter**.
   - **Zero Series Suffix:** Dilarang menaruh `| Bedah Material #X`, `| Daily Science #X`, atau `| Sejarah Sains #X` di judul. Penomoran seri hanya ada di Playlist & Deskripsi.
   - Gunakan kontras ekstrem konkret atau diksi pencarian alami audiens Indonesia (mis. *"kebelet BAB / mules"* alih-alih *"sakit perut"*; *"99% Udara Kebal Api 1.000°C"* alih-alih *"Material Paling Ringan"*).
2. **Anti-Kanibalisasi Topik:**
   - Dilarang menjadwalkan 2 Shorts dari topik / episode Long-form yang sama pada hari berturut-turut.
   - Wajib beri **jeda minimal 2 hari** antar-Short dari episode yang sama dan **selang-seling antarseri** (*Daily Science* / *Bedah Material* / *Sejarah Sains*).
3. **Konsistensi & Typo:**
   - Validasi ketat KBBI/typo pada judul & subtitle, serta pastikan nomor episode konsisten antara judul, deskripsi, kode seri (`BM01`, dll.), dan tautan Video Terkait.

---

## E. QC Gatekeeper (`src/tools/qa_gate.py::evaluate_5_gate_qc`)
Setiap draft Shorts maupun Long-form wajib lolos 5 gerbang berikut sebelum render/upload (`PASS` atau `REJECT` + revisi otomatis):
1. **GATE 1 — Akurasi Sains:** Tolak klaim absolut keliru (mis. menyebut heksagon sebagai "satu-satunya" bangun beraturan tanpa celah) atau placeholder terlarang.
2. **GATE 2 — Sinkronisasi Visual, Safe Zone & Layout:** Tolak jika `visual_cue` / aset tidak sinkron dengan narasi, layout Shorts bertumpuk (`clutter`), memakai badge pojok AI/maskot, elemen penting masuk area judul/komentar YT, atau foto tampil statis tanpa gerakan.
3. **GATE 3 — Kelancaran TTS:** Tolak jika istilah asing/satuan mentah masih lolos ke `TTS_SCRIPT` atau terdapat kata berulang/tawa teks.
4. **GATE 4 — Retensi & Durasi:** Tolak Shorts jika > 50 detik, tanpa payoff tuntas, atau CTA penutup > 8 kata; tolak Long-form jika tidak ada pertanyaan komentar lisan di 10 detik terakhir.
5. **GATE 5 — Packaging, Typo & Jadwal:** Tolak jika ada typo, judul kepanjangan / memakai suffix seri, kode episode tidak konsisten, atau melanggar jeda anti-kanibalisasi 2 hari.
