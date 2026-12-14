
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
WIDTH, HEIGHT, FPS = 720, 1280, 24
MAX_PHOTOS = 12
MAX_IMAGE_MB = 10

st.set_page_config(page_title=APP_TITLE, page_icon="🎬", layout="centered")
st.title("🎬 AI CREATOR STUDIO")
st.caption("Turn your photos and narration into a vertical video.")

st.info(
    "Upload your own topic-related photos, paste your narration, and create "
    "a video with spoken voice, moving-photo effects, captions, and optional music."
)


def ffmpeg_path():
    return imageio_ffmpeg.get_ffmpeg_exe()


def run_ffmpeg(args, timeout=300):
    command = [ffmpeg_path(), "-y"] + args
    result = subprocess.run(
        command, capture_output=True, text=True, timeout=timeout
    )
    if result.returncode != 0:
        details = (
            result.stderr or result.stdout or "Unknown FFmpeg error"
        )[-2500:]
        raise RuntimeError(details)
    return result


def split_script(script, count):
    paragraphs = [
        p.strip() for p in re.split(r"\n\s*\n", script) if p.strip()
    ]

    if len(paragraphs) >= count:
        chunks = [[] for _ in range(count)]
        for i, paragraph in enumerate(paragraphs):
            chunks[min(i, count - 1)].append(paragraph)
        return [" ".join(group) for group in chunks]

    sentences = re.split(r"(?<=[.!?])\s+", script.strip())
    sentences = [s.strip() for s in sentences if s.strip()]

    if not sentences:
        sentences = [script.strip()]

    chunks = [[] for _ in range(count)]
    for i, sentence in enumerate(sentences):
        chunks[min(i * count // len(sentences), count - 1)].append(
            sentence
        )

    return [" ".join(group) if group else "" for group in chunks]


def load_font(size, bold=True):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",

        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]

    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            pass

    return ImageFont.load_default()


def wrap_to_width(draw, text, font, max_width):
    words = text.split()
    lines = []
    current = ""

    for word in words:
        candidate = word if not current else current + " " + word

        if draw.textbbox((0, 0), candidate, font=font)[2] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines


def make_caption(title, caption_text, output_path):
    canvas = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    title_font = load_font(32)
    body_font = load_font(25)

    draw.rounded_rectangle(
        (34, 850, 686, 1225),
        radius=26,
        fill=(0, 0, 0, 190),
        outline=(255, 255, 255, 75),
        width=2,
    )

    y = 880

    for line in wrap_to_width(
        draw, title.upper(), title_font, 570
    )[:2]:
        draw.text(
            (62, y), line, font=title_font,
            fill=(255, 220, 70, 255)
        )
        y += 46

    y += 12

    lines = wrap_to_width(draw, caption_text, body_font, 570)

    for line in lines[:5]:
        draw.text(
            (62, y), line, font=body_font,
            fill=(255, 255, 255, 255)
        )
        y += 42

    canvas.save(output_path)


def get_audio_duration(audio_path, fallback_seconds):
    result = subprocess.run(
        [ffmpeg_path(), "-i", str(audio_path), "-f", "null", "-"],
        capture_output=True,
        text=True,
        timeout=45
    )

    text = result.stderr or ""

    match = re.search(
        r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)",
        text
    )

    if match:
        hours, minutes, seconds = match.groups()
        duration = (
            int(hours) * 3600
            + int(minutes) * 60
            + float(seconds)
        )

        if duration > 0:
            return duration

    return max(5.0, fallback_seconds)


async def create_voice(script, output_path, voice):
    communicator = edge_tts.Communicate(
        script,
        voice=voice
    )
    await communicator.save(str(output_path))


def prepare_photo(uploaded_file, destination):
    image = Image.open(uploaded_file)
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.save(destination, format="JPEG", quality=92)


def render_photo_scene(photo_path, caption_path, duration, output_path):
    frames = max(1, math.ceil(duration * FPS))

    video_filter = (
        "[0:v]"
        "scale=900:1600:force_original_aspect_ratio=increase,"
        "crop=900:1600,"
        "zoompan=z='min(zoom+0.0012,1.12)':"
        "x='iw/2-(iw/zoom/2)':"
        "y='ih/2-(ih/zoom/2)':"
        f"d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
        "setsar=1,format=yuv420p[bg];"
        "[1:v]format=rgba[cap];"
        "[bg][cap]overlay=0:0:shortest=1,format=yuv420p[v]"
    )

    run_ffmpeg([
        "-loop", "1", "-framerate", "1", "-i", str(photo_path),
        "-loop", "1", "-framerate", str(FPS), "-i", str(caption_path),
        "-filter_complex", video_filter,
        "-map", "[v]", "-an",
        "-t", f"{duration:.3f}",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        str(output_path)
    ], timeout=180)


def join_scenes(scene_paths, durations, output_path):
    if len(scene_paths) == 1:
        run_ffmpeg([
            "-i", str(scene_paths[0]),
            "-c", "copy",
            str(output_path)
        ])
        return

    inputs = []

    for scene in scene_paths:
        inputs += ["-i", str(scene)]

    filter_parts = []

    for i in range(len(scene_paths)):
        filter_parts.append(
            f"[{i}:v]settb=AVTB,fps={FPS},"
            f"format=yuv420p[v{i}]"
        )

    current = "v0"
    elapsed = durations[0]
    fade = 0.35

    for i in range(1, len(scene_paths)):
        next_label = f"mix{i}"
        offset = max(0.0, elapsed - fade * i)

        filter_parts.append(
            f"[{current}][v{i}]"
            f"xfade=transition=fade:"
            f"duration={fade}:offset={offset:.3f}"
            f"[{next_label}]"
        )

        current = next_label
        elapsed += durations[i]

    run_ffmpeg(
        inputs + [
            "-filter_complex", ";".join(filter_parts),
            "-map", f"[{current}]",
            "-an",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-pix_fmt", "yuv420p",
            "-r", str(FPS),
            str(output_path)
        ],
        timeout=240
    )


def add_audio(video_path, narration_path, music_path, output_path):
    if music_path is None:
        run_ffmpeg([
            "-i", str(video_path),
            "-i", str(narration_path),
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            "-movflags", "+faststart",
            str(output_path)
        ], timeout=180)

    else:
        run_ffmpeg([
            "-i", str(video_path),
            "-i", str(narration_path),
            "-stream_loop", "-1",
            "-i", str(music_path),
            "-filter_complex",
            "[1:a]volume=1.0[narr];"
            "[2:a]volume=0.14[music];"
            "[narr][music]amix=inputs=2:duration=first:"
            "dropout_transition=2[a]",
            "-map", "0:v:0",
            "-map", "[a]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            "-movflags", "+faststart",
            str(output_path)
        ], timeout=180)


with st.form("video_form"):

    title = st.text_input(
        "Video title",
        placeholder="Amazing Facts About Nepal"
    )

    photos = st.file_uploader(
        "Upload your topic-related photos (up to 12)",
        type=["jpg", "jpeg", "png", "webp"],
        accept_multiple_files=True
    )

    narration = st.text_area(
        "Paste your narration",
        height=220,
        placeholder="Paste the narration script here..."
    )

    voice = st.selectbox(
        "Narration voice",
        options=[
            "en-US-AriaNeural",
            "en-US-GuyNeural",
            "en-GB-SoniaNeural",
            "hi-IN-SwaraNeural",
            "hi-IN-MadhurNeural",
        ],
        format_func=lambda v: {
            "en-US-AriaNeural": "English — US female",
            "en-US-GuyNeural": "English — US male",
            "en-GB-SoniaNeural": "English — UK female",
            "hi-IN-SwaraNeural": "Hindi — female",
            "hi-IN-MadhurNeural": "Hindi — male",
        }[v]
    )

    music = st.file_uploader(
        "Optional background music",
        type=["mp3", "wav", "m4a", "aac", "ogg"]
    )

    submitted = st.form_submit_button(
        "🎬 CREATE MY VIDEO",
        type="primary"
    )


if submitted:

    if not title.strip():
        st.error("Please enter a video title.")

    elif not photos:
        st.error("Please upload at least one photo.")

    elif not narration.strip():
        st.error("Please paste your narration.")

    elif len(photos) > MAX_PHOTOS:
        st.error(f"Please upload no more than {MAX_PHOTOS} photos.")

    elif any(
        len(photo.getvalue()) > MAX_IMAGE_MB * 1024 * 1024
        for photo in photos
    ):
        st.error(
            f"Each photo must be {MAX_IMAGE_MB} MB or smaller."
        )

    else:
        progress = st.progress(0)
        status = st.empty()

        try:
            with tempfile.TemporaryDirectory() as temp_folder:

                work = Path(temp_folder)

                status.info("1/5 — Preparing your photos...")

                photo_paths = []

                for index, uploaded in enumerate(photos):
                    path = work / f"photo_{index:02d}.jpg"
                    prepare_photo(uploaded, path)
                    photo_paths.append(path)

                progress.progress(10)

                status.info("2/5 — Generating narration voice...")

                narration_path = work / "narration.mp3"

                asyncio.run(
                    create_voice(
                        narration.strip(),
                        narration_path,
                        voice
                    )
                )

                progress.progress(30)

                words = len(narration.split())
                estimated = max(5.0, words / 2.4)

                audio_duration = get_audio_duration(
                    narration_path,
                    estimated
                )

                scene_duration = audio_duration / len(photo_paths)

                captions = split_script(
                    narration.strip(),
                    len(photo_paths)
                )

                status.info(
                    "3/5 — Animating photos and creating captions..."
                )

                scene_paths = []
                durations = []

                for index, photo_path in enumerate(photo_paths):

                    duration = scene_duration

                    caption_path = work / f"caption_{index:02d}.png"
                    scene_path = work / f"scene_{index:02d}.mp4"

                    make_caption(
                        title.strip(),
                        captions[index],
                        caption_path
                    )

                    render_photo_scene(
                        photo_path,
                        caption_path,
                        duration,
                        scene_path
                    )

                    scene_paths.append(scene_path)
                    durations.append(duration)

                    progress.progress(
                        30 + int(45 * (index + 1) / len(photo_paths))
                    )

                status.info(
                    "4/5 — Joining scenes with transitions..."
                )

                joined_path = work / "joined.mp4"

                join_scenes(
                    scene_paths,
                    durations,
                    joined_path
                )

                progress.progress(82)

                music_path = None

                if music is not None:
                    music_path = (
                        work / ("background_music" + Path(music.name).suffix)
                    )
                    music_path.write_bytes(music.getvalue())

                status.info(
                    "5/5 — Adding narration and exporting MP4..."
                )

                final_path = work / "AI_Creator_Studio_Video.mp4"

                add_audio(
                    joined_path,
                    narration_path,
                    music_path,
                    final_path
                )

                video_data = final_path.read_bytes()

                progress.progress(100)
                status.success("Your video is ready!")

                st.video(video_data)

                st.download_button(
                    "⬇️ Download your MP4",
                    data=video_data,
                    file_name="AI_Creator_Studio_Video.mp4",
                    mime="video/mp4"
                )

                st.caption(
                    "Photos are animated with a slow zoom effect. "
                    "Scene transitions, voice narration and optional music "
                    "are included."
                )

        except Exception as error:

            status.error("Video creation failed.")
            st.exception(error)

            st.info(
                "Check the error details above. Free hosting has limited "
                "memory and processing time, so large projects may fail."
            )


st.divider()

st.caption(
    "Use photos and music that you own or have permission to reuse. "
    "Voice generation requires an internet connection and may be unavailable."
)
