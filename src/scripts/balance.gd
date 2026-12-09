class_name BalanceKeeper
extends Node
## Autoload "Balance": loads data/balance_v0.1.json + data/content_v0.1.json.
## All tuning lives in the JSON files; gameplay code reads here, never hardcodes numbers.
## Dotted-path lookups: Balance.d("player.speed", 200.0)

var data: Dictionary = {}
var content: Dictionary = {}


func _ready() -> void:
	data = _load_json("res://data/balance_v0.1.json")
	content = _load_json("res://data/content_v0.1.json")
	_define_input_actions()
	if data.is_empty():
		push_warning("Balance: balance_v0.1.json missing/empty — using fallbacks.")
	if content.is_empty():
		push_warning("Balance: content_v0.1.json missing/empty — using fallbacks.")


## Robust input layer (gamedev input-systems skill): named actions by intent,
## physical-key bindings (AZERTY-positional WASD), radial deadzone via
## Input.get_vector. Gameplay code never reads raw keycodes anymore.
func _define_input_actions() -> void:
	var defs := {
		"move_left": [KEY_A, KEY_LEFT],
		"move_right": [KEY_D, KEY_RIGHT],
		"move_up": [KEY_W, KEY_UP],
		"move_down": [KEY_S, KEY_DOWN],
		"slash": [KEY_J, KEY_SPACE],
		"sprint": [KEY_SHIFT],
		"sneak": [KEY_C],
		"interact": [KEY_E, KEY_ENTER, KEY_KP_ENTER],
		"pause": [KEY_ESCAPE, KEY_P],
		"mute": [KEY_M],
	}
	for action in defs.keys():
		var created: bool = false
		if not InputMap.has_action(action):
			InputMap.add_action(action, 0.18)
			created = true
		if created:
			for key in defs[action]:
				var ev := InputEventKey.new()
				ev.physical_keycode = key
				InputMap.action_add_event(action, ev)


func _load_json(path: String) -> Dictionary:
	if not FileAccess.file_exists(path):
		push_warning("Balance: file not found: " + path)
		return {}
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		push_warning("Balance: cannot open " + path)
		return {}
	var parsed: Variant = JSON.parse_string(f.get_as_text())
	if typeof(parsed) != TYPE_DICTIONARY:
		push_warning("Balance: invalid JSON in " + path)
		return {}
	return parsed


func _walk(root: Dictionary, path: String) -> Variant:
	var cur: Variant = root
	for part in path.split("."):
		if typeof(cur) == TYPE_DICTIONARY and cur.has(part):
			cur = cur[part]
		else:
			return null
	return cur


## Numeric lookup with fallback. Balances are floats here; cast with int(...) at call sites.
func d(path: String, fallback: float = 0.0) -> float:
	var v: Variant = _walk(data, path)
	if v == null:
		return fallback
	return float(v)


func s(path: String, fallback: String = "") -> String:
	var v: Variant = _walk(data, path)
	if v == null:
		return fallback
	return String(v)


func dict_at(path: String) -> Dictionary:
	var v: Variant = _walk(data, path)
	if typeof(v) == TYPE_DICTIONARY:
		return v
	return {}


func content_at(path: String) -> Variant:
	return _walk(content, path)


func habit_def(habit_id: String) -> Dictionary:
	var h: Dictionary = dict_at("habits." + habit_id)
	if h.is_empty():
		h = {"display_name": habit_id, "damage": 10.0, "speed": 115.0, "awareness": 175.0}
	return h


func habit_content(habit_id: String) -> Dictionary:
	var h: Dictionary = dict_at("habits." + habit_id)  # balance dict (unused fallback path)
	var c: Variant = _walk(content, "habits." + habit_id)
	if typeof(c) == TYPE_DICTIONARY:
		return c
	return {"flavor": "", "givein_lessons": [], "solve_lessons": []}


## Pure scoring formula (unit-tested headlessly, see tests/logic_test.gd).
## HBP = round(base x difficulty x streak_mult x scripture_mult x princess_mult)
func calc_hbp(tier: int, streak: int, scripture_count: int, princess_id: String) -> int:
	var base: float = d("scoring.base_hbp", 10.0)
	var diff_mult: float = [1.0, 1.5, 2.0][clampi(tier, 1, 3) - 1]
	var streak_mult: float = streak_multiplier(streak)
	var scr_mult: float = 1.0 + d("scoring.scripture_hbp_bonus_pct", 0.02) * float(scripture_count)
	var p_mult: float = d("princesses." + princess_id + ".hbp_multiplier", 1.0)
	return maxi(1, int(round(base * diff_mult * streak_mult * scr_mult * p_mult)))


func streak_multiplier(consecutive_solves: int) -> float:
	var step: float = d("scoring.streak_step", 0.1)
	var cap: float = d("scoring.streak_cap", 2.0)
	return minf(1.0 + step * float(maxi(0, consecutive_solves)), cap)


## Run score per design doc section 13.2 (time bonus only applies once the princess is reached).
func calc_score(hbp_total: int, scripture_count: int, giveins: int, deaths: int, time_bonus: float) -> int:
	var v: int = hbp_total
	v += scripture_count * int(d("scoring.scripture_score", 20.0))
	v += int(round(time_bonus))
	v -= giveins * int(d("scoring.givein_penalty", 15.0))
	v -= deaths * int(d("scoring.death_penalty", 25.0))
	return maxi(0, v)


func rank_for_score(score: int) -> String:
	if score >= 600:
		return "S"
	if score >= 450:
		return "A"
	if score >= 300:
		return "B"
	if score >= 150:
		return "C"
	return "D"


## Deterministic daily-challenge seed from a "YYYY-MM-DD" date string (djb2).
## Same date -> same seed on every device, so daily runs are fair/comparable.
func date_seed(date_str: String) -> int:
	var h: int = 5381
	for i in date_str.length():
		h = ((h * 33) + date_str.unicode_at(i)) & 0x7fffffff
	return h
