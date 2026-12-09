extends Node
## v0.4 bot playtest: plays through real movement (HUD joystick vector),
## real interactions, and solves encounters by clicking the actual panel
## buttons (odds heuristic, breath timing, priority order lookup, budget
## needed-items, focus-sequence recall, sprint tapping). Prints BOT lines
## and a summary; exit code = hard-check failures.
## Run: godot --headless --path src res://tests/bot_playtest.tscn

var main: Node
var failures: int = 0
var checks: int = 0
var notes: Array[String] = []
var t_game: float = 0.0
var stuck_events: int = 0
var slash_stuns: int = 0
var _rng := RandomNumberGenerator.new()


func _check(cond: bool, label: String) -> void:
	checks += 1
	print(("PASS  " if cond else "FAIL  ") + label)
	if not cond:
		failures += 1


func _note(s: String) -> void:
	notes.append(s)
	print("NOTE  " + s)


func _frames(n: int) -> void:
	for i in n:
		await get_tree().physics_frame


func _ready() -> void:
	_rng.seed = 7
	_run()


func _set_joy(v: Vector2) -> void:
	if is_instance_valid(main) and is_instance_valid(main.hud):
		main.hud.joy_vector = v


func _steer_to(target: Vector2, timeout_s: float, arrive_dist: float = 30.0) -> bool:
	var waited: float = 0.0
	var sample_pos: Vector2 = main.player.position
	var sample_t: float = 0.0
	var nudge_dir := Vector2.ZERO
	var nudge_t: float = 0.0
	while waited < timeout_s:
		await get_tree().physics_frame
		waited += 1.0 / 60.0
		t_game += 1.0 / 60.0
		if int(main.state) != 1:  # PLAYING
			_set_joy(Vector2.ZERO)
			return false
		var to_t: Vector2 = target - main.player.position
		var dist: float = to_t.length()
		if dist < arrive_dist:
			_set_joy(Vector2.ZERO)
			return true
		sample_t += 1.0 / 60.0
		if sample_t >= 1.0:
			if main.player.position.distance_to(sample_pos) < 9.0 and dist > arrive_dist:
				stuck_events += 1
				nudge_dir = to_t.normalized().rotated(PI / 2.0) * (1.0 if _rng.randf() < 0.5 else -1.0)
				nudge_t = 0.7
				_note("stuck en route to %s at %s — sidestepping (event %d)" % [str(target), str(main.player.position), stuck_events])
			sample_pos = main.player.position
			sample_t = 0.0
		if nudge_t > 0.0:
			nudge_t -= 1.0 / 60.0
			_set_joy(nudge_dir)
		else:
			_set_joy(to_t.normalized() * clampf(dist / 90.0, 0.4, 1.0))
	_set_joy(Vector2.ZERO)
	return false


func _interact_kind(kind: String, timeout_s: float = 5.0) -> bool:
	var waited: float = 0.0
	while waited < timeout_s:
		await get_tree().physics_frame
		waited += 1.0 / 60.0
		t_game += 1.0 / 60.0
		if int(main.state) != 1:
			return false
		if String(main._current_interact.get("kind", "")) == kind:
			main._on_interact_key()
			return true
	return false


func _all_buttons(n: Node) -> Array:
	var out: Array = []
	if n is Button:
		out.append(n)
	for c in n.get_children():
		out.append_array(_all_buttons(c))
	return out


func _click(b: Button) -> void:
	if b != null and not b.disabled:
		b.emit_signal("pressed")


func _find_button_containing(substr: String) -> Button:
	for b in _all_buttons(main.panel._body):
		var btn := b as Button
		if btn.text.contains(substr) and not btn.disabled:
			return btn
	return null


func _dismiss_panel_button() -> bool:
	if int(main.state) != 3 and int(main.state) != 4:
		return false
	for b in _all_buttons(main.panel._body):
		var btn := b as Button
		if not btn.disabled:
			_click(btn)
			return true
	return false


func _odds_guess(question: String, options: Array) -> String:
	if question.contains("fairest"):
		for o in options:
			if String(o).contains("1:1"):
				return String(o)
	if question.contains("next flip"):
		for o in options:
			if String(o).contains("Still 1 in 2"):
				return String(o)
	if question.contains("House edge"):
		for o in options:
			if String(o).contains("About 5.3%"):
				return String(o)
	if question.contains("trap"):
		for o in options:
			if String(o).contains("35-to-1"):
				return String(o)
	var best: String = ""
	var best_n: int = 1 << 30
	for o in options:
		var s: String = String(o)
		var idx: int = s.find("1 in ")
		if idx >= 0:
			var num_str: String = s.substr(idx + 5)
			var n: int = 0
			for ch in num_str:
				if ch >= "0" and ch <= "9":
					n = n * 10 + int(ch)
				else:
					break
			if n > 0 and n < best_n:
				best_n = n
				best = s
	return best


func _solve_encounter() -> bool:
	var habit_id: String = String(main.panel._habit_id)
	var kind: String = String(main.panel._kind)
	_note("encounter with %s (tier %d) — solving via UI" % [habit_id, int(main.panel._tier)])
	await get_tree().process_frame
	main.panel._start_solve()
	var waited: float = 0.0
	var odds_t: float = 0.0
	var pri_t: float = 0.0
	var budget_stage: int = 0
	var budget_t: float = 0.0
	var breath_prev: bool = false
	var focus_recorded: Array[String] = []
	var focus_idx: int = 0
	var focus_t: float = 0.0
	var sprint_t: float = 0.0
	var wrong_guesses: Array[String] = []
	while waited < 30.0:
		await get_tree().physics_frame
		waited += 1.0 / 60.0
		t_game += 1.0 / 60.0
		if int(main.state) != 2:  # no longer ENCOUNTER
			break
		match kind:
			"gambler":
				odds_t += 1.0 / 60.0
				if odds_t > 0.35:
					odds_t = 0.0
					var question: String = ""
					var options: Array = []
					for c in main.panel._body.get_children():
						if c is Label and (c as Label).text.contains("?"):
							question = (c as Label).text
						if c is Button and not (c as Button).disabled and not wrong_guesses.has((c as Button).text):
							options.append((c as Button).text)
					var guess: String = _odds_guess(question, options)
					if guess != "":
						wrong_guesses.append(guess)
						for b in _all_buttons(main.panel._body):
							if (b as Button).text == guess:
								_click(b)
			"smoky":
				var w: bool = bool(main.panel._in_breath_window())
				if w and not breath_prev:
					main.panel._on_breathe_tap()
				breath_prev = w
			"pinkslip":
				pri_t += 1.0 / 60.0
				if pri_t > 0.3:
					pri_t = 0.0
					var btns := _all_buttons(main.panel._body)
					var texts: Array[String] = []
					for b in btns:
						texts.append(_button_base_text(b as Button))
					for s in EncounterPanel.PRIORITY_SETS:
						var arr: Array = s
						if arr.size() != texts.size():
							continue
						var match_all: bool = true
						for item in arr:
							if not texts.has(String(item)):
								match_all = false
						if match_all:
							var expected: String = String(arr[int(main.panel._priority_next)])
							for b in btns:
								if _button_base_text(b as Button) == expected:
									_click(b as Button)
							break
			"junkmonger":
				budget_t += 1.0 / 60.0
				if budget_stage == 0:
					for b in _all_buttons(main.panel._body):
						var btn := b as Button
						if btn.text.contains("(NEEDED)"):
							_click(btn)
					budget_stage = 1
				elif budget_stage == 1 and budget_t > 0.5:
					var confirm := _find_button_containing("CONFIRM")
					_click(confirm)
					budget_stage = 2
			"doomscroller":
				if String(main.panel._focus_phase) == "show" and is_instance_valid(main.panel._focus_display):
					var shown: String = String((main.panel._focus_display as Label).text)
					if EncounterPanel.FOCUS_POOL.has(shown) and (focus_recorded.is_empty() or focus_recorded[-1] != shown):
						focus_recorded.append(shown)
				elif String(main.panel._focus_phase) == "input":
					focus_t += 1.0 / 60.0
					if focus_t > 0.18 and focus_idx < focus_recorded.size():
						focus_t = 0.0
						var want: String = focus_recorded[focus_idx]
						for b in _all_buttons(main.panel._body):
							var btn := b as Button
							if _button_base_text(btn) == want and not btn.disabled:
								_click(btn)
								focus_idx += 1
								break
			"worrywisp":
				odds_t += 1.0 / 60.0
				if odds_t > 0.35:
					odds_t = 0.0
					var rw_q: String = ""
					for c in main.panel._body.get_children():
						if c is Label and (c as Label).text.contains("?"):
							rw_q = (c as Label).text.trim_prefix("🧩 ").strip_edges()
					for entry in EncounterPanel.REFRAME_Q:
						if String(entry[0]) == rw_q:
							for b in _all_buttons(main.panel._body):
								if (b as Button).text == String(entry[1]):
									_click(b as Button)
							break
			"procrastinator":
				sprint_t += 1.0 / 60.0
				if sprint_t > 0.12:
					sprint_t = 0.0
					_click(_find_button_containing("START"))
			_:
				pass
	var solved_it: bool = int(main.state) == 3 and main.hbp_total > 0
	_note("encounter %s ended state=%d hearts_left=%d after %.1fs game time" % [habit_id, int(main.state), int(main.panel._hearts_left), waited])
	return solved_it


func _button_base_text(b: Button) -> String:
	var t: String = b.text.strip_edges()
	t = t.trim_prefix("✓ ").trim_prefix("•  ").strip_edges()
	return t


func _nearest_habit() -> Habit:
	var best: Habit = null
	var best_d: float = 1e9
	for h in main.habits:
		var hh := h as Habit
		if hh.defeated:
			continue
		var d: float = hh.position.distance_to(main.player.position)
		if d < best_d:
			best_d = d
			best = hh
	return best


func _building_def(bname: String) -> Dictionary:
	for d in main.buildings_data:
		if String(d.get("name", "")) == bname:
			return d
	return {}


func _recover_to_playing() -> void:
	if int(main.state) == 2:
		await _solve_encounter()
	if int(main.state) == 3 or int(main.state) == 4:
		_dismiss_panel_button()
		await _frames(2)


## Walk to a target (handles en-route encounters/lesson cards), optionally
## firing an interact kind when its prompt appears. Returns arrival/interact.
func _play_to(target: Vector2, timeout_s: float, arrive_dist: float = 30.0, interact_kind: String = "") -> bool:
	var waited: float = 0.0
	var sample_pos: Vector2 = main.player.position
	var sample_t: float = 0.0
	var nudge_dir := Vector2.ZERO
	var nudge_t: float = 0.0
	while waited < timeout_s:
		await get_tree().physics_frame
		waited += 1.0 / 60.0
		t_game += 1.0 / 60.0
		var st: int = int(main.state)
		if st == 2:
			_set_joy(Vector2.ZERO)
			await _solve_encounter()
			continue
		if st == 3 or st == 4:
			_set_joy(Vector2.ZERO)
			_dismiss_panel_button()
			await _frames(2)
			continue
		if st != 1:
			_set_joy(Vector2.ZERO)
			return false
		if interact_kind != "" and String(main._current_interact.get("kind", "")) == interact_kind:
			main._on_interact_key()
			_set_joy(Vector2.ZERO)
			return true
		var to_t: Vector2 = target - main.player.position
		var dist: float = to_t.length()
		if dist < arrive_dist:
			_set_joy(Vector2.ZERO)
			return true
		sample_t += 1.0 / 60.0
		if sample_t >= 1.0:
			if main.player.position.distance_to(sample_pos) < 9.0 and dist > arrive_dist:
				stuck_events += 1
				nudge_dir = to_t.normalized().rotated(PI / 2.0) * (1.0 if _rng.randf() < 0.5 else -1.0)
				nudge_t = 0.7
				_note("stuck en route to %s at %s — sidestepping (event %d)" % [str(target), str(main.player.position), stuck_events])
			sample_pos = main.player.position
			sample_t = 0.0
		if nudge_t > 0.0:
			nudge_t -= 1.0 / 60.0
			_set_joy(nudge_dir)
		else:
			_set_joy(to_t.normalized() * clampf(dist / 90.0, 0.4, 1.0))
	_set_joy(Vector2.ZERO)
	return false


func _run() -> void:
	var scene: PackedScene = load("res://scenes/main.tscn")
	main = scene.instantiate()
	add_child(main)
	await _frames(5)
	_check(int(main.state) == 0, "boots to TITLE")
	main.hud._start_btn.emit_signal("pressed")
	await _frames(3)
	_check(int(main.state) == 1, "start button -> PLAYING")
	_note("run started at %s" % str(main.player.position))

	# 1) Common Tree west
	var tree_t0: float = t_game
	var reached_tree: bool = await _play_to(Vector2(300, 1450), 16.0, 80.0)
	_check(reached_tree or main._player_in_active_aura(), "reached Common Tree west (%.1fs)" % (t_game - tree_t0))
	_check(main._player_in_active_aura(), "common tree aura active on arrival")
	await _frames(90)
	_note("rested at tree 1.5s, HP=%d" % int(main.player.hp))

	# 2) Schoolhouse door -> enter -> scripture -> exit
	var door_in: Vector2 = _building_def("Schoolhouse").get("door_in", Vector2(430, 1455))
	var entered: bool = await _play_to(door_in, 16.0, 30.0, "enter")
	_check(entered and not main.current_interior.is_empty(), "entered schoolhouse interior")
	var stand_pos: Vector2 = (main.stands["prov_14_12"] as Node2D).position
	var read_it: bool = await _play_to(stand_pos, 14.0, 36.0, "scripture")
	await _frames(3)
	_check(read_it and main.collected_scriptures.has("prov_14_12"), "collected prov_14_12 scripture")
	_dismiss_panel_button()
	await _frames(3)
	_check(int(main.state) == 1, "scripture card dismissed -> PLAYING")
	var exit_pos: Vector2 = main.current_interior.get("exit_pos", Vector2.ZERO) if not main.current_interior.is_empty() else Vector2(600, -3436)
	await _play_to(exit_pos, 12.0, 36.0, "exit")
	_check(main.current_interior.is_empty(), "exited back outdoors")

	# 3) Seek nearest habit, slash when close, solve encounter via UI
	await _recover_to_playing()
	var seek_t: float = 0.0
	var target_habit: Habit = null
	while seek_t < 30.0 and int(main.state) == 1:
		await get_tree().physics_frame
		seek_t += 1.0 / 60.0
		t_game += 1.0 / 60.0
		target_habit = _nearest_habit()
		if target_habit == null:
			break
		var to_h: Vector2 = target_habit.position - main.player.position
		var dist_h: float = to_h.length()
		if dist_h < 62.0:
			if main.player.try_slash():
				slash_stuns += 1  # connected (stun or immediate encounter)
		_set_joy(to_h.normalized() * clampf(dist_h / 90.0, 0.45, 1.0))
		if seek_t > 2.0 and fmod(seek_t, 1.0) < 0.02:
			_note("seeking %s dist=%d" % [target_habit.habit_id, int(dist_h)])
	_set_joy(Vector2.ZERO)
	_check(int(main.state) == 2, "encounter triggered by walking into %s (%.1fs)" % [
		target_habit.habit_id if target_habit != null else "none", seek_t])
	_note("slash stuns landed during seek: %d" % slash_stuns)
	var hbp_before: int = main.hbp_total
	var hp_before_enc: float = main.player.hp
	if int(main.state) == 2:
		var solved_it: bool = await _solve_encounter()
		_note("solve attempt result: solved=%s hbp %d->%d hp %.0f->%.0f" % [str(solved_it), hbp_before, main.hbp_total, hp_before_enc, main.player.hp])
		_check(solved_it or main.hbp_total > hbp_before, "encounter solved through UI (hbp gained)")
		await _frames(3)
		_dismiss_panel_button()
		await _frames(3)
	_check(int(main.state) == 1, "back to PLAYING after encounter")

	# 4) Eat nearest apple (zone-aware: never target behind a locked gate)
	await _recover_to_playing()
	var apple_target: ApplePickup = null
	var apple_d: float = 1e9
	var gate2_open: bool = (main.gates["zone2"] as ZoneGate).opened
	var gate3_open: bool = (main.gates["zone3"] as ZoneGate).opened
	var castle_open: bool = (main.gates["castle"] as ZoneGate).opened
	for a in main.apples:
		var ap := a as ApplePickup
		if not is_instance_valid(ap) or ap.golden:
			continue
		var ay: float = ap.position.y
		if not gate2_open and ay < 1070.0:
			continue
		if not gate3_open and ay < 470.0:
			continue
		if not castle_open and ay < 300.0:
			continue
		if ap.position.distance_to(main.player.position) < apple_d:
			apple_d = ap.position.distance_to(main.player.position)
			apple_target = ap
	if apple_target != null:
		_note("targeting apple at %s (gate2_open=%s)" % [str(apple_target.position), str(gate2_open)])
		await _recover_to_playing()
		await _play_to(apple_target.position, 40.0, 30.0, "apple")
		if main.player.barrier_timer <= 0.0 and not main.player.is_frozen():
			await _interact_kind("apple", 3.0)
		await _frames(2)
		if main.player.barrier_timer > 0.0:
			_note("apple outcome: GOOD (barrier %.0fs, %d charges)" % [main.player.barrier_timer, main.player.barrier_charges])
			_check(true, "apple eaten: good outcome")
		elif main.player.is_frozen():
			_note("apple outcome: BAD (frozen %.1fs)" % main.player.frozen_timer)
			_check(true, "apple eaten: bad outcome (frozen)")
			var thaw_t: float = 0.0
			while main.player.is_frozen() and thaw_t < 9.0:
				await get_tree().physics_frame
				thaw_t += 1.0 / 60.0
				t_game += 1.0 / 60.0
			_note("thawed after %.1fs (HP now %d)" % [thaw_t, int(main.player.hp)])
		else:
			_check(false, "apple eaten: no barrier/freeze observed")
	else:
		_note("no apples on ground to eat")

	# 5) Locked Zone-2 gate blocks northward progress
	var gate_before_y: float = main.player.position.y
	var reached_gate: bool = await _play_to(Vector2(1200, 990), 22.0, 42.0)
	await _frames(20)
	var gate2_now: bool = (main.gates["zone2"] as ZoneGate).opened
	if gate2_now:
		_note("zone2 gate OPEN at %d HBP — bot crossed legitimately (y=%d)" % [main.hbp_total, int(main.player.position.y)])
		_check(main.player.position.y < 1045.0, "open gate lets player cross north (y=%d, arrived=%s)" % [int(main.player.position.y), str(reached_gate)])
	else:
		_note("zone2 gate still locked at %d HBP — held south (y=%d)" % [main.hbp_total, int(main.player.position.y)])
		_check(main.player.position.y > 1040.0, "locked gate holds player south (y=%d, arrived=%s)" % [int(main.player.position.y), str(reached_gate)])
	_note("gate test: start_y=%d end_y=%d stuck_events=%d total_game_time=%.1fs" % [int(gate_before_y), int(main.player.position.y), stuck_events, t_game])

	print("--- BOT SUMMARY ---")
	print("checks=%d failures=%d stuck=%d slash_stuns=%d game_time=%.1fs hp=%d hbp=%d scriptures=%d" % [
		checks, failures, stuck_events, slash_stuns, t_game, int(main.player.hp), main.hbp_total, main.collected_scriptures.size()])
	for n in notes:
		print("NOTE " + n)
	get_tree().quit(1 if failures > 0 else 0)
