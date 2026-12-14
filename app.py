
import asyncio
import math
import re
import subprocess
import tempfile
import wave
from pathlib import Path

import edge_tts
import imageio_ffmpeg
import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps

APP_TITLE = "AI CREATOR STUDIO"
FPS = 24
MAX_PHOTOS = 12
MAX_IMAGE_MB = 10
INTRO_SECONDS = 2.8
OUTRO_SECONDS = 3.0

st.set_page_config(
    page_title=APP_TITLE,
    page_icon="🎬",
    layout="centered"
)


# =========================================================
# FONTS
# =========================================================

def load_font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"
    ]

    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass

    return ImageFont.load_default()


# =========================================================
# FFMPEG ENGINE
# =========================================================

def ffmpeg_path():
    return imageio_ffmpeg.get_ffmpeg_exe()


def run_ffmpeg(args, timeout=900):
    result = subprocess.run(
        [ffmpeg_path(), "-y"] + args,
        capture_output=True,
        text=True,
        timeout=timeout
    )

    if result.returncode != 0:
        details = (
            result.stderr or result.stdout or "Unknown FFmpeg error"
        )[-4500:]

        raise RuntimeError(details)


def wav_duration(path):
    with wave.open(str(path), "rb") as audio:
        return audio.getnframes() / audio.getframerate()


# =========================================================
# NARRATION
# =========================================================

async def create_voice(text, output_path, voice, speed):
    communicator = edge_tts.Communicate(
        text,
        voice=voice,
        rate=f"{speed:+d}%"
    )

    await communicator.save(str(output_path))


def split_script(script, count):
    """
    Divide the narration into consecutive, approximately
    equal word-count sections.
    """

    words = script.split()

    if not words:
        return [""] * count

    chunks = []

    for i in range(count):
        start = round(i * len(words) / count)
        end = round((i + 1) * len(words) / count)

        chunks.append(" ".join(words[start:end]))

    return chunks


def create_narration_chunks(chunks, voice, speed, folder):
    audio_files = []
    durations = []

    for i, chunk in enumerate(chunks):
        if not chunk.strip():
            raise ValueError(
                "There are not enough narration words for all photos. "
                "Use fewer photos or a longer script."
            )

        mp3_path = folder / f"voice_{i:02d}.mp3"
        wav_path = folder / f"voice_{i:02d}.wav"

        asyncio.run(
            create_voice(
                chunk,
                mp3_path,
                voice,
                speed
            )
        )

        run_ffmpeg([
            "-i", str(mp3_path),
            "-ar", "44100",
            "-ac", "2",
            "-c:a", "pcm_s16le",
            str(wav_path)
        ])

        audio_files.append(wav_path)
        durations.append(wav_duration(wav_path))

    return audio_files, durations


def join_audio(audio_files, output_path, folder):
    list_path = folder / "audio_list.txt"

    with open(list_path, "w", encoding="utf-8") as f:
        for path in audio_files:
            safe_path = str(path).replace("'", "'\\''")
            f.write(f"file '{safe_path}'\n")

    run_ffmpeg([
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_path),
        "-c:a", "pcm_s16le",
        str(output_path)
    ])


# =========================================================
# TEXT LAYOUT
# =========================================================

def wrap_text(draw, text, font, max_width):
    words = text.split()
    lines = []
    current = ""

    for word in words:
        candidate = word if not current else current + " " + word

        box = draw.textbbox((0, 0), candidate, font=font)

        if box[2] - box[0] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines


# =========================================================
# BRANDING SCREENS
# =========================================================

def make_brand_card(title, creator, path, width, height, ending=False):
    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)

    for y in range(height):
        ratio = y / max(1, height - 1)

        color = (
            int(7 + 10 * ratio),
            int(13 + 13 * ratio),
            int(32 + 28 * ratio)
        )

        draw.line((0, y, width, y), fill=color)

    draw.ellipse(
        (
            width * 0.55,
            height * 0.05,
            width * 1.25,
            height * 0.60
        ),
        outline=(55, 100, 190),
        width=max(2, width // 250)
    )

    draw.ellipse(
        (
            -width * 0.40,
            height * 0.55,
            width * 0.45,
            height * 1.20
        ),
        outline=(35, 75, 145),
        width=max(2, width // 250)
    )

    center = width // 2

    small = load_font(max(18, width // 30), True)
    large = load_font(max(32, width // 14), True)
    body = load_font(max(21, width // 24), False)

    def centered(text, y, font, color):
        lines = wrap_text(
            draw, text, font, int(width * 0.84)
        )[:3]

        line_height = int(font.size * 1.3)

        for line in lines:
            box = draw.textbbox((0, 0), line, font=font)
            text_width = box[2] - box[0]

            draw.text(
                (center - text_width // 2, y),
                line,
                font=font,
                fill=color
            )

            y += line_height

    if ending:
        centered(
            "THANK YOU FOR WATCHING",
            int(height * 0.30),
            small,
            (185, 205, 235)
        )

        centered(
            "FOLLOW FOR MORE",
            int(height * 0.43),
            large,
            (255, 215, 85)
        )

        centered(
            creator.strip() or "MY CHANNEL",
            int(height * 0.59),
            body,
            (255, 255, 255)
        )

    else:
        centered(
            "PRESENTED BY",
            int(height * 0.27),
            small,
            (185, 205, 235)
        )

        centered(
            creator.strip() or "MY CHANNEL",
            int(height * 0.38),
            large,
            (255, 215, 85)
        )

        centered(
            title.strip().upper(),
            int(height * 0.55),
            body,
            (255, 255, 255)
        )

        centered(
            "LET'S BEGIN",
            int(height * 0.73),
            small,
            (185, 205, 235)
        )

    image.save(path, quality=95)


# =========================================================
# MODERN SHORTS PHOTO DESIGN
# =========================================================

def make_modern_photo(
    photo_path,
    caption,
    output_path,
    width,
    height,
    index,
    total
):
    image = Image.open(photo_path)
    image = ImageOps.exif_transpose(image).convert("RGB")

    image = ImageOps.fit(
        image,
        (width, height),
        method=Image.Resampling.LANCZOS
    )

    canvas = image.convert("RGBA")
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Top label.
    label_font = load_font(max(18, width // 32), True)

    label = f"FACT  {index + 1:02d} / {total:02d}"

    label_box = draw.textbbox(
        (0, 0), label, font=label_font
    )

    label_width = label_box[2] - label_box[0] + 40
    label_height = label_box[3] - label_box[1] + 26

    draw.rounded_rectangle(
        (
            int(width * 0.07),
            int(height * 0.07),
            int(width * 0.07) + label_width,
            int(height * 0.07) + label_height
        ),
        radius=label_height // 2,
        fill=(8, 15, 32, 205),
        outline=(255, 205, 75, 230),
        width=2
    )

    draw.text(
        (
            int(width * 0.07) + 20,
            int(height * 0.07) + 10
        ),
        label,
        font=label_font,
        fill=(255, 220, 105, 255)
    )

    # Bottom gradient behind the caption.
    gradient = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gradient)

    start_y = int(height * 0.62)

    for y in range(start_y, height):
        strength = int(
            185 * (y - start_y) / max(1, height - start_y)
        )

        gd.line(
            (0, y, width, y),
            fill=(0, 0, 0, strength)
        )

    overlay = Image.alpha_composite(overlay, gradient)
    draw = ImageDraw.Draw(overlay)

    # Caption card.
    font = load_font(max(25, width // 23), True)
    max_width = int(width * 0.84)

    lines = wrap_text(
        draw,
        caption,
        font,
        max_width
    )[:4]

    line_height = max(38, int(height * 0.052))
    card_height = len(lines) * line_height + 48

    card_x = int(width * 0.055)
    card_y = height - card_height - int(height * 0.075)

    draw.rounded_rectangle(
        (
            card_x,
            card_y,
            width - card_x,
            card_y + card_height
        ),
        radius=max(16, width // 35),
        fill=(7, 12, 25, 175),
        outline=(255, 255, 255, 65),
        width=2
    )

    text_y = card_y + 23

    for line in lines:
        box = draw.textbbox(
            (0, 0), line, font=font, stroke_width=1
        )

        text_width = box[2] - box[0]
        x = (width - text_width) // 2

        draw.text(
            (x, text_y),
            line,
            font=font,
            fill=(255, 255, 255, 255),
            stroke_width=1,
            stroke_fill=(0, 0, 0, 180)
        )

        text_y += line_height

    # Progress indicator.
    bar_x = int(width * 0.07)
    bar_y = int(height * 0.94)
    bar_width = int(width * 0.86)
    bar_height = max(5, width // 160)

    draw.rounded_rectangle(
        (
            bar_x,
            bar_y,
            bar_x + bar_width,
            bar_y + bar_height
        ),
        radius=bar_height,
        fill=(255, 255, 255, 90)
    )

    draw.rounded_rectangle(
        (
            bar_x,
            bar_y,
            bar_x + int(bar_width * (index + 1) / total),
            bar_y + bar_height
        ),
        radius=bar_height,
        fill=(255, 210, 75, 255)
    )

    final_image = Image.alpha_composite(canvas, overlay)
    final_image.convert("RGB").save(output_path, quality=95)


# =========================================================
# DYNAMIC PHOTO MOVEMENT
# =========================================================

def render_scene(
    image_path,
    output_path,
    duration,
    width,
    height,
    direction=0
):
    frames = max(1, math.ceil(duration * FPS))

    # Alternate horizontal and vertical camera movement.
    if direction % 4 == 0:
        x_expr = f"(iw-iw/zoom)*on/{frames}"
        y_expr = "(ih-ih/zoom)*0.5"

    elif direction % 4 == 1:
        x_expr = f"(iw-iw/zoom)*(1-on/{frames})"
        y_expr = "(ih-ih/zoom)*0.5"

    elif direction % 4 == 2:
        x_expr = "(iw-iw/zoom)*0.5"
        y_expr = f"(ih-ih/zoom)*on/{frames}"

    else:
        x_expr = "(iw-iw/zoom)*0.5"
        y_expr = f"(ih-ih/zoom)*(1-on/{frames})"

    video_filter = (
        f"scale={width}:{height}:"
        "force_original_aspect_ratio=increase,"
        f"crop={width}:{height},"
        "zoompan="
        "z='min(zoom+0.0011,1.13)':"
        f"x='{x_expr}':"
        f"y='{y_expr}':"
        f"d={frames}:"
        f"s={width}x{height}:"
        f"fps={FPS},"
        "setsar=1,"
        "format=yuv420p"
    )

    run_ffmpeg([
        "-loop", "1",
        "-framerate", "1",
        "-i", str(image_path),
        "-vf", video_filter,
        "-an",
        "-t", f"{duration:.3f}",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "21",
        "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        str(output_path)
    ])


# =========================================================
# VIDEO JOINING
# =========================================================

def join_scenes(scene_paths, output_path, folder):
    list_path = folder / "video_list.txt"

    with open(list_path, "w", encoding="utf-8") as f:
        for path in scene_paths:
            safe_path = str(path).replace("'", "'\\''")
            f.write(f"file '{safe_path}'\n")

    run_ffmpeg([
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_path),
        "-an",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "21",
        "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        str(output_path)
    ])


# =========================================================
# AUDIO MIXING
# =========================================================

def add_audio(
    video_path,
    narration_path,
    music_path,
    output_path,
    music_volume,
    final_duration
):
    delay = int(INTRO_SECONDS * 1000)

    if music_path is None:
        inputs = [
            "-i", str(video_path),
            "-i", str(narration_path)
        ]

        audio_filter = (
            f"[1:a]adelay={delay}|{delay},apad[a]"
        )

    else:
        inputs = [
            "-i", str(video_path),
            "-i", str(narration_path),
            "-stream_loop", "-1",
            "-i", str(music_path)
        ]

        audio_filter = (
            f"[1:a]adelay={delay}|{delay}[voice];"
            f"[2:a]volume={music_volume / 100:.2f}[music];"
            "[voice][music]amix=inputs=2:"
            "duration=longest:dropout_transition=2,"
            "apad[a]"
        )

    run_ffmpeg(
        inputs + [
            "-filter_complex", audio_filter,
            "-map", "0:v:0",
            "-map", "[a]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-t", f"{final_duration:.3f}",
            "-movflags", "+faststart",
            str(output_path)
        ]
    )


# =========================================================
# STREAMLIT INTERFACE
# =========================================================

st.title("🎬 AI CREATOR STUDIO")

st.caption(
    "Modern Shorts • Dynamic visuals • Timed narration"
)

st.markdown(
    "Create modern photo-based videos with animated visuals, "
    "narration, clean captions and creator branding."
)

VOICE_OPTIONS = {
    "English — US female": "en-US-AriaNeural",
    "English — US male": "en-US-GuyNeural",
    "English — UK female": "en-GB-SoniaNeural",
    "Hindi — female": "hi-IN-SwaraNeural",
    "Hindi — male": "hi-IN-MadhurNeural"
}

QUALITY_OPTIONS = {
    "720p — Recommended": (720, 1280),
    "1080p — Higher quality": (1080, 1920)
}

FORMAT_OPTIONS = {
    "Vertical — 9:16": "vertical",
    "Landscape — 16:9": "landscape",
    "Square — 1:1": "square"
}

TARGET_OPTIONS = [
    "Automatic — match narration",
    "Approximately 30 seconds",
    "Approximately 45 seconds",
    "Approximately 60 seconds",
    "Approximately 90 seconds"
]

with st.form("creator_video_form"):

    st.subheader("🎨 Creator identity")

    creator = st.text_input(
        "Creator or channel name",
        placeholder="Your channel name"
    )

    title = st.text_input(
        "Video title",
        placeholder="5 Amazing Facts About Nepal"
    )

    st.divider()

    st.subheader("🖼️ Visuals")

    photos = st.file_uploader(
        "Upload photos in the order you want them shown",
        type=["jpg", "jpeg", "png", "webp"],
        accept_multiple_files=True
    )

    st.divider()

    st.subheader("🎙️ Narration")

    narration = st.text_area(
        "Complete narration script",
        height=230,
        placeholder="Write or paste your complete narration..."
    )

    voice_label = st.selectbox(
        "Narration voice",
        list(VOICE_OPTIONS.keys())
    )

    voice_speed = st.slider(
        "Voice speed",
        -20, 20, 0, 5
    )

    st.divider()

    st.subheader("🎞️ Video settings")

    target_choice = st.selectbox(
        "Target duration (approximate)",
        TARGET_OPTIONS
    )

    format_choice = st.selectbox(
        "Video format",
        list(FORMAT_OPTIONS.keys())
    )

    quality_choice = st.selectbox(
        "Video quality",
        list(QUALITY_OPTIONS.keys())
    )

    st.divider()

    st.subheader("🎵 Background music")

    music = st.file_uploader(
        "Optional background music",
        type=["mp3", "wav", "m4a", "aac", "ogg"]
    )

    music_volume = st.slider(
        "Music volume",
        0, 30, 10
    )

    submitted = st.form_submit_button(
        "🎬 CREATE MY SHORTS VIDEO",
        type="primary"
    )


# =========================================================
# VIDEO GENERATION
# =========================================================

if submitted:

    if not creator.strip():
        st.error("Enter your creator or channel name.")

    elif not title.strip():
        st.error("Enter your video title.")

    elif not photos:
        st.error("Upload at least one photograph.")

    elif len(photos) > MAX_PHOTOS:
        st.error(f"You can upload a maximum of {MAX_PHOTOS} photos.")

    elif not narration.strip():
        st.error("Enter your narration script.")

    elif any(
        len(p.getvalue()) > MAX_IMAGE_MB * 1024 * 1024
        for p in photos
    ):
        st.error(
            f"Each photograph must be {MAX_IMAGE_MB} MB or smaller."
        )

    elif len(narration.split()) < len(photos):
        st.error(
            "There are too few words for the number of photos. "
            "Add more narration or upload fewer photos."
        )

    else:

        progress = st.progress(0)
        status = st.empty()

        try:

            with tempfile.TemporaryDirectory() as temp:
                folder = Path(temp)

                # Video dimensions.
                width, height = QUALITY_OPTIONS[quality_choice]

                selected_format = FORMAT_OPTIONS[format_choice]

                if selected_format == "landscape":
                    width, height = height, width

                elif selected_format == "square":
                    width = height = min(width, height)

                # Prepare photos.
                status.info("Preparing your photographs...")

                photo_paths = []

                for i, uploaded in enumerate(photos):
                    path = folder / f"photo_{i:02d}.jpg"

                    image = Image.open(uploaded)
                    image = ImageOps.exif_transpose(image).convert("RGB")
                    image.save(path, "JPEG", quality=94)

                    photo_paths.append(path)

                progress.progress(8)

                # Split narration into sections.
                chunks = split_script(
                    narration.strip(),
                    len(photo_paths)
                )

                # Generate each section separately.
                status.info(
                    "Generating narration and measuring each section..."
                )

                voice = VOICE_OPTIONS[voice_label]

                audio_files, scene_durations = create_narration_chunks(
                    chunks,
                    voice,
                    voice_speed,
                    folder
                )

                progress.progress(32)

                # Join narration sections.
                status.info("Joining narration sections...")

                narration_path = folder / "complete_narration.wav"

                join_audio(
                    audio_files,
                    narration_path,
                    folder
                )

                progress.progress(40)

                # Create intro and outro branding images.
                status.info("Creating professional intro and outro...")

                intro_image = folder / "intro.jpg"
                outro_image = folder / "outro.jpg"

                make_brand_card(
                    title,
                    creator,
                    intro_image,
                    width,
                    height,
                    ending=False
                )

                make_brand_card(
                    title,
                    creator,
                    outro_image,
                    width,
                    height,
                    ending=True
                )

                # Render intro and outro as video clips.
                def render_brand_clip(image_path, output_path, duration):
                    run_ffmpeg([
                        "-loop", "1",
                        "-framerate", str(FPS),
                        "-i", str(image_path),
                        "-vf",
                        f"scale={width}:{height},"
                        f"fps={FPS},"
                        "format=yuv420p",
                        "-an",
                        "-t", f"{duration:.3f}",
                        "-c:v", "libx264",
                        "-preset", "ultrafast",
                        "-crf", "21",
                        "-pix_fmt", "yuv420p",
                        "-r", str(FPS),
                        str(output_path)
                    ])

                intro_video = folder / "intro.mp4"
                outro_video = folder / "outro.mp4"

                render_brand_clip(
                    intro_image,
                    intro_video,
                    INTRO_SECONDS
                )

                progress.progress(45)

                # Prepare and render each photo scene.
                status.info(
                    "Designing modern captions and dynamic photo movement..."
                )

                scene_paths = []

                total_scenes = len(photo_paths)

                for i, photo_path in enumerate(photo_paths):

                    designed_image = folder / f"designed_{i:02d}.jpg"
                    scene_video = folder / f"scene_{i:02d}.mp4"

                    # Create modern photo design.
                    make_modern_photo(
                        photo_path,
                        chunks[i],
                        designed_image,
                        width,
                        height,
                        i,
                        total_scenes
                    )

                    # Render dynamic zoom and pan.
                    render_scene(
                        designed_image,
                        scene_video,
                        scene_durations[i],
                        width,
                        height,
                        direction=i
                    )

                    scene_paths.append(scene_video)

                    progress_value = 45 + int(
                        35 * (i + 1) / total_scenes
                    )

                    progress.progress(progress_value)

                    status.info(
                        f"Creating photo scene {i + 1} of {total_scenes}..."
                    )

                # Render outro.
                status.info("Rendering the ending screen...")

                render_brand_clip(
                    outro_image,
                    outro_video,
                    OUTRO_SECONDS
                )

                progress.progress(83)

                # Join intro, photo scenes and outro.
                status.info("Combining all video scenes...")

                all_video_scenes = [
                    intro_video,
                    *scene_paths,
                    outro_video
                ]

                silent_video = folder / "silent_video.mp4"

                join_scenes(
                    all_video_scenes,
                    silent_video,
                    folder
                )

                progress.progress(90)

                # Prepare optional music.
                music_path = None

                if music is not None:
                    status.info("Preparing background music...")

                    music_path = folder / "background_music"

                    music_extension = Path(music.name).suffix.lower()

                    if music_extension not in [
                        ".mp3", ".wav", ".m4a", ".aac", ".ogg"
                    ]:
                        music_extension = ".mp3"

                    music_path = folder / f"background_music{music_extension}"

                    music_path.write_bytes(music.getvalue())

                # Calculate approximate final duration.
                final_duration = (
                    INTRO_SECONDS
                    + sum(scene_durations)
                    + OUTRO_SECONDS
                )

                # Add narration and optional background music.
                status.info("Mixing narration and background music...")

                final_video = folder / "AI_CREATOR_STUDIO.mp4"

                add_audio(
                    silent_video,
                    narration_path,
                    music_path,
                    final_video,
                    music_volume,
                    final_duration
                )

                progress.progress(100)

                # Show and provide the completed video.
                video_bytes = final_video.read_bytes()

                st.success("Your video has been created successfully!")

                st.subheader("🎬 Your finished video")

                st.video(video_bytes)

                st.download_button(
                    label="⬇️ DOWNLOAD MY VIDEO",
                    data=video_bytes,
                    file_name="AI_CREATOR_STUDIO.mp4",
                    mime="video/mp4",
                    type="primary"
                )

                st.info(
                    f"Approximate video duration: "
                    f"{final_duration:.1f} seconds"
                )

                status.success("Video creation completed!")

        except Exception as error:

            progress.empty()

            st.error("Video creation failed.")

            st.code(str(error))

            st.warning(
                "Check your internet connection and try again. "
                "If the problem continues, send me the complete error message."
            )
 
