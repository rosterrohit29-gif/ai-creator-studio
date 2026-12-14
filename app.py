
import streamlit as st
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
from datetime import datetime
import subprocess
import tempfile
import os
import textwrap

APP_NAME = "AI CREATOR STUDIO"
WIDTH = 720
HEIGHT = 1280
FPS = 10

st.set_page_config(
    page_title=APP_NAME,
    page_icon="🎬",
    layout="wide"
)

st.markdown("""
<style>
.stApp {
    background: #0b1020;
    color: #ffffff;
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
# SCRIPT GENERATION
# -------------------------------

def create_scenes(topic):
    topic = topic.strip()

    return [
        {
            "heading": "STOP SCROLLING!",
            "body": f"Today, we explore something interesting about {topic}.",
            "color": (24, 44, 85)
        },
        {
            "heading": "THE BIG IDEA",
            "body": f"Let's understand the most important idea behind {topic}.",
            "color": (55, 35, 95)
        },
        {
            "heading": "DID YOU KNOW?",
            "body": f"There is more to {topic} than you might initially think.",
            "color": (15, 75, 90)
        },
        {
            "heading": "WHY IT MATTERS",
            "body": f"Learning about {topic} can give us a new perspective.",
            "color": (75, 40, 65)
        },
        {
            "heading": "REMEMBER THIS",
            "body": f"Keep exploring, learning and discovering more about {topic}.",
            "color": (35, 55, 85)
        }
    ]


# -------------------------------
# TEXT WRAPPING
# -------------------------------

def draw_wrapped(draw, text, font, max_width, y, fill):
    words = text.split()
    lines = []
    current = ""

    for word in words:
        test = f"{current} {word}".strip()

        if draw.textbbox((0, 0), test, font=font)[2] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    for line in lines:
        draw.text(
            (WIDTH // 2, y),
            line,
            font=font,
            fill=fill,
            anchor="mm"
        )
        y += 58

    return y


# -------------------------------
# FRAME GENERATION
# -------------------------------

def create_frame(scene, scene_index, frame_index):
    image = Image.new(
        "RGB",
        (WIDTH, HEIGHT),
        scene["color"]
    )

    draw = ImageDraw.Draw(image)

    # Decorative background shapes
    shift = (frame_index * 3) % 150

    draw.ellipse(
        (WIDTH - 230 - shift, 90, WIDTH + 120 - shift, 440),
        fill=(45, 65, 115)
    )

    draw.ellipse(
        (-140 + shift, 850, 250 + shift, 1250),
        fill=(35, 60, 105)
    )

    # Top label
    small_font = get_font(27)
    draw.text(
        (WIDTH // 2, 95),
        "AI CREATOR STUDIO",
        font=small_font,
        fill=(190, 210, 255),
        anchor="mm"
    )

    # Main heading
    heading_font = get_font(55)
    draw_wrapped(
        draw,
        scene["heading"],
        heading_font,
        600,
        410,
        (255, 255, 255)
    )

    # Body
    body_font = get_font(34)
    draw_wrapped(
        draw,
        scene["body"],
        body_font,
        590,
        610,
        (225, 235, 255)
    )

    # Bottom scene indicator
    draw.rounded_rectangle(
        (70, 1110, 650, 1122),
        radius=6,
        fill=(90, 110, 155)
    )

    progress = (scene_index + 1) / 5

    draw.rounded_rectangle(
        (70, 1110, 70 + int(580 * progress), 1122),
        radius=6,
        fill=(255, 195, 75)
    )

    draw.text(
        (WIDTH // 2, 1170),
        f"SCENE {scene_index + 1} / 5",
        font=small_font,
        fill=(210, 220, 245),
        anchor="mm"
    )

    return image


# -------------------------------
# VIDEO RENDERING
# -------------------------------

def render_video(topic, duration, audio_file):
    try:
        import imageio_ffmpeg
    except ImportError:
        raise RuntimeError(
            "Video engine dependency missing. "
            "We need to install imageio-ffmpeg."
        )

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    scenes = create_scenes(topic)

    frames_per_scene = max(
        1,
        int((duration * FPS) / len(scenes))
    )

    with tempfile.TemporaryDirectory() as temp_dir:
        output_path = os.path.join(temp_dir, "creator_video.mp4")

        audio_path = None

        if audio_file is not None:
            audio_path = os.path.join(temp_dir, audio_file.name)

            with open(audio_path, "wb") as audio_output:
                audio_output.write(audio_file.getvalue())

        command = [
            ffmpeg,
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24",
            "-s", f"{WIDTH}x{HEIGHT}",
            "-r", str(FPS),
            "-i", "pipe:0"
        ]

        if audio_path:
            command.extend(["-i", audio_path])

        command.extend([
            "-map", "0:v:0"
        ])

        if audio_path:
            command.extend(["-map", "1:a:0"])

        command.extend([
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-pix_fmt", "yuv420p",
            "-r", str(FPS),
            "-t", str(duration)
        ])

        if audio_path:
            command.extend([
                "-c:a", "aac",
                "-b:a", "128k"
            ])
        else:
            command.append("-an")

        command.extend([
            "-movflags", "+faststart",
            output_path
        ])

        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE
        )

        try:
            total_frames = duration * FPS
            progress = st.progress(0)

            frame_number = 0

            for scene_index, scene in enumerate(scenes):
                for local_frame in range(frames_per_scene):
                    if frame_number >= total_frames:
                        break

                    frame = create_frame(
                        scene,
                        scene_index,
                        local_frame
                    )

                    process.stdin.write(frame.tobytes())
                    frame_number += 1

                    if frame_number % FPS == 0:
                        progress.progress(
                            min(frame_number / total_frames, 1.0)
                        )

            process.stdin.close()
            error_output = process.stderr.read()
            return_code = process.wait()

            if return_code != 0:
                raise RuntimeError(
                    error_output.decode(
                        "utf-8",
                        errors="replace"
                    )[-3000:]
                )

            progress.progress(1.0)

            with open(output_path, "rb") as video_file:
                return video_file.read()

        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


# -------------------------------
# APPLICATION
# -------------------------------

with st.sidebar:
    st.markdown("## 🎬 AI CREATOR STUDIO")
    st.caption("Your video production workspace")
    st.divider()
    st.markdown("### Production")
    st.write("Visual engine: Available")
    st.write("MP4 export: Available")
    st.write("Audio upload: Available")
    st.write("AI voice: Not yet implemented")


st.markdown("""
<div class="hero">
    <h1>🎬 AI CREATOR STUDIO</h1>
    <p>
    Turn your ideas into vertical short videos.
    Create scenes, add audio and export your MP4.
    </p>
</div>
""", unsafe_allow_html=True)


st.title("Create Your Video")

topic = st.text_area(
    "What should your video be about?",
    placeholder="Example: 5 amazing facts about the universe",
    max_chars=300
)

col1, col2 = st.columns(2)

with col1:
    duration = st.selectbox(
        "Video duration",
        [15, 30, 45],
        format_func=lambda value: f"{value} seconds"
    )

with col2:
    st.selectbox(
        "Video format",
        ["9:16 Vertical (720p)"],
        disabled=True
    )

st.markdown("### 🔊 Audio")

audio_file = st.file_uploader(
    "Upload your narration or background audio (optional)",
    type=["mp3", "wav", "m4a", "aac", "ogg"]
)

st.caption(
    "Use audio that you own or are permitted to use. "
    "Without uploaded audio, the video will be silent."
)

st.markdown("### 🎨 Visual Style")

visual_style = st.selectbox(
    "Choose a visual theme",
    [
        "Cinematic",
        "Documentary",
        "Educational",
        "Motivational",
        "Mystery"
    ]
)

st.caption(
    "The first rendering engine currently uses a clean animated "
    "scene design. Additional visual themes will be implemented later."
)

if st.button(
    "🚀 GENERATE MY VIDEO",
    type="primary",
    use_container_width=True
):
    if not topic.strip():
        st.error("Please enter a video topic.")
    else:
        try:
            with st.spinner(
                "Creating scenes and rendering your MP4..."
            ):
                video_bytes = render_video(
                    topic.strip(),
                    duration,
                    audio_file
                )

            st.session_state["generated_video"] = video_bytes
            st.session_state["generated_name"] = (
                "AI_Creator_Studio_"
                + datetime.now().strftime("%Y%m%d_%H%M%S")
                + ".mp4"
            )

            st.success("Your MP4 video has been generated!")

        except Exception as error:
            st.error("Video generation failed.")
            st.code(str(error))


if st.session_state.get("generated_video"):
    st.divider()
    st.subheader("🎉 Your Finished Video")

    st.video(st.session_state["generated_video"])

    st.download_button(
        "⬇️ DOWNLOAD MP4",
        data=st.session_state["generated_video"],
        file_name=st.session_state["generated_name"],
        mime="video/mp4",
        type="primary",
        use_container_width=True
    )


st.divider()

st.caption(
    "AI Creator Studio | Personal zero-cost project | "
    "Actual production features are being developed in stages."
)
