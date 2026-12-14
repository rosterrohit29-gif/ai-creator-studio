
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
            
