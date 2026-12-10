import curses
import bisect
from ui.base import BaseRenderer, lane_info

class MwRenderer(BaseRenderer):
    """MixWaver Mode (Horizontal 2-Pane Alternating Scanning) Renderer.
    ui/mw.py - MixWaver Mode (Horizontal Play Mode) Renderer with 2-Pane Alternating Scanning

    MixWaver (MW) mode renders two horizontal panes (Upper Pane & Lower Pane).
    The scanning judgement line sweeps across Upper Pane (Measure N), then moves to
    Lower Pane (Measure N+1), wrapping back to Upper Pane (Measure N+2) seamlessly.
    """

    def __init__(self, mode: str, judgement_y_config: int = 12, lane_x: int = 8, start_y: int = 3):
        super().__init__(mode, judgement_y_config, lane_x, start_y)
        self.last_judge_x = self.lane_x
        self.frozen_active_pane: str | None = None  # 'upper' or 'lower'。None=通常モード
        self.frozen_judge_x: int = self.lane_x      # ギミック突入時の judge_x を凍結
        self.frozen_start_height_upper: float = 0.0 # ギミック突入時のUpperウィンドウ開始高さ
        self.frozen_start_height_lower: float = 0.0 # ギミック突入時のLowerウィンドウ開始高さ
        self.frozen_height: float = 0.0             # ギミック突入時の基準累積高さ
        self.visual_height_offset: float = 0.0      # ギミック終了後の表示高さ補正量
        self.last_current_height: float = 0.0       # 前フレームのheight位置（速度検出用）
        self.last_time_sec: float | None = None     # 前フレームの時刻
        self.last_active_pane: str = 'upper'        # 前フレームの正常active_pane（凍結先決定用）
        self.last_start_height_upper: float = 0.0   # 前フレームのUpperウィンドウ開始高さ
        self.last_start_height_lower: float = 0.0   # 前フレームのLowerウィンドウ開始高さ
        self.last_bpm_sign: int = 1                 # 前フレームのBPM符号 (+1 or -1)


    def _render_pane(self, stdscr, pane_title: str, start_y: int, start_height: float, heights_per_window: float,
                     height_width: float, track_width: int, is_active: bool, current_height: float, current_time: float,
                     events: list, event_index: int, player, lane_chars, opts, max_y: int, max_x: int,
                     key_names: list = None, use_fixed_judge: bool = False,
                     flipbook_partner_pane: bool = False, partner_offset_heights: float = 0.0,
                     visual_height_offset: float = 0.0, is_reverse_bpm: bool = False,
                     rendered_events: set = None):

        end_height = start_height + heights_per_window
        dp_offset = 1 if (self.is_dp and self.half > 0) else 0

        # Draw Pane Title Header & Top Border (横幅100%)
        border_title = f"[ {pane_title} ]"
        full_width = max(10, max_x - 1)
        border_dashes = max(0, full_width - len(border_title) - 4)
        border_str = f"+--{border_title}" + "-" * border_dashes + "+"
        top_attr = curses.A_BOLD if is_active else curses.A_DIM
        self.safe_addstr(stdscr, start_y, 0, border_str, top_attr)

        # 背景は空欄（スペース）で初期化し、リガチャ/字詰めによるセル幅ズレを防ぐ
        track_line = " " * track_width

        # Draw Lanes, Labels, and Track Background
        for idx in range(self.lane_count):
            offset = 1 if (self.is_dp and self.half > 0 and idx >= self.half) else 0
            row_y = start_y + 1 + idx + offset
            if row_y >= max_y - 2:
                break

            label = (key_names[idx] if (key_names and idx < len(key_names)) else f"[L{idx}]")
            is_key_active = self.is_key_active(player, idx, current_time)
            label_attr = curses.A_REVERSE if is_key_active else (curses.A_BOLD if is_active else curses.A_NORMAL)
            self.safe_addstr(stdscr, row_y, 1, f"{label:^5s}", label_attr)

            self.safe_addstr(stdscr, row_y, self.lane_x, track_line, curses.A_NORMAL)

        # Draw DP Middle Separator (1Pと2Pの間の中間線)
        if self.is_dp and self.half > 0:
            mid_y = start_y + 1 + self.half
            if mid_y < max_y - 2:
                self.safe_addstr(stdscr, mid_y, 1, "[---]", curses.A_DIM)
                self.safe_addstr(stdscr, mid_y, self.lane_x, "-" * track_width, curses.A_DIM)

        bottom_y = start_y + 1 + self.lane_count + dp_offset
        bot_border = "+" + "-" * max(0, full_width - 2) + "+"
        if bottom_y < max_y - 1:
            self.safe_addstr(stdscr, bottom_y, 0, bot_border, curses.A_DIM)

        # 判定ラインX座標の決定（高速ギミック時は凍結座標、通常時は進行heightに応じた位置）
        if use_fixed_judge:
            judge_x = self.frozen_judge_x
        else:
            judge_rel_height = max(0.0, min(heights_per_window, current_height - start_height))
            if is_reverse_bpm:
                # 負BPM時は右端から左端へ進行
                judge_x = self.lane_x + track_width - 1 - int(round(judge_rel_height * height_width))
            else:
                # 正BPM時は左端から右端へ進行
                judge_x = self.lane_x + int(round(judge_rel_height * height_width))
            if is_active:
                self.last_judge_x = judge_x

        # Helper: heightからX座標を算出（is_reverse_bpm対応）
        def calc_x_from_disp_height(d_height: float) -> int:
            if is_reverse_bpm:
                return self.lane_x + track_width - 1 - int(round((d_height - start_height) * height_width))
            else:
                return self.lane_x + int(round((d_height - start_height) * height_width))

        # Helper: イベントの累積表示高さを取得（キャッシュを活用して高速化）
        def get_ev_height(ev: dict) -> float:
            h = ev.get('_mw_height')
            if h is None:
                if getattr(player, 'timeline', None):
                    h = player.timeline.get_height_at_beat(ev.get('beat', 0.0))
                else:
                    h = ev.get('beat', 0.0)
                ev['_mw_height'] = h
            return h

        # Draw Measure Lines
        show_m_lines = getattr(opts, 'show_measure_lines', True) if opts else True
        if show_m_lines:
            for i in range(event_index, len(events)):
                event = events[i]
                if event.get('channel') != 'measure_line':
                    continue

                ev_height = get_ev_height(event)
                if use_fixed_judge:
                    if ev_height < current_height - heights_per_window:
                        continue
                    if ev_height > current_height + heights_per_window * 2:
                        break
                    if flipbook_partner_pane:
                        m_x = self.lane_x + int(round((ev_height - current_height - partner_offset_heights) * height_width))
                    else:
                        m_x = judge_x + int(round((ev_height - current_height) * height_width))
                else:
                    disp_m_height = ev_height - visual_height_offset
                    # 左端セル (m_x == lane_x) に丸め込まれる直前の微小オフセットまで受け入れる
                    if disp_m_height < start_height - (0.5 / height_width):
                        continue
                    if disp_m_height >= end_height + 1.0:
                        break
                    raw_m_x = calc_x_from_disp_height(disp_m_height)
                    # 右端枠外 (raw_m_x >= lane_x + track_width) は右端に押し込まず次ペインに任せる
                    if not (self.lane_x <= raw_m_x < self.lane_x + track_width):
                        continue
                    m_x = raw_m_x

                if self.lane_x <= m_x < self.lane_x + track_width:
                    for idx in range(self.lane_count):
                        offset = 1 if (self.is_dp and self.half > 0 and idx >= self.half) else 0
                        row_y = start_y + 1 + idx + offset
                        if row_y < bottom_y and row_y < max_y - 1:
                            self.safe_addstr(stdscr, row_y, m_x, "|", curses.A_DIM)

        # Draw Long Notes (LN Bodies & Heads) — Foreground layer 1
        for i in range(event_index, len(events)):
            event = events[i]
            if event.get('ln_state') != 'end':
                continue
            if not self.is_note_visible(event, current_time):
                continue

            start_ev = event.get('ln_partner')
            if not start_ev:
                continue

            channel = event.get('channel')
            lane_idx = self.get_lane_index(channel, player) if channel else None
            if lane_idx is None or lane_idx >= self.lane_count:
                continue

            s_height = get_ev_height(start_ev)
            e_height = get_ev_height(event)

            if use_fixed_judge:
                if e_height < current_height - heights_per_window:
                    continue
                if s_height > current_height + heights_per_window * 2:
                    continue
            else:
                disp_s_height = s_height - visual_height_offset
                disp_e_height = e_height - visual_height_offset
                if disp_e_height < start_height or disp_s_height > end_height:
                    continue

            offset = 1 if (self.is_dp and self.half > 0 and lane_idx >= self.half) else 0
            row_y = start_y + 1 + lane_idx + offset
            if row_y >= bottom_y or row_y >= max_y - 1:
                continue

            if use_fixed_judge:
                if flipbook_partner_pane:
                    x_start_ln = self.lane_x + int(round((s_height - current_height - partner_offset_heights) * height_width))
                    x_end_ln   = self.lane_x + int(round((e_height - current_height - partner_offset_heights) * height_width))
                else:
                    x_start_ln = judge_x + int(round((s_height - current_height) * height_width))
                    x_end_ln   = judge_x + int(round((e_height - current_height) * height_width))
            else:
                disp_s_height = s_height - visual_height_offset
                disp_e_height = e_height - visual_height_offset
                if is_reverse_bpm:
                    x_start_ln = self.lane_x + track_width - 1 - int(round(max(0.0, disp_s_height - start_height) * height_width))
                    x_end_ln   = self.lane_x + track_width - 1 - int(round(min(heights_per_window, disp_e_height - start_height) * height_width))
                else:
                    x_start_ln = self.lane_x + int(round(max(0.0, disp_s_height - start_height) * height_width))
                    x_end_ln   = self.lane_x + int(round(min(heights_per_window, disp_e_height - start_height) * height_width))

            x_start_ln = max(self.lane_x, min(x_start_ln, self.lane_x + track_width - 1))
            x_end_ln   = max(self.lane_x, min(x_end_ln, self.lane_x + track_width - 1))

            # トラック領域内に収まる範囲でボディ描画
            body_left = min(x_start_ln, x_end_ln)
            body_right = max(x_start_ln, x_end_ln)
            draw_body_start = max(self.lane_x, body_left + 1)
            draw_body_end = min(self.lane_x + track_width, body_right)
            # MW: 判定ライン通過済みのLNボディは非表示（アクティブペインのみ）
            if is_active:
                if is_reverse_bpm:
                    draw_body_end = min(draw_body_end, judge_x)
                else:
                    draw_body_start = max(draw_body_start, judge_x + 1)
            for x_b in range(draw_body_start, draw_body_end):
                self.safe_addstr(stdscr, row_y, x_b, "=", curses.A_BOLD if (is_active or use_fixed_judge) else curses.A_NORMAL)

            ch = lane_chars.get(lane_idx, "*") if isinstance(lane_chars, dict) else lane_chars[lane_idx]
            head_char = ch[0] if isinstance(ch, str) and len(ch) > 0 else "*"

            # LNヘッド：ギミック時はHeight範囲条件をX座標範囲で代替
            disp_s = s_height if use_fixed_judge else (s_height - visual_height_offset)
            disp_e = e_height if use_fixed_judge else (e_height - visual_height_offset)
            head_ev_id = id(start_ev)
            already_drawn_head = (rendered_events is not None and head_ev_id in rendered_events)
            show_head = (
                not already_drawn_head
                and (use_fixed_judge or (start_height - (0.5 / height_width) <= disp_s < end_height - (0.5 / height_width)))
                and not start_ev.get('manual_hit')
                and (current_time < start_ev.get('time', 0.0))
            )
            if show_head:
                if self.lane_x <= x_start_ln < self.lane_x + track_width:
                    # MW: 判定ライン通過済みのLNヘッドは非表示（アクティブペインのみ）
                    passed = (x_start_ln > judge_x) if is_reverse_bpm else (x_start_ln < judge_x)
                    if not (is_active and passed):
                        self.safe_addstr(stdscr, row_y, x_start_ln, head_char, curses.A_BOLD if (is_active or use_fixed_judge) else curses.A_NORMAL)
                        if rendered_events is not None:
                            rendered_events.add(head_ev_id)

            tail_ev_id = id(event)
            already_drawn_tail = (rendered_events is not None and tail_ev_id in rendered_events)
            show_tail = (
                not already_drawn_tail
                and (use_fixed_judge or (start_height - (0.5 / height_width) <= disp_e < end_height - (0.5 / height_width)))
            )
            if show_tail:
                if self.lane_x <= x_end_ln < self.lane_x + track_width:
                    show_end = opts.show_ln_end_head if opts else False
                    end_char = head_char if show_end else "|"
                    self.safe_addstr(stdscr, row_y, x_end_ln, end_char, curses.A_BOLD if (is_active or use_fixed_judge) else curses.A_NORMAL)
                    if rendered_events is not None:
                        rendered_events.add(tail_ev_id)

        # Draw Notes in active window — Foreground layer 2
        for i in range(event_index, len(events)):
            event = events[i]
            channel = event.get('channel')
            if not channel or channel == 'measure_line':
                continue

            # Skip LN end events in note loop (handled by LN loop above)
            if event.get('ln_state') == 'end':
                continue

            if not self.is_note_visible(event, current_time):
                continue

            ev_id = id(event)
            if rendered_events is not None and ev_id in rendered_events:
                continue

            lane_idx = self.get_lane_index(channel, player)
            if lane_idx is None or lane_idx >= self.lane_count:
                continue

            ev_height = get_ev_height(event)
            if use_fixed_judge:
                if ev_height < current_height - heights_per_window:
                    continue
                if ev_height > current_height + heights_per_window * 2:
                    break
                if flipbook_partner_pane:
                    note_x = self.lane_x + int(round((ev_height - current_height - partner_offset_heights) * height_width))
                else:
                    note_x = judge_x + int(round((ev_height - current_height) * height_width))
                note_x = max(self.lane_x, min(note_x, self.lane_x + track_width - 1))
                if not (self.lane_x <= note_x < self.lane_x + track_width):
                    continue
            else:
                disp_ev_height = ev_height - visual_height_offset
                # 左端セル (note_x == lane_x) に四捨五入される直前の微小オフセットまで受け入れる
                # これにより、小節境界直前のノーツが次ペインの左端で確実に拾われる
                if disp_ev_height < start_height - (0.5 / height_width):
                    continue
                if disp_ev_height >= end_height + 1.0:
                    break
                raw_x = calc_x_from_disp_height(disp_ev_height)
                # 右端枠外 (raw_x >= lane_x + track_width) のノーツは右端に押し込まずスキップ（次ペインの左端に委ねる）
                # 左端枠外 (raw_x < lane_x) のノーツも前ペインの領域外なのでスキップ
                if not (self.lane_x <= raw_x < self.lane_x + track_width):
                    continue
                note_x = raw_x

            # MW: 判定ラインを通過した位置のノートは非表示（アクティブペインのみ）
            # 正BPM時: 左から右へ進むため note_x < judge_x が通過済み
            # 負BPM時: 右から左へ進むため note_x > judge_x が通過済み
            if is_active:
                if is_reverse_bpm and note_x > judge_x:
                    continue
                elif not is_reverse_bpm and note_x < judge_x:
                    continue

            offset = 1 if (self.is_dp and self.half > 0 and lane_idx >= self.half) else 0
            row_y = start_y + 1 + lane_idx + offset

            if row_y < bottom_y and row_y < max_y - 1:
                if event.get('is_mine'):
                    n_str = "!"
                    n_attr = curses.A_REVERSE
                else:
                    ch = lane_chars.get(lane_idx, "*") if isinstance(lane_chars, dict) else lane_chars[lane_idx]
                    n_str = ch[0] if isinstance(ch, str) and len(ch) > 0 else "*"
                    n_attr = curses.A_BOLD if (is_active or use_fixed_judge) else curses.A_NORMAL

                self.safe_addstr(stdscr, row_y, note_x, n_str, n_attr)
                if rendered_events is not None:
                    rendered_events.add(ev_id)

        # Draw Scanning Judgement Line (Playhead) - ONLY on Active Pane
        if is_active:
            if self.lane_x <= judge_x < self.lane_x + track_width:
                for idx in range(self.lane_count):
                    offset = 1 if (self.is_dp and self.half > 0 and idx >= self.half) else 0
                    row_y = start_y + 1 + idx + offset
                    if row_y < bottom_y and row_y < max_y - 1:
                        is_key_active = self.is_key_active(player, idx, current_time)
                        j_attr = curses.A_REVERSE if is_key_active else (curses.A_BOLD | curses.A_STANDOUT)
                        self.safe_addstr(stdscr, row_y, judge_x, "|", j_attr)

    def render(self, stdscr, player, current_time, events, event_index, initial_bpm, resolution, auto_play, opts, key_names, lane_chars, key_to_lane, use_pynput, get_key_events):
        draw_time = self.get_draw_time(current_time, opts)
        scale, player_height, current_bpm = self.calculate_scale_and_state(player, draw_time, initial_bpm, opts)

        # 楽曲本来の進行拍数（小節番号表示用）
        current_logical_beat = 0.0
        if getattr(player, 'timeline', None):
            current_logical_beat, _, _, _ = player.timeline.get_state(draw_time)

        max_y, max_x = stdscr.getmaxyx()
        available_width = max(20, max_x - self.lane_x)

        # Header Info
        self.safe_addstr(stdscr, 0, 2, "Shinonome-Mini -- MixWaver Mode (2-Pane Alternating Scanning)", curses.A_BOLD)
        self.safe_addstr(stdscr, 1, 2, f"Song: {player.chart['info'].get('title', '___')} / Artist: {player.chart['info'].get('artist', '___')}")
        playback_speed = getattr(opts, 'playback_speed', 1.0)
        speed_suffix = f" | {playback_speed:.2f}x" if playback_speed != 1.0 else ""
        self.safe_addstr(stdscr, 2, 2, f"BPM: {current_bpm:.1f} | Time: {draw_time:.2f}s | HS: {opts.hispeed:.1f}{speed_suffix}")

        # Gauge & Score Header
        gauge_label, gauge_attr = self.get_gauge_display_info(player, opts)
        gauge_str = f"{gauge_label}: {player.gauge:5.1f}%"
        self.safe_addstr(stdscr, 2, 45, gauge_str, gauge_attr)

        max_score = player.total_playable_notes * 2
        self.safe_addstr(stdscr, 2, 45 + len(gauge_str) + 2, f"EX: {player.ex_score:4d}/{max_score:4d} | COMBO: {player.combo:4d}")

        # Calculate height progression & measure windows for 2-pane alternating sweep
        heights_per_window = 4.0 / max(0.01, opts.hispeed)
        track_width = max(1, available_width - 1)
        height_width = max(1.0, track_width / heights_per_window)

        current_height = player_height

        # BPMの正負切り替え（反転）検出
        current_bpm_sign = -1 if current_bpm < 0 else 1
        if self.last_bpm_sign != current_bpm_sign and self.last_time_sec is not None:
            # 切り替わり前の表示heightにおけるウィンドウ内位置（進行度）
            old_display_height = current_height - self.visual_height_offset
            rel_in_window = old_display_height % heights_per_window
            # 正負反転時に judge_x が跳ばないよう、ウィンドウ内の進行度を (heights_per_window - rel) に折り返す
            delta_offset = 2.0 * rel_in_window - heights_per_window
            self.visual_height_offset += delta_offset

        display_height = current_height - self.visual_height_offset

        # --- 判定ライン移動速度および高速BPMギミック検出 ---
        # 1. タイムラインセグメントの現在BPM判定（STOP中や超高速セグメントの安定検出）
        _init_bpm = getattr(player, 'initial_bpm', initial_bpm) or initial_bpm
        seg_bpm = current_bpm
        if getattr(player, 'timeline', None) and getattr(player.timeline, 'segments', None):
            tl = player.timeline
            if tl._segment_start_times:
                idx = bisect.bisect_right(tl._segment_start_times, draw_time) - 1
                idx = max(0, min(idx, len(tl.segments) - 1))
                seg_bpm = tl.segments[idx].bpm

        is_high_bpm = (seg_bpm >= _init_bpm * 100.0 or seg_bpm >= 10000.0)

        # 2. 1フレームあたりの変化速度判定（急激な変化）
        # ※ BPM符号反転による折り返しは正常な方向転換なのでジャンプ検出から除外
        dt = (draw_time - self.last_time_sec) if self.last_time_sec is not None else 0.0
        delta_height = abs(current_height - self.last_current_height) if self.last_time_sec is not None else 0.0
        delta_judge_px = delta_height * height_width
        speed_threshold_px = max(10.0, track_width * 0.25)
        bpm_switched = (self.last_bpm_sign != current_bpm_sign)
        is_fast_jump = not bpm_switched and ((delta_judge_px >= speed_threshold_px) or (delta_height >= heights_per_window * 0.4))

        # どちらかを満たすか、あるいは一度凍結された後で急変状態が収まるまではギミックモードを維持
        use_fixed_judge = is_high_bpm or is_fast_jump or (self.frozen_active_pane is not None and is_high_bpm)

        # 通常スキャンウィンドウ計算（表示用 display_height を基準）
        measure_idx = int(display_height // heights_per_window)
        if measure_idx % 2 == 0:
            active_pane = 'upper'
            start_height_upper = measure_idx * heights_per_window
            start_height_lower = (measure_idx + 1) * heights_per_window
        else:
            active_pane = 'lower'
            start_height_upper = (measure_idx + 1) * heights_per_window
            start_height_lower = measure_idx * heights_per_window

        dp_extra = 1 if (self.is_dp and self.half > 0) else 0

        # --- Flipbook凍結管理 ---
        if use_fixed_judge:
            if self.frozen_active_pane is None:
                # ギミック突入: 直前の正常フレームでのPane、判定ライン、ウィンドウ開始位置を凍結
                self.frozen_active_pane = self.last_active_pane
                self.frozen_judge_x = self.last_judge_x
                self.frozen_start_height_upper = self.last_start_height_upper
                self.frozen_start_height_lower = self.last_start_height_lower
                self.frozen_height = self.last_current_height
            # ギミック中は小節番号・基準heightも凍結時の値に固定し、Paneタイトルの目まぐるしい反転やズレを防ぐ
            disp_start_height_upper = self.frozen_start_height_upper
            disp_start_height_lower = self.frozen_start_height_lower
            upper_is_active = (self.frozen_active_pane == 'upper')
            lower_is_active = (self.frozen_active_pane == 'lower')
            upper_flipbook_partner = not upper_is_active
            lower_flipbook_partner = not lower_is_active
            pass_height = current_height
        else:
            # ギミック終了（通常スキャンへ復帰）
            if self.frozen_active_pane is not None:
                # 終了の瞬間: 凍結されていた位置からそのままスキャンが再開するようにオフセットを確定
                self.visual_height_offset += (current_height - self.frozen_height)
                self.frozen_active_pane = None
                display_height = current_height - self.visual_height_offset
                measure_idx = int(display_height // heights_per_window)
                if measure_idx % 2 == 0:
                    active_pane = 'upper'
                    start_height_upper = measure_idx * heights_per_window
                    start_height_lower = (measure_idx + 1) * heights_per_window
                else:
                    active_pane = 'lower'
                    start_height_upper = (measure_idx + 1) * heights_per_window
                    start_height_lower = measure_idx * heights_per_window

            disp_start_height_upper = start_height_upper
            disp_start_height_lower = start_height_lower
            upper_is_active = (active_pane == 'upper')
            lower_is_active = (active_pane == 'lower')
            upper_flipbook_partner = False
            lower_flipbook_partner = False
            pass_height = display_height

        draw_start_idx = self.get_draw_start_index(events, draw_time, lookback_sec=10.0)
        rendered_events = None if use_fixed_judge else set()

        # 小節番号の決定（実際の楽曲小節番号に連動）
        if getattr(player, 'timeline', None) and getattr(player.timeline, 'measure_beats', None):
            cur_measure = bisect.bisect_right(player.timeline.measure_beats, current_logical_beat)
        else:
            cur_measure = int(current_logical_beat // 4.0) + 1
        cur_measure = max(1, cur_measure)

        if upper_is_active:
            m_num_upper = cur_measure
            m_num_lower = cur_measure + 1
        else:
            m_num_upper = cur_measure + 1
            m_num_lower = cur_measure

        # Render Upper Pane
        upper_start_y = 3
        upper_title = f"UPPER PANE - Measure {m_num_upper}" + (" [ACTIVE]" if upper_is_active else " [PREVIEW]")
        self._render_pane(stdscr, upper_title, upper_start_y, disp_start_height_upper, heights_per_window,
                          height_width, track_width, upper_is_active, pass_height, draw_time,
                          events, draw_start_idx, player, lane_chars, opts, max_y, max_x,
                          key_names=key_names, use_fixed_judge=use_fixed_judge,
                          flipbook_partner_pane=upper_flipbook_partner,
                          partner_offset_heights=heights_per_window,
                          visual_height_offset=self.visual_height_offset,
                          is_reverse_bpm=(current_bpm < 0),
                          rendered_events=rendered_events)

        # Render Lower Pane
        lower_start_y = upper_start_y + 2 + self.lane_count + dp_extra
        lower_title = f"LOWER PANE - Measure {m_num_lower}" + (" [ACTIVE]" if lower_is_active else " [PREVIEW]")
        self._render_pane(stdscr, lower_title, lower_start_y, disp_start_height_lower, heights_per_window,
                          track_width=track_width, height_width=height_width, is_active=lower_is_active,
                          current_height=pass_height, current_time=draw_time,
                          events=events, event_index=draw_start_idx, player=player,
                          lane_chars=lane_chars, opts=opts, max_y=max_y, max_x=max_x,
                          key_names=key_names, use_fixed_judge=use_fixed_judge,
                          flipbook_partner_pane=lower_flipbook_partner,
                          partner_offset_heights=heights_per_window,
                          visual_height_offset=self.visual_height_offset,
                          is_reverse_bpm=(current_bpm < 0),
                          rendered_events=rendered_events)

        # Footer Stats & Judgement Display
        footer_y = lower_start_y + 2 + self.lane_count + dp_extra
        if footer_y < max_y - 2:
            if self.is_judgement_visible(player, current_time):
                j_text = f"[{player.last_judgement}]"
                self.safe_addstr(stdscr, footer_y, self.lane_x, j_text, curses.A_BOLD)
                if player.combo >= 3:
                    self.safe_addstr(stdscr, footer_y, self.lane_x + 15, f"{player.combo} COMBO!", curses.A_BOLD)

            stat_str = f"P:{player.perfect_count} G:{player.great_count} g:{player.good_count} B:{player.bad_count} M:{player.miss_count}"
            self.safe_addstr(stdscr, footer_y + 1, self.lane_x, stat_str, curses.A_DIM)

        # 次フレームの速度計算・凍結判定用に通常状態を更新（通常時のみ最新状態を記録）
        if not use_fixed_judge:
            self.last_active_pane = active_pane
            self.last_start_height_upper = start_height_upper
            self.last_start_height_lower = start_height_lower
        self.last_current_height = current_height
        self.last_time_sec = draw_time
        self.last_bpm_sign = current_bpm_sign

        # Handle Keyboard & Input Loop
        self.process_input(stdscr, player, auto_play, opts, key_to_lane, use_pynput, get_key_events)
