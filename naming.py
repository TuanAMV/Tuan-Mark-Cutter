"""Title, episode, tags and output filenames for PotPlayer bookmark exports."""
import datetime
import re

from guessit import guessit

ABBREVIATIONS = dict(p="psyche", d="dance", dr="drama", f="fun", s="sexy",
                     l="live", r="romance", a="action", k="kiss", h="horror")
# 需要排除的数字（分辨率、年份等）
EXCLUDED_NUMBERS = {480, 720, 1080, 2160, 4320}


def parse_episode_info(filename):
    """
    解析剧集信息（移植自 VideoNameParser）

    优先级：
    1. guessit 解析
    2. 正则回退链：
       - SxxExx / Season / Episode
       - OP/ED/NCOP/NCED
       - OVA/OAD/SP/Special
       - Movie/Film
       - PV/MV/Trailer/CM
       - 独立数字
       - 保底 PV+时间戳
    """
    # ========== 第零优先级：OP/ED 完整检测（优先于 guessit） ==========

    oped_result = None

    # ① S数字+OP/ED 紧凑格式，带数字+可选字母后缀（如 S2OP1A → S02OP1A, S1NCED2 → S01NCED2）
    s_oped = re.search(r'(?<![A-Za-z])S(\d+)((?:NC)?(?:OP|ED))(\d+[A-Za-z]*)', filename, re.IGNORECASE)
    if s_oped:
        season = int(s_oped.group(1))
        type_ = s_oped.group(2).upper()
        suffix = s_oped.group(3)
        return f"S{season:02d}{type_}{suffix}"

    # ① S数字+OP/ED 紧凑格式，无后缀（如 S2OP → S02OP）
    s_oped = re.search(r'(?<![A-Za-z])S(\d+)((?:NC)?(?:OP|ED))(?![A-Za-z0-9])', filename, re.IGNORECASE)
    if s_oped:
        season = int(s_oped.group(1))
        type_ = s_oped.group(2).upper()
        return f"S{season:02d}{type_}"

    # ② OP/ED/NCOP/NCED 带数字+可选字母后缀（如 OP1A, NCED2B）
    oped_match = re.search(r'(?<![A-Za-z])(NC)?(OP|ED)(\d+[A-Za-z]*)', filename, re.IGNORECASE)
    if oped_match:
        nc = (oped_match.group(1) or '').upper()
        type_ = oped_match.group(2).upper()
        suffix = oped_match.group(3)
        oped_result = f"{nc}{type_}{suffix}"

    # ③ 纯 OP/ED/NCOP/NCED（无后缀）
    if not oped_result:
        oped_match = re.search(r'(?<![A-Za-z])(NC)?(OP|ED)(?![A-Za-z0-9])', filename, re.IGNORECASE)
        if oped_match:
            nc = (oped_match.group(1) or '').upper()
            type_ = oped_match.group(2).upper()
            oped_result = f"{nc}{type_}"

    # ④ Opening/Ending 全拼
    if not oped_result:
        if re.search(r'\bOpening\b', filename, re.IGNORECASE):
            oped_result = "OP"
        elif re.search(r'\bEnding\b', filename, re.IGNORECASE):
            oped_result = "ED"

    # 如果检测到 OP/ED，尝试拼接 season 信息
    if oped_result:
        season_match = re.search(r'(?:S|Season)[\s_\-]*(\d+)', filename, re.IGNORECASE)
        if season_match:
            season = int(season_match.group(1))
            return f"S{season:02d}{oped_result}"
        return oped_result

    # ========== 第一优先级：guessit ==========
    try:
        guess = guessit(filename)
        season = guess.get('season')
        episode = guess.get('episode')

        # 处理列表情况
        if isinstance(season, list):
            season = season[0]
        if isinstance(episode, list):
            episode = episode[0]

        if season is not None and episode is not None:
            return f"S{int(season):02d}E{int(episode):02d}"
        elif episode is not None:
            # 支持小数集数
            if isinstance(episode, float):
                return f"E{episode}"
            return f"E{int(episode):02d}"

    except Exception:
        pass

    # ========== 第二优先级：正则回退链 ==========

    # ① 标准剧集：SxxExx / Season / Episode
    season_match = re.search(r'(?:S|Season)[\s_\-]*(\d+)', filename, re.IGNORECASE)
    ep_match = re.search(r'(?:E|EP|Episode)[\s_\-]*(\d+)', filename, re.IGNORECASE)

    if season_match and ep_match:
        return f"S{int(season_match.group(1)):02d}E{int(ep_match.group(1)):02d}"
    if ep_match:
        return f"E{int(ep_match.group(1)):02d}"

    # ①b 小数集数（如 "- 12.5" → E12.5）
    decimal_ep = re.search(r'(?:^|[\s\-])(\d+\.\d+)(?:$|[\s\-])', filename)
    if decimal_ep:
        ep_val = decimal_ep.group(1)
        if season_match:
            return f"S{int(season_match.group(1)):02d}E{ep_val}"
        return f"E{ep_val}"

    # ①c S数字 [数字] 格式（如 S3 [01] → S03E01）
    s_bracket = re.search(r'[Ss](\d+)\s*\[(\d+)\]', filename)
    if s_bracket:
        return f"S{int(s_bracket.group(1)):02d}E{int(s_bracket.group(2)):02d}"

    # ①d S数字 分隔符 数字 格式（如 S1 - 01, S1_01 → S01E01）
    s_sep_ep = re.search(r'[Ss](\d+)[\s_\-]+(\d+)', filename)
    if s_sep_ep:
        ep_num = int(s_sep_ep.group(2))
        if ep_num not in EXCLUDED_NUMBERS and ep_num < 500:
            return f"S{int(s_sep_ep.group(1)):02d}E{ep_num:02d}"

    # ② OVA/OAD/SP/Special
    special = re.search(r'\b(OVA|OAD|SP|Special)[\s_\-]*(\d*)\b', filename, re.IGNORECASE)
    if special:
        type_ = "SP" if special.group(1).upper() == "SPECIAL" else special.group(1).upper()
        num = special.group(2) or ''
        return f"{type_}{num}"

    # ④ Movie/Film
    movie = re.search(r'\b(Movie|Film)[\s_\-]*(\d*)\b', filename, re.IGNORECASE)
    if movie:
        num = movie.group(2) or ''
        return f"Movie{num}"

    # ⑤ Music Video / PV/MV/Trailer/Preview/CM（PV/MV 类型加时间戳）
    music_video = re.search(r'\bMusic[\s_\-]*Video[\s_\-]*(\d*)\b', filename, re.IGNORECASE)
    if music_video:
        num = music_video.group(1) or ''
        if num:
            return f"MV{num}"
        return f"MV{datetime.datetime.now().strftime('%Y%m%d%H%M')}"

    pv = re.search(r'\b(PV|MV|Trailer|Preview|CM)(\d*)\b', filename, re.IGNORECASE)
    if pv:
        type_ = pv.group(1).upper()
        if type_ in ["TRAILER", "PREVIEW", "CM"]:
            type_ = "PV"
        if type_ in ["PV", "MV"]:
            return f"{type_}{datetime.datetime.now().strftime('%Y%m%d%H%M')}"

    # ⑥ 独立数字（如 "- 05", "[01]"）
    standalone = re.search(r'[\s\-_\[]+(\d{1,3})(?:[\s\-_\.\]\)]|$)', filename)
    if standalone:
        num = int(standalone.group(1))
        if num not in EXCLUDED_NUMBERS and num < 500:
            return f"E{num:02d}"

    # ⑦ 保底：PV+时间戳
    return f"PV{datetime.datetime.now().strftime('%Y%m%d%H%M')}"


def parse_title(filename):
    """
    解析剧名（移植自 VideoNameParser）

    优先级：
    1. 特殊括号提取（《》『』""）
    2. guessit.title
    3. 正则清理文件名
    """
    # ========== 第一优先级：特殊括号 ==========
    special_title = extract_title_with_special_brackets(filename)
    if special_title:
        return special_title

    # ========== 第二优先级：guessit ==========
    title = None
    try:
        guess = guessit(filename)
        guessit_title = guess.get('title')
        if guessit_title and isinstance(guessit_title, str):
            title = guessit_title
    except Exception:
        pass

    # ========== 第三优先级：清理文件名 ==========
    if not title:
        title = filename

    # 移除方括号内容（如 [Judas], [1080p]）
    title = re.sub(r'\[.*?\]', '', title).strip()

    # 移除剧集信息
    title = re.sub(r'[\s\-_]*\bS\d+E\d+(?:v\d+)?\b', '', title, flags=re.IGNORECASE).strip()
    title = re.sub(r'[\s\-_]*\bS[\s_\-]*\d+\b', '', title, flags=re.IGNORECASE).strip()
    title = re.sub(r'[\s\-_]*\bE[\s_\-]*\d+\b', '', title, flags=re.IGNORECASE).strip()
    title = re.sub(r'[\s\-_]*\bEP[\s_\-]*\d+\b', '', title, flags=re.IGNORECASE).strip()
    title = re.sub(r'[\s\-_]*\bSeason[\s_\-]*\d+\b', '', title, flags=re.IGNORECASE).strip()
    title = re.sub(r'[\s\-_]*\bEpisode[\s_\-]*\d+\b', '', title, flags=re.IGNORECASE).strip()
    # 移除 OP/ED/NCOP/NCED
    title = re.sub(r'[\s\-_]*\b(?:NC)?(?:OP|ED)\d*\b', '', title, flags=re.IGNORECASE).strip()
    # 移除 Opening/Ending
    title = re.sub(r'[\s\-_]*\bOpening\b[\s\-_]*\bTheme\b', '', title, flags=re.IGNORECASE).strip()
    title = re.sub(r'[\s\-_]*\bEnding\b[\s\-_]*\bTheme\b', '', title, flags=re.IGNORECASE).strip()
    title = re.sub(r'[\s\-_]*\bOpening\b', '', title, flags=re.IGNORECASE).strip()
    title = re.sub(r'[\s\-_]*\bEnding\b', '', title, flags=re.IGNORECASE).strip()
    # 移除 OVA/OAD/SP/Special
    title = re.sub(r'[\s\-_]*\bSpecial[\s_\-]*\d*\b', '', title, flags=re.IGNORECASE).strip()
    title = re.sub(r'[\s\-_]*\b(?:OVA|OAD|SP)[\s_\-]*\d*\b', '', title, flags=re.IGNORECASE).strip()
    # 移除 Film
    title = re.sub(r'[\s\-_]*\bFilm[\s_\-]*\d*\b', '', title, flags=re.IGNORECASE).strip()
    # 移除 PV/MV/Trailer/CM
    title = re.sub(r'[\s\-_]*\b(?:PV|MV|Trailer|Preview|CM)\d*\b', '', title, flags=re.IGNORECASE).strip()
    # 移除独立数字
    title = re.sub(r'[\s\-_]+\d{1,3}(?=[\s\-_\.]|$)', '', title).strip()

    # 移除编码信息
    title = re.sub(r'\b(?:x26[45]|HEVC|H\.?264|AVC|10bit|Hi10P)\b', '', title, flags=re.IGNORECASE).strip()
    title = re.sub(r'\b(?:FLAC|AAC|AC3|DTS|MP3|Opus)\b', '', title, flags=re.IGNORECASE).strip()
    title = re.sub(r'\b(?:1080p|720p|480p|2160p|4K|BD|BluRay|WEB-DL|HDR)\b', '', title, flags=re.IGNORECASE).strip()

    # 移除年份
    title = re.sub(r'\s*[\(\[]\d{4}[\)\]]', '', title).strip()

    # 清理多余的分隔符
    title = re.sub(r'[\s\-_]+', ' ', title).strip()
    title = re.sub(r'^[\s\-_]+|[\s\-_]+$', '', title).strip()

    if not title:
        title = filename

    return title


def extract_title_with_special_brackets(filename):
    """提取特殊括号内的剧名"""
    special_bracket_patterns = [
        r'^"(.+?)"',
        r'^《(.+?)》',
        r'^『(.+?)』',
    ]

    for pattern in special_bracket_patterns:
        match = re.search(pattern, filename)
        if match:
            return match.group(1)

    return None


def expand_tags(text):
    text = text.strip()
    if text in ("标签1", "标签2"):
        return ""
    tags = (item.strip() for item in re.split(r"[，,]", text))
    return "_".join(ABBREVIATIONS.get(tag, tag) for tag in tags if tag)


def output_filename(video, start_ms, title, episode, tag1, tag2):
    seconds, ms = divmod(start_ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    timestamp = f"{hours * 10000 + minutes * 100 + seconds}.{ms:03d}"
    title, episode = title.strip(), episode.strip()
    parts = ("" if title == "作品名" else title,
             "" if episode == "集数/特征" else episode,
             expand_tags(tag1), expand_tags(tag2), timestamp)
    name = "_".join(part for part in parts if part)
    return re.sub(r'[<>:"/\\|?*]', "", name) + video.suffix
