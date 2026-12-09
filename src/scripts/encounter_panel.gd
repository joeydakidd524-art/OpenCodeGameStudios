class_name EncounterPanel
extends CanvasLayer
## Habit encounter: [GIVE IN] vs [SOLVE IT] choice, then one of four timed
## micro-problems (Gambler=odds, Smoky=breath timing, Pink Slip=priority
## order, Junk Monger=budget fit), then a lesson card. Main owns scoring/HP;
## this panel emits facts: gave_in / solved(tier, hearts_left, time_left) /
## failed. World pauses while visible (Main state machine).

signal gave_in(habit_id: String)
signal solved(habit_id: String, tier: int, hearts_left: int, time_left: float)
signal solve_failed(habit_id: String)
signal lesson_dismissed

var _root: Control
var _title: Label
var _flavor: Label
var _hearts: Label
var _timer_bar: ProgressBar
var _body: VBoxContainer
var _feedback: Label
var _active: bool = false
var _kind: String = ""
var _habit_id: String = ""
var _tier: int = 1
var _hearts_left: int = 3
var _time_left: float = 15.0
var _time_total: float = 15.0
var _rng := RandomNumberGenerator.new()

# --- breath timing state
var _breath_stage: int = 0
var _breath_needed: int = 3
var _breath_phase: float = 0.0
var _breath_cycle: float = 1.15
var _breath_btn: Button
var _breath_ring_label: Label

# --- priority state
var _priority_next: int = 0
var _priority_total: int = 3

# --- budget state
var _budget_items: Array = []
var _budget_limit: int = 10
var _budget_needed_idx: Array[int] = []
var _budget_selected: Array[bool] = []
var _budget_total_label: Label

# --- doomscroller focus-sequence state
var _focus_seq: Array[String] = []
var _focus_next: int = 0
var _focus_phase: String = ""
var _focus_t: float = 0.0
var _focus_display: Label = null
var _focus_buttons_root: Node = null
var _first_hint_shown: bool = false
var _panel_box: PanelContainer = null
var motion_reduced: bool = false
# --- sir later sprint state
var _sprint_needed: int = 10
var _sprint_progress: float = 0.0
var _sprint_bar: ProgressBar = null
var _sprint_label: Label = null
const FOCUS_POOL := ["🐶", "📚", "🌳", "🏃", "🎹", "🍎", "✏️", "🎨"]
const FOCUS_STEP_S := 0.85


func _ready() -> void:
	layer = 20
	_rng.randomize()
	_root = Control.new()
	_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.mouse_filter = Control.MOUSE_FILTER_STOP
	_root.visible = false
	add_child(_root)
	var dim := Panel.new()
	var dim_style := StyleBoxFlat.new()
	dim_style.bg_color = Color(0, 0, 0, 0.45)
	dim.add_theme_stylebox_override("panel", dim_style)
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	dim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(dim)
	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.add_child(center)
	var panel := PanelContainer.new()
	var ps := StyleBoxFlat.new()
	ps.bg_color = Color("#26331f")
	ps.corner_radius_top_left = 20
	ps.corner_radius_top_right = 20
	ps.corner_radius_bottom_left = 20
	ps.corner_radius_bottom_right = 20
	ps.border_color = Color(1, 1, 1, 0.35)
	ps.set_border_width_all(3)
	ps.content_margin_left = 26
	ps.content_margin_right = 26
	ps.content_margin_top = 22
	ps.content_margin_bottom = 22
	panel.add_theme_stylebox_override("panel", ps)
	panel.custom_minimum_size = Vector2(560, 0)
	center.add_child(panel)
	_panel_box = panel
	var vbox := VBoxContainer.new()
	vbox.add_theme_constant_override("separation", 12)
	panel.add_child(vbox)

	_title = _mk(30, Color("#ffe9a8"))
	_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(_title)
	_flavor = _mk(19, Color("#d8e2d8"))
	_flavor.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(_flavor)
	_hearts = _mk(20, Color("#ff9a9a"))
	_hearts.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(_hearts)
	_timer_bar = ProgressBar.new()
	_timer_bar.min_value = 0.0
	_timer_bar.show_percentage = false
	_timer_bar.custom_minimum_size = Vector2(0, 16)
	_timer_bar.focus_mode = Control.FOCUS_NONE
	var bg := StyleBoxFlat.new()
	bg.bg_color = Color(0.1, 0.1, 0.12)
	bg.corner_radius_top_left = 8
	bg.corner_radius_top_right = 8
	bg.corner_radius_bottom_left = 8
	bg.corner_radius_bottom_right = 8
	var fill := StyleBoxFlat.new()
	fill.bg_color = Color("#e8bc55")
	fill.corner_radius_top_left = 8
	fill.corner_radius_top_right = 8
	fill.corner_radius_bottom_left = 8
	fill.corner_radius_bottom_right = 8
	_timer_bar.add_theme_stylebox_override("background", bg)
	_timer_bar.add_theme_stylebox_override("fill", fill)
	vbox.add_child(_timer_bar)
	_body = VBoxContainer.new()
	_body.add_theme_constant_override("separation", 10)
	vbox.add_child(_body)
	_feedback = _mk(18, Color("#ffd9a8"))
	_feedback.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	vbox.add_child(_feedback)


func _mk(size: int, color: Color) -> Label:
	var l := Label.new()
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	l.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.8))
	l.add_theme_constant_override("outline_size", 5)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return l


func _btn(text: String, bg: Color = Color("#2e4a34"), font_size: int = 20) -> Button:
	var b := Button.new()
	b.text = text
	b.focus_mode = Control.FOCUS_ALL  # keyboard/gamepad navigable (game-ui-ux)
	b.add_theme_font_size_override("font_size", font_size)
	b.add_theme_color_override("font_color", Color.WHITE)
	var n := StyleBoxFlat.new()
	n.bg_color = bg
	n.corner_radius_top_left = 14
	n.corner_radius_top_right = 14
	n.corner_radius_bottom_left = 14
	n.corner_radius_bottom_right = 14
	n.border_color = Color(1, 1, 1, 0.3)
	n.set_border_width_all(2)
	n.content_margin_top = 10
	n.content_margin_bottom = 10
	n.content_margin_left = 14
	n.content_margin_right = 14
	b.add_theme_stylebox_override("normal", n)
	var h: StyleBoxFlat = n.duplicate() as StyleBoxFlat
	h.bg_color = bg.lightened(0.2)
	b.add_theme_stylebox_override("hover", h)
	var pr: StyleBoxFlat = n.duplicate() as StyleBoxFlat
	pr.bg_color = bg.darkened(0.2)
	b.add_theme_stylebox_override("pressed", pr)
	var dis: StyleBoxFlat = n.duplicate() as StyleBoxFlat
	dis.bg_color = Color(0.2, 0.2, 0.2, 0.8)
	b.add_theme_stylebox_override("disabled", dis)
	# ui-ux-pro-max priority 1: visible focus ring on panel buttons
	var foc: StyleBoxFlat = n.duplicate() as StyleBoxFlat
	foc.bg_color = Color(0, 0, 0, 0)
	foc.border_color = Color("#ffd94a")
	foc.set_border_width_all(3)
	b.add_theme_stylebox_override("focus", foc)
	b.add_theme_color_override("font_disabled_color", Color(0.75, 0.75, 0.75))
	b.custom_minimum_size = Vector2(0, 54)
	return b


func _clear_body() -> void:
	for c in _body.get_children():
		c.queue_free()


func is_visible_panel() -> bool:
	return _root.visible


## Reseed the mini-game RNG (daily-challenge determinism; Main calls per run).
func set_seed(value: int) -> void:
	_rng.seed = value


func hide_panel() -> void:
	_root.visible = false
	_active = false
	get_viewport().gui_release_focus()


# --------------------------------------------------------------- encounter

func _pop_in() -> void:
	if not is_instance_valid(_panel_box):
		return
	if motion_reduced:
		_panel_box.modulate.a = 1.0
		return
	_panel_box.modulate.a = 0.0
	var tw := create_tween()
	tw.tween_property(_panel_box, "modulate:a", 1.0, 0.18)


func show_encounter(habit_id: String, display_name: String, flavor: String, tier: int, time_seconds: float) -> void:
	_habit_id = habit_id
	_kind = habit_id
	_tier = clampi(tier, 1, 3)
	_hearts_left = 3
	_time_total = time_seconds
	_time_left = time_seconds
	_active = false  # timer starts only once solving begins
	_root.visible = true
	_pop_in()
	_title.text = _emoji(habit_id) + "  " + display_name.to_upper()
	_flavor.text = "\"" + flavor + "\""
	_hearts.text = ""
	_timer_bar.value = _time_total
	_timer_bar.max_value = _time_total
	_feedback.text = ""
	_clear_body()
	if not _first_hint_shown:
		_first_hint_shown = true
		_feedback.text = "💡 Tip: SOLVE IT earns HBP + builds your streak. GIVE IN costs 20 HP."
	var q := _mk(21, Color.WHITE)
	q.text = "Give in to %s — or solve its problem and beat it for good?" % display_name
	q.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_body.add_child(q)
	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 16)
	_body.add_child(row)
	var give_b := _btn("🎲 GIVE IN\n−20 Life · streak lost", Color("#7a3a34"))
	give_b.custom_minimum_size = Vector2(250, 84)
	give_b.pressed.connect(_on_give_in)
	row.add_child(give_b)
	var solve_b := _btn("🧩 SOLVE IT\n+HBP · streak grows", Color("#2e6b34"))
	solve_b.custom_minimum_size = Vector2(250, 84)
	solve_b.pressed.connect(_start_solve)
	row.add_child(solve_b)
	solve_b.grab_focus()


func _emoji(habit_id: String) -> String:
	match habit_id:
		"gambler": return "🎲"
		"smoky": return "🌫"
		"pinkslip": return "📋"
		"junkmonger": return "🛍"
		"doomscroller": return "📱"
		"procrastinator": return "🐌"
		"worrywisp": return "🌀"
	return "👾"


func _on_give_in() -> void:
	hide_panel()
	gave_in.emit(_habit_id)


func _start_solve() -> void:
	_active = true
	_hearts_left = 3
	_time_left = _time_total
	_update_hud_solve()
	_feedback.text = ""
	_clear_body()
	match _kind:
		"gambler": _build_odds()
		"smoky": _build_breath()
		"pinkslip": _build_priority()
		"junkmonger": _build_budget()
		"doomscroller": _build_focus()
		"procrastinator": _build_sprint()
		"worrywisp": _build_reframe()
		_: _build_odds()
	var first_btn: Button = _first_enabled_button(_body)
	if first_btn != null:
		first_btn.grab_focus()


func _first_enabled_button(n: Node) -> Button:
	if n is Button and not (n as Button).disabled:
		return n as Button
	for c in n.get_children():
		var found: Button = _first_enabled_button(c)
		if found != null:
			return found
	return null


func _update_hud_solve() -> void:
	_hearts.text = "❤❤❤".substr(0, _hearts_left * 2) if _hearts_left > 0 else "💔"
	_timer_bar.max_value = _time_total
	_timer_bar.value = _time_left


func _process(delta: float) -> void:
	if not _root.visible:
		return
	if _kind == "doomscroller" and _active and _focus_phase == "show" and is_instance_valid(_focus_display):
		_focus_t += delta
		var stage: int = int(_focus_t / FOCUS_STEP_S)
		if stage < _focus_seq.size():
			_focus_display.text = _focus_seq[stage]
		elif stage == _focus_seq.size():
			_focus_display.text = "❓"
		else:
			# flash sequence done — switch to input phase once
			_focus_phase = "input"
			_focus_display.text = "👉 Your turn — tap in order!"
			_build_focus_buttons()
	if _kind == "procrastinator" and _active and is_instance_valid(_sprint_bar):
		if _sprint_progress > 0.0:
			_sprint_progress = maxf(0.0, _sprint_progress - delta * 1.4)
			_sprint_bar.value = _sprint_progress
			if is_instance_valid(_sprint_label):
				_sprint_label.text = "Momentum: %d / %d tap START — don't stop!" % [int(_sprint_progress), _sprint_needed]
			if _sprint_progress <= 0.0:
				_lose_heart("🐌 Momentum died... Sir Later yawns. START NOW — tap tap tap!")
	if _kind == "smoky" and _active and _breath_btn != null and is_instance_valid(_breath_ring_label):
		_breath_phase += delta / _breath_cycle
		if _breath_phase >= 1.0:
			_breath_phase = fmod(_breath_phase, 1.0)
		var ring: float = 0.55 + _breath_phase * 0.9
		_breath_ring_label.text = "◯"
		_breath_ring_label.add_theme_font_size_override("font_size", int(54 * ring))
		_breath_ring_label.add_theme_color_override("font_color",
			Color("#b6ffb6") if _in_breath_window() else Color.WHITE)
	if _active:
		_time_left -= delta
		_timer_bar.value = maxf(0.0, _time_left)
		if _time_left <= 0.0:
			_fail("⏰ Time's up! The habit slips away... this time.")


func _lose_heart(feedback: String) -> void:
	_hearts_left -= 1
	_update_hud_solve()
	_feedback.text = feedback
	if _hearts_left <= 0:
		_fail("")


func _win() -> void:
	_active = false
	var tl: float = _time_left
	var hid: String = _habit_id
	hide_panel()
	solved.emit(hid, _tier, _hearts_left, tl)


func _fail(why: String) -> void:
	if not _active:
		return
	_active = false
	var hid: String = _habit_id
	hide_panel()
	if why != "":
		_feedback.text = why
	solve_failed.emit(hid)


# --------------------------------------------------------------- gambler: odds

const REFRAME_Q := [
	["\"I'll definitely fail tomorrow,\" your brain says. Most grounded response?", "I prepared some — first step: review topic one now", ["Yes, I'm doomed, why try", "Tests don't matter at all, never study"]],
	["One rejection arrives: \"No one will ever hire me.\" Grounded reply?", "One no is data about fit, not a verdict — apply to the next three", ["Everyone will always reject me", "Jobs are pointless, give up applying"]],
	["A cough starts: \"This must be something serious.\" Grounded reply?", "A cough is a symptom to watch, not a diagnosis — rest, fluids, doctor if it worsens", ["Web said the worst case is certain", "Ignore it completely forever"]],
	["Your friend hasn't replied in hours. Grounded reply?", "People get busy and forget — one kind follow-up beats scrolling their profile", ["They hate me now, obviously", "Message them twelve times today"]],
	["Money feels tight this month. Grounded first step?", "List income, then trim one essential expense this week", ["Panic-spend to feel better", "Never look at the numbers again"]],
	["Before presenting: \"Everyone will judge me.\" Grounded reply?", "Nervous energy helps focus — they came for the content, not a performance", ["They will definitely laugh at me", "Pretend to be sick and skip it"]],
]


const ODDS_Q := [
	["Which is MOST likely?", "Heads on 1 coin (1 in 2)", ["Heads twice on 2 coins (1 in 4)", "A specific number on 1 die (1 in 6)"]],
	["A wheel has 2 green slots and 1 red. You want red. Better bet?", "Red on 2-slot wheel (1 in 3)", ["Red on 38-slot wheel (1 in 38)", "Red on 100-slot wheel (1 in 100)"]],
	["Which game is fairest to YOU, the player?", "50/50 coin, payout 1:1", ["Pay 1 to win 0.9 on 50/50", "Pay 1 to win 100 on a 1-in-200 roll"]],
	["You flip heads twice in a row. Next flip?", "Still 1 in 2 for heads", ["Almost surely tails now", "Heads is 'due' — 3 in 4"]],
	["Casino rule: you LOSE your stake on red with prob 20/38 on a 38-wheel. House edge?", "About 5.3% against you every spin", ["0% — it's just luck", "5.3% in YOUR favour"]],
	["Which payout is a trap?", "Win 1 paid on a 35-to-1 event (1 in 36)", ["Win 1 paid on a 50/50 flip", "Win 9 paid on a 1-in-10 roll"]],
]


func _build_odds() -> void:
	var pool: Array = []
	for entry in ODDS_Q:
		pool.append(entry)
	var q: Array = pool[_rng.randi_range(0, pool.size() - 1)]
	var prompt := _mk(21, Color.WHITE)
	prompt.text = "🧩 " + String(q[0])
	prompt.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_body.add_child(prompt)
	var options: Array = [String(q[1])]
	for d in q[2]:
		options.append(String(d))
	options.shuffle()
	for opt in options:
		var b := _btn(String(opt), Color("#3d4a6b"), 19)
		var captured: String = String(opt)
		var correct: String = String(q[1])
		b.pressed.connect(func() -> void:
			if captured == correct:
				_win()
			else:
				b.disabled = true
				_lose_heart("✗ Gambler giggles: \"Try again, sucker — think odds!\"")
		)
		_body.add_child(b)


# --------------------------------------------------------------- smoky: breath

func _in_breath_window() -> bool:
	# mobile-games skill: avoid precise-timing requirements on touch —
	# windows kept generous (tier3 widened in v0.5), retries via hearts.
	var window: float = [0.38, 0.32, 0.28][_tier - 1]
	return absf(_breath_phase - 0.85) <= window * 0.5


func _build_breath() -> void:
	_breath_needed = [3, 4, 5][_tier - 1]
	_breath_stage = 0
	_breath_phase = 0.0
	_breath_cycle = [1.2, 1.1, 1.0][_tier - 1]
	var info := _mk(20, Color.WHITE)
	info.text = "🌫 Ride the craving wave: tap BREATHE when the ring turns GREEN (%d calm breaths)." % _breath_needed
	info.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_body.add_child(info)
	_breath_ring_label = _mk(60, Color.WHITE)
	_breath_ring_label.text = "◯"
	_breath_ring_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_body.add_child(_breath_ring_label)
	_breath_btn = _btn("💨 BREATHE (tap on green!)", Color("#2c6b5a"), 22)
	_breath_btn.custom_minimum_size = Vector2(0, 68)
	_breath_btn.pressed.connect(_on_breathe_tap)
	_body.add_child(_breath_btn)
	var prog := _mk(18, Color("#bfe3ff"))
	prog.name = "BreathProgress"
	prog.text = "Breaths: 0 / %d" % _breath_needed
	prog.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	prog.set_meta("is_breath_progress", true)
	_body.add_child(prog)


func _on_breathe_tap() -> void:
	if not _active:
		return
	if _in_breath_window():
		_breath_stage += 1
		_feedback.text = "✓ Calm breath %d/%d — the wave falls..." % [_breath_stage, _breath_needed]
		var prog: Node = _body.get_node_or_null("BreathProgress")
		if prog is Label:
			(prog as Label).text = "Breaths: %d / %d" % [_breath_stage, _breath_needed]
		if _breath_stage >= _breath_needed:
			_win()
	else:
		_lose_heart("✗ Too soon — wait for green. Breathe OUT and ride it.")


# --------------------------------------------------------------- pink slip: priority

const PRIORITY_SETS := [
	["Show up on time tomorrow", "Update your CV / résumé", "Ask a trusted mentor for advice"],
	["Make a simple list of jobs to apply to", "Send the first application today", "Follow up politely after applying"],
	["Sleep and eat properly tonight", "Practice talking about your skills", "Apply to 3 suitable jobs"],
	["Show up on time", "Prepare one good example of your work", "Ask a mentor to review it", "Panic-post about it online"],
	["Write down who can give you a reference", "Ask that person (today)", "Apply with the reference ready", "Wait a month in hope"],
	["Pick 3 target jobs", "Tailor each application", "Send all 3 this week", "Complain that nobody replies"],
]


func _build_priority() -> void:
	var set_idx: int = _rng.randi_range(0, PRIORITY_SETS.size() - 1)
	var cards: Array = (PRIORITY_SETS[set_idx] as Array).duplicate()
	_priority_next = 0
	_priority_total = cards.size()
	var info := _mk(20, Color.WHITE)
	info.text = "📋 Put Pink Slip back in his box: tap the actions in the RIGHT ORDER (%d steps)." % cards.size()
	info.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_body.add_child(info)
	var display: Array = cards.duplicate()
	display.shuffle()
	for card_text in display:
		var correct_text: String = String(cards[_priority_next]) if _priority_next < cards.size() else ""
		var b := _btn("•  " + String(card_text), Color("#4a4a6b"), 19)
		var ct: String = String(card_text)
		var expected: Array = cards
		b.pressed.connect(func() -> void:
			if _priority_next < expected.size() and ct == String(expected[_priority_next]):
				b.disabled = true
				b.text = "✓ " + ct
				_priority_next += 1
				_feedback.text = "✓ Step %d/%d done. Keep going." % [_priority_next, _priority_total]
				if _priority_next >= _priority_total:
					_win()
			else:
				_lose_heart("✗ Wrong order — what comes FIRST when you're knocked down?")
		)
		_body.add_child(b)


# --------------------------------------------------------------- junk monger: budget

const BUDGET_SETS := [
	{"budget": 12, "items": [["School shoes (NEEDED)", 7, true], ["Raincoat (NEEDED)", 5, true], ["Toy rocket", 6, false], ["Glow stickers", 4, false], ["Candy x10", 5, false]]},
	{"budget": 20, "items": [["Bus pass (NEEDED)", 9, true], ["Notebook (NEEDED)", 4, true], ["Game skin", 8, false], ["Plush toy", 7, false], ["Soda case", 6, false]]},
	{"budget": 30, "items": [["Interview shirt (NEEDED)", 14, true], ["Lunch for a week (NEEDED)", 12, true], ["Designer cap", 15, false], ["Phone charger (2nd)", 9, false], ["Party balloons", 11, false], ["Novel (nice-to-have)", 10, false]]},
	{"budget": 47, "items": [["Course fees (NEEDED)", 25, true], ["Work boots (NEEDED)", 18, true], ["Gift for a friend (NEEDED)", 4, true], ["Limited sneakers", 40, false], ["Snack hamper", 22, false], ["Extra gadget", 19, false], ["Magazines x6", 12, false]]},
]


func _build_budget() -> void:
	var pool_idx: int = _tier - 1 if _tier <= 2 else _rng.randi_range(1, BUDGET_SETS.size() - 1)
	var data_set: Dictionary = BUDGET_SETS[clampi(pool_idx, 0, BUDGET_SETS.size() - 1)]
	_budget_limit = int(data_set["budget"])
	_budget_items = (data_set["items"] as Array).duplicate()
	_budget_selected.clear()
	_budget_needed_idx.clear()
	for i in _budget_items.size():
		_budget_selected.append(false)
		if bool(_budget_items[i][2]):
			_budget_needed_idx.append(i)
	var info := _mk(20, Color.WHITE)
	info.text = "🛍 Budget battle: tap items to buy. You MUST afford every NEEDED item within %d coins. Junk stays on the shelf!" % _budget_limit
	info.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_body.add_child(info)
	_budget_total_label = _mk(20, Color("#ffe9a8"))
	_budget_total_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_body.add_child(_budget_total_label)
	var toggle_btns: Array[Button] = []
	for i in _budget_items.size():
		var item_name: String = String(_budget_items[i][0])
		var price: int = int(_budget_items[i][1])
		var b := _btn("%s — %d coins" % [item_name, price], Color("#5a4a6b"), 18)
		var idx: int = i
		b.toggle_mode = false
		b.pressed.connect(func() -> void:
			_budget_selected[idx] = not _budget_selected[idx]
			b.modulate = Color(1.25, 1.25, 1.25) if _budget_selected[idx] else Color.WHITE
			b.text = ("✓ " if _budget_selected[idx] else "") + "%s — %d coins" % [String(_budget_items[idx][0]), int(_budget_items[idx][1])]
			_refresh_budget_total()
		)
		_body.add_child(b)
		toggle_btns.append(b)
	var confirm := _btn("💰 CONFIRM PURCHASE", Color("#2e6b34"), 21)
	confirm.custom_minimum_size = Vector2(0, 60)
	confirm.pressed.connect(_confirm_budget)
	_body.add_child(confirm)
	_refresh_budget_total()


func _refresh_budget_total() -> void:
	var total: int = 0
	for i in _budget_items.size():
		if _budget_selected[i]:
			total += int(_budget_items[i][1])
	if is_instance_valid(_budget_total_label):
		var c: Color = Color("#ff9a9a") if total > _budget_limit else Color("#ffe9a8")
		_budget_total_label.text = "Total: %d / %d coins" % [total, _budget_limit]
		_budget_total_label.add_theme_color_override("font_color", c)


func _confirm_budget() -> void:
	if not _active:
		return
	var total: int = 0
	for i in _budget_items.size():
		if _budget_selected[i]:
			total += int(_budget_items[i][1])
	if total > _budget_limit:
		_lose_heart("✗ Over budget! The Monger cackles. Drop the junk, keep the NEEDED items.")
		return
	for idx in _budget_needed_idx:
		if not _budget_selected[idx]:
			_lose_heart("✗ Missing a NEEDED item: " + String(_budget_items[idx][0]) + ". Needs before shiny junk!")
			return
	_win()


# --------------------------------------------------------------- doomscroller: focus sequence

func _build_focus() -> void:
	_focus_phase = "show"
	_focus_t = 0.0
	_focus_next = 0
	var n: int = [3, 4, 5][_tier - 1]
	var pool: Array = FOCUS_POOL.duplicate()
	pool.shuffle()
	_focus_seq.clear()
	for i in n:
		_focus_seq.append(String(pool[i]))
	var info := _mk(20, Color.WHITE)
	info.text = "📱 The Doom-Scroller floods your mind! MEMORIZE the flashing sequence…"
	info.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_body.add_child(info)
	_focus_display = _mk(64, Color("#ffe9a8"))
	_focus_display.text = "◯"
	_focus_display.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_body.add_child(_focus_display)
	_focus_buttons_root = VBoxContainer.new()
	(_focus_buttons_root as VBoxContainer).add_theme_constant_override("separation", 8)
	_body.add_child(_focus_buttons_root)


func _build_focus_buttons() -> void:
	if not is_instance_valid(_focus_buttons_root):
		return
	var options: Array[String] = []
	for s in _focus_seq:
		options.append(s)
	var decoys: Array = FOCUS_POOL.duplicate()
	decoys.shuffle()
	var added: int = 0
	for d in decoys:
		if added >= 2:
			break
		if not options.has(String(d)):
			options.append(String(d))
			added += 1
	options.shuffle()
	var row_box := _focus_buttons_root as VBoxContainer
	for sym in options:
		var b := _btn(sym, Color("#4a3a6b"), 26)
		b.custom_minimum_size = Vector2(0, 58)
		var captured: String = sym
		b.pressed.connect(func() -> void:
			if _focus_next < _focus_seq.size() and captured == _focus_seq[_focus_next]:
				b.disabled = true
				b.text = "✓ " + captured
				b.modulate = Color(0.8, 1.3, 0.8)
				_focus_next += 1
				_feedback.text = "✓ %d/%d remembered. Focus!" % [_focus_next, _focus_seq.size()]
				if _focus_next >= _focus_seq.size():
					_win()
			else:
				_lose_heart("✗ The feed scrambled it! Next symbol: " +
					(_focus_seq[_focus_next] if _focus_next < _focus_seq.size() else "?"))
		)
		row_box.add_child(b)


# --------------------------------------------------------------- worry wisp: reframe

func _build_reframe() -> void:
	var pool: Array = []
	for entry in REFRAME_Q:
		pool.append(entry)
	var q: Array = pool[_rng.randi_range(0, pool.size() - 1)]
	var prompt := _mk(21, Color.WHITE)
	prompt.text = "🧩 " + String(q[0])
	prompt.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_body.add_child(prompt)
	var options: Array = [String(q[1])]
	for d in q[2]:
		options.append(String(d))
	options.shuffle()
	for opt in options:
		var b := _btn(String(opt), Color("#4a6b7a"), 19)
		var captured: String = String(opt)
		var correct: String = String(q[1])
		b.pressed.connect(func() -> void:
			if captured == correct:
				_win()
			else:
				b.disabled = true
				_lose_heart("✗ The Wisp giggles: \"See? Disaster!\" — pick the grounded thought.")
		)
		_body.add_child(b)


# --------------------------------------------------------------- sir later: sprint

func _build_sprint() -> void:
	_sprint_needed = [10, 14, 18][_tier - 1]
	_sprint_progress = 0.0
	var info := _mk(20, Color.WHITE)
	info.text = "🐌 Sir Later shrinks only for people who START. Mash the button — momentum decays if you idle!"
	info.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_body.add_child(info)
	_sprint_label = _mk(20, Color("#ffe9a8"))
	_sprint_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_sprint_label.text = "Momentum: 0 / %d" % _sprint_needed
	_body.add_child(_sprint_label)
	_sprint_bar = ProgressBar.new()
	_sprint_bar.min_value = 0.0
	_sprint_bar.max_value = float(_sprint_needed)
	_sprint_bar.value = 0.0
	_sprint_bar.show_percentage = false
	_sprint_bar.focus_mode = Control.FOCUS_NONE
	_sprint_bar.custom_minimum_size = Vector2(0, 20)
	var bg := StyleBoxFlat.new()
	bg.bg_color = Color(0.1, 0.1, 0.12)
	bg.corner_radius_top_left = 10
	bg.corner_radius_top_right = 10
	bg.corner_radius_bottom_left = 10
	bg.corner_radius_bottom_right = 10
	var fill := StyleBoxFlat.new()
	fill.bg_color = Color("#9fe86b")
	fill.corner_radius_top_left = 10
	fill.corner_radius_top_right = 10
	fill.corner_radius_bottom_left = 10
	fill.corner_radius_bottom_right = 10
	_sprint_bar.add_theme_stylebox_override("background", bg)
	_sprint_bar.add_theme_stylebox_override("fill", fill)
	_body.add_child(_sprint_bar)
	var b := _btn("👊 START NOW!", Color("#6b8a2c"), 26)
	b.custom_minimum_size = Vector2(0, 84)
	b.pressed.connect(func() -> void:
		if not _active:
			return
		_sprint_progress += 1.0
		_sprint_bar.value = _sprint_progress
		_sprint_label.text = "Momentum: %d / %d — YES! Keep going!" % [int(_sprint_progress), _sprint_needed]
		b.text = "👊 x%d START!" % int(_sprint_progress)
		if _sprint_progress >= float(_sprint_needed):
			_win()
	)
	_body.add_child(b)


# --------------------------------------------------------------- lesson card

func show_lesson(title: String, body_text: String, button_text: String = "Continue ➜") -> void:
	_active = false
	_root.visible = true
	_pop_in()
	_title.text = title
	_flavor.text = body_text
	_hearts.text = ""
	_timer_bar.value = 0
	_feedback.text = ""
	_topic_icon_reset()
	_clear_body()
	var b := _btn(button_text, Color("#2e6b34"), 22)
	b.custom_minimum_size = Vector2(0, 62)
	b.pressed.connect(func() -> void:
		hide_panel()
		lesson_dismissed.emit()
	)
	_body.add_child(b)
	b.grab_focus()


func _topic_icon_reset() -> void:
	pass
