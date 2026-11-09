
import random
import subprocess
import os

from pathlib import Path

from .ffmpeg_service import (
    FFMPEG_PATH,
    PROJECT_ROOT,
    get_media_duration,
    run_hidden,
    is_nvenc_available
)

from .timeline import build_timeline
from .preset_manager import generate_effect_presets

from .effects.color import get_color_filter

from .effects.motion import (
    get_motion_filter,
    OUTPUT_WIDTH,
    OUTPUT_HEIGHT,
    WORK_WIDTH,
    WORK_HEIGHT,
    DEFAULT_FPS
)


OVERLAY_DIR = PROJECT_ROOT / "assets" / "overlays"
STICKER_DIR = PROJECT_ROOT / "assets" / "stickers"

VISUALIZER_OPTIONS = (
    "visualizer_equalizer",
    "visualizer_waveform"
)

VIDEO_CRF = 23
VIDEO_PRESET = "ultrafast"
NVENC_PRESET = "p4"

def render_effects_video(
    audio_path: Path,
    image_paths: list[Path],
    output_path: Path,
    visualizer_name: str | None = None,
    seed: int | None = None
) -> None:
    """
    Render video hoàn chỉnh với Color, Motion, Overlay
    và Audio Visualizer.

    - 8 đoạn hình ảnh.
    - 4 preset độc lập cho 4 base clip.
    - 4 đoạn sau dùng lại preset của 4 đoạn đầu.
    - Audio giữ nguyên bằng stream copy.
    """

    # =========================
    # KIỂM TRA ĐẦU VÀO
    # =========================

    if not FFMPEG_PATH.is_file():
        raise FileNotFoundError(
            f"Khong tim thay FFmpeg: {FFMPEG_PATH}"
        )

    if not audio_path.is_file():
        raise FileNotFoundError(
            f"Khong tim thay audio: {audio_path}"
        )

    if output_path.exists():
        raise FileExistsError(
            f"Video da ton tai, khong ghi de: {output_path}"
        )

    for image_path in image_paths:
        if not image_path.is_file():
            raise FileNotFoundError(
                f"Khong tim thay anh: {image_path}"
            )

    # =========================
    # TẠO TIMELINE VÀ PRESET
    # =========================

    audio_duration = get_media_duration(audio_path)

    segments = build_timeline(
        audio_duration,
        image_paths
    )

    presets = generate_effect_presets(
        count=4,
        seed=seed
    )

    presets_by_base = {
        preset.base_clip: preset
        for preset in presets
    }

    if set(presets_by_base) != {1, 2, 3, 4}:
        raise RuntimeError(
            "Khong tao duoc 4 preset cho base clip."
        )

    # Chọn ngẫu nhiên một Audio Visualizer cho video.
    rng = random.Random(seed)

    if visualizer_name is None:
        visualizer_name = rng.choice(VISUALIZER_OPTIONS)

    if visualizer_name not in VISUALIZER_OPTIONS:
        raise ValueError(
            f"Visualizer khong hop le: {visualizer_name}"
        )

    visualizer_path = (
        STICKER_DIR / f"{visualizer_name}.mp4"
    )

    if not visualizer_path.is_file():
        raise FileNotFoundError(
            f"Khong tim thay visualizer: {visualizer_path}"
        )

    # =========================
    # TỰ ĐỘNG CHỌN VIDEO ENCODER
    # =========================

    nvenc_available = is_nvenc_available()

    if nvenc_available:

        encoder_name = "NVIDIA NVENC (h264_nvenc)"

        encoder_options = [
            "-c:v", "h264_nvenc",
            "-preset", NVENC_PRESET,
            "-rc", "vbr",
            "-cq", str(VIDEO_CRF),
            "-b:v", "0"
        ]

    else:

        encoder_name = "CPU (libx264)"

        encoder_options = [
            "-c:v", "libx264",
            "-preset", VIDEO_PRESET,
            "-crf", str(VIDEO_CRF)
        ]

    # =========================
    # KHỞI TẠO FFmpeg COMMAND
    # =========================

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    fps = DEFAULT_FPS
    frame_duration = 1 / fps

    # Tối đa 8 luồng cho filter graph.
    # Ví dụ: VM có 4 CPU thì dùng 4,
    # máy i5-14400F có 16 luồng thì bắt đầu với 8.
    filter_threads = max(
        2,
        min(os.cpu_count() or 4, 8)
    )

    command = [
        str(FFMPEG_PATH),
        "-hide_banner",
        "-n",
        "-filter_complex_threads", str(filter_threads)
    ]

    image_input_indices = []
    overlay_input_indices = []

    input_index = 0

    # =========================
    # THÊM 8 INPUT HÌNH ẢNH
    # =========================

    for segment in segments:

        input_duration = (
            segment.duration + frame_duration * 2
        )

        command.extend([
            "-loop", "1",
            "-framerate", str(fps),
            "-t", f"{input_duration:.9f}",
            "-i", str(segment.image_path)
        ])

        image_input_indices.append(input_index)
        input_index += 1

    # =========================
    # THÊM INPUT OVERLAY
    # =========================

    for segment in segments:

        preset = presets_by_base[segment.base_clip]

        if preset.overlay == "none":
            overlay_input_indices.append(None)
            continue

        overlay_path = (
            OVERLAY_DIR / f"{preset.overlay}.mp4"
        )

        if not overlay_path.is_file():
            raise FileNotFoundError(
                f"Khong tim thay overlay: {overlay_path}"
            )

        # Lặp overlay liên tục cho toàn bộ đoạn hình ảnh.
        command.extend([
            "-stream_loop", "-1",
            "-i", str(overlay_path)
        ])

        overlay_input_indices.append(input_index)
        input_index += 1

    # =========================
    # THÊM VISUALIZER VÀ AUDIO
    # =========================

    visualizer_input_index = input_index

    command.extend([
        "-stream_loop", "-1",
        "-i", str(visualizer_path)
    ])

    input_index += 1

    audio_input_index = input_index

    command.extend([
        "-i", str(audio_path)
    ])

    # =========================
    # XÂY DỰNG FILTER GRAPH
    # =========================

    filter_parts = []

    for index, segment in enumerate(segments):

        preset = presets_by_base[segment.base_clip]

        image_input = image_input_indices[index]

        base_label = f"base{index}"
        final_label = f"v{index}"

        filters = []

        # Lật ảnh nếu timeline yêu cầu mirror.
        if segment.mirrored:
            filters.append("hflip")

        # =========================
        # MOTION
        # =========================

        motion_filter = get_motion_filter(
            preset.motion,
            duration=segment.duration,
            fps=fps
        )

        if motion_filter is None:

            # Static: xử lý trực tiếp ở 1080p.
            filters.extend([
                (
                    f"scale={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}:"
                    "force_original_aspect_ratio=increase:"
                    "flags=lanczos"
                ),
                f"crop={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}",
                "setsar=1",
                "format=yuv444p"
            ])

        else:

            # Motion: xử lý ở độ phân giải 2x.
            filters.extend([
                (
                    f"scale={WORK_WIDTH}:{WORK_HEIGHT}:"
                    "force_original_aspect_ratio=increase:"
                    "flags=lanczos"
                ),
                f"crop={WORK_WIDTH}:{WORK_HEIGHT}",
                "setsar=1",
                "format=yuv444p",

                motion_filter,

                (
                    f"scale={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}:"
                    "flags=lanczos"
                ),
                "setsar=1",
                "format=yuv444p"
            ])

        # =========================
        # COLOR
        # =========================

        color_filter = get_color_filter(preset.color)

        filters.append(color_filter)

        # =========================
        # CHUẨN HÓA ĐOẠN VIDEO
        # =========================

        filters.extend([
            f"fps={fps}",
            f"trim=duration={segment.duration:.9f}",
            "setpts=PTS-STARTPTS",
            "format=gbrp"
        ])

        filter_parts.append(
            f"[{image_input}:v:0]"
            + ",".join(filters)
            + f"[{base_label}]"
        )

        # =========================
        # OVERLAY
        # =========================

        overlay_input = overlay_input_indices[index]

        if overlay_input is None:

            filter_parts.append(
                f"[{base_label}]null[{final_label}]"
            )

        else:

            overlay_label = f"overlay{index}"

            filter_parts.append(
                f"[{overlay_input}:v:0]"
                f"scale={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}:flags=lanczos,"
                f"fps={fps},"
                f"trim=duration={segment.duration:.9f},"
                "setpts=PTS-STARTPTS,"
                f"format=gbrp[{overlay_label}]"
            )

            # Screen giúp loại bỏ nền đen của overlay.
            filter_parts.append(
                f"[{base_label}][{overlay_label}]"
                "blend=all_mode=screen:shortest=1,"
                f"trim=duration={segment.duration:.9f},"
                "setpts=PTS-STARTPTS,"
                f"format=gbrp[{final_label}]"
            )

    # =========================
    # GHÉP 8 ĐOẠN HÌNH ẢNH
    # =========================

    concat_inputs = "".join(
        f"[v{index}]"
        for index in range(len(segments))
    )

    filter_parts.append(
        f"{concat_inputs}"
        f"concat=n={len(segments)}:v=1:a=0"
        "[joined]"
    )

    # Bù một đoạn ngắn để tránh video kết thúc sớm
    # do sai lệch thời lượng theo frame.
    filter_parts.append(
        "[joined]"
        "tpad=stop_mode=clone:stop_duration=0.2"
        "[mainvideo]"
    )

    # =========================
    # AUDIO VISUALIZER
    # =========================

    visualizer_duration = audio_duration + 0.2

    filter_parts.append(
        f"[{visualizer_input_index}:v:0]"
        f"scale={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}:flags=lanczos,"
        f"fps={fps},"
        f"trim=duration={visualizer_duration:.9f},"
        "setpts=PTS-STARTPTS,"
        f"format=gbrp[visualizer]"
    )

    # Ghép Visualizer xuyên suốt toàn bộ video.
    filter_parts.append(
        "[mainvideo][visualizer]"
        "blend=all_mode=screen:shortest=1,"
        "format=yuv420p[vout]"
    )

    # =========================
    # CẤU HÌNH VIDEO ĐẦU RA
    # =========================

    command.extend([
        "-filter_complex",
        ";".join(filter_parts),

        "-map", "[vout]",
        "-map", f"{audio_input_index}:a:0",

        *encoder_options,

        "-pix_fmt", "yuv420p",
        "-r", str(fps),

        # Giữ nguyên audio gốc.
        "-c:a", "copy",

        # Giới hạn đúng theo thời lượng audio.
        "-t", f"{audio_duration:.9f}",

        "-movflags", "+faststart",

        str(output_path)
    ])

    # =========================
    # HIỂN THỊ THÔNG TIN RENDER
    # =========================

    print("\n=== VIDEO AUTOMATION - EFFECT RENDER ===")

    print(f"Audio: {audio_path.name}")
    print(f"Duration: {audio_duration:.3f} seconds")
    print(f"Images: {len(image_paths)}")
    print(f"Segments: {len(segments)}")
    print(f"Visualizer: {visualizer_name}")
    print(f"Video encoder: {encoder_name}")
    print(f"Filter threads: {filter_threads}")

    print("\n--- 4 BASE CLIP PRESETS ---")

    for preset in presets:
        print(
            f"Base {preset.base_clip}: "
            f"Color={preset.color} | "
            f"Motion={preset.motion} | "
            f"Overlay={preset.overlay}"
        )

    print("\n--- TIMELINE ---")

    for segment in segments:
        print(
            f"Segment {segment.position}: "
            f"Base={segment.base_clip} | "
            f"{segment.image_path.name} | "
            f"{segment.start:.3f}-{segment.end:.3f}"
        )

    # =========================
    # CHẠY FFmpeg
    # =========================

    print("\nDang render video...")

    result = run_hidden(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False
    )

    if result.returncode != 0:

        # Xóa file render dở để có thể chạy lại.
        if output_path.exists():
            output_path.unlink()

        raise RuntimeError(
            "Effect render that bai:\n"
            + result.stderr[-8000:]
        )

    if (
        not output_path.is_file()
        or output_path.stat().st_size == 0
    ):
        raise RuntimeError(
            "Video khong duoc tao hoac file rong."
        )

    print("\nRENDER THANH CONG!")
    print(f"Output: {output_path}")
    print(
        f"Size: {output_path.stat().st_size / 1024:.2f} KB"
    )
