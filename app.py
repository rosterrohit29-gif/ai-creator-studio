
import asyncio
import math
import re
import subprocess
import tempfile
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
OUTRO_SECONDS = 3.2

st.set_page_config(
    page_title=APP_TITLE,
    page_icon="🎬",
    layout="centered"
)


# -------------------- FONTS --------------------

def load_font(size, bold=False):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"
    ]

    for path in paths:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass

    return ImageFont.load_default()


# -------------------- FFMPEG --------------------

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
        raise RuntimeError(
            (result.stderr or result.stdout or "FFmpeg error")[-4000:]
        )


def get_audio_duration(path, fallback):
    result = subprocess.run(
        [ffmpeg_path(), "-i", str(path), "-f", "null", "-"],
        capture_output=True,
        text=True,
        timeout=60
    )

    match = re.search(
        r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)",
        result.stderr or ""
    )

    if not match:
        return fallback

    h, m, s = match.groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


# -------------------- VOICE --------------------

async def create_voice(script, path, voice, speed):
    rate = f"{speed:+d}%"

    communicator = edge_tts.Communicate(
        script,
        voice=voice,
        rate=rate
    )

    await communicator.save(str(path))


# -------------------- TEXT --------------------

def split_script(script, count):
    sentences = [
        x.strip()
        for x in re.split(r"(?<=[.!?।])\s+", script.strip())
        if x.strip()
    ]

    if not sentences:
        return [""] * count

    chunks = [[] for _ in range(count)]
    total = sum(len(s.split()) for s in sentences)
    cumulative = 0

    for sentence in sentences:
        index = min(
            int(cumulative * count / max(1, total)),
            count - 1
        )
        chunks[index].append(sentence)
        cumulative += len(sentence.split())

    result = [" ".join(x) for x in chunks]

    # Distribute any empty chunks from the available sentences.
    for i in range(count):
        if not result[i] and sentences:
            result[i] = sentences[min(i, len(sentences) - 1)]

    return result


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


# -------------------- BRAND SCREENS --------------------

def make_brand_card(title, creator, path, width, height, ending=False):
    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)

    for y in range(height):
        r = y / max(1, height - 1)
        color = (
            int(10 + 12 * r),
            int(17 + 12 * r),
            int(38 + 28 * r)
        )
        draw.line((0, y, width, y), fill=color)

    draw.ellipse(
        (width * 0.58, height * 0.10,
         width * 1.25, height * 0.60),
        outline=(65, 100, 160),
        width=max(2, width // 250)
    )

    center = width // 2
    small = load_font(max(18, width // 28), True)
    large = load_font(max(30, width // 15), True)
    body = load_font(max(20, width // 24), False)

    def centered(text, y, font, color):
        lines = wrap_text(draw, text, font, int(width * 0.86))
        line_height = int(font.size * 1.3)

        for line in lines[:3]:
            box = draw.textbbox((0, 0), line, font=font)
            x = center - (box[2] - box[0]) // 2
            draw.text((x, y), line, font=font, fill=color)
            y += line_height

    if ending:
        centered(
            "THANK YOU FOR WATCHING",
            int(height * 0.30), small, (180, 200, 235)
        )
        centered(
            "FOLLOW FOR MORE",
            int(height * 0.43), large, (255, 220, 95)
        )
        centered(
            creator.strip() or "MY CHANNEL",
            int(height * 0.57), body, (255, 255, 255)
        )
    else:
        centered(
            "PRESENTED BY",
            int(height * 0.28), small, (180, 200, 235)
        )
        centered(
            creator.strip() or "MY CHANNEL",
            int(height * 0.38), large, (255, 220, 95)
        )
        centered(
            title.strip().upper(),
            int(height * 0.55), body, (255, 255, 255)
        )
        centered(
            "LET'S BEGIN",
            int(height * 0.72), small, (180, 200, 235)
        )

    image.save(path, quality=95)


# -------------------- PHOTO AND CAPTIONS --------------------

def prepare_photo(uploaded, destination):
    image = Image.open(uploaded)
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.save(destination, "JPEG", quality=94)


def make_captioned_photo(photo_path, caption, output_path, width, height):
    image = Image.open(photo_path).convert("RGB")

    image = ImageOps.fit(
        image,
        (width, height),
        method=Image.Resampling.LANCZOS
    )

    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    if caption.strip():
        font = load_font(max(22, width // 27), True)
        lines = wrap_text(draw, caption, font, int(width * 0.86))[:4]

        line_height = max(34, int(height * 0.05))
        total_height = len(lines) * line_height
        y = height - int(height * 0.15) - total_height

        for line in lines:
            box = draw.textbbox(
                (0, 0), line, font=font, stroke_width=2
            )
            text_width = box[2] - box[0]
            x = (width - text_width) // 2

            draw.text(
                (x, y),
                line,
                font=font,
                fill=(255, 255, 255, 255),
                stroke_width=3,
                stroke_fill=(0, 0, 0, 240)
            )
            y += line_height

    image = Image.alpha_composite(
        image.convert("RGBA"), overlay
    ).convert("RGB")

    image.save(output_path, quality=94)


# -------------------- SCENE RENDERING --------------------

def render_scene(image_path, output_path, duration, width, height):
    frames = max(1, math.ceil(duration * FPS))

    video_filter = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},"
        "zoompan="
        f"z='min(zoom+0.0008,1.08)':"
        "x='iw/2-(iw/zoom/2)':"
        "y='ih/2-(ih/zoom/2)':"
        f"d={frames}:s={width}x{height}:fps={FPS},"
        "setsar=1,format=yuv420p"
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


# -------------------- JOIN SCENES --------------------

def join_scenes(scene_paths, output_path, folder):
    list_path = folder / "scenes.txt"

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


# -------------------- AUDIO --------------------

def add_audio(
    video_path,
    narration_path,
    music_path,
    output_path,
    music_volume,
    final_duration
):
    delay_ms = int(INTRO_SECONDS * 1000)

    if music_path is None:
        audio_filter = (
            f"[1:a]adelay={delay_ms}:all=1,apad[a]"
        )
        inputs = ["-i", str(video_path), "-i", str(narration_path)]
    else:
        audio_filter = (
            f"[1:a]adelay={delay_ms}:all=1[narr];"
            f"[2:a]volume={music_volume / 100:.2f}[music];"
            "[narr][music]amix=inputs=2:"
            "duration=longest:dropout_transition=2,"
            "apad[a]"
        )
        inputs = [
            "-i", str(video_path),
            "-i", str(narration_path),
            "-stream_loop", "-1",
            "-i", str(music_path)
        ]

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


# -------------------- INTERFACE --------------------

st.title("🎬 AI CREATOR STUDIO")
st.caption("Your personal video production studio.")

st.write(
    "Create branded photo videos with narration, captions, "
    "background music and an opening and ending screen."
)

VOICE_LABELS = {
    "en-US-AriaNeural": "English — US female",
    "en-US-GuyNeural": "English — US male",
    "en-GB-SoniaNeural": "English — UK female",
    "hi-IN-SwaraNeural": "Hindi — female",
    "hi-IN-MadhurNeural": "Hindi — male"
}

QUALITY_OPTIONS = {
    "720p — Recommended": (720, 1280),
    "1080p — Higher quality": (1080, 1920)
}

RATIO_OPTIONS = {
    "Vertical — 9:16": "vertical",
    "Landscape — 16:9": "landscape",
    "Square — 1:1": "square"
}

DURATION_OPTIONS = {
    "Automatic — match narration": 0,
    "Approximately 30 seconds": 30,
    "Approximately 45 seconds": 45,
    "Approximately 60 seconds": 60,
    "Approximately 90 seconds": 90
}

with st.form("video_form"):
    st.subheader("🎨 Creator identity")

    creator = st.text_input(
        "Creator or channel name",
        placeholder="Your channel name"
    )

    title = st.text_input(
        "Video title",
        placeholder="Amazing Facts About Nepal"
    )

    st.divider()
    st.subheader("🖼️ Photos")

    photos = st.file_uploader(
        "Upload photos in the order you want them shown",
        type=["jpg", "jpeg", "png", "webp"],
        accept_multiple_files=True
    )

    st.divider()
    st.subheader("🎙️ Narration")

    narration = st.text_area(
        "Complete narration script",
        height=220,
        placeholder="Paste your complete narration here..."
    )

    voice = st.selectbox(
        "Voice",
        list(VOICE_LABELS.keys()),
        format_func=lambda x: VOICE_LABELS[x]
    )

    voice_speed = st.slider(
        "Voice speed",
        -20, 20, 0, 5
    )

    st.divider()
    st.subheader("🎞️ Video settings")

    duration_choice = st.selectbox(
        "Target duration",
        list(DURATION_OPTIONS.keys())
    )

    ratio_choice = st.selectbox(
        "Video format",
        list(RATIO_OPTIONS.keys())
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
        0, 30, 12
    )

    submitted = st.form_submit_button(
        "🎬 CREATE MY VIDEO",
        type="primary"
    )


# -------------------- VIDEO CREATION --------------------

if submitted:
    if not creator.strip():
        st.error("Enter your creator or channel name.")
    elif not title.strip():
        st.error("Enter your video title.")
    elif not photos:
        st.error("Upload at least one photo.")
    elif len(photos) > MAX_PHOTOS:
        st.error(f"Maximum {MAX_PHOTOS} photos allowed.")
    elif not narration.strip():
        st.error("Enter your narration script.")
    elif any(
        len(p.getvalue()) > MAX_IMAGE_MB * 1024 * 1024
        for p in photos
    ):
        st.error(f"Each photo must be {MAX_IMAGE_MB} MB or smaller.")
    else:
        progress = st.progress(0)
        status = st.empty()

        try:
            with tempfile.TemporaryDirectory() as temp:
                folder = Path(temp)

                width, height = QUALITY_OPTIONS[quality_choice]
                ratio = RATIO_OPTIONS[ratio_choice]

                if ratio == "landscape":
                    width, height = height, width
                elif ratio == "square":
                    width = height = min(width, height)

                # Prepare photographs.
                status.info("Preparing photographs...")
                photo_paths = []

                for i, uploaded in enumerate(photos):
                    path = folder / f"photo_{i}.jpg"
                    prepare_photo(uploaded, path)
                    photo_paths.append(path)

                progress.progress(10)

                # Create narration.
                status.info("Generating narration...")
                narration_path = folder / "narration.mp3"

                asyncio.run(
                    create_voice(
                        narration.strip(),
                        narration_path,
                        voice,
                        voice_speed
                    )
                )

                audio_duration = get_audio_duration(
                    narration_path,
                    max(5.0, len(narration.split()) / 2.4)
                )

                progress.progress(25)

                # Calculate video duration.
                target = DURATION_OPTIONS[duration_choice]
                minimum_content = (
                    max(0, target - INTRO_SECONDS - OUTRO_SECONDS)
                    if target else 0
                )

                content_duration = max(
                    audio_duration,
                    minimum_content,
                    len(photo_paths) * 2.5
                )

                if target and audio_duration > minimum_content:
                    st.warning(
                        "Your narration is longer than the selected "
                        "target. The video will extend to keep all "
                        "your narration."
                    )

                final_duration = (
                    INTRO_SECONDS + content_duration + OUTRO_SECONDS
                )

                # Create opening and ending.
                status.info("Creating branded screens...")

                intro_image = folder / "intro.jpg"
                outro_image = folder / "outro.jpg"

                make_brand_card(
                    title, creator, intro_image,
                    width, height, False
                )

                make_brand_card(
                    title, creator, outro_image,
                    width, height, True
                )

                # Divide script for captions.
                chunks = split_script(
                    narration.strip(),
                    len(photo_paths)
                )

                weights = [
                    max(1, len(x.split()))
                    for x in chunks
                ]
                total_weight = sum(weights)

                scene_durations = [
                    content_duration * w / total_weight
                    for w in weights
                ]

                # Render intro.
                status.info("Rendering introduction...")
                intro_video = folder / "intro.mp4"

                render_scene(
                    intro_image, intro_video,
                    INTRO_SECONDS, width, height
                )

                scenes = [intro_video]

                # Render photo scenes.
                for i, photo_path in enumerate(photo_paths):
                    status.info(
                        f"Rendering photograph {i + 1} of {len(photo_paths)}..."
                    )

                    caption_image = folder / f"caption_{i}.jpg"
                    scene_video = folder / f"scene_{i}.mp4"

                    make_captioned_photo(
                        photo_path,
                        chunks[i],
                        caption_image,
                        width,
                        height
                    )

                    render_scene(
                        caption_image,
                        scene_video,
                        scene_durations[i],
                        width,
                        height
                    )

                    scenes.append(scene_video)

                    progress.progress(
                        35 + int(45 * (i + 1) / len(photo_paths))
                    )

                # Render ending.
                status.info("Rendering ending...")
                outro_video = folder / "outro.mp4"

                render_scene(
                    outro_image, outro_video,
                    OUTRO_SECONDS, width, height
                )

                scenes.append(outro_video)

                # Join all video scenes.
                status.info("Joining video scenes...")
                silent_video = folder / "silent_video.mp4"

                join_scenes(scenes, silent_video, folder)

                progress.progress(85)

                # Save optional music.
                music_path = None

                if music is not None:
                    music_path = folder / "music"
                    with open(music_path, "wb") as f:
                        f.write(music.getvalue())

                # Add narration and music.
                status.info("Mixing narration and music...")
                final_video = folder / "AI_Creator_Studio.mp4"

                add_audio(
                    silent_video,
                    narration_path,
                    music_path,
                    final_video,
                    music_volume,
                    final_duration
                )

                progress.progress(100)
                status.success("Your video is ready!")

                video_bytes = final_video.read_bytes()

                st.video(video_bytes)

                st.download_button(
                    "⬇️ DOWNLOAD MY VIDEO",
                    data=video_bytes,
                    file_name="AI_Creator_Studio.mp4",
                    mime="video/mp4",
                    type="primary"
                )

        except Exception as error:
            st.error("Video creation failed.")
            st.code(str(error))
            st.info(
                "If this happens, share the complete error message "
                "so the exact problem can be corrected."
            )
