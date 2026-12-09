class_name HUD
extends CanvasLayer
## All screen-space UI, built in code: top stat bar, objective/status/prompt
## labels, touch joystick + Slash/Use buttons, title+princess select, pause,
## ending. Main drives values through the set_* methods.

signal slash_pressed
signal interact_pressed
signal pause_pressed
signal resume_pressed
signal restart_pressed
signal title_pressed
signal start_pressed
signal daily_pressed
signal princess_picked(princess_id: String)
signal music_volume_changed(db: float)
signal sfx_volume_changed(db: float)
signal reduce_motion_changed(enabled: bool)
signal graphics_changed(quality_index: int)

var joy_vector: Vector2 = Vector2.ZERO
var selected_princess: String = "aurelia"

var _hp_bar: ProgressBar
var _hp_label: Label
var _hbp_label: Label
var _scr_label: Label
var _score_label: Label
var _objective_label: Label
var _status_label: Label
var _prompt_label: Label
var _message_label: Label
var _band_label: Label
var _msg_timer: float = 0.0
var _dmg_rect: ColorRect
var _damage_flash: float = 0.0
var _hp_frac: float = 1.0
var _t_sec: float = 0.0
var _top_bar: Panel
var _top_controls: Array = []
var _bottom_controls: Array = []
var _safe_top_px: float = 0.0
var _safe_bottom_px: float = 0.0
var _resume_btn: Button
var _again_btn: Button
var _reduce_check: CheckBox
var _gfx_option: OptionButton
var _hp_band: int = 1
var _stats_key: String = ""
var _joy_base: Panel
var _joy_knob: Panel
var _joy_center: Vector2 = Vector2.ZERO
var _joy_touch_id: int = -999
var _joy_mouse: bool = false
var _on_joystick: bool = false
var _title_root: Control
var _pause_root: Control
var _ending_root: Control
var _ending_stats: Label
var _ending_rank: Label
var _best_label: Label
var _daily_btn: Button
var _leaderboard_label: Label
var _princess_buttons: Dictionary = {}
var _start_btn: Button
var _pause_btn: Button
var _slash_btn: Button
var _use_btn: Button

const JOY_RADIUS := 48.0


func _ready() -> void:
	layer = 10
	_build_vignette()
	_build_top_bar()
	_build_center_labels()
	_build_touch_controls()
	_build_title()
	_build_pause()
	_build_ending()
	_apply_safe_area()
	_title_root.visible = false
	_pause_root.visible = false
	_ending_root.visible = false


# ------------------------------------------------------------------ builders

func _style(bg: Color, radius: int = 14, border: Color = Color(0, 0, 0, 0)) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = bg
	s.corner_radius_top_left = radius
	s.corner_radius_top_right = radius
	s.corner_radius_bottom_left = radius
	s.corner_radius_bottom_right = radius
	if border.a > 0.0:
		s.border_color = border
		s.set_border_width_all(2)
	s.content_margin_left = 12
	s.content_margin_right = 12
	s.content_margin_top = 8
	s.content_margin_bottom = 8
	return s


func _mk_label(text: String, size: int, color: Color = Color.WHITE) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	l.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.85))
	l.add_theme_constant_override("outline_size", 6)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	return l


func _mk_button(text: String, font_size: int, bg: Color = Color("#2e4a34"), focusable: bool = false) -> Button:
	var b := Button.new()
	b.text = text
	# Menu buttons take keyboard/gamepad focus (game-ui-ux); gameplay touch
	# buttons stay unfocusable so Space always means "slash".
	b.focus_mode = Control.FOCUS_ALL if focusable else Control.FOCUS_NONE
	b.add_theme_font_size_override("font_size", font_size)
	b.add_theme_color_override("font_color", Color.WHITE)
	b.add_theme_stylebox_override("normal", _style(bg, 16, Color(1, 1, 1, 0.25)))
	b.add_theme_stylebox_override("hover", _style(bg.lightened(0.18), 16, Color(1, 1, 1, 0.45)))
	b.add_theme_stylebox_override("pressed", _style(bg.darkened(0.18), 16, Color(1, 1, 1, 0.5)))
	b.add_theme_stylebox_override("disabled", _style(Color(0.25, 0.25, 0.25, 0.7), 16))
	# ui-ux-pro-max priority 1: visible focus ring (never remove focus outline)
	b.add_theme_stylebox_override("focus", _style(Color(0, 0, 0, 0), 16, Color("#ffd94a")))
	b.add_theme_color_override("font_disabled_color", Color(0.7, 0.7, 0.7))
	return b


func _place(c: Control, al: float, at: float, ar: float, ab: float,
		ol: float, ot: float, orr: float, ob: float) -> void:
	c.anchor_left = al
	c.anchor_top = at
	c.anchor_right = ar
	c.anchor_bottom = ab
	c.offset_left = ol
	c.offset_top = ot
	c.offset_right = orr
	c.offset_bottom = ob


func _build_vignette() -> void:
	_dmg_rect = ColorRect.new()
	_dmg_rect.color = Color(0.82, 0.10, 0.05, 0.0)
	_dmg_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_dmg_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_dmg_rect)


## Red edge flash on damage (0..1 strength); also pulses while HP is critical.
func flash_damage(strength: float = 1.0) -> void:
	_damage_flash = minf(1.0, _damage_flash + strength)


func _build_top_bar() -> void:
	var bar := Panel.new()
	_top_bar = bar
	bar.add_theme_stylebox_override("panel", _style(Color(0.05, 0.08, 0.05, 0.72), 0))
	bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_place(bar, 0, 0, 1, 0, 0, 0, 0, 104)
	add_child(bar)

	_hp_label = _mk_label("Life Energy", 16, Color("#ffd97a"))
	_place(_hp_label, 0, 0, 0, 0, 12, 6, 220, 28)
	add_child(_hp_label)
	_hp_bar = ProgressBar.new()
	_hp_bar.min_value = 0
	_hp_bar.max_value = 100
	_hp_bar.value = 100
	_hp_bar.show_percentage = false
	_hp_bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_hp_bar.add_theme_stylebox_override("background", _style(Color(0.12, 0.12, 0.14, 0.9), 8))
	_hp_bar.add_theme_stylebox_override("fill", _style(Color("#7fc95e"), 8))
	_place(_hp_bar, 0, 0, 0, 0, 12, 28, 230, 46)
	add_child(_hp_bar)

	_hbp_label = _mk_label("HBP 0", 20, Color("#ffe9a8"))
	_place(_hbp_label, 0, 0, 0, 0, 244, 8, 430, 36)
	add_child(_hbp_label)
	_band_label = _mk_label("", 16, Color("#bfe3ff"))
	_band_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_LEFT
	_place(_band_label, 0, 0, 0, 0, 244, 38, 560, 62)
	add_child(_band_label)

	_scr_label = _mk_label("📖 0", 20)
	_place(_scr_label, 0, 0, 0, 0, 244, 64, 430, 96)
	add_child(_scr_label)
	_score_label = _mk_label("Score 0", 20, Color("#d8c8ff"))
	_place(_score_label, 0, 0, 0, 0, 12, 64, 230, 96)
	add_child(_score_label)

	_pause_btn = _mk_button("II", 20, Color("#3a3f4a"))
	_pause_btn.tooltip_text = "Pause"
	_place(_pause_btn, 1, 0, 1, 0, -58, 8, -10, 56)
	_pause_btn.pressed.connect(func() -> void: pause_pressed.emit())
	add_child(_pause_btn)
	_top_controls = [_top_bar, _hp_label, _hp_bar, _hbp_label, _band_label, _scr_label, _score_label, _pause_btn]


func _apply_safe_area() -> void:
	## Shift top/bottom anchored controls by the display safe-area insets
	## (notch / gesture-bar aware). No-op on desktop/headless (insets 0).
	_safe_top_px = 0.0
	_safe_bottom_px = 0.0
	var safe: Rect2i = DisplayServer.get_display_safe_area()
	var vs: Vector2 = get_viewport().get_visible_rect().size
	var ws := Vector2(DisplayServer.window_get_size())
	if ws.x <= 0.0 or ws.y <= 0.0 or vs.x <= 0.0 or safe.size.x <= 0:
		return
	var sy: float = vs.y / ws.y
	_safe_top_px = maxf(0.0, float(safe.position.y) * sy)
	_safe_bottom_px = maxf(0.0, float(ws.y - (safe.position.y + safe.size.y)) * sy)
	for c in _top_controls:
		if is_instance_valid(c):
			(c as Control).offset_top += _safe_top_px
			(c as Control).offset_bottom += _safe_top_px
	for c in _bottom_controls:
		if is_instance_valid(c):
			(c as Control).offset_top += _safe_bottom_px
			(c as Control).offset_bottom += _safe_bottom_px


func _build_center_labels() -> void:
	_objective_label = _mk_label("", 17, Color("#fff6d8"))
	_objective_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_place(_objective_label, 0.12, 0, 0.88, 0, 0, 110, 0, 150)
	add_child(_objective_label)

	_status_label = _mk_label("", 19, Color("#ffe27a"))
	_status_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_place(_status_label, 0.15, 0, 0.85, 0, 0, 140, 0, 176)
	add_child(_status_label)

	_message_label = _mk_label("", 23, Color.WHITE)
	_message_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_place(_message_label, 0.08, 0.18, 0.92, 0.18, 0, 0, 0, 130)
	_message_label.modulate.a = 0.0
	add_child(_message_label)

	_prompt_label = _mk_label("", 20, Color("#b6ffb6"))
	_prompt_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_place(_prompt_label, 0.1, 1, 0.9, 1, 0, -196, 0, -158)
	add_child(_prompt_label)


func _build_touch_controls() -> void:
	_joy_base = Panel.new()
	_joy_base.add_theme_stylebox_override("panel", _style(Color(1, 1, 1, 0.10), 70, Color(1, 1, 1, 0.35)))
	_joy_base.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_place(_joy_base, 0, 1, 0, 1, 28, -218, 178, -68)
	add_child(_joy_base)
	_joy_knob = Panel.new()
	_joy_knob.add_theme_stylebox_override("panel", _style(Color(1, 1, 1, 0.35), 32, Color(1, 1, 1, 0.6)))
	_joy_knob.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_place(_joy_knob, 0, 1, 0, 1, 73, -173, 133, -113)
	add_child(_joy_knob)

	_slash_btn = _mk_button("⚔\nSLASH", 20, Color("#8a5a2c"))
	_place(_slash_btn, 1, 1, 1, 1, -176, -196, -28, -72)
	_slash_btn.pressed.connect(func() -> void: slash_pressed.emit())
	add_child(_slash_btn)

	_use_btn = _mk_button("✋\nUSE", 18, Color("#2c5a8a"))
	_place(_use_btn, 1, 1, 1, 1, -186, -300, -56, -212)
	_use_btn.pressed.connect(func() -> void: interact_pressed.emit())
	add_child(_use_btn)
	_bottom_controls = [_joy_base, _joy_knob, _slash_btn, _use_btn, _prompt_label]


func _build_title() -> void:
	_title_root = Control.new()
	_title_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_title_root.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(_title_root)
	var dim := Panel.new()
	dim.add_theme_stylebox_override("panel", _style(Color(0.03, 0.05, 0.03, 0.82), 0))
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	dim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_title_root.add_child(dim)
	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	_title_root.add_child(center)
	var vbox := VBoxContainer.new()
	vbox.add_theme_constant_override("separation", 10)
	center.add_child(vbox)

	var title := _mk_label("HABIT QUEST", 54, Color("#ffe9a8"))
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(title)
	var sub := _mk_label("Road to the Princess\nSmall boy. Bright sword. A maze of bad habits.", 20, Color("#cfe8c8"))
	sub.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(sub)

	var choose := _mk_label("Choose your princess — the virtue you journey toward:", 19, Color("#fff6d8"))
	choose.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(choose)

	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 12)
	vbox.add_child(row)
	var princesses := [
		["aurelia", "👑 PRINCESS AURELIA\nWisdom\n\nScholar of the library.\n+10% HBP from solves.", Color("#8a6a1f")],
		["brianna", "⚔ PRINCESS BRIANNA\nCourage\n\nKnight-princess.\n−10% damage taken.", Color("#3f6b34")],
		["seraphine", "💗 PRINCESS SERAPHINE\nKindness\n\nHealer of Castle Hill.\n+1 HP per Scripture.", Color("#8a3f52")],
	]
	for entry in princesses:
		var pid: String = String(entry[0])
		var b := _mk_button(String(entry[1]), 17, entry[2], true)
		b.custom_minimum_size = Vector2(208, 128)
		b.pressed.connect(func() -> void: _pick_princess(pid))
		row.add_child(b)
		_princess_buttons[pid] = b
	_pick_princess("aurelia")

	var how := _mk_label("Move: joystick / WASD / arrows    •    Slash: button / J / Space    •    Use: button / E\nBeat bad habits by SOLVING their problems — or give in and pay. Rest at Common Trees.\nApples are a coin flip: good = barrier, bad = frozen. Eat near a tree!", 16, Color("#d8e2d8"))
	how.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(how)

	_start_btn = _mk_button("▶  START THE JOURNEY", 26, Color("#2e6b34"), true)
	_start_btn.custom_minimum_size = Vector2(380, 60)
	_start_btn.pressed.connect(func() -> void: start_pressed.emit())
	var sc := CenterContainer.new()
	sc.add_child(_start_btn)
	vbox.add_child(sc)

	_daily_btn = _mk_button("📅  DAILY CHALLENGE", 21, Color("#6b4a8a"), true)
	_daily_btn.custom_minimum_size = Vector2(430, 54)
	_daily_btn.pressed.connect(func() -> void: daily_pressed.emit())
	var dc := CenterContainer.new()
	dc.add_child(_daily_btn)
	vbox.add_child(dc)

	_best_label = _mk_label("", 17, Color("#d8c8ff"))
	_best_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(_best_label)

	_leaderboard_label = _mk_label("", 16, Color("#cfe8c8"))
	_leaderboard_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(_leaderboard_label)


func _pick_princess(pid: String) -> void:
	selected_princess = pid
	for k in _princess_buttons.keys():
		var b: Button = _princess_buttons[k]
		b.modulate = Color.WHITE if k == pid else Color(0.62, 0.62, 0.62)
	princess_picked.emit(pid)


func _build_pause() -> void:
	_pause_root = Control.new()
	_pause_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_pause_root.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(_pause_root)
	var dim := Panel.new()
	dim.add_theme_stylebox_override("panel", _style(Color(0, 0, 0, 0.55), 0))
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	dim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_pause_root.add_child(dim)
	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	_pause_root.add_child(center)
	var panel := PanelContainer.new()
	panel.add_theme_stylebox_override("panel", _style(Color("#22331f"), 18, Color(1, 1, 1, 0.25)))
	center.add_child(panel)
	var vbox := VBoxContainer.new()
	vbox.add_theme_constant_override("separation", 12)
	panel.add_child(vbox)
	var t := _mk_label("PAUSED", 32, Color("#ffe9a8"))
	t.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(t)
	var resume_b := _mk_button("▶  Resume", 21, Color("#2e4a34"), true)
	_resume_btn = resume_b
	resume_b.custom_minimum_size = Vector2(300, 52)
	resume_b.pressed.connect(func() -> void: resume_pressed.emit())
	vbox.add_child(resume_b)
	var restart_b := _mk_button("↻  Restart run", 21, Color("#6b4a2c"), true)
	restart_b.custom_minimum_size = Vector2(300, 52)
	restart_b.pressed.connect(func() -> void: restart_pressed.emit())
	vbox.add_child(restart_b)
	var music_l := _mk_label("Music volume", 17)
	vbox.add_child(music_l)
	var music_s := HSlider.new()
	music_s.min_value = -30.0
	music_s.max_value = 0.0
	music_s.step = 1.0
	music_s.value = -8.0
	music_s.focus_mode = Control.FOCUS_NONE
	music_s.value_changed.connect(func(v: float) -> void: music_volume_changed.emit(v))
	vbox.add_child(music_s)
	var sfx_l := _mk_label("Sound effects volume", 17)
	vbox.add_child(sfx_l)
	var sfx_s := HSlider.new()
	sfx_s.min_value = -30.0
	sfx_s.max_value = 0.0
	sfx_s.step = 1.0
	sfx_s.value = -4.0
	sfx_s.focus_mode = Control.FOCUS_NONE
	sfx_s.value_changed.connect(func(v: float) -> void: sfx_volume_changed.emit(v))
	vbox.add_child(sfx_s)
	_reduce_check = CheckBox.new()
	_reduce_check.text = "Reduce motion (accessibility)"
	_reduce_check.focus_mode = Control.FOCUS_ALL
	_reduce_check.add_theme_font_size_override("font_size", 18)
	_reduce_check.toggled.connect(func(on: bool) -> void: reduce_motion_changed.emit(on))
	vbox.add_child(_reduce_check)
	var gfx_label := _mk_label("Graphics quality", 17)
	vbox.add_child(gfx_label)
	_gfx_option = OptionButton.new()
	_gfx_option.focus_mode = Control.FOCUS_ALL
	_gfx_option.add_theme_font_size_override("font_size", 18)
	_gfx_option.add_item("Performance (battery saver)", 0)
	_gfx_option.add_item("Balanced", 1)
	_gfx_option.add_item("Pretty (high visual)", 2)
	_gfx_option.select(1)
	_gfx_option.item_selected.connect(func(idx: int) -> void: graphics_changed.emit(idx))
	vbox.add_child(_gfx_option)
	music_volume_changed.emit(-8.0)
	sfx_volume_changed.emit(-4.0)


func _build_ending() -> void:
	_ending_root = Control.new()
	_ending_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_ending_root.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(_ending_root)
	var dim := Panel.new()
	dim.add_theme_stylebox_override("panel", _style(Color(0.08, 0.05, 0.02, 0.66), 0))
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	dim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ending_root.add_child(dim)
	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	_ending_root.add_child(center)
	var vbox := VBoxContainer.new()
	vbox.add_theme_constant_override("separation", 14)
	center.add_child(vbox)
	var t := _mk_label("YOU REACHED YOUR PRINCESS! 👑", 34, Color("#ffe9a8"))
	t.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(t)
	_ending_rank = _mk_label("RANK S", 48, Color("#ffd94a"))
	_ending_rank.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(_ending_rank)
	_ending_stats = _mk_label("", 21)
	_ending_stats.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(_ending_stats)
	var again := _mk_button("↻  Play again", 23, Color("#2e6b34"), true)
	_again_btn = again
	again.custom_minimum_size = Vector2(300, 56)
	again.pressed.connect(func() -> void: play_again_pressed())
	vbox.add_child(again)
	var title_b := _mk_button("⌂  Back to title", 20, Color("#3a3f4a"), true)
	title_b.custom_minimum_size = Vector2(300, 52)
	title_b.pressed.connect(func() -> void: title_pressed.emit())
	vbox.add_child(title_b)


func play_again_pressed() -> void:
	restart_pressed.emit()


# ------------------------------------------------------------------ joystick

func _input(event: InputEvent) -> void:
	var vs: Vector2 = get_viewport().get_visible_rect().size
	if event is InputEventScreenTouch:
		var tt := event as InputEventScreenTouch
		if tt.pressed and tt.position.x < vs.x * 0.48 and tt.position.y > vs.y * 0.5:
			_joy_touch_id = tt.index
			_on_joystick = true
			_joy_center = tt.position
			_update_knob(tt.position)
		elif not tt.pressed and tt.index == _joy_touch_id:
			_reset_joy()
	elif event is InputEventScreenDrag:
		var td := event as InputEventScreenDrag
		if _on_joystick and td.index == _joy_touch_id:
			_update_knob(td.position)
	elif event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_LEFT:
			if mb.pressed and mb.position.x < vs.x * 0.48 and mb.position.y > vs.y * 0.5 \
					and not _position_on_button(mb.position):
				_joy_mouse = true
				_on_joystick = true
				_joy_center = mb.position
				_update_knob(mb.position)
			elif not mb.pressed and _joy_mouse:
				_joy_mouse = false
				_reset_joy()
	elif event is InputEventMouseMotion:
		var mm := event as InputEventMouseMotion
		if _on_joystick and _joy_mouse:
			_update_knob(mm.position)


func _position_on_button(p: Vector2) -> bool:
	for b in [_slash_btn, _use_btn, _pause_btn]:
		if b != null and b.get_global_rect().has_point(p):
			return true
	return false


func _update_knob(pos: Vector2) -> void:
	var off: Vector2 = pos - _joy_center
	if off.length() > JOY_RADIUS:
		off = off.normalized() * JOY_RADIUS
	joy_vector = off / JOY_RADIUS
	if joy_vector.length() < 0.12:
		joy_vector = Vector2.ZERO
	var base_pos: Vector2 = _joy_base.global_position + _joy_base.size * 0.5
	_joy_knob.global_position = base_pos + off - _joy_knob.size * 0.5


func _reset_joy() -> void:
	_on_joystick = false
	_joy_touch_id = -999
	joy_vector = Vector2.ZERO
	var base_pos: Vector2 = _joy_base.global_position + _joy_base.size * 0.5
	_joy_knob.global_position = base_pos - _joy_knob.size * 0.5


func _process(delta: float) -> void:
	_t_sec += delta
	_damage_flash = maxf(0.0, _damage_flash - delta * 1.6)
	if is_instance_valid(_dmg_rect):
		var low_alpha: float = 0.0
		if _hp_frac > 0.0 and _hp_frac < 0.35:
			low_alpha = 0.11 + 0.07 * sin(_t_sec * 5.0)
		_dmg_rect.color.a = maxf(_damage_flash * 0.36, low_alpha)
	if _msg_timer > 0.0:
		_msg_timer -= delta
		_message_label.modulate.a = clampf(_msg_timer / 0.6, 0.0, 1.0) if _msg_timer < 0.6 else \
			clampf(1.0, 0.0, 1.0)
		if _msg_timer <= 0.0:
			_message_label.modulate.a = 0.0


# ------------------------------------------------------------------ API

func set_hp(hp: float, max_hp: float) -> void:
	_hp_bar.max_value = max_hp
	_hp_bar.value = hp
	_hp_frac = hp / maxf(max_hp, 1.0)
	_hp_label.text = "Life Energy  %d / %d" % [int(hp), int(max_hp)]
	var band: int = 1 if _hp_frac > 0.35 else 0
	if band != _hp_band:
		_hp_band = band
		_hp_bar.add_theme_stylebox_override("fill",
			_style(Color("#7fc95e") if band == 1 else Color("#e05a4a"), 8))


func set_stats(hbp: int, streak_count: int, scripture_count: int, score: int) -> void:
	var key: String = "%d|%d|%d|%d" % [hbp, streak_count, scripture_count, score]
	if key == _stats_key:
		return
	_stats_key = key
	var mult: float = Balance.streak_multiplier(streak_count)
	_hbp_label.text = "⚔ HBP %d   🔥 x%.1f" % [hbp, mult]
	_band_label.text = "Streak: %d" % streak_count
	_scr_label.text = "📖 Scriptures %d" % scripture_count
	_score_label.text = "Score %d" % score


func set_objective(text: String) -> void:
	if _objective_label.text != text:
		_objective_label.text = text


func set_status(text: String) -> void:
	if _status_label.text != text:
		_status_label.text = text


func set_prompt(text: String) -> void:
	if _prompt_label.text != text:
		_prompt_label.text = text


func show_message(text: String, duration: float = 3.2) -> void:
	_message_label.text = text
	_msg_timer = duration
	_message_label.modulate.a = 1.0


func show_title(best_text: String) -> void:
	_title_root.visible = true
	_best_label.text = best_text
	set_touch_enabled(false)
	if _start_btn != null:
		_start_btn.grab_focus()


func set_daily_button_text(text: String) -> void:
	if _daily_btn != null:
		_daily_btn.text = text


func set_leaderboard_text(text: String) -> void:
	if _leaderboard_label != null:
		_leaderboard_label.text = text


func hide_title() -> void:
	_title_root.visible = false
	get_viewport().gui_release_focus()
	set_touch_enabled(true)


func show_pause(on: bool) -> void:
	_pause_root.visible = on
	set_touch_enabled(not on)
	if on and _resume_btn != null:
		_resume_btn.grab_focus()
	elif not on:
		get_viewport().gui_release_focus()


func show_ending(rank: String, stats_text: String) -> void:
	_ending_root.visible = true
	_ending_rank.text = "RANK  " + rank
	_ending_stats.text = stats_text
	set_touch_enabled(false)
	if _again_btn != null:
		_again_btn.grab_focus()


func hide_ending() -> void:
	_ending_root.visible = false
	get_viewport().gui_release_focus()


func set_reduce_motion(on: bool) -> void:
	if _reduce_check != null:
		_reduce_check.set_pressed_no_signal(on)


func set_graphics_quality(q: String) -> void:
	if _gfx_option == null:
		return
	var idx: int = {"performance": 0, "balanced": 1, "pretty": 2}.get(q, 1)
	_gfx_option.select(idx)


func set_touch_enabled(on: bool) -> void:
	if _slash_btn != null:
		_slash_btn.disabled = not on
	if _use_btn != null:
		_use_btn.disabled = not on
	if _joy_base != null:
		_joy_base.visible = on
		_joy_knob.visible = on
