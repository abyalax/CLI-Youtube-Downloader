# YouTube Bulk Downloader

Script Python untuk download dari YouTube secara massal dengan fitur resume dan skip duplicate.

## Feature

✅ Download dari multiple YouTube links  
✅ Download single link langsung  
✅ Format output: MP3 (192 kbps)  
✅ Resume downloads (skip file yang sudah ada)  
✅ Skip duplicate (jika URL sudah pernah didownload)  
✅ Log history terpusat di `~/.log/download_log.json`  
✅ Default output ke Music folder user  
✅ Cross-platform (Windows, macOS, Linux)  
✅ Error handling & progress display  
✅ **Download synchronized lyrics (.lrc) dari multiple sources**  
✅ **Download cover art (.jpg) otomatis**

## Requirement

- Python 3.7+
- Node.js atau Bun (untuk YouTube extraction)
- FFmpeg (untuk convert audio ke MP3)
- Library: `yt-dlp`

## Setup

### 1. Install Node.js atau Bun (Required for YouTube extraction)

**Windows:**

- Download dari: https://nodejs.org/ (pilih LTS version)
- Jalankan installer dan ikuti langkah-langkahnya
- Verify dengan: `node --version`

**macOS:**

```bash
brew install node
```

**Linux (Ubuntu/Debian):**

```bash
sudo apt-get install nodejs npm
```

### 2. Install Python Dependencies dengan UV (Recommended)

**Install UV jika belum ada:**

```bash
# Windows/macOS/Linux
pip install uv
```

**Kemudian install dependencies:**

```bash
uv sync
```

**Alternative: Install dengan pip**

```bash
pip install -r requirements.txt
```

Atau install langsung dengan uv:

```bash
uv add yt-dlp
```

### 3. Install FFmpeg

**Windows - OPSI 1: Menggunakan Chocolatey (Recommended)**

Jika belum install Chocolatey, buka PowerShell as Admin dan jalankan:

```powershell
Set-ExecutionPolicy Bypass -Scope Process -Force; [System.Net.ServicePointManager]::SecurityProtocol = [System.Net.ServicePointManager]::SecurityProtocol -bor 3072; iex ((New-Object System.Net.WebClient).DownloadString('https://community.chocolatey.org/install.ps1'))
```

Kemudian install FFmpeg:

```powershell
choco install ffmpeg -y
```

Restart command prompt/PowerShell dan test:

```bash
ffmpeg -version
```

**Windows - OPSI 2: Manual Download**

1. Download dari: https://ffmpeg.org/download.html
2. Pilih **Full build** untuk Windows
3. Extract ke folder, contoh: `C:\ffmpeg`
4. Tambahkan ke System PATH:
   - Buka **Control Panel** → **System and Security** → **System** → **Advanced system settings**
   - Klik **Environment Variables**
   - Under **System variables**, cari dan klik **Path** → **Edit**
   - Klik **New** dan tambahkan: `C:\ffmpeg\bin`
   - Klik **OK** beberapa kali
5. Restart command prompt dan test: `ffmpeg -version`

**Jika masih error, gunakan opsi custom path:**

```bash
uv run youtube-downloader links.txt --ffmpeg-path "C:\ffmpeg\bin"
```

**macOS (menggunakan Homebrew):**

```bash
brew install ffmpeg
```

**Linux (Ubuntu/Debian):**

```bash
sudo apt-get install ffmpeg
```

### 4. Verifikasi Instalasi

```bash
node --version                   # Should show version
ffmpeg -version                  # Should show version
uv --version                     # Should show uv version
uv run youtube-downloader --help # Should show help message
```

## Build Executable
You can compile the application into a standalone executable using [Nuitka](https://nuitka.net/).

**Windows:**

```powershell
uv run python -m nuitka --mode=onefile --windows-console-mode=force --output-filename=youtube-downloader.exe ./src/youtube_downloader/cli.py
```

**Linux:**

```bash
uv run python -m nuitka --mode=onefile --output-filename=youtube-downloader ./src/youtube_downloader/cli.py
```

**macOS:**

```bash
uv run python -m nuitka --mode=onefile --output-filename=youtube-downloader ./src/youtube_downloader/cli.py
```

### 3. Output

The compiled executable will be generated in the project directory:

- Windows: `youtube-downloader.exe`
- Linux: `youtube-downloader`
- macOS: `youtube-downloader`

**Note:** Nuitka requires a compatible C compiler on each platform. Build the executable on the target operating system; cross-platform compilation is not generally supported. The resulting executable is platform-specific.

## Usage

### Mode 0: Interactive Background Queue

Gunakan mode ini seperti terminal agent untuk memasukkan banyak link tanpa menunggu download sebelumnya selesai:

```bash
uv run youtube-downloader
```

`--interactive` atau `--agent` juga dapat digunakan secara eksplisit.

Setelah program berjalan, paste URL lalu tekan Enter. Default-nya `audio`, sehingga setiap URL langsung masuk ke background queue. Ubah default dengan `:type video`, `:type video-only`, atau `:type audio`. Tampilan interactive memiliki tiga layer tetap: URL input, download report, dan log proses yt-dlp. Gunakan `:status` untuk melihat antrean, `:help` untuk bantuan, dan `:quit` untuk menunggu semua task selesai lalu keluar dengan aman.

Command interactive menggunakan awalan `/` dan tombol `Tab` untuk autocomplete:

```text
/type video
/directory D:\\Downloads\\youtube
/status
/help
/quit
```

Perubahan `/directory` berlaku untuk task baru; task yang sedang berjalan tetap menyelesaikan download di folder sebelumnya.

Output folder dan opsi yang sama tetap tersedia, misalnya:

```bash
uv run youtube-downloader --interactive -o my_downloads --ffmpeg-path "C:\\ffmpeg\\bin"
```

### Mode 1: Download dari File (Multiple Links)

#### Step 1: Buat File Links

Buat file `links.txt` dengan YouTube links (satu URL per baris):

```
https://www.youtube.com/watch?v=dQw4w9WgXcQ
https://www.youtube.com/watch?v=jNQXAC9IVRw
https://www.youtube.com/watch?v=9bZkp7q19f0
```

#### Step 2: Jalankan Script

```bash
# Download ke Music folder (default)
uv run youtube-downloader links.txt

# Download ke custom folder
uv run youtube-downloader links.txt -o my_music

# Download tanpa skip duplicate
uv run youtube-downloader links.txt --no-resume
```

### Mode 2: Download Single Link

```bash
# Download single link ke Music folder
uv run youtube-downloader --link "https://youtu.be/fLexgOxsZu0"

# Download ke custom folder
uv run youtube-downloader --link "https://youtu.be/fLexgOxsZu0" -o my_music
```

### Options Lengkap

| Option              | Deskripsi                                | Contoh                                                               |
| ------------------- | ---------------------------------------- | -------------------------------------------------------------------- |
| `links.txt`         | File dengan list links                   | `uv run youtube-downloader links.txt`                                |
| `--link`            | Download single link                     | `uv run youtube-downloader --link "https://youtu.be/xxxxx"`          |
| `-o, --output`      | Output directory (default: Music folder) | `uv run youtube-downloader links.txt -o folder`                      |
| `--no-resume`       | Disable resume mode                      | `uv run youtube-downloader links.txt --no-resume`                    |
| `--ffmpeg-path`     | Custom FFmpeg path                       | `uv run youtube-downloader links.txt --ffmpeg-path "C:\ffmpeg\bin"`  |
| `--video`           | Download video instead of audio          | `uv run youtube-downloader links.txt --video`                        |
| `--video-only`      | Download video only (no audio)           | `uv run youtube-downloader links.txt --video-only`                   |
| `--no-lyrics`       | Disable lyrics retrieval                 | `uv run youtube-downloader links.txt --no-lyrics`                    |
| `--no-cover`        | Disable cover art retrieval              | `uv run youtube-downloader links.txt --no-cover`                     |
| `--lyrics-source`   | Lyrics source priority                   | `uv run youtube-downloader links.txt --lyrics-source youtube lrclib` |
| `--lyrics-language` | Subtitle language                        | `uv run youtube-downloader links.txt --lyrics-language id`           |
| `--refresh-lyrics`  | Refresh existing lyrics files            | `uv run youtube-downloader links.txt --refresh-lyrics`               |
| `--refresh-cover`   | Refresh existing cover images            | `uv run youtube-downloader links.txt --refresh-cover`                |
| `--interactive`     | Interactive background queue mode        | `uv run youtube-downloader --interactive`                            |

### Contoh Penggunaan Lengkap

```bash
# File mode - ke Music folder
uv run youtube-downloader links.txt

# File mode - custom folder
uv run youtube-downloader links.txt -o Bruno_Mars

# File mode - tanpa resume (download semua)
uv run youtube-downloader links.txt --no-resume

# Single link - ke Music folder
uv run youtube-downloader --link "https://youtu.be/fLexgOxsZu0"

# Single link - custom folder
uv run youtube-downloader --link "https://youtu.be/fLexgOxsZu0" -o my_playlist

# Custom FFmpeg path
uv run youtube-downloader links.txt --ffmpeg-path "C:\ffmpeg\bin"
```

## Output

Struktur folder setelah download:

```
Music/
├── "Song Title 1".mp3
├── "Song Title 1".lrc
├── "Song Title 1".jpg
├── "Song Title 2".mp3
├── "Song Title 2".lrc
├── "Song Title 2".jpg
├── "Song Title 3".mp3
├── "Song Title 3".lrc
├── "Song Title 3".jpg
```

## Lyrics & Cover Art

### Lyrics Retrieval

Downloader otomatis mencoba mengambil lyrics dari multiple sources dengan urutan prioritas:

1. **LRCLIB API** - Database lyrics synchronized dengan timestamp (prioritas tertinggi)
2. **YouTube Subtitles** - Captions manual dari video (synchronized)
3. **LRCLIB Plain Lyrics** - Plain lyrics jika synchronized tidak tersedia
4. **YouTube Auto-Captions** - Auto-generated captions sebagai fallback
5. **Metadata/Description** - Lyrics dari description video (hanya last resort)

**Penting tentang Description-based Lyrics:**
- Hanya diekstrak jika ada section lyrics yang jelas (dengan marker seperti "Lyrics:")
- Non-lyric content (credits, social links, production info) otomatis dihapus
- Jika tidak ada marker yang jelas, lyrics tidak akan diekstrak dari description
- Ini adalah metode last-resort - prefer LRCLIB dan subtitles untuk kualitas lebih baik

Lyrics disimpan dalam format `.lrc`:
- **Synchronized lyrics**: Memiliki timestamp `[mm:ss.xx]` untuk playback sinkron
- **Plain lyrics**: Tidak memiliki timestamp (disimpan sebagai plain text tanpa fabricated timestamps)

### Cover Art Retrieval

Cover art otomatis diambil dari thumbnail YouTube dengan resolusi tertinggi yang tersedia dan disimpan sebagai `.jpg`.

### CLI Options untuk Lyrics & Cover

| Option              | Deskripsi                                     | Default                 |
| ------------------- | --------------------------------------------- | ----------------------- |
| `--lyrics`          | Enable lyrics retrieval                       | Enabled                 |
| `--no-lyrics`       | Disable lyrics retrieval                      | -                       |
| `--cover`           | Enable cover art retrieval                    | Enabled                 |
| `--no-cover`        | Disable cover art retrieval                   | -                       |
| `--lyrics-source`   | Prioritas sources (lrclib, youtube, metadata) | lrclib youtube metadata |
| `--lyrics-language` | Bahasa subtitle (en, id, dll)                 | en                      |
| `--refresh-lyrics`  | Refresh lyrics file yang sudah ada            | -                       |
| `--refresh-cover`   | Refresh cover image yang sudah ada            | -                       |

### Contoh Penggunaan Lyrics & Cover

```bash
# Download dengan lyrics dan cover (default)
uv run youtube-downloader --link "https://youtu.be/xxxxx"

# Download tanpa lyrics
uv run youtube-downloader --link "https://youtu.be/xxxxx" --no-lyrics

# Download tanpa cover
uv run youtube-downloader --link "https://youtu.be/xxxxx" --no-cover

# Prioritaskan YouTube captions untuk lyrics
uv run youtube-downloader --link "https://youtu.be/xxxxx" --lyrics-source youtube lrclib metadata

# Gunakan bahasa Indonesia untuk subtitles
uv run youtube-downloader --link "https://youtu.be/xxxxx" --lyrics-language id

# Refresh lyrics dan cover yang sudah ada
uv run youtube-downloader --link "https://youtu.be/xxxxx" --refresh-lyrics --refresh-cover
```

### Catatan Penting

- **Tidak semua lagu memiliki lyrics** - Beberapa lagu mungkin tidak memiliki lyrics dari source manapun
- **Auto-generated captions dapat mengandung error** - YouTube auto-captions mungkin tidak 100% akurat
- **Plain lyrics tidak memiliki timestamp** - Jika hanya plain lyrics tersedia, tidak akan ada timestamp synchronized (tidak ada fabricated timestamps)
- **Description-based lyrics adalah last resort** - Hanya diekstrak jika section lyrics jelas teridentifikasi, content non-lyrics dihapus
- **Lyrics/cover failures tidak membatalkan download audio** - Jika lyrics atau cover gagal diambil, audio tetap berhasil didownload

File log tersimpan terpusat di `~/.log/download_log.json`.

## Troubleshooting

### Error: "ffmpeg and ffprobe not found"

**Solusi 1: Install FFmpeg via Chocolatey (Windows - Recommended)**

```powershell
# Buka PowerShell as Administrator
choco install ffmpeg -y
# Restart PowerShell/cmd setelah selesai
ffmpeg -version
```

**Solusi 2: Download Manual FFmpeg (Windows)**

1. Download full build dari: https://ffmpeg.org/download.html
2. Extract ke: `C:\ffmpeg`
3. Tambah ke PATH di Environment Variables
4. Restart command prompt

**Solusi 3: Gunakan Custom FFmpeg Path**

```bash
uv run youtube-downloader links.txt --ffmpeg-path "C:\ffmpeg\bin"
```

### Error: "yt-dlp not found"

```bash
uv add yt-dlp
```

### Error: "No supported JavaScript runtime"

Install Node.js dari https://nodejs.org/ (LTS version recommended)

### Download stuck/timeout

- Cek koneksi internet
- Coba dengan `--no-resume` untuk reset
- Hapus log file dan coba lagi

### Video/Link tidak valid

- Pastikan URL format valid (gunakan full link)
- Coba buka di browser untuk memastikan video masih tersedia
- Beberapa video mungkin di-restrict atau memerlukan login

## Tips

1. **Batch Download**: Masukkan semua link di `links.txt`, script akan otomatis download semua
2. **Resume Otomatis**: Jika download terputus, jalankan script lagi - akan melanjutkan dari file yang sudah ada
3. **Monitor Progress**: Lihat `~/.log/download_log.json` untuk history download
4. **Custom Folder**: Gunakan `-o nama_folder` untuk organize file
5. **Default Music Folder**: Semua download otomatis ke Music folder user Anda (cross-platform)

## License

MIT License

## Support

Jika ada error, cek output lengkap error message untuk debugging.
