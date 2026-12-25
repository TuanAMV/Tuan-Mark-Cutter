"""Export a bookmarked interval. All intermediate files live in one job directory."""
import json
import os
import subprocess
import tempfile
from decimal import Decimal
from pathlib import Path

COPY_FORMATS = {"source", "mp4", "mkv", "mov", "ts"}
PRECISE_FORMATS = {"mp4", "mkv", "mov", "gif"}
VIDEO_DEFAULTS = ("H.264", "18", "veryfast", "192")
ENCODERS = {"H.264": "libx264", "H.265": "libx265"}
SPEEDS = ("ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow")


def video_options(settings, suffix):
    codec, crf, speed, audio = settings
    if codec not in ENCODERS or speed not in SPEEDS:
        raise ValueError("请选择有效的视频编码和编码速度。")
    if not crf.isascii() or not crf.isdigit() or not 0 <= int(crf) <= 51:
        raise ValueError("CRF 须为 0 至 51 的整数，数值越小画质越高。")
    if not audio.isascii() or not audio.isdigit() or not 32 <= int(audio) <= 512:
        raise ValueError("AAC 音频码率须为 32 至 512 kbps 的整数。")
    tag = ["-tag:v", "hvc1"] if codec == "H.265" and suffix in (".mp4", ".mov") else []
    return ["-c:v", ENCODERS[codec], "-preset", speed, "-crf", crf, *tag,
            "-fps_mode:v", "passthrough", "-c:a", "aac", "-b:a", audio + "k"]


def command(executable, args):
    proc = subprocess.run([str(executable), *map(str, args)], stdin=subprocess.DEVNULL,
                          capture_output=True, encoding="utf-8", errors="replace",
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode:
        raise ValueError(proc.stderr.strip()[-1000:] or f"{executable.name} 退出码 {proc.returncode}")
    return proc.stdout.strip()


def gif_filters(settings):
    width, height, rate = settings
    for value in (width, height):
        if value and (not value.isascii() or not value.isdigit() or not 1 <= int(value) <= 4096):
            raise ValueError("GIF 宽高可留空，或填写 1 至 4096 的整数。")
    if not rate.isascii() or not rate.isdigit() or not 1 <= int(rate) <= 60:
        raise ValueError("GIF 帧率须为 1 至 60 的整数。")
    scale = f"scale={width or -1}:{height or -1}:flags=lanczos"
    if width and height:
        scale += ":force_original_aspect_ratio=decrease"
    return f"fps={rate}" + ("," + scale if width or height else "")


def rough_copy(ffmpeg, common, source, start, end, rough):
    # Keep source-relative PTS across the remux, including keyframe preroll.
    probe = ffmpeg.with_name("ffprobe.exe")
    seek = max(0, start-2)
    while True:
        command(ffmpeg, [*common, "-y", "-copyts", "-start_at_zero", *(["-ss", seek] if seek else []),
                         "-i", source, "-to", end+2, "-map", "0:V:0", "-map", "0:a:0?",
                         "-sn", "-dn", "-c", "copy", "-avoid_negative_ts", "disabled", rough])
        if not seek:
            break
        packet = first_video_packet(probe, rough)
        pts, _, flags = packet.partition(",")
        if pts not in ("", "N/A") and Decimal(pts) <= start and "K" in flags:
            break
        # Some transport streams seek forward to the next GOP. Widen the preroll.
        seek = max(0, start - (start-seek)*4)
    first = command(probe, ["-v", "error", "-show_entries",
                    "format=start_time", "-of", "default=nw=1:nk=1", rough])
    return Decimal(first)


def first_video_packet(probe, file):
    try:
        return command(probe, ["-v", "error", "-select_streams", "V:0", "-read_intervals", "%+#1",
                               "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0", file])
    except ValueError:
        # A video-only seek past the final keyframe can produce an empty, unreadable container.
        return ""


def aac_layout_options(probe, file):
    # Some AAC program configurations decode as six unnamed channels. The
    # AAC encoder requires a layout; use 5.1 only as a fallback for these files.
    info = command(probe, ["-v", "error", "-select_streams", "a:0", "-show_entries",
                           "stream=codec_name,channels,channel_layout", "-of", "json", file])
    streams = json.loads(info).get("streams", [])
    if streams:
        audio = streams[0]
        if (audio.get("codec_name") == "aac" and audio.get("channels") == 6
                and audio.get("channel_layout") in (None, "", "unknown")):
            return ["-ch_layout:a", "5.1"]
    return []


def render(ffmpeg, source, target, start_ms, end_ms, mode, gif_settings=("640", "", "15"),
           video_settings=VIDEO_DEFAULTS):
    if not 0 <= start_ms < end_ms:
        raise ValueError("结束书签必须晚于开始书签。")
    if not target.parent.is_dir():
        raise ValueError("请选择有效的输出目录。")
    if target.exists():
        raise ValueError(f"文件已存在：{target.name}，请更改命名或目录。")
    start = Decimal(start_ms) / 1000
    end = Decimal(end_ms) / 1000
    gif = mode == "precise" and target.suffix.lower() == ".gif"
    filters = gif_filters(gif_settings) if gif else ""
    options = video_options(video_settings, target.suffix.lower()) if mode == "precise" and not gif else []
    common = ["-hide_banner", "-nostdin", "-v", "error"]
    with tempfile.TemporaryDirectory(prefix=".tuan-cut-", dir=target.parent) as temp:
        result = Path(temp) / ("clip" + target.suffix)
        rough = Path(temp) / "range.mkv"
        probe = ffmpeg.with_name("ffprobe.exe")
        if mode == "copy":
            command(ffmpeg, [*common, "-ss", start, "-i", source, "-t", end-start,
                             "-c", "copy", "-avoid_negative_ts", "make_zero", result])
            if "K" not in first_video_packet(probe, result):
                first = rough_copy(ffmpeg, common, source, start, end, rough)
                command(ffmpeg, [*common, "-y", "-ss", max(0, start-first), "-i", rough, "-t", end-start,
                                 "-c", "copy", "-avoid_negative_ts", "make_zero", result])
        elif mode == "precise":
            first = rough_copy(ffmpeg, common, source, start, end, rough)
            # Without -copyts FFmpeg subtracts the container start time at input.
            offset = start - first
            stop = end - first
            trim = f"start={max(0, offset)}:end={stop}"
            if gif:
                edit = (f"[0:v:0]settb=AVTB,trim={trim},"
                        f"setpts=PTS-STARTPTS,{filters},split[v][colors];"
                        "[colors]palettegen[palette];[v][palette]paletteuse[out]")
                command(ffmpeg, [*common, "-i", rough, "-filter_complex", edit, "-map", "[out]",
                                 "-an", "-loop", "0", result])
            else:
                options.extend(aac_layout_options(probe, rough))
                command(ffmpeg, [*common, "-i", rough, "-map", "0:V:0", "-map", "0:a:0?",
                                 "-vf", f"settb=AVTB,trim={trim},setpts=PTS-({offset})/TB",
                                 "-af", f"atrim={trim},asetpts=PTS-({offset})/TB", *options, result])
        else:
            raise ValueError("未知导出模式。")
        if result.stat().st_size == 0 or not first_video_packet(probe, result):
            raise ValueError("FFmpeg 返回了空片段。")
        os.rename(result, target)  # Same volume. On Windows this refuses overwrite.

