import os
import sys
import re
import glob
import random
import subprocess

os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
os.environ["CTRANSLATE2_LOG_LEVEL"] = "3"

from faster_whisper import WhisperModel


# ============================================================
#  НАСТРОЙКИ (тут крутим)
# ============================================================
# Секция -> имя папки в Voice + таймкод старта фразы (в секундах)
SECTIONS = [
    ("Intro",   0.25),
    ("1q",     15.50),
    ("2q",     30.00),
    ("3q",     45.20),
    ("4q",     53.00),
    ("Outtro", 57.40),
]

# Громкость дорожек при сведении (звук игры приглушаем, голос на полную)
GAME_VOLUME = 0.70
VOICE_VOLUME = 1.00

# Целевой фреймрейт. None = взять из исходника (avg), иначе принудительно (напр. 60)
TARGET_FPS = None
FALLBACK_FPS = 60

# Качество финального видео (ниже = лучше, 0 = lossless, обычно 16-20 — хороший баланс)
OUTPUT_CRF = 18
OUTPUT_PRESET = "slow"   # ultrafast / veryfast / fast / medium / slow

# Какие файлы считаем аудио
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac")

# Цвета субтитров (ASS, формат BGR)
YELLOW = "&H0000FFFF&"   # жёлтый
WHITE  = "&H00FFFFFF&"   # белый
# ============================================================


def clean_word(word):
    """Чистим спецсимволы для ASS"""
    word = word.strip().upper()
    word = word.replace("{", "").replace("}", "").replace("\\", "")
    word = re.sub(r"[^\w\s\-',.!?]", "", word, flags=re.UNICODE)
    return word


def get_video_info(ffprobe_bin, video_path):
    """Возвращает (width, height, fps). fps = avg_frame_rate исходника."""
    w = h = None
    fps = None
    try:
        cmd = [
            ffprobe_bin, '-v', 'error',
            '-select_streams', 'v:0',
            '-show_entries', 'stream=width,height,avg_frame_rate',
            '-of', 'csv=p=0',
            video_path
        ]
        out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()
        # формат: width,height,num/den
        parts = out.split(',')
        if len(parts) >= 3:
            w, h = int(parts[0]), int(parts[1])
            num, den = parts[2].split('/')
            num, den = float(num), float(den)
            if num > 0 and den > 0:
                f = num / den
                if 1 < f <= 120:
                    fps = int(round(f))
    except Exception:
        pass
    return w, h, fps


def format_time(seconds):
    seconds = max(0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    centiseconds = int(round((seconds % 1) * 100))
    if centiseconds >= 100:
        centiseconds = 99
    return f"{hours}:{minutes:02d}:{secs:02d}.{centiseconds:02d}"


def pick_voice_file(voice_root, section):
    """
    Заходим в Voice/<section>/1/, среди вариантов (1..4) выбираем
    случайный непустой и берём из него единственный аудиофайл.
    Возвращает (путь_к_файлу, имя_варианта) или (None, причина).
    """
    base = os.path.join(voice_root, section, "1")
    if not os.path.isdir(base):
        return None, f"нет папки {base}"

    candidates = []
    for name in sorted(os.listdir(base), key=lambda x: (len(x), x)):
        sub = os.path.join(base, name)
        if not os.path.isdir(sub):
            continue
        files = [f for f in os.listdir(sub) if f.lower().endswith(AUDIO_EXTS)]
        if files:
            candidates.append((name, os.path.join(sub, files[0])))

    if not candidates:
        return None, f"нет аудио в вариантах {base}"

    variant, path = random.choice(candidates)
    return path, variant


def words_to_dialogue(words, dialogue_lines):
    """Караоке по 2 слова: жёлтый бежит по паре. words уже со сдвигом по таймкоду."""
    i = 0
    while i < len(words):
        w1 = words[i]
        w2 = words[i + 1] if i + 1 < len(words) else None

        if w2 is not None:
            # ФАЗА 1: W1 жёлтый, W2 белый
            start1 = format_time(w1['start'])
            end1   = format_time(w2['start'])
            line1  = f"{{\\1c{YELLOW}}}{w1['text']} {{\\1c{WHITE}}}{w2['text']}"
            dialogue_lines.append(f"Dialogue: 0,{start1},{end1},Default,,0,0,0,,{line1}\n")

            # ФАЗА 2: W1 белый, W2 жёлтый
            start2 = format_time(w2['start'])
            end2   = format_time(w2['end'])
            line2  = f"{{\\1c{WHITE}}}{w1['text']} {{\\1c{YELLOW}}}{w2['text']}"
            dialogue_lines.append(f"Dialogue: 0,{start2},{end2},Default,,0,0,0,,{line2}\n")
            i += 2
        else:
            # одиночное слово
            start = format_time(w1['start'])
            end   = format_time(w1['end'])
            line  = f"{{\\1c{YELLOW}}}{w1['text']}"
            dialogue_lines.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{line}\n")
            i += 1


def main():
    if len(sys.argv) < 2:
        print("Использование: python merge.py <номер>")
        return

    video_number = sys.argv[1].strip()
    padded = str(int(video_number)).zfill(4)  # 1 -> "0001"

    # Ищем файл — игра может сохранить .webm или .mp4
    _base = os.path.join("NonReady", f"ball-escape-{padded}")
    if os.path.exists(_base + ".webm"):
        video_name = _base + ".webm"
    elif os.path.exists(_base + ".mp4"):
        video_name = _base + ".mp4"
    else:
        video_name = _base + ".webm"  # для корректного сообщения об ошибке

    voice_root  = "Voice"
    output_name = os.path.join("Ready", f"ready-{padded}.mp4")
    subs_file   = f"temp_subs_{padded}.ass"

    ffmpeg_bin  = "ffmpeg.exe"
    ffprobe_bin = "ffprobe.exe"

    # ===== ПРОВЕРКА ВИДЕО =====
    print("\n" + "=" * 60)
    print("  ПРОВЕРКА ФАЙЛОВ")
    print("=" * 60)

    if not os.path.exists(video_name):
        print(f"✗ ОШИБКА: Видео не найдено: {video_name}")
        return

    w, h, src_fps = get_video_info(ffprobe_bin, video_name)
    fps = TARGET_FPS or src_fps or FALLBACK_FPS

    if w and h:
        print(f"✓ Видео: {video_name} ({w}x{h}, ~{src_fps or '?'} fps)")
    else:
        print(f"✓ Видео: {video_name}")
    print(f"✓ Целевой FPS: {fps}")
    print(f"✓ Качество: CRF {OUTPUT_CRF}, preset {OUTPUT_PRESET}")

    # ===== ВЫБОР ОЗВУЧЕК (рандом по секциям) =====
    print("\n" + "=" * 60)
    print("  ВЫБОР ОЗВУЧЕК")
    print("=" * 60)

    voice_inputs = []  # {section, path, tc, variant}
    for folder, tc in SECTIONS:
        path, variant = pick_voice_file(voice_root, folder)
        if path is None:
            print(f"⚠ {folder} @ {tc:.2f}s — ПРОПУСК ({variant})")
            continue
        voice_inputs.append({"section": folder, "path": path, "tc": tc, "variant": variant})
        print(f"✓ {folder:<7} @ {tc:6.2f}s ← вариант {variant}: {os.path.basename(path)}")

    if not voice_inputs:
        print("✗ ОШИБКА: не нашёл ни одной озвучки.")
        return

    os.makedirs("Ready", exist_ok=True)

    # ===== ШАГ 1: РАСПОЗНАВАНИЕ РЕЧИ (по каждому клипу) =====
    print("\n" + "=" * 60)
    print("  ШАГ 1: РАСПОЗНАВАНИЕ РЕЧИ")
    print("=" * 60)

    try:
        print("Загружаем Whisper...")
        model = WhisperModel("base", device="cpu", compute_type="int8")
        print("✓ Модель загружена")
    except Exception as e:
        print(f"✗ ОШИБКА Whisper (загрузка): {e}")
        return

    all_dialogue = []
    for vi in voice_inputs:
        try:
            print(f"Распознаём [{vi['section']}]: {os.path.basename(vi['path'])} ...")
            segments, _ = model.transcribe(vi["path"], language="en", word_timestamps=True)
            words = []
            for seg in segments:
                for word in (seg.words or []):
                    cleaned = clean_word(word.word)
                    if cleaned:
                        words.append({
                            'text':  cleaned,
                            'start': word.start + vi["tc"],
                            'end':   word.end   + vi["tc"],
                        })
            words_to_dialogue(words, all_dialogue)
            print(f"  ✓ слов: {len(words)}")
        except Exception as e:
            print(f"  ⚠ ОШИБКА распознавания [{vi['section']}]: {e} (продолжаю без сабов этой секции)")

    if not all_dialogue:
        print("✗ Не получилось собрать ни одной строки субтитров!")
        return

    # ===== ASS =====
    ass_header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, Strikeout, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,90,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,5,0,2,40,40,250,1
"""

    with open(subs_file, "w", encoding="utf-8") as f:
        f.write(ass_header)
        f.write("\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
        f.writelines(all_dialogue)

    print(f"\n✓ ASS файл: {subs_file} ({len(all_dialogue)} строк)")
    print("--- Превью ---")
    for line in all_dialogue[:4]:
        print(line.strip()[:120])
    print("--- /Превью ---")

    # ===== ШАГ 2: ЕДИНЫЙ ПРОХОД — VFR→CFR + scale + сабы + аудиомикс =====
    #
    # Архитектура одного прохода:
    #   • -fflags +genpts — чиним кривые таймстампы VFR-исходника (MediaRecorder)
    #   • Видеоцепочка:
    #       setpts=PTS-STARTPTS  — сдвигаем видео-таймлайн в ноль
    #       scale=1080:1920      — приводим к портретному 9:16
    #       fps=<N>,             — CFR-приведение (без отдельного промежуточного файла)
    #       ass=<файл>           — прожигаем субтитры
    #   • Аудиоцепочка:
    #       aresample=async=1:first_pts=0 — синхронизируем аудио с видео-таймлайном
    #       adelay на озвучки — ставим каждый клип на нужный таймкод
    #       amix — микшируем всё вместе
    #   • Одно кодирование libx264 с CRF 18 + slow preset — максимальное качество
    #     без лишнего generation loss.
    #
    print("\n" + "=" * 60)
    print("  ШАГ 2: ЕДИНЫЙ ПРОХОД — СБОРКА")
    print("=" * 60)

    # входы: 0 = игровое видео, далее озвучки
    inputs = ["-fflags", "+genpts", "-i", video_name]
    for vi in voice_inputs:
        inputs += ["-i", vi["path"]]

    fmt = "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"

    # ВИДЕО: VFR→CFR + масштаб + субтитры — всё в одном filter
    video_chain = (
        f"[0:v]"
        f"setpts=PTS-STARTPTS,"
        f"scale=1080:1920:flags=lanczos,"
        f"setsar=1,"
        f"fps={fps},"
        f"ass={subs_file}"
        f"[v]"
    )

    # АУДИО: игра + озвучки с задержками
    audio_parts = [f"[0:a]aresample=async=1:first_pts=0,{fmt},volume={GAME_VOLUME}[game]"]
    mix_labels  = ["[game]"]
    for idx, vi in enumerate(voice_inputs, start=1):
        ms  = int(round(vi["tc"] * 1000))
        lbl = f"[a{idx}]"
        audio_parts.append(f"[{idx}:a]adelay={ms}:all=1,{fmt},volume={VOICE_VOLUME}{lbl}")
        mix_labels.append(lbl)

    n_inputs    = len(voice_inputs) + 1
    audio_chain = (
        ";".join(audio_parts) + ";" +
        "".join(mix_labels) +
        f"amix=inputs={n_inputs}:duration=first:dropout_transition=0:normalize=0[a]"
    )

    filter_complex = video_chain + ";" + audio_chain

    ffmpeg_cmd = (
        [ffmpeg_bin, "-y"]
        + inputs
        + [
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-map", "[a]",
            # Без лишнего -r здесь: fps= фильтр уже задал ритм
            "-c:v", "libx264", "-crf", str(OUTPUT_CRF), "-preset", OUTPUT_PRESET,
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            output_name,
        ]
    )

    try:
        print(f"⏳ Кодируем... (CRF {OUTPUT_CRF}, {OUTPUT_PRESET}) — это займёт чуть дольше, зато один раз")
        result = subprocess.run(
            ffmpeg_cmd, check=False,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )

        if result.returncode == 0:
            file_size = os.path.getsize(output_name) / (1024 * 1024)
            print("\n" + "=" * 60)
            print("✓✓✓ УСПЕХ! ✓✓✓")
            print(f"Видео: {output_name}")
            print(f"Размер: {file_size:.1f} МБ (1080x1920, {fps} fps)")
            print("=" * 60)
        else:
            print(f"\n✗ ОШИБКА FFmpeg (код {result.returncode})")
            if result.stderr:
                print("\n--- FFmpeg STDERR (последние 2000 символов) ---")
                print(result.stderr[-2000:])
                print("--- END ---")

            debug_subs = f"debug_subs_{padded}.ass"
            try:
                import shutil
                shutil.copy(subs_file, debug_subs)
                print(f"\n[DEBUG] ASS файл сохранён: {debug_subs}")
            except Exception:
                pass

    except Exception as e:
        print(f"✗ ОШИБКА: {e}")
    finally:
        if os.path.exists(subs_file):
            try:
                os.remove(subs_file)
            except Exception:
                pass
        print("✓ Временные файлы очищены")


if __name__ == "__main__":
    main()