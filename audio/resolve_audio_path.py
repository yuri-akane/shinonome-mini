import os

from helpers.config import get_filename_variants, normalize_filename_chars

def _is_safe_audio_path(base_path: str, base_real: str, target_path: str) -> bool:
    """シンボリックリンクの拒否および base_real 配下であることの境界検証を行う。"""
    try:
        if os.path.islink(target_path):
            return False
        rel = os.path.relpath(target_path, base_path)
        if rel == '..' or rel.startswith('..' + os.sep) or os.path.isabs(rel):
            return False
        cur = base_path
        for part in PurePosixPath(rel.replace('\\', '/')).parts:
            if part in ('', '.'):
                continue
            cur = os.path.join(cur, part)
            if os.path.islink(cur):
                return False
        target_real = os.path.realpath(target_path)
        return os.path.commonpath([base_real, target_real]) == base_real
    except (ValueError, OSError):
        return False


def resolve_audio_path(base_path: str, relative_file_name: str) -> str | None:
    """
    指定されたベースパスと相対ファイル名から実際の音源ファイルパスを解決する。
    - パス区切り (\\) を / に統一
    - 特殊文字（波ダッシュ、ダッシュ、マイナス記号等）の表記揺れバリエーション検索
    - 拡張子フォールバック順 (.wav -> .ogg -> .flac -> .mp3 -> 元の拡張子)
    - ディレクトリ内スキャンによる文字正規化・大文字小文字無視曖昧一致
    - シンボリックリンク解決後のベースディレクトリ境界チェック
    """
    relative_file_name = sanitize_wav_path(relative_file_name)
    if not relative_file_name:
        return None

    base_real = os.path.realpath(base_path)
    rel_path = relative_file_name.replace('\\', '/')
    full_target = os.path.join(base_path, rel_path)

    dir_name, base_name = os.path.split(full_target)
    stem, ext = os.path.splitext(base_name)

    # 試行する拡張子の優先順位 (.wav -> .ogg -> .flac -> .mp3 -> 元の拡張子)
    candidate_exts = ['.wav', '.ogg', '.flac', '.mp3']
    if ext and ext.lower() not in candidate_exts:
        candidate_exts.append(ext.lower())

    # 1. 互換文字バリエーション (波ダッシュ、ダッシュ、マイナス記号等)
    stem_variants = get_filename_variants(stem)

    # 1-A. 直接存在判定
    for e in candidate_exts:
        ext_patterns = [e, e.upper()] if e.islower() else [e, e.lower()]
        for st in stem_variants:
            for ep in ext_patterns:
                cand_path = os.path.join(dir_name, st + ep)
                if os.path.exists(cand_path) and _is_safe_audio_path(base_path, base_real, cand_path):
                    return cand_path

    # 2. ディレクトリ内スキャンによるフォールバック
    if os.path.isdir(dir_name) and _is_safe_audio_path(base_path, base_real, dir_name):
        try:
            files_in_dir = os.listdir(dir_name)
        except OSError:
            files_in_dir = []

        norm_target_stem = normalize_filename_chars(stem).lower()
        norm_candidate_exts = [e.lower() for e in candidate_exts]

        for target_ext in norm_candidate_exts:
            for real_fname in files_in_dir:
                real_stem, real_ext = os.path.splitext(real_fname)
                if normalize_filename_chars(real_stem).lower() == norm_target_stem and real_ext.lower() == target_ext:
                    cand_path = os.path.join(dir_name, real_fname)
                    if _is_safe_audio_path(base_path, base_real, cand_path):
                        return cand_path

    return None

import re
from pathlib import PurePosixPath

# Regular expression to detect Windows invalid filename characters.
_INVALID_CHARS_RE = re.compile(r'[<>:"|?*]')

# Allowed audio file extensions (lower‑case).
_ALLOWED_EXTENSIONS = {'.wav', '.ogg', '.mp3', '.flac'}

_MAX_PATH_LENGTH = 250

from helpers.sanitizer import has_nfkc_traversal, has_suspicious_chars


"""
Utility for sanitizing WAV paths referenced in BMS files.

1. Normalise slashes (`\\` → `/`) and strip surrounding whitespace.
1a. Reject paths containing suspicious Unicode characters (control chars,
    zero‑width spaces, bidirectional controls, BOM).
1b. Apply NFKC normalisation to a copy of the path and reject it if `..`
    or path separators appear after normalisation (Unicode disguise check).
2. Reject absolute paths (starting with '/' or containing a drive letter).
3. Resolve `.` segments and reject any `..` segment that would escape
   the base directory.
4. Ensure the path contains only allowed characters:
   - No Windows invalid filename characters: `< > : " | ? *`
5. Enforce a whitelist of audio extensions: `.wav`, `.ogg`, `.mp3`,
   `.flac` (case‑insensitive).
6. Limit total length to 255->250 characters (common filesystem limit).
"""
def sanitize_wav_path(raw_path: str) -> str | None:
    """Sanitize a raw WAV path extracted from a BMS file."""
    if not isinstance(raw_path, str):
        return None

    # 1. Normalise slashes and strip whitespace.
    path = raw_path.replace('\\', '/').strip()

    # Empty string after stripping is invalid.
    if not path:
        return None

    # 1a. Reject suspicious Unicode characters.
    #     These include control characters, zero‑width spaces, bidirectional
    #     control/isolate characters, and BOM — none of which have a legitimate
    #     use in a file path and could be used to obscure malicious content.
    if has_suspicious_chars(path):
        return None

    # 1b. NFKC traversal check.
    #     Apply Unicode NFKC normalisation to a *copy* of the path and verify
    #     that no `..` or path‑separator characters appear after normalisation.
    #     This catches tricks such as using FULLWIDTH FULL STOPs (U+FF0E) or
    #     FULLWIDTH SOLIDUS (U+FF0F) to disguise traversal sequences.
    #     The original `path` is NOT modified so that the actual filename on
    #     disk (which may use non‑ASCII characters) can still be found.
    if has_nfkc_traversal(path):
        return None

    # 2. Reject absolute paths.
    #   - Unix absolute: starts with '/'
    #   - Windows drive letter: contains ':' before any slash
    if path.startswith('/') or re.match(r'^[A-Za-z]:', path):
        return None

    # 3. Resolve '.' segments and reject '..'.
    parts = []
    for part in PurePosixPath(path).parts:
        if part == '' or part == '.':
            continue
        if part == '..':
            # Attempting to escape the base directory.
            return None
        parts.append(part)

    if not parts:
        # Path resolved to empty (e.g., only '.' segments).
        return None

    sanitized = PurePosixPath(*parts).as_posix()

    # 4. Check for invalid characters in each component.
    for part in sanitized.split('/'):
        if _INVALID_CHARS_RE.search(part):
            return None

    # 5. Enforce allowed extensions (allow empty suffix for fallback search).
    ext = PurePosixPath(sanitized).suffix.lower()
    if ext and ext not in _ALLOWED_EXTENSIONS:
        return None

    # 6. Length check (total path length).
    if len(sanitized) > _MAX_PATH_LENGTH:
        return None

    return sanitized
