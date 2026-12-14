
import streamlit as st
from PIL import Image, ImageDraw, ImageFont
import subprocess
import tempfile
import os
import textwrap
from datetime import datetime

APP_NAME = "AI CREATOR STUDIO"
WIDTH = 720
HEIGHT = 1280
FPS = 24

st.set_page_config(
    page_title=APP_NAME,
    page_icon="🎬",
    layout="wide"
)

st.markdown("""
<style>
.stApp {
    background: #0b1020;
    color: white;
}
section[data-testid="stSidebar"] {
    background: #111a30;
}
.block-container {
    max-width: 1100px;
    padding-top: 2rem;
}
.hero {
    background: linear-gradient(120deg,#172c55,#45236a);
    padding: 28px;
    border-radius: 18px;
    border: 1px solid #40517b;
    margin-bottom: 24px;
}
.hero h1 {
    font-size: 34px;
}
.hero p {
    color: #dce5ff;
}
</style>
""", unsafe_allow_html=True)


# -------------------------------
# FONT
# -------------------------------

def get_font(size):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"
    ]

    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)

    return ImageFont.load_default()


# -------------------------------
# CAPTION IMAGE
# -------------------------------

def create_caption_image(text, output_path):
    image = Image.new(
        "RGBA",
        (WIDTH, HEIGHT),
        (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(image)
    font = get_font(38)

    lines = textwrap.wrap(text, width=27)

    if not lines:
        lines = [""]

    line_height = 52
    box_height = len(lines) * line_height + 48

    top = HEIGHT - 260
    bottom = top + box_height

    draw.rounded_rectangle(
        (35, top, WIDTH - 35, bottom),
        radius=22,
        fill=(0, 0, 0, 175)
    )

    y = top + 24

    for line in lines:
        draw.text(
            (WIDTH // 2, y),
            line,
            font=font,
            fill=(255, 255, 255, 255),
            anchor="mt",
            stroke_width=2,
            stroke_fill=(0, 0, 0, 255)
        )
        y += line_height

    image.save(output_path)


# -------------------------------
# VIDEO ENGINE
# -------------------------------

def run_ffmpeg(command):
    result = subprocess.run(
        command,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE
    )

    if result.returncode != 0:
        message = result.stderr.decode(
            "utf-8",
            errors="replace"
        )

        raise RuntimeError(message[-2500:])


# -------------------------------
# GENERATE VIDEO
# -------------------------------

def render_video(
    video_files,
    script,
    duration,
    narration_file,
    music_file
):
    try:
        import imageio_ffmpeg
    except ImportError:
        raise RuntimeError(
            "Missing imageio-ffmpeg dependency."
        )

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    with tempfile.TemporaryDirectory() as folder:

        normalized_clips = []
        caption_images = []

        # Save and normalize real video footage
        segment_duration = duration / len(video_files)

        for index, uploaded_file in enumerate(video_files):

            input_path = os.path.join(
                folder,
                f"input_{index}.mp4"
            )

            output_path = os.path.join(
                folder,
                f"clip_{index}.mp4"
            )

            with open(input_path, "wb") as file:
                file.write(uploaded_file.getvalue())

            command = [
                ffmpeg,
                "-y",
                "-loglevel", "error",
                "-stream_loop", "-1",
                "-i", input_path,
                "-t", str(segment_duration),
                "-vf",
                (
                    f"scale={WIDTH}:{HEIGHT}:"
                    "force_original_aspect_ratio=increase,"
                    f"crop={WIDTH}:{HEIGHT},"
                    f"fps={FPS},setsar=1"
                ),
                "-an",
                "-c:v", "libx264",
                "-preset", "ultrafast",
                "-pix_fmt", "yuv420p",
                output_path
            ]

            run_ffmpeg(command)
            normalized_clips.append(output_path)

        # Join all footage clips
        concat_file = os.path.join(
            folder,
            "clips.txt"
        )

        with open(concat_file, "w") as file:
            for clip in normalized_clips:
                safe_path = clip.replace("'", "'\\''")
                file.write(f"file '{safe_path}'\n")

        joined_video = os.path.join(
            folder,
            "joined.mp4"
        )

        run_ffmpeg([
            ffmpeg,
            "-y",
            "-loglevel", "error",
            "-f", "concat",
            "-safe", "0",
            "-i", concat_file,
            "-c", "copy",
            joined_video
        ])

        # Prepare captions
        caption_texts = [
            line.strip()
            for line in script.replace("\n", ".").split(".")
            if line.strip()
        ]

        if not caption_texts:
            caption_texts = ["Welcome to AI Creator Studio"]

        caption_duration = duration / len(caption_texts)

        # Add caption images as timed overlays
        command = [
            ffmpeg,
            "-y",
            "-loglevel", "error",
            "-i", joined_video
        ]

        for index, caption in enumerate(caption_texts):
            image_path = os.path.join(
                folder,
                f"caption_{index}.png"
            )

            create_caption_image(
                caption,
                image_path
            )

            caption_images.append(image_path)

            command.extend([
                "-loop", "1",
                "-t", str(duration),
                "-i", image_path
            ])

        # Audio inputs
        narration_path = None
        music_path = None

        if narration_file is not None:
            narration_path = os.path.join(
                folder,
                "narration_audio"
            )

            with open(narration_path, "wb") as file:
                file.write(narration_file.getvalue())

            command.extend(["-i", narration_path])

        if music_file is not None:
            music_path = os.path.join(
                folder,
                "background_music"
            )

            with open(music_path, "wb") as file:
                file.write(music_file.getvalue())

            command.extend(["-stream_loop", "-1", "-i", music_path])

        # Build caption overlay filters
        filters = []
        previous = "[0:v]"

        for index in range(len(caption_texts)):
            start = index * caption_duration
            end = (index + 1) * caption_duration

            output_label = f"[v{index + 1}]"

            filters.append(
                f"{previous}[{index + 1}:v]"
                f"overlay=0:0:"
                f"enable='between(t,{start},{end})'"
                f"{output_label}"
            )

            previous = output_label

        audio_start = 1 + len(caption_texts)
        audio_inputs = []

        if narration_path:
            audio_inputs.append(audio_start)
            audio_start += 1

        if music_path:
            audio_inputs.append(audio_start)

        if len(audio_inputs) == 2:
            filters.append(
                f"[{audio_inputs[0]}:a]"
                f"volume=1.0[narration];"
                f"[{audio_inputs[1]}:a]"
                f"volume=0.18[music];"
                "[narration][music]"
                "amix=inputs=2:duration=longest:dropout_transition=2"
                "[audio]"
            )

        elif len(audio_inputs) == 1:
            filters.append(
                f"[{audio_inputs[0]}:a]"
                "apad[audio]"
            )

        final_video = os.path.join(
            folder,
            "final_video.mp4"
        )

        command.extend([
            "-filter_complex",
            ";".join(filters),
            "-map", previous
        ])

        if audio_inputs:
            command.extend([
                "-map", "[audio]"
            ])
        else:
            command.append("-an")

        command.extend([
            "-t", str(duration),
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            final_video
        ])

        progress = st.progress(0.8)

        run_ffmpeg(command)

        progress.progress(1.0)

        with open(final_video, "rb") as file:
            return file.read()


# -------------------------------
# SIDEBAR
# -------------------------------

with st.sidebar:
    st.markdown("## 🎬 AI CREATOR STUDIO")
    st.caption("Your video production workspace")

    st.divider()

    st.markdown("### Production")
    st.write("Real footage editing: Available")
    st.write("Caption engine: Available")
    st.write("MP4 export: Available")
    st.write("Narration upload: Available")
    st.write("AI voice generation: Coming next")
    st.write("Automatic footage search: Coming next")


# -------------------------------
# MAIN PAGE
# -------------------------------

st.markdown("""
<div class="hero">
    <h1>🎬 AI CREATOR STUDIO</h1>
    <p>
    Transform your video clips into social media videos.
    Add captions, narration and background music.
    </p>
</div>
""", unsafe_allow_html=True)


st.title("Create Your Video")


# Topic and script
topic = st.text_input(
    "Video title",
    placeholder="Example: 5 Amazing Facts About Space"
)

script = st.text_area(
    "Video script for captions",
    placeholder=(
        "Paste your narration script here. "
        "Separate sentences with full stops."
    ),
    height=180
)


# Real footage upload
st.markdown("### 🎥 Real Video Footage")

video_files = st.file_uploader(
    "Upload your video clips",
    type=["mp4", "mov", "m4v"],
    accept_multiple_files=True
)

st.caption(
    "Upload multiple video clips. "
    "They will be combined into one vertical video."
)


# Video settings
col1, col2 = st.columns(2)

with col1:
    duration = st.selectbox(
        "Final video duration",
        [15, 30, 45],
        format_func=lambda value: f"{value} seconds"
    )

with col2:
    st.selectbox(
        "Video format",
        ["9:16 Vertical"],
        disabled=True
    )


# Audio
st.markdown("### 🔊 Audio")

narration_file = st.file_uploader(
    "Upload narration audio (optional)",
    type=["mp3", "wav", "m4a", "aac", "ogg"]
)

music_file = st.file_uploader(
    "Upload background music (optional)",
    type=["mp3", "wav", "m4a", "aac", "ogg"]
)

st.caption(
    "Use audio you own or are permitted to use. "
    "Narration can be added separately from background music."
)


# Generate button
if st.button(
    "🚀 GENERATE MY VIDEO",
    type="primary",
    use_container_width=True
):

    if not topic.strip():
        st.error("Please enter a video title.")

    elif not script.strip():
        st.error("Please enter your video script.")

    elif not video_files:
        st.error("Please upload at least one real video clip.")

    else:
        try:
            with st.spinner(
                "Combining footage, captions and audio..."
            ):
                video_bytes = render_video(
                    video_files,
                    script,
                    duration,
                    narration_file,
                    music_file
                )

            st.session_state["generated_video"] = video_bytes

            st.session_state["generated_name"] = (
                "AI_Creator_Studio_"
                + datetime.now().strftime("%Y%m%d_%H%M%S")
                + ".mp4"
            )

            st.success("Your video has been created!")

        except Exception as error:
            st.error("Video generation failed.")
            st.code(str(error))


# Output
if st.session_state.get("generated_video"):

    st.divider()
    st.subheader("🎉 Your Finished Video")

    video_bytes = st.session_state["generated_video"]

    st.video(video_bytes)

    st.download_button(
        "⬇️ DOWNLOAD YOUR VIDEO",
        data=video_bytes,
        file_name=st.session_state.get(
            "generated_name",
            "ai_creator_studio.mp4"
        ),
        mime="video/mp4",
        use_container_width=True
    )


st.divider()

st.caption(
    "AI Creator Studio | Real footage video editor | "
    "Development version"
    )

# ===== AUTOMATIC TOPIC-TO-VIDEO MODULE =====

import requests as auto_requests
import asyncio as auto_asyncio
import tempfile as auto_tempfile
import subprocess as auto_subprocess
import textwrap as auto_textwrap
import re as auto_re
import html as auto_html
from pathlib import Path as AutoPath
from urllib.parse import quote as auto_quote
from PIL import Image as AutoImage, ImageDraw as AutoDraw, ImageFont as AutoFont
import edge_tts as auto_edge_tts
import imageio_ffmpeg as auto_ffmpeg


def auto_research(topic):
    url = "https://en.wikipedia.org/w/api.php"
    headers = {
        "User-Agent": "AICreatorStudio/1.0 (educational project)"
    }

    params = {
        "action": "query",
        "list": "search",
        "srsearch": topic,
        "srlimit": 10,
        "format": "json"
    }

    response = auto_requests.get(
        url, params=params, headers=headers, timeout=30
    )
    response.raise_for_status()

    results = response.json().get("query", {}).get("search", [])

    stopwords = {
        "about", "amazing", "facts", "interesting", "the",
        "and", "of", "for", "with", "history"
    }
    keywords = {
        word.lower() for word in auto_re.findall(r"[a-zA-Z]+", topic)
        if word.lower() not in stopwords
    }

    if not keywords:
        keywords = set(topic.lower().split())

    matching = []
    for item in results:
        title_words = set(
            word.lower()
            for word in auto_re.findall(r"[a-zA-Z]+", item["title"])
        )
        score = len(keywords & title_words)
        if score:
            matching.append((score, item["pageid"]))

    if not matching:
        raise ValueError("No sufficiently relevant article found.")

    page_id = max(matching)[1]

    extract_params = {
        "action": "query",
        "prop": "extracts",
        "explaintext": 1,
        "exintro": 1,
        "pageids": page_id,
        "format": "json"
    }

    response = auto_requests.get(
        url, params=extract_params,
        headers=headers, timeout=30
    )
    response.raise_for_status()

    pages = response.json().get("query", {}).get("pages", {})
    return pages.get(str(page_id), {}).get("extract", "")
    
 

def auto_script(topic, research):
    sentences = auto_re.split(r"(?<=[.!?])\s+", research)
    sentences = [s.strip() for s in sentences if len(s.strip()) > 25]
    if not sentences:
        raise ValueError("No useful research found.")
    return (
        f"Discover interesting facts about {topic}. "
        + " ".join(sentences[:5])
        + " Follow for more interesting facts!"
    )

def auto_find_footage(topic):
    url = "https://commons.wikimedia.org/w/api.php"
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": f"filetype:video {topic}",
        "gsrnamespace": 6,
        "gsrlimit": 15,
        "prop": "imageinfo",
        "iiprop": "url|mime|extmetadata",
        "format": "json"
    }
    r = auto_requests.get(
        url, params=params,
        headers={"User-Agent": "AI-Creator-Studio/1.0"},
        timeout=30
    )
    r.raise_for_status()

    pages = r.json().get("query", {}).get("pages", {})
    for page in pages.values():
        info = page.get("imageinfo", [{}])[0]
        if not info.get("mime", "").startswith("video/"):
            continue

        meta = info.get("extmetadata", {})
        license_name = meta.get("LicenseShortName", {}).get("value", "")
        if not license_name:
            continue

        title = page.get("title", "Video")
        return {
            "url": info["url"],
            "title": title,
            "license": auto_html.unescape(
                auto_re.sub("<.*?>", "", license_name)
            ),
            "creator": auto_html.unescape(
                auto_re.sub(
                    "<.*?>", "",
                    meta.get("Artist", {}).get("value", "Unknown")
                )
            ),
            "page": "https://commons.wikimedia.org/wiki/" +
                    auto_quote(title.replace(" ", "_"))
        }
    return None

async def auto_voice(script, output):
    voice = auto_edge_tts.Communicate(
        script, voice="en-US-AriaNeural"
    )
    await voice.save(output)

def auto_caption(topic, script, output):
    img = AutoImage.new("RGBA", (720, 1280), (0, 0, 0, 0))
    draw = AutoDraw.Draw(img)

    try:
        title_font = AutoFont.truetype(
            "DejaVuSans-Bold.ttf", 40
        )
        body_font = AutoFont.truetype(
            "DejaVuSans-Bold.ttf", 26
        )
    except OSError:
        title_font = AutoFont.load_default()
        body_font = AutoFont.load_default()

    draw.rounded_rectangle(
        (30, 760, 690, 1220),
        radius=25,
        fill=(0, 0, 0, 190)
    )

    y = 800
    for line in auto_textwrap.wrap(topic.upper(), 24):
        draw.text((55, y), line, font=title_font, fill="yellow")
        y += 55

    y += 15
    for line in auto_textwrap.wrap(script[:350], 38):
        if y > 1170:
            break
        draw.text((55, y), line, font=body_font, fill="white")
        y += 38

    img.save(output)

def auto_download(url, destination):
    total = 0
    with auto_requests.get(
        url, stream=True, timeout=60
    ) as r:
        r.raise_for_status()
        with open(destination, "wb") as f:
            for chunk in r.iter_content(256 * 1024):
                if not chunk:
                    continue
                total += len(chunk)
                if total > 30 * 1024 * 1024:
                    raise ValueError("Footage exceeds the 30 MB limit.")
                f.write(chunk)

def auto_render(clip, audio, caption, output):
    ffmpeg = auto_ffmpeg.get_ffmpeg_exe()
    command = [
        ffmpeg, "-y",
        "-stream_loop", "-1", "-i", clip,
        "-loop", "1", "-i", caption,
        "-i", audio,
        "-filter_complex",
        "[0:v]scale=720:1280:force_original_aspect_ratio=increase,"
        "crop=720:1280,fps=24,setsar=1[bg];"
        "[1:v]format=rgba[cap];"
        "[bg][cap]overlay=0:0[v]",
        "-map", "[v]", "-map", "2:a",
        "-c:v", "libx264", "-preset", "ultrafast",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-shortest", "-movflags", "+faststart",
        output
    ]
    result = auto_subprocess.run(
        command, capture_output=True, text=True, timeout=240
    )
    if result.returncode:
        raise RuntimeError(result.stderr[-1200:])

st.divider()
st.header("🚀 Automatic Topic-to-Video Creator")
auto_topic = st.text_input(
    "Enter a topic",
    placeholder="Example: Amazing facts about space",
    key="auto_video_topic"
)

if st.button("CREATE AUTOMATIC VIDEO", key="auto_create_video"):
    if not auto_topic.strip():
        st.warning("Enter a topic first.")
    else:
        try:
            with st.spinner("Researching topic..."):
                research = auto_research(auto_topic.strip())
                if not research:
                    raise ValueError("No research found.")
                script = auto_script(auto_topic.strip(), research)

            st.subheader("Generated narration")
            st.write(script)

            with st.spinner("Searching for related footage..."):
                footage = auto_find_footage(auto_topic.strip())

            if not footage:
                raise ValueError(
                    "No suitable licensed video footage was found."
                )

            with auto_tempfile.TemporaryDirectory() as folder:
                folder = AutoPath(folder)

                extension = AutoPath(
                    auto_quote(footage["url"], safe=":/")
                    .split("?")[0]
                ).suffix or ".video"

                clip = str(folder / ("footage" + extension))
                audio = str(folder / "narration.mp3")
                caption = str(folder / "caption.png")
                output = str(folder / "final_video.mp4")

                with st.spinner("Downloading footage..."):
                    auto_download(footage["url"], clip)

                with st.spinner("Generating narration..."):
                    auto_asyncio.run(auto_voice(script, audio))

                auto_caption(auto_topic.strip(), script, caption)

                with st.spinner("Rendering MP4..."):
                    auto_render(clip, audio, caption, output)

                st.success("Video rendering completed!")
                video_bytes = AutoPath(output).read_bytes()
                st.video(video_bytes)

                st.download_button(
                    "⬇️ Download your MP4",
                    video_bytes,
                    file_name="ai_creator_video.mp4",
                    mime="video/mp4"
                )

                credits = (
                    f"Footage: {footage['title']}\n"
                    f"Creator: {footage['creator']}\n"
                    f"Licence: {footage['license']}\n"
                    f"Source: {footage['page']}\n"
                )
                st.write("Footage attribution:")
                st.text(credits)

                st.download_button(
                    "Download footage credits",
                    credits,
                    file_name="video_credits.txt"
                )

        except Exception as error:
            st.error(f"Video creation failed: {error}")

# ===== END AUTOMATIC MODULE =====

            
