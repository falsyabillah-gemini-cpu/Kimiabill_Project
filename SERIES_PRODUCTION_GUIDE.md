# Panduan Standar Produksi Agent Long-Form & Shorts Series (@kimiabill)

Dokumen ini adalah SOP dan **prompt siap pakai** untuk agent/pipeline eksternal yang memproduksi **Long-Form (`DS` / `BM` / `SJ`)** dan **Shorts Series (2 Shorts per episode)** agar ritme, durasi, gaya visual, audio TTS, penamaan file, dan packaging 100% seragam dengan channel utama `@kimiabill` (mengacu pada `execution_rules.md` dan `config/brand.yaml`).

---

## 1. Masalah Utama yang Wajib Diperbaiki pada Shorts Series
1. **Terlalu Panjang (> 50 detik):** Potongan langsung dari Long-Form membuat durasi melar (`> 60 dtk`) sehingga retensi anjlok.
2. **Ritme Lambat:** Banyak jeda diam, pembukaan bertele-tele, dan tanpa pergantian visual cepat tiap `3–4 detik`.
3. **Style Tidak Seragam:** Suara TTS berbeda, font/layout menumpuk (*clutter*), tidak mengikuti *safe zone* 9:16, serta masih memakai maskot/badge bertumpuk.

---

## 2. Aturan Wajib Shorts Series (Strict Mode)

### A. Durasi, Kata & Tempo
- **Durasi final wajib `35–48 detik`** (HARD CAP **`<= 50 detik`** — tolak/pangkas ulang jika `> 50 detik`).
- **Panjang naskah:** **`90–115` kata** Bahasa Indonesia baku (tolak jika `> 125` kata).
- **Anti-Potong Mentah:** Dilarang mengambil segmen Long-Form mentah-mentah. **Tulis ulang** seluruh narasi agar padat dengan kecepatan bicara **`140–165 WPM`**, tanpa salam pembuka, basa-basi, jeda lambat `> 0.3s`, atau tawa teks (`"hehe"`, `"wkwk"`).

### B. Struktur 4 Bagian & Anti-Cliffhanger
1. **`[0–3 dtk]` Hook Konkret / Paradoks** — langsung tabrak fenomena paling bikin penasaran.
2. **`[3–28 dtk]` 1 Mekanisme + 1 Analogi Kuat** — fokus pada **1 fakta/mekanisme tunggal**, jangan masukkan terlalu banyak sub-topik sekaligus.
3. **`[28–40 dtk]` Payoff Tuntas** — jawab sampai tuntas dan memuaskan dalam Shorts itu sendiri (**dilarang menggantung jawaban** demi memaksa penonton klik Long-Form).
4. **`[40–43 dtk]` Soft Bridge (Opsional, Maks 8 Kata / <= 2 Detik)** — 1 kalimat bonus ke Long-Form, misal: *"Cara aman padamkan wajan ada di Video Terkait."* (dilarang CTA panjang *"jangan lupa like, komen, subscribe"*).

### C. Penyeragaman Style Visual & Layout (`9:16`)
- **Resolusi & FPS:** `1080 × 1920` px (`9:16`), `30 fps`, format `MP4 (H.264 + AAC)`.
- **Pacing Visual:** Pergantian klip/grafis spesifik setiap **`3–4 detik`** dan wajib **100% sinkron** dengan objek narasi saat itu.
- **Anti-Clutter Layout (`clean_single_visual`):**
  - Gunakan real footage / animasi bersih full-screen `9:16` dengan **maksimal 1 visual/animasi utama + 1 baris/blok subtitle kontras** per frame.
  - **Maskot NONAKTIF (`enabled: false`).** Dilarang menumpuk badge topik, banner tahapan, kotak infografis ganda, dan maskot sekaligus.
  - **HUD Atas:** Cukup 1 pill kecil `@kimiabill` di kiri atas (`top: 68px, left: 48px`, background gelap transparan).
  - **Hook Card Awal:** Opsional hanya muncul `0–3.2 detik`, lalu fade-out.
  - **Palet Warna Aksen Brand:** Latar lab gelap `#050914`–`#122447`; aksen Kimia `#38D9FF`, Fisika `#3884FF`, Biologi `#24C47C`, Medisinal `#EE425C`, Matematika `#8B5CF6`.
  - **YouTube Shorts Safe Zone:** Atas bebas elemen penting `>= 12%`, bawah bebas subtitle `>= 22%` (area tombol judul/Like Shorts), kiri/kanan `>= 7%`.

### D. Penyeragaman Audio & Dual-Script (`id-ID-ArdiNeural`)
- **Voice Terkunci:** `id-ID-ArdiNeural` (`rate: +4%`, `pitch: +4Hz`, `volume: +0%`).
- **Audio Mixing:** Voice **`-15.0 LUFS`**, SFX `-10.0 dB`, BGM `-24.0 dB`.
- **Dual-Script Wajib:**
  - `TTS_SCRIPT`: Tulis istilah asing, singkatan, dan satuan dengan ejaan fonetik Indonesia (mis. `styrofoam` → `stirofom`, `decaf` → `dikaf`, `Knudsen` → `Knud-sen`, `aerogel` → `a-e-ro-gel`, `nitinol` → `ni-ti-nol`, `graphene` → `gra-fen`, `W/m·K` → `watt per meter kelvin`).
  - `ONSCREEN_TEXT`: Tulis istilah/angka/satuan ilmiah baku KBBI/SI untuk teks di layar.

---

## 3. Aturan Wajib Long-Form (`DS` / `BM` / `SJ`)
- **Resolusi & Audio:** `1920 × 1080` (`16:9`), `30 fps`, suara utama seragam `id-ID-ArdiNeural` (`-15.0 LUFS`).
- **Spoken Engagement Trigger (10 Detik Terakhir):** Pertanyaan pemantik komentar (voting episode berikutnya atau pertanyaan pengalaman penonton) **wajib diucapkan di naskah lisan 10 detik terakhir**, bukan hanya ditulis di deskripsi.
- **Dual-Script TTS:** Terapkan sanitasi ejaan fonetik pada `TTS_SCRIPT` dan ejaan baku pada `ONSCREEN_TEXT`.
- **Diferensiasi 2 Shorts per Episode:** Setiap Long-Form menghasilkan tepat `Part1` dan `Part2` yang mengangkat **2 sudut mekanisme berbeda secara tuntas** agar tidak terasa kembar saat dijadwalkan terpisah.

---

## 4. Packaging, Penamaan File & Folder Google Drive
Agar bot scheduler otomatis mengekstrak metadata tanpa memotong judul atau gagal mencocokkan episode:
- **Folder Long-Form:** `My Drive/Kimiabill_Studio/Long_Form_Ready`
  - Format nama file: `<SERI><EP>__<Judul_Bersih_Maks_60_Karakter>.mp4`
  - Contoh: `DS09__Kenapa_Es_Batu_Mengapung_Di_Air.mp4`
- **Folder Shorts Series:** `My Drive/Kimiabill_Studio/Related_Shorts_Queue`
  - Format nama file: `<SERI><EP>__Part1__<Judul_Pendek_Maks_45_Karakter>.mp4` dan `<SERI><EP>__Part2__<Judul_Pendek_Maks_45_Karakter>.mp4`
  - Contoh: `DS09__Part1__Rahasia_Es_Mengapung_Di_Air.mp4`
- **Aturan Judul:**
  - Long-Form **maks `60` karakter**; Shorts **maks `45` karakter**.
  - **DILARANG suffix seri** (`| Bedah Material #X`, `| Daily Science #X`, `| Sejarah Sains #X`) di judul maupun nama file judul.
  - Gunakan kontras ekstrem atau diksi pencarian natural audiens Indonesia, bebas typo KBBI.
- **Mapping Seri:**
  - `DS` = Daily Science (tayang Long-Form **Senin 19:00 WIB**)
  - `BM` = Bedah Material (tayang Long-Form **Rabu 19:00 WIB**)
  - `SJ` = Sejarah Sains (tayang Long-Form **Jumat 19:00 WIB**)
