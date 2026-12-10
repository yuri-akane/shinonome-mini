import json
import os
import re

from typing import Any, Optional
from constants import get_channel_to_lane_map
from helpers.sanitizer import safe_float, safe_int
from player.mine import is_mine_channel, decode_mine_damage, decode_mine_damage_numeric
from parser.mode_detector import detect_mode_from_bmson
from parser.util import (
    MAX_CHART_FILE_SIZE,
    build_timeline,
    calculate_event_times,
    filter_duplicate_01_events,
    get_event_priority,
    resolve_ln_partners,
    validate_chart_file,
)

_MAX_MEASURES = 50_000        # 小節数の上限（メモリ枯渇 DoS 対策）
_MAX_BEAT = _MAX_MEASURES * 4 # 許容する最大 beat (200,000 beat)
_MAX_LINES = _MAX_MEASURES    # lines 配列の最大受け入れ件数

# JSONファイルサイズの上限（デフォルト 20MB: 通常のbmsonは数MB以下）
_MAX_JSON_FILE_SIZE = MAX_CHART_FILE_SIZE

class BmsonParser:
    def __init__(self):
        pass

    def _add_measure_lines(
        self,
        events: list[dict[str, Any]],
        max_beat: float,
        lines_data: Optional[list[dict[str, Any]]] = None,
        resolution: int = 480
    ) -> None:
        """bmson用の小節線追加処理"""
        if lines_data is not None:
            if not isinstance(lines_data, list):
                return
            # bmson specification: lines 配列が定義されている場合はその指定位置のみ使用
            # lines の最大件数を _MAX_LINES に制限し、有効な y のみ追加
            for idx, line in enumerate(lines_data[:_MAX_LINES]):
                if isinstance(line, dict) and "y" in line:
                    y_val = safe_float(line["y"], min_val=0.0)
                    if y_val is not None:
                        beat = y_val / resolution
                        if beat <= _MAX_BEAT:
                            events.append({
                                "beat": beat,
                                "time": 0.0,
                                "channel": "measure_line",
                                "measure_idx": idx,
                            })
        else:
            # lines が省略されている場合は 4拍間隔で max_beat まで自動生成
            clamped_max_beat = min(max_beat, float(_MAX_BEAT))
            num_measures = min(int(clamped_max_beat / 4.0) + 2, _MAX_MEASURES)
            for idx in range(num_measures):
                m_start_beat = idx * 4.0
                if m_start_beat > clamped_max_beat:
                    break
                events.append({
                    "beat": m_start_beat,
                    "time": 0.0,
                    "channel": "measure_line",
                    "measure_idx": idx,
                })

    def parse(self, file_path: str, filter_duplicate_01: bool = True) -> dict:
        """bmsonファイルをパースして内部形式に変換する"""
        validate_chart_file(file_path, max_size=_MAX_JSON_FILE_SIZE, label="bmson")

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            raise ValueError(f"Failed to parse bmson JSON: {e}") from e
        except OSError as e:
            raise OSError(f"Failed to read bmson file: {e}") from e

        if not isinstance(data, dict):
            raise ValueError(f"Invalid bmson root structure: expected dict, got {type(data).__name__}")

        # 抽出する基本情報
        info_data = data.get('info', {})
        if not isinstance(info_data, dict):
            info_data = {}
        resolution = safe_int(info_data.get('resolution', 480), min_val=1, default=480)

        ext_is_pms = file_path.lower().endswith('.pms')
        raw_mode_hint = str(info_data.get('mode_hint', '')).lower().strip()

        sound_channels_raw = data.get('sound_channels', [])
        sound_channels = sound_channels_raw if isinstance(sound_channels_raw, list) else []
        mine_channels_raw = data.get('mine_channels', [])
        mine_channels_data = mine_channels_raw if isinstance(mine_channels_raw, list) else []

        used_x = set()
        for channel in sound_channels:
            if not isinstance(channel, dict):
                continue
            notes = channel.get('notes', [])
            if not isinstance(notes, list):
                continue
            for note in notes:
                if not isinstance(note, dict):
                    continue
                x = note.get('x')
                if isinstance(x, (int, float, str)) and not isinstance(x, bool):
                    used_x.add(x)
        for mine_ch in mine_channels_data:
            if not isinstance(mine_ch, dict):
                continue
            notes = mine_ch.get('notes', [])
            if not isinstance(notes, list):
                continue
            for note in notes:
                if not isinstance(note, dict):
                    continue
                x = note.get('x')
                if isinstance(x, (int, float, str)) and not isinstance(x, bool):
                    used_x.add(x)

        detected_mode = detect_mode_from_bmson(raw_mode_hint, used_x, ext_is_pms)

        raw_bpm = info_data.get('init_bpm', info_data.get('bpm', 130.0))
        init_bpm = safe_float(raw_bpm, default=130.0)
        if init_bpm is None:
            init_bpm = 130.0

        song_info = {
            'title': info_data.get('title', '___'),
            'artist': info_data.get('artist', '___'),
            'bpm': init_bpm,
            'rank': info_data.get('judge_rank', 3),
            'total': info_data.get('total', None),
            'bpm_table': {},
            'stop_table': {},
            'lnobj': None,
            'lntype': 1,
            'lnmode': info_data.get('lnmode', 1),
            'mode': detected_mode,
            'player_mode': 'DP' if detected_mode in ('10K', '14K') else 'SP'
        }

        # Handle rank conversion if bmson judge_rank is specified in standard 100/etc scale
        jr_val = safe_float(song_info.get('rank'), default=3.0)
        song_info['rank'] = jr_val if jr_val is not None else 3
        if song_info['rank'] >= 5:
            jr = song_info['rank']
            if jr >= 120:
                song_info['rank'] = 4  # VERY EASY
            elif jr >= 100:
                song_info['rank'] = 3  # EASY
            elif jr >= 80:
                song_info['rank'] = 2  # NORMAL
            elif jr >= 50:
                song_info['rank'] = 1  # HARD
            else:
                song_info['rank'] = 0  # VERY HARD

        wav_table = {}
        events = []

        # Mapping from bmson x-lane values to BMS channels
        if detected_mode == '4K':
            X_TO_CHANNEL_NORMAL = {
                1: "11", 2: "12", 3: "14", 4: "15"
            }
            X_TO_CHANNEL_LN = {
                1: "51", 2: "52", 3: "54", 4: "55"
            }
        elif detected_mode == '6K':
            X_TO_CHANNEL_NORMAL = {
                1: "11", 2: "12", 3: "13", 4: "15", 5: "18", 6: "19"
            }
            X_TO_CHANNEL_LN = {
                1: "51", 2: "52", 3: "53", 4: "55", 5: "58", 6: "59"
            }
        elif detected_mode == '9K':
            X_TO_CHANNEL_NORMAL = {
                1: "11", 2: "12", 3: "13", 4: "14", 5: "15", 6: "22", 7: "23", 8: "24", 9: "25"
            }
            X_TO_CHANNEL_LN = {
                1: "51", 2: "52", 3: "53", 4: "54", 5: "55", 6: "62", 7: "63", 8: "64", 9: "65"
            }
        else:
            X_TO_CHANNEL_NORMAL = {
                1: "11", 2: "12", 3: "13", 4: "14", 5: "15", 6: "18", 7: "19", 8: "16",
                9: "21", 10: "22", 11: "23", 12: "24", 13: "25", 14: "28", 15: "29", 16: "26"
            }
            X_TO_CHANNEL_LN = {
                1: "51", 2: "52", 3: "53", 4: "54", 5: "55", 6: "58", 7: "59", 8: "56",
                9: "61", 10: "62", 11: "63", 12: "64", 13: "65", 14: "68", 15: "69", 16: "66"
            }

        polyphony_table = {}

        # 音源とイベントの抽出
        for channel in sound_channels:
            if not isinstance(channel, dict):
                continue
            name = channel.get('name', '')
            if not isinstance(name, str) or not name:
                continue
            # Store in wav_table: map the file name to itself
            # We normalize backslashes to forward slashes
            name_norm = name.replace('\\', '/')
            wav_table[name_norm] = name_norm
            
            # polyphony があればパースし、なければデフォルト 1
            polyphony = channel.get('polyphony', 1)
            polyphony_table[name_norm] = safe_int(polyphony, min_val=1, default=1)

            notes = channel.get('notes', [])
            if not isinstance(notes, list):
                continue
            for note in notes:
                if not isinstance(note, dict):
                    continue
                y = note.get('y', 0)
                l = note.get('l', 0)
                x = note.get('x', 0)
                c = note.get('c', False)
                y = safe_float(y, min_val=0.0)
                if y is None:
                    continue
                l = safe_float(l, min_val=0.0, default=0.0)
                beat = y / resolution
                if beat > _MAX_BEAT:
                    continue
                sound_id_to_play = None if c else name_norm

                if x in X_TO_CHANNEL_NORMAL:
                    if l > 0:
                        # Long Note: generate start and end events
                        ch = X_TO_CHANNEL_LN[x]
                        end_beat = (y + l) / resolution
                        if end_beat > _MAX_BEAT:
                            end_beat = float(_MAX_BEAT)
                        events.append({
                            'beat': beat,
                            'time': 0.0,
                            'sound_id': sound_id_to_play,
                            'channel': ch,
                            'ln_state': 'start'
                        })
                        events.append({
                            'beat': end_beat,
                            'time': 0.0,
                            'sound_id': sound_id_to_play,
                            'channel': ch,
                            'ln_state': 'end'
                        })
                    else:
                        ch = X_TO_CHANNEL_NORMAL[x]
                        events.append({
                            'beat': beat,
                            'time': 0.0,
                            'sound_id': sound_id_to_play,
                            'channel': ch
                        })
                else:
                    # BGM note (or key sound not played in any lane)
                    events.append({
                        'beat': beat,
                        'time': 0.0,
                        'sound_id': sound_id_to_play,
                        'channel': '01'
                    })

        # mine_channels の抽出 (bmson 独自拡張: beatoraja 等で対応)
        for mine_ch in mine_channels_data:
            if not isinstance(mine_ch, dict):
                continue
            name = mine_ch.get('name', '')
            # 爆発音ファイルがあれば wav_table に登録する
            explosion_sound = None
            if isinstance(name, str) and name:
                name_norm = name.replace('\\', '/')
                wav_table[name_norm] = name_norm
                explosion_sound = name_norm

            notes = mine_ch.get('notes', [])
            if not isinstance(notes, list):
                continue
            for note in notes:
                if not isinstance(note, dict):
                    continue
                y = note.get('y', 0)
                x = note.get('x', 0)
                damage = note.get('damage', 0)
                y = safe_float(y, min_val=0.0)
                if y is None:
                    continue
                beat = y / resolution
                if beat > _MAX_BEAT:
                    continue

                if x in X_TO_CHANNEL_NORMAL:
                    ch = X_TO_CHANNEL_NORMAL[x]  # 通常チャンネルでレーンを引く
                    events.append({
                        'beat': beat,
                        'time': 0.0,
                        'sound_id': explosion_sound,  # 爆発音 (None でも可)
                        'channel': ch,
                        'is_mine': True,
                        'mine_damage': decode_mine_damage_numeric(damage),
                    })

        # Add BPM changes
        bpm_events_raw = data.get('bpm_events', [])
        for bpm_ev in (bpm_events_raw if isinstance(bpm_events_raw, list) else []):
            if not isinstance(bpm_ev, dict):
                continue
            y = bpm_ev.get('y', 0)
            bpm_val = bpm_ev.get('bpm')
            y = safe_float(y, min_val=0.0)
            bpm_val = safe_float(bpm_val)  # 負BPM可、NaN/inf のみ弾く
            if y is not None and bpm_val is not None:
                beat = y / resolution
                if beat <= _MAX_BEAT:
                    events.append({
                        'beat': beat,
                        'time': 0.0,
                        'channel': '03',
                        'bpm': bpm_val
                    })

        # Add STOP events
        stop_events_raw = data.get('stop_events', [])
        for stop_ev in (stop_events_raw if isinstance(stop_events_raw, list) else []):
            if not isinstance(stop_ev, dict):
                continue
            y = stop_ev.get('y', 0)
            duration = stop_ev.get('duration', 0)
            y = safe_float(y, min_val=0.0)
            duration = safe_float(duration, min_val=0.0)
            if y is not None and duration is not None and duration > 0:
                beat = y / resolution
                if beat <= _MAX_BEAT:
                    stop_val = 48.0 * duration / resolution
                    events.append({
                        'beat': beat,
                        'time': 0.0,
                        'channel': '09',
                        'stop': stop_val
                    })

        # Add SCROLL events
        scroll_events_raw = data.get('scroll_events', [])
        for scroll_ev in (scroll_events_raw if isinstance(scroll_events_raw, list) else []):
            if not isinstance(scroll_ev, dict):
                continue
            y = scroll_ev.get('y', 0)
            y = safe_float(y, min_val=0.0)
            if y is not None:
                beat = y / resolution
                if beat <= _MAX_BEAT:
                    rate_val = safe_float(scroll_ev.get('rate', 1.0), min_val=0.0, default=1.0)
                    events.append({
                        'beat': beat,
                        'time': 0.0,
                        'channel': 'SC',
                        'scroll': rate_val
                    })

        # Add visual measure lines at the start of each measure
        max_beat = max((ev['beat'] for ev in events), default=0.0)
        self._add_measure_lines(events, max_beat, data.get('lines'), resolution)

        # 01ch の重複除去
        if filter_duplicate_01:
            events = filter_duplicate_01_events(events)
        # Sort events by beat and priority
        events.sort(key=lambda x: (x['beat'], get_event_priority(x)))

        # 時系列順（beat順）にBPM変化とSTOPコマンドを適用しながら累積経過時間を計算する。
        calculate_event_times(events, song_info['bpm'])

        # Resolve LN partners
        resolve_ln_partners(events)

        # bmson の total は相対値（デフォルト = 100）。
        # 未設定(None)や不正値（NaN/Inf/非数値）のときはデフォルト値 100.0 にフォールバックする。
        # total = 0 は「ゲージ増加なし」を表す有効な値なので推定で上書きしない。
        # total < 0 は仕様上「絶対値を取る」。
        total_val = safe_float(song_info.get('total'), default=100.0)
        if total_val is None:
            total_val = 100.0
        elif total_val < 0:
            total_val = abs(total_val)
        song_info['total'] = total_val

        measures_multiplier = [1.0] * min(int(max_beat / 4.0) + 100, _MAX_MEASURES)
        timeline = build_timeline(song_info, events, measures_multiplier)

        # Channel to lane mapping
        channel_to_lane = get_channel_to_lane_map(song_info['mode'], 'left')

        return {
            'info': song_info,
            'wav_table': wav_table,
            'polyphony_table': polyphony_table,
            'events': events,
            'base_path': os.path.dirname(file_path),
            'timeline': timeline,
            'channel_to_lane': channel_to_lane
        }
