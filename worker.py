"""No UI. A native PotPlayer child page starts one job and reads its reply."""
import sys
from pathlib import Path

from potplayer_bookmarks import playing_file
from vid_cut_8 import SimpleVideoCutter
from vid_cut_potplayer import BookmarkCutter
from render import COPY_FORMATS, PRECISE_FORMATS, VIDEO_DEFAULTS, render


class Value:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


def clean(value):
    return str(value).replace("\r", " ").replace("\n", " ")


def run(player, request):
    args = request.read_text(encoding="utf-16").splitlines()
    if args[0] == "read":
        video = Path(args[1])
        parser = SimpleVideoCutter.__new__(SimpleVideoCutter)
        episode = parser._parse_episode_info(video.stem)
        title = parser._parse_title(video.stem, episode)
        return [video, title, episode]
    _, source, start, end, folder, mode, fmt, width, height, fps, *fields = args
    if len(fields) not in (4, 8) or not folder:
        raise ValueError("请选择输出目录。")
    video = Path(source)
    if playing_file(player) != video:
        raise ValueError("播放文件已切换，请重新读取书签。")
    model = BookmarkCutter.__new__(BookmarkCutter)
    model.video_path = Value(source)
    model.abbreviations = SimpleVideoCutter.ABBREVIATIONS
    model.box1_var, model.box2_var, model.box3_var, model.box4_var = map(Value, fields[:4])
    name = model.generate_output_filename(int(start))
    if mode not in ("copy", "precise") or fmt not in (COPY_FORMATS if mode == "copy" else PRECISE_FORMATS):
        raise ValueError("不支持的模式或输出格式。")
    target = Path(folder) / (name if fmt == "source" else Path(name).with_suffix("." + fmt).name)
    if target.exists():
        raise ValueError(f"已存在 {name}，请修改命名或输出目录。")
    ffmpeg = Path(sys.executable).with_name("ffmpeg.exe")
    if not ffmpeg.is_file():
        raise ValueError("插件缺少随附的 ffmpeg.exe，请重新安装。")
    render(ffmpeg, video, target, int(start), int(end), mode, (width, height, fps),
           fields[4:] or VIDEO_DEFAULTS)
    return [target]


if __name__ == "__main__":
    request = Path(sys.argv[2])
    try:
        result = ["ok", *run(int(sys.argv[1]), request)]
    except Exception as exc:
        result = ["error", str(exc)]
    request.with_suffix(".reply").write_text("\n".join(map(clean, result)) + "\n", encoding="utf-16", newline="\n")

