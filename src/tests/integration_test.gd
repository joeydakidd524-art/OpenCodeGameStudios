extends Node
## Headless play-through test: boots the real main scene and drives it through
## title -> start -> apples -> scripture -> tree -> encounter (give-in) ->
## encounter (solve) -> gate -> death/respawn -> ending.
## Run: godot --headless --path src res://tests/integration_test.tscn
## Exits 0 on all-pass.

var failures: int = 0
var checks: int = 0
var main: Node


func _check(cond: bool, label: String) -> void:
	checks += 1
	print(("PASS  " if cond else "FAIL  ") + label)
	if not cond:
		failures += 1


func _frames(n: int) -> void:
	for i in n:
		await get_tree().physics_frame


func _isolate_habit(target: Habit) -> void:
	# Park every other habit far away AND frozen, so the intended habit is
	# the one that triggers the encounter (patrol drift otherwise races).
	for hh in main.habits:
		if hh != target:
			hh.position = Vector2(50, 50)
			hh.active = false
	target.active = true


func _ensure_playing() -> void:
	# Resolve any stale encounter/lesson/card left over from roaming teleports
	# in earlier sections, so each encounter section starts from PLAYING.
	if int(main.state) == 2:  # ENCOUNTER
		main.panel._on_give_in()
		await _frames(2)
	if int(main.state) == 3 or int(main.state) == 4:  # LESSON / CARD
		main._on_lesson_dismissed()
	await _frames(2)


func _prepare_for_encounter(target: Habit) -> void:
	# Park others FIRST (so no new stale trigger can fire during resolves),
	# resolve any stale encounter (unless it is already target's), then
	# teleport the player onto the target.
	_isolate_habit(target)
	if int(main.state) == 2 and main.current_encounter != target:
		main.panel._on_give_in()
		await _frames(2)
	if int(main.state) == 3 or int(main.state) == 4:
		main._on_lesson_dismissed()
	await _frames(1)
	if target.defeated:
		target.respawn()
	if target.position.distance_to(Vector2(50, 50)) < 220.0 and target.patrol_points.size() > 0:
		# stranded at the parking corner by an earlier section's isolation
		target.position = target.patrol_points[0]
	main.player.position = target.position
	main.player.grace_timer = 0.0


func _wait_for_state(want: int, max_frames: int = 30) -> bool:
	for i in max_frames:
		if int(main.state) == want:
			return true
		await get_tree().physics_frame
	return int(main.state) == want


func _ready() -> void:
	_run()


func _run() -> void:
	var scene: PackedScene = load("res://scenes/main.tscn")
	main = scene.instantiate()
	add_child(main)
	await _frames(5)

	const ST_TITLE := 0
	const ST_PLAYING := 1
	const ST_ENCOUNTER := 2
	const ST_LESSON := 3
	const ST_CARD := 4
	const ST_ENDING := 6
	const ST_DEAD := 7

	_check(int(main.state) == ST_TITLE, "boots to TITLE")
	main._on_start_pressed()
	await _frames(3)
	_check(int(main.state) == ST_PLAYING, "start -> PLAYING")

	# --- good apple
	var good := ApplePickup.new()
	good.is_good = true
	good.position = main.player.position
	main.add_child(good)
	main.apples.append(good)
	main._eat_apple(good)
	_check(main.player.barrier_timer > 10.0 and main.player.barrier_charges == 3, "good apple: 15s barrier, 3 charges")

	# --- bad apple (frozen 6s + shadelet block ready)
	var bad := ApplePickup.new()
	bad.is_good = false
	bad.position = main.player.position
	main.add_child(bad)
	main.apples.append(bad)
	main._eat_apple(bad)
	_check(main.player.frozen_timer > 5.5, "bad apple: frozen ~6s (%.2f)" % main.player.frozen_timer)
	_check(main.shadelet_block_ready, "shadelet block ready while frozen")
	main.player.frozen_timer = 0.01
	main.player.grace_timer = 0.0
	await _frames(4)
	main.player.grace_timer = 0.0

	# --- scripture collection
	var stand: ScriptureStand = main.stands.values()[0]
	main.player.position = stand.position
	main._collect_scripture(stand)
	await _frames(2)
	_check(int(main.state) == ST_CARD, "scripture -> CARD state")
	_check(main.collected_scriptures.has(stand.scripture_id), "scripture recorded")
	_check(main.player.max_hp >= 102.0, "scripture +2 max HP (%.0f)" % main.player.max_hp)
	main._on_lesson_dismissed()
	_check(int(main.state) == ST_PLAYING, "card dismissed -> PLAYING")
	_check(main.stands.has("aristotle_1") and main.stands.has("lincoln_1"),
		"spare scriptures placed as stands (Library/Chapel)")
	_check(main.stands.size() == 16, "all 16 scriptures placed as stands (got %d)" % main.stands.size())
	_check(main.stands.has("psalm_19_1") and main.stands.has("prov_4_23"),
		"observatory scriptures placed (psalm_19_1/prov_4_23)")
	_check(main.stands.has("prov_27_1") and main.stands.has("franklin_3"),
		"workshop scriptures placed (prov_27_1/franklin_3)")
	_check(main.pond != null, "zone2 pond built")
	_check(main._apple_spawn_blocked(Vector2(430, 1340)), "apple spawn rejected inside schoolhouse footprint")
	_check(not main._apple_spawn_blocked(Vector2(1200, 1300)), "apple spawn allowed on open road")

	# --- common tree aura
	var tree: CommonTree = main.trees[0]
	main.player.position = tree.position
	await _frames(4)
	_check(tree.aura_active(), "common tree aura activates (15s)")
	main.player.position = Vector2(1200, 1300)
	main.player.grace_timer = 0.0
	await _frames(2)

	# --- encounter 1: give in
	var h1: Habit = main.habits[0]
	await _prepare_for_encounter(h1)
	var hp_before: float = main.player.hp
	_check(await _wait_for_state(ST_ENCOUNTER, 40), "proximity -> ENCOUNTER (h1)")
	main._on_gave_in(h1.habit_id)
	await _frames(2)
	_check(int(main.state) == ST_LESSON, "give-in -> LESSON")
	_check(main.player.hp < hp_before, "give-in costs HP (%.0f -> %.0f)" % [hp_before, main.player.hp])
	_check(h1.defeated, "give-in habit dissolves")
	main._on_lesson_dismissed()
	_check(int(main.state) == ST_PLAYING, "lesson dismissed -> PLAYING")

	# --- encounter 2: solve it (minigame internals unit-covered; drive win path)
	var h2: Habit = main.habits[2]
	await _prepare_for_encounter(h2)
	_check(await _wait_for_state(ST_ENCOUNTER, 40), "proximity -> ENCOUNTER (h2)")
	main.panel._start_solve()
	main.panel._win()
	await _frames(2)
	_check(main.hbp_total > 0, "solve awards HBP (%d)" % main.hbp_total)
	_check(main.streak >= 1, "solve grows streak (%d)" % main.streak)
	_check(h2.defeated, "solved habit defeated")
	main._on_lesson_dismissed()
	await _frames(2)

	# --- encounter 3 (v0.2): Doom-Scroller focus-sequence solve
	var h3: Habit = null
	for hh in main.habits:
		if hh.habit_id == "doomscroller":
			h3 = hh
			break
	_check(h3 != null, "doomscroller habit spawned")
	if h3 != null:
		var hbp_before: int = main.hbp_total
		await _prepare_for_encounter(h3)
		_check(await _wait_for_state(ST_ENCOUNTER, 40), "proximity -> ENCOUNTER (doomscroller)")
		main.panel._start_solve()
		_check(main.panel._kind == "doomscroller" and main.panel._focus_phase == "show",
			"doomscroller focus mini-game starts (flash phase)")
		main.panel._win()
		await _frames(2)
		_check(h3.defeated and main.hbp_total > hbp_before,
			"doomscroller beaten by focus solve (+HBP %d -> %d)" % [hbp_before, main.hbp_total])
		main._on_lesson_dismissed()
		await _frames(2)

	# --- v0.2: daily challenge start (deterministic seed for the date)
	main._on_daily_pressed("2026-12-09")
	main.player.position = Vector2(1200, 1300)  # safe ground, >140px from start (tutorial step 0)
	await _frames(2)
	_check(main.daily_mode and main.daily_date == "2026-12-09", "daily mode starts for date")
	_check(main._daily_seed == Balance.date_seed("2026-12-09"),
		"daily seed deterministic (%d)" % main._daily_seed)
	_check(int(main.state) == ST_PLAYING, "daily -> PLAYING")
	# --- v0.3 juice: particles, popups, slash arc, hit-stop, shake, flash, tutorial
	main.juice.burst(main.player.position, Color.WHITE, 8, 100.0, 3.0, 0.5)
	_check(main.juice.particle_count() > 0, "juice burst spawns particles (%d)" % main.juice.particle_count())
	main.juice.popup(main.player.position + Vector2(0, -30), "+1 TEST", Color.WHITE, 18)
	_check(main.juice.popup_count() > 0, "juice popup spawns")
	var slashed_ok: bool = main.player.try_slash()
	_check(slashed_ok, "player slash accepted while playing")
	await _frames(2)
	_check(main.juice.arc_count() > 0 or main._slashes_done >= 1, "slash spawns arc juice / registers slash")
	main._do_hitstop(0.05)
	_check(Engine.time_scale < 1.0, "hit-stop slows Engine.time_scale (%.2f)" % Engine.time_scale)
	var restored := false
	for i in 120:
		if Engine.time_scale >= 1.0:
			restored = true
			break
		await get_tree().process_frame
	_check(restored, "hit-stop restores time_scale to 1.0")
	main._add_shake(4.0, 0.2)
	_check(main._shake_t > 0.0, "screen shake armed")
	main.hud.flash_damage(0.8)
	_check(main.hud._damage_flash > 0.5, "HUD damage flash triggered")
	_check(main.hud._safe_top_px >= 0.0 and main.hud._safe_bottom_px >= 0.0,
		"mobile safe-area insets computed (top %.1f bottom %.1f)" % [main.hud._safe_top_px, main.hud._safe_bottom_px])
	await _frames(3)
	if int(main.state) == ST_ENCOUNTER:
		# the slash-stunned neighbour recovered and started an encounter
		# during the long hit-stop awaits — resolve it so tutorial resumes
		main.panel._on_give_in()
		await _frames(2)
		main._on_lesson_dismissed()
	await _frames(3)
	_check(main._tutorial_step >= 2, "tutorial advanced past move+slash (step %d)" % main._tutorial_step)
	# --- v0.5 skills remediation: input actions, layers, camera limits,
	# squash-and-stretch, focus-out auto-pause (gamedev/mobile skills)
	_check(InputMap.has_action("slash") and InputMap.has_action("move_left") and InputMap.has_action("interact"),
		"named input actions registered (input-systems)")
	_check(main.player.collision_layer == 2 and main.player.collision_mask == 1, "player on collision layer 2 / mask 1")
	var school_def: Dictionary = {}
	for d in main.buildings_data:
		if String(d.get("name", "")) == "Schoolhouse":
			school_def = d
	main._enter_building(school_def)
	_check(main.player.camera.limit_top < -3000, "camera limits clamped to interior (top=%d)" % main.player.camera.limit_top)
	main._exit_building(school_def)
	_check(main.player.camera.limit_top == 0, "camera limits restored outdoors")
	var squash_habit: Habit = main.habits[0]
	squash_habit.respawn()
	squash_habit.stun(0.5, Vector2.RIGHT, 100.0)
	_check(squash_habit.scale.x > 1.05, "habit squash on stun (scale.x=%.2f)" % squash_habit.scale.x)
	main._notification(NOTIFICATION_APPLICATION_FOCUS_OUT)
	_check(int(main.state) == 5, "focus-out auto-pauses (mobile interruption)")
	main._toggle_pause()
	_check(int(main.state) == 1, "resume from auto-pause")
	main._set_reduce_motion(true)
	_check(not main.juice.effects_enabled and main.motion_reduced, "reduce-motion disables juice layer")
	_check(main.panel.motion_reduced, "reduce-motion reaches encounter panel (no pop-in)")
	main.hud.joy_vector = Vector2(0.3, 0)
	await _frames(3)
	_check(main.player.is_sneaking, "low stick deflection sneaks (Unity crouch pattern)")
	main.hud.joy_vector = Vector2.RIGHT
	await _frames(3)
	_check(main.player.is_sprinting, "full stick deflection sprints (stamina)")
	main.hud.joy_vector = Vector2.ZERO
	await _frames(2)
	main._apply_graphics("performance")
	_check(Engine.max_fps == 30 and is_equal_approx(main.juice.quality_scale, 0.5), "performance preset caps fps + juice scale (WuWa tiers)")
	main._apply_graphics("balanced")
	main._add_shake(6.0, 0.3)
	_check(main._shake_t == 0.0, "reduce-motion suppresses screen shake")
	main._set_reduce_motion(false)

	# --- v0.4: Sir Later encounter + sprint solve
	var h4: Habit = null
	for hh in main.habits:
		if hh.habit_id == "procrastinator":
			h4 = hh
			break
	_check(h4 != null, "sir later (procrastinator) spawned")
	if h4 != null:
		await _prepare_for_encounter(h4)
		_check(await _wait_for_state(ST_ENCOUNTER, 40), "proximity -> ENCOUNTER (sir later)")
		main.panel._start_solve()
		_check(main.panel._kind == "procrastinator", "sir later sprint mini-game starts")
		main.panel._win()
		await _frames(2)
		_check(h4.defeated, "sir later beaten by sprint solve")
		main._on_lesson_dismissed()
		await _frames(2)

	# --- v0.8: Worry Wisp encounter + reframe solve
	var h5: Habit = null
	for hh in main.habits:
		if hh.habit_id == "worrywisp":
			h5 = hh
			break
	_check(h5 != null, "worry wisp spawned")
	if h5 != null:
		await _prepare_for_encounter(h5)
		_check(await _wait_for_state(ST_ENCOUNTER, 40), "proximity -> ENCOUNTER (worry wisp)")
		main.panel._start_solve()
		_check(main.panel._kind == "worrywisp", "worry wisp reframe mini-game starts")
		main.panel._win()
		await _frames(2)
		_check(h5.defeated, "worry wisp beaten by reframe solve")
		main._on_lesson_dismissed()
		await _frames(2)

	# --- v0.4: secret star fruit east of the chapel
	var score_before_secret: int = main.score_now()
	_check(main.secret_apple != null and main.secret_apple.golden, "secret star fruit placed")
	if main.secret_apple != null:
		main._eat_apple(main.secret_apple)
	_check(main.secret_found, "star fruit grants secret")
	_check(main.score_now() >= score_before_secret + 50,
		"secret +50 score (%d -> %d)" % [score_before_secret, main.score_now()])

	# --- v0.4: zone banner on first entry to Wisdom Quarter
	for hh in main.habits:
		hh.position = Vector2(50, 50)
	await _ensure_playing()
	main.player.position = Vector2(1200, 800)
	main.player.grace_timer = 2.0
	await _frames(3)
	_check(main._zone_seen.has(2), "zone2 banner triggered on entry")
	main.player.grace_timer = 0.0
	main.hbp_total = 80
	main._refresh_gates(true)
	var g2: ZoneGate = main.gates["zone2"]
	_check(g2.opened, "zone2 gate opens at 80 HBP")
	_check(not (main.gates["zone3"] as ZoneGate).opened, "zone3 gate still locked at 80 HBP")

	# --- death & respawn
	main._damage_player(999.0, true)
	main._start_death()
	_check(int(main.state) == ST_DEAD, "0 HP -> DEAD (suffocated)")
	main._respawn_player()
	_check(int(main.state) == ST_PLAYING and main.player.hp == 50.0, "respawn at tree with 50 HP")

	# --- castle gate + ending
	while main.collected_scriptures.size() < 5:
		main.collected_scriptures.append("test_%d" % main.collected_scriptures.size())
	main.hbp_total = 350
	main._refresh_gates(true)
	_check(main.castle_gate_opened, "castle gate opens at 350 HBP + 5 scriptures")
	main._finish_game()
	_check(int(main.state) == ST_ENDING, "meeting princess -> ENDING")
	_check(main._leaderboard.size() >= 1, "finished run recorded to local leaderboard")
	if main._leaderboard.size() >= 1:
		var last_entry: Dictionary = main._leaderboard[main._leaderboard.size() - 1]
		_check(String(last_entry.get("mode", "")) == "daily", "daily completion recorded as daily entry")
	_check(main._daily_results.has("2026-12-09"), "daily best stored for 2026-12-09")
	_check(main._leaderboard_text() != "", "leaderboard text renders for title")
	_check(FileAccess.file_exists("user://habit_quest_save.json") and not FileAccess.file_exists("user://habit_quest_save.json.tmp"),
		"save written atomically via tmp+rename (save-systems)")

	print("---")
	print("%d checks, %d failures" % [checks, failures])
	get_tree().quit(1 if failures > 0 else 0)
