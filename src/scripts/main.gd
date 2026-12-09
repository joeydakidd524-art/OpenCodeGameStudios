extends Node2D
## Habit Quest v0.1 — main controller & world builder.
## Builds the whole open world in code (ground drawn in _draw, entities are
## scripted nodes) so placeholder art can be swapped per-character later
## without touching gameplay. State machine:
## TITLE -> PLAYING <-> ENCOUNTER/LESSON/CARD/PAUSED -> DEAD -> PLAYING -> ENDING

enum GameState { TITLE, PLAYING, ENCOUNTER, LESSON, CARD, PAUSED, ENDING, DEAD }

const WORLD_RECT := Rect2(0, 0, 2400, 1600)
const PLAYER_START := Vector2(1200, 1490)
const PRINCESS_ORDER := ["aurelia", "brianna", "seraphine"]
const SAVE_PATH := "user://habit_quest_save.json"
const SAVE_VERSION := 2  # v1 = unversioned legacy; v2 = versioned + atomic writes

var state: GameState = GameState.TITLE
var player: Player
var shadelet: Shadelet
var hud: HUD
var panel: EncounterPanel
var audio: AudioManager
var gates: Dictionary = {}            # id -> ZoneGate
var trees: Array[CommonTree] = []
var habits: Array = []                # Habit nodes
var apples: Array = []                # ApplePickup nodes
var stands: Dictionary = {}           # scripture_id -> ScriptureStand
var buildings_data: Array = []        # dicts: name, pos, size, door_in, interior_center, exit_pos, entry_pos, zone, scriptures[]
var princess_node: PrincessNPC
var castle_gate_opened: bool = false

var current_princess: String = "aurelia"
var princess_names: Dictionary = {}
var hbp_total: int = 0
var streak: int = 0
var giveins: int = 0
var deaths: int = 0
var solved_count: int = 0
var run_time: float = 0.0
var collected_scriptures: Array[String] = []

var last_tree_pos: Vector2 = PLAYER_START
var current_interior: Dictionary = {}
var current_encounter: Habit = null
var shadelet_block_ready: bool = false
var suffocation_meter: float = 0.0

var _rng := RandomNumberGenerator.new()
var _hit_cd: Dictionary = {}          # Habit -> float
var _respawns: Array = []             # {habit, ready_msec}
var _pending_messages: Array[String] = []
var _apple_spawn_t: float = 8.0
var _death_t: float = 0.0
var _current_interact: Dictionary = {}
var _decor: Array = []
var _saved_best: int = 0
var _saved_best_rank: String = ""
var _saved_princess: String = "aurelia"
var _muted: bool = false
# v0.2: daily challenge + local leaderboard persistence
var daily_mode: bool = false
var daily_date: String = ""
var _daily_seed: int = 0
var _daily_results: Dictionary = {}   # date -> best entry dict for that date
var _leaderboard: Array = []          # finished-run entries, newest last (cap 30)
# v0.3 juice: particles/popups layer, camera shake, hit-stop, tutorial
var juice: JuiceLayer
var _shake_t: float = 0.0
var _shake_dur: float = 0.2
var _shake_mag: float = 0.0
var _hitstop_t: float = 0.0
var _tutorial_step: int = 0
var motion_reduced: bool = false
var graphics_quality: String = "balanced"
var _slashes_done: int = 0
var _apples_eaten: int = 0
# v0.4: pond, secret star fruit, zone banners, ambient leaves
var pond: Pond = null
var secret_apple: ApplePickup = null
var secret_found: bool = false
var _zone_seen: Array[int] = [1]
var _last_zone: int = 1
var _ambient_t: float = 0.3
const CAM_BASE := Vector2(0, -24)


# ---------------------------------------------------------------------- setup

func _ready() -> void:
	_rng.randomize()
	# FPS/graphics presets applied after save load (see _apply_graphics).
	_load_save()
	audio = AudioManager.new()
	audio.name = "AudioManager"
	add_child(audio)
	juice = JuiceLayer.new()
	juice.name = "JuiceLayer"
	add_child(juice)
	_apply_graphics(graphics_quality)

	_build_world_static()
	_build_gates()
	_build_buildings_and_interiors()
	_build_pond_and_secret()
	_build_castle()
	_build_trees()
	_build_habits()
	_build_player_and_shadelet()
	_build_apples_initial()

	hud = HUD.new()
	hud.name = "HUD"
	add_child(hud)
	hud.slash_pressed.connect(func() -> void: player.try_slash())
	hud.interact_pressed.connect(_on_interact_key)
	hud.pause_pressed.connect(_toggle_pause)
	hud.resume_pressed.connect(_toggle_pause)
	hud.restart_pressed.connect(_restart_run)
	hud.title_pressed.connect(_restart_run)
	hud.start_pressed.connect(_on_start_pressed)
	hud.daily_pressed.connect(func() -> void: _on_daily_pressed(""))
	hud.princess_picked.connect(func(pid: String) -> void: _set_princess(pid, false))
	hud.music_volume_changed.connect(func(db: float) -> void: audio.set_music_volume_db(db))
	hud.sfx_volume_changed.connect(func(db: float) -> void: audio.set_sfx_volume_db(db))

	panel = EncounterPanel.new()
	panel.name = "EncounterPanel"
	add_child(panel)
	panel.gave_in.connect(_on_gave_in)
	panel.solved.connect(_on_solved)
	panel.solve_failed.connect(_on_solve_failed)
	panel.lesson_dismissed.connect(_on_lesson_dismissed)

	player.stepped.connect(_on_player_stepped)
	player.slash_requested.connect(_on_slash)
	player.hp_changed.connect(func(hp_now: float, hp_max: float) -> void: hud.set_hp(hp_now, hp_max))

	_set_princess(_saved_princess, false)
	hud.call("_pick_princess", _saved_princess)
	hud.set_hp(player.hp, player.max_hp)
	hud.reduce_motion_changed.connect(_set_reduce_motion)
	hud.set_reduce_motion(motion_reduced)
	hud.graphics_changed.connect(_set_graphics_quality)
	hud.set_graphics_quality(graphics_quality)
	_set_reduce_motion(motion_reduced)
	_refresh_hud_stats()
	_enter_title()
	queue_redraw()


func _enter_title() -> void:
	state = GameState.TITLE
	_reset_time_effects()
	_apply_camera_limits()
	player.controls_enabled = false
	_set_habits_active(false)
	hud.show_title(_best_text())
	var today: String = Time.get_date_string_from_system()
	hud.set_daily_button_text("📅  DAILY CHALLENGE · %s\n(same seed for everyone today)" % today)
	hud.set_leaderboard_text(_leaderboard_text())


func _best_text() -> String:
	if _saved_best > 0:
		return "🏆 Best score: %d (Rank %s)" % [_saved_best, _saved_best_rank]
	return "No journey completed yet — the road awaits, hero."


func _on_start_pressed() -> void:
	_begin_run(false, "")


func _on_daily_pressed(date_override: String = "") -> void:
	var d: String = date_override if date_override != "" else Time.get_date_string_from_system()
	_begin_run(true, d)


## Shared run start. Daily mode reseeds every gameplay RNG from the date so
## all players face the same tiers/apples/lessons/mini-games that day.
func _begin_run(daily: bool, date_str: String) -> void:
	daily_mode = daily
	daily_date = date_str
	if daily:
		_apply_daily_seed(Balance.date_seed(date_str))
	_save_game(current_princess)
	_reset_time_effects()
	hud.hide_title()
	state = GameState.PLAYING
	player.controls_enabled = true
	_set_habits_active(true)
	_refresh_hud_stats()
	audio.play("bell", -8.0)
	if daily:
		hud.show_message("📅 DAILY CHALLENGE · %s\nSame road for everyone today. Solve well, hero! (seed %d)" % [date_str, _daily_seed], 4.5)
	else:
		hud.show_message("👑 Journey to %s!\nBeat bad habits by SOLVING their problems. Find 📖 Scriptures in buildings." % princess_names.get(current_princess, "your princess"), 4.5)


func _apply_daily_seed(seed_value: int) -> void:
	_daily_seed = seed_value
	_rng.seed = seed_value
	if is_instance_valid(panel):
		panel.set_seed(seed_value * 31 + 7)
	var idx: int = 0
	for h in habits:
		(h as Habit).reseed(seed_value + idx * 7919)
		idx += 1


func _restart_run() -> void:
	get_tree().reload_current_scene()


func _set_habits_active(on: bool) -> void:
	for h in get_tree().get_nodes_in_group("habits"):
		(h as Habit).active = on


# ------------------------------------------------------------------ juice fx

func _habit_color(habit_id: String) -> Color:
	match habit_id:
		"gambler": return Color("#7fb069")
		"smoky": return Color(0.65, 0.65, 0.7)
		"pinkslip": return Color("#e88ca0")
		"junkmonger": return Color("#c9b44a")
		"doomscroller": return Color("#8e6cc8")
		"procrastinator": return Color("#b8a6d9")
		"worrywisp": return Color("#9fb6c9")
	return Color.WHITE


func _apply_graphics(q: String) -> void:
	# WuWa-config preset tiers adapted to Godot (their patcher/CVars target a
	# different game+engine and are NOT copied): Performance / Balanced / Pretty(High-Visual).
	graphics_quality = q
	var mobile: bool = OS.has_feature("mobile")
	match q:
		"performance":
			Engine.max_fps = 30
			if is_instance_valid(juice):
				juice.quality_scale = 0.5
			if mobile:
				get_tree().root.content_scale_factor = 0.8
		"pretty":
			Engine.max_fps = 0
			if is_instance_valid(juice):
				juice.quality_scale = 1.0
			if mobile:
				get_tree().root.content_scale_factor = 1.0
		_:
			graphics_quality = "balanced"
			Engine.max_fps = 60 if mobile else 0
			if is_instance_valid(juice):
				juice.quality_scale = 0.85
			if mobile:
				get_tree().root.content_scale_factor = 1.0


func _set_graphics_quality(q: String) -> void:
	_apply_graphics(q)
	_save_game(current_princess)


func _set_reduce_motion(on: bool) -> void:
	motion_reduced = on
	if is_instance_valid(juice):
		juice.effects_enabled = not on
	if is_instance_valid(panel):
		panel.motion_reduced = on


func _add_shake(mag_px: float, dur: float) -> void:
	if dur <= 0.0 or mag_px <= 0.0 or motion_reduced:
		return
	_shake_mag = maxf(_shake_mag, mag_px)
	_shake_t = maxf(_shake_t, dur)
	_shake_dur = maxf(_shake_dur, dur)


func _do_hitstop(dur_real_s: float) -> void:
	if dur_real_s <= 0.0 or motion_reduced:
		return
	Engine.time_scale = 0.07
	_hitstop_t = maxf(_hitstop_t, dur_real_s)


func _cam_base_offset() -> Vector2:
	return player.cam_look_offset if is_instance_valid(player) else CAM_BASE


func _apply_camera_limits() -> void:
	# camera-systems skill: clamp view to the current area rect (world outdoors,
	# the room rect indoors) instead of showing void beyond level bounds.
	if not is_instance_valid(player) or player.camera == null:
		return
	var cam: Camera2D = player.camera
	if not current_interior.is_empty():
		var ic: Vector2 = current_interior["interior_center"]
		cam.limit_left = int(ic.x - 320)
		cam.limit_top = int(ic.y - 210)
		cam.limit_right = int(ic.x + 320)
		cam.limit_bottom = int(ic.y + 210)
	else:
		cam.limit_left = 0
		cam.limit_top = 0
		cam.limit_right = 2400
		cam.limit_bottom = 1600
	cam.reset_smoothing()


func _reset_time_effects() -> void:
	Engine.time_scale = 1.0
	_hitstop_t = 0.0
	_shake_t = 0.0
	_shake_mag = 0.0
	if is_instance_valid(player) and player.camera != null:
		player.camera.offset = _cam_base_offset()
		player.camera.zoom = Vector2.ONE


func _on_player_stepped() -> void:
	var on_road: bool = (player.position.x > 1145.0 and player.position.x < 1255.0) or \
		absf(player.position.y - 210.0) < 35.0 or absf(player.position.y - 740.0) < 35.0 or \
		absf(player.position.y - 1320.0) < 35.0
	var pitch: float = 1.28 if on_road else (0.82 if player.position.y < -1000.0 else 1.0)
	if player.is_sprinting:
		pitch *= 1.2
	elif player.is_sneaking:
		pitch *= 0.85
	audio.play("step", -18.0, pitch * _rng.randf_range(0.92, 1.12))
	if is_instance_valid(juice) and is_instance_valid(player) and state == GameState.PLAYING:
		juice.dust(player.position + Vector2(0, 20))


func _update_tutorial() -> void:
	match _tutorial_step:
		0:
			if player.position.distance_to(PLAYER_START) > 140.0:
				_tutorial_step = 1
				hud.show_message("⚔ SLASH habits (button / J / Space) to stun them — then SOLVE their problem!", 3.8)
		1:
			if _slashes_done >= 1:
				_tutorial_step = 2
				hud.show_message("🌳 Rest inside a Common Tree ring: 15s safe + healing. 📖 Enter buildings for Scriptures.", 3.8)
		2:
			if _player_in_active_aura() or collected_scriptures.size() > 0 or _apples_eaten > 0:
				_tutorial_step = 3
				hud.show_message("🍎 Apples are 50/50! Good = barrier, bad = frozen. Eat near a tree. Good luck, hero!", 3.8)


# ------------------------------------------------------------------ building

func _add_static_rect(center: Vector2, size: Vector2) -> StaticBody2D:
	var body := StaticBody2D.new()
	var shape := CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = size
	shape.shape = rect
	shape.position = center
	body.add_child(shape)
	add_child(body)
	return body


func _add_world_label(pos: Vector2, text: String, size: int = 19) -> WorldLabel:
	var l := WorldLabel.new()
	l.text = text
	l.font_size = size
	l.font_color = Color("#fff6d8")
	l.position = pos
	add_child(l)
	return l


func _build_world_static() -> void:
	# boundary walls
	_add_static_rect(Vector2(1200, -24), Vector2(2480, 48))
	_add_static_rect(Vector2(1200, 1624), Vector2(2480, 48))
	_add_static_rect(Vector2(-24, 800), Vector2(48, 1648))
	_add_static_rect(Vector2(2424, 800), Vector2(48, 1648))
	# deterministic decoration (seeded RNG: same layout every run)
	var drng := RandomNumberGenerator.new()
	drng.seed = 12345
	var roads_y := [210.0, 740.0, 1320.0]
	for i in 280:
		var p := Vector2(drng.randf_range(24, 2376), drng.randf_range(24, 1576))
		if p.x > 1132 and p.x < 1268:
			continue
		var on_road := false
		for ry in roads_y:
			if absf(p.y - ry) < 42:
				on_road = true
		if on_road:
			continue
		var kind: int = drng.randi_range(0, 2)
		_decor.append({"pos": p, "kind": kind, "s": drng.randf_range(0.8, 1.3),
			"c": drng.randi_range(0, 2)})


func _build_gates() -> void:
	var defs := [
		{"id": "zone2", "y": 1030.0, "hbp": 80, "scr": 0, "style": "hedge", "label": "School Meadow → Wisdom Quarter"},
		{"id": "zone3", "y": 470.0, "hbp": 200, "scr": 0, "style": "stone", "label": "Wisdom Quarter → Castle Hill"},
		{"id": "castle", "y": 300.0, "hbp": 350, "scr": 5, "style": "castle", "label": "Castle Gate"},
	]
	for d in defs:
		var gy: float = float(d["y"])
		# permanent hedge/stone side segments (no walking around the gate)
		_add_static_rect(Vector2(572, gy), Vector2(1145, 36))
		_add_static_rect(Vector2(1827, gy), Vector2(1145, 36))
		var gate := ZoneGate.new()
		gate.gate_id = String(d["id"])
		gate.required_hbp = int(d["hbp"])
		gate.required_scriptures = int(d["scr"])
		gate.style = String(d["style"])
		gate.position = Vector2(0, gy)
		add_child(gate)
		gates[String(d["id"])] = gate
	_refresh_gates(false)


func _building_defs() -> Array:
	return [
		{"name": "Schoolhouse", "pos": Vector2(430, 1340), "size": Vector2(260, 170),
		 "wall": Color("#cbb590"), "roof": Color("#9a4a3a"), "chapel": false, "zone": 1,
		 "scriptures": ["prov_14_12", "prov_21_5"], "interior": Vector2(600, -3400)},
		{"name": "Library", "pos": Vector2(360, 760), "size": Vector2(270, 180),
		 "wall": Color("#b8a888"), "roof": Color("#5a6b8a"), "chapel": false, "zone": 2,
		 "scriptures": ["prov_13_11", "aurelius_1", "franklin_1", "aristotle_1"], "interior": Vector2(2000, -3400)},
		{"name": "Chapel", "pos": Vector2(1980, 760), "size": Vector2(250, 190),
		 "wall": Color("#ddd5c2"), "roof": Color("#8a7a68"), "chapel": true, "zone": 2,
		 "scriptures": ["prov_7_14", "prov_16_32", "douglass_1", "lincoln_1"], "interior": Vector2(3400, -3400)},
		{"name": "Market Hall", "pos": Vector2(650, 915), "size": Vector2(280, 180),
		 "wall": Color("#cfb08a"), "roof": Color("#a86b3a"), "chapel": false, "zone": 2,
		 "scriptures": ["epictetus_1", "franklin_2"], "interior": Vector2(4800, -3400)},
		{"name": "Maker's Workshop", "pos": Vector2(2050, 1420), "size": Vector2(240, 160),
		 "wall": Color("#8a97a8"), "roof": Color("#a85f3a"), "chapel": false, "zone": 1,
		 "scriptures": ["prov_27_1", "franklin_3"], "interior": Vector2(6200, -3400)},
		{"name": "Observatory", "pos": Vector2(430, 250), "size": Vector2(240, 160),
		 "wall": Color("#7d8aa8"), "roof": Color("#33415e"), "chapel": false, "zone": 3,
		 "scriptures": ["psalm_19_1", "prov_4_23"], "interior": Vector2(7600, -3400)},
	]


func _build_buildings_and_interiors() -> void:
	var stand_offsets := [Vector2(-170, -90), Vector2(180, -40), Vector2(0, 70), Vector2(-40, -150)]
	for def in _building_defs():
		var pos: Vector2 = def["pos"]
		var size: Vector2 = def["size"]
		var b := Building.new()
		b.setup(String(def["name"]), size, def["wall"], def["roof"], bool(def["chapel"]))
		b.position = pos
		add_child(b)
		_add_static_rect(pos, size)
		var ic: Vector2 = def["interior"]
		var room := Vector2(640, 420)
		# interior perimeter walls (bottom split for the door gap)
		_add_static_rect(ic + Vector2(0, -room.y * 0.5), Vector2(room.x + 48, 24))
		_add_static_rect(ic + Vector2(-room.x * 0.5, 0), Vector2(24, room.y + 48))
		_add_static_rect(ic + Vector2(room.x * 0.5, 0), Vector2(24, room.y + 48))
		_add_static_rect(ic + Vector2(-194, room.y * 0.5), Vector2(299, 24))
		_add_static_rect(ic + Vector2(194, room.y * 0.5), Vector2(299, 24))
		var scr_ids: Array = def["scriptures"]
		for i in scr_ids.size():
			var stand := ScriptureStand.new()
			stand.scripture_id = String(scr_ids[i])
			stand.position = ic + (stand_offsets[i] as Vector2)
			add_child(stand)
			stands[String(scr_ids[i])] = stand
		var entry := {
			"name": String(def["name"]), "pos": pos, "size": size,
			"door_in": pos + Vector2(0, size.y * 0.5 + 30),
			"interior_center": ic,
			"exit_pos": ic + Vector2(0, room.y * 0.5 - 36),
			"entry_pos": ic + Vector2(0, room.y * 0.5 - 96),
			"zone": int(def["zone"]),
			"scriptures": scr_ids,
		}
		buildings_data.append(entry)
	_add_world_label(Vector2(1200, 1430), "🏫 Schoolhouse ←    Common Trees 🌳 heal & protect", 19)
	_add_world_label(Vector2(1200, 1080), "⬆  North road — gates open with Habit-Beat Points", 18)


func _build_pond_and_secret() -> void:
	pond = Pond.new()
	pond.position = Vector2(1500, 620)
	pond.radius = 64.0
	add_child(pond)
	_add_static_rect(Vector2(1500, 620), Vector2(122, 96))
	# secret Star Fruit east of the Chapel (guaranteed good when eaten)
	secret_apple = ApplePickup.new()
	secret_apple.golden = true
	secret_apple.is_good = true
	secret_apple.position = Vector2(2295, 770)
	add_child(secret_apple)
	apples.append(secret_apple)
	_add_world_label(Vector2(2190, 700), "🌟 something glitters east of the Chapel…", 16)


func _build_castle() -> void:
	# castle body north of the princess courtyard
	_add_static_rect(Vector2(1200, 100), Vector2(440, 140))
	princess_node = PrincessNPC.new()
	princess_node.position = Vector2(1200, 218)
	add_child(princess_node)
	_add_world_label(Vector2(1200, 262), "👑 Meet your princess here — once the Castle Gate opens", 17)


func _build_trees() -> void:
	var spots := [Vector2(300, 1450), Vector2(2100, 1220), Vector2(330, 620),
		Vector2(2070, 880), Vector2(2050, 390)]
	for p in spots:
		var t := CommonTree.new()
		t.position = p
		t.aura_radius = Balance.d("trees.aura_radius_px", 90.0)
		t.aura_duration = Balance.d("trees.aura_s", 15.0)
		add_child(t)
		trees.append(t)


func _build_habits() -> void:
	var defs := [
		["gambler", [Vector2(600, 1250), Vector2(1200, 1180), Vector2(1850, 1300), Vector2(1200, 1450)]],
		["gambler", [Vector2(900, 1380), Vector2(1500, 1200), Vector2(1500, 1480)]],
		["smoky", [Vector2(1200, 1150), Vector2(500, 1480), Vector2(1900, 1180)]],
		["smoky", [Vector2(800, 650), Vector2(1600, 900), Vector2(1200, 1000)]],
		["pinkslip", [Vector2(500, 850), Vector2(1200, 650), Vector2(1900, 950)]],
		["junkmonger", [Vector2(1200, 850), Vector2(700, 600), Vector2(1700, 980)]],
		["junkmonger", [Vector2(800, 380), Vector2(1700, 360), Vector2(1200, 420)]],
		["gambler", [Vector2(1200, 340), Vector2(1900, 180), Vector2(600, 200)]],
		["doomscroller", [Vector2(1200, 360), Vector2(700, 380), Vector2(1800, 340)]],
		["doomscroller", [Vector2(1500, 240), Vector2(900, 330), Vector2(1200, 400)]],
		["procrastinator", [Vector2(1200, 1260), Vector2(700, 1460), Vector2(1700, 1200)]],
		["procrastinator", [Vector2(900, 700), Vector2(1600, 980), Vector2(1200, 560)]],
		["worrywisp", [Vector2(800, 900), Vector2(1700, 620), Vector2(1200, 980)]],
		["worrywisp", [Vector2(600, 300), Vector2(1800, 250), Vector2(1200, 420)]],
	]
	for d in defs:
		var h := Habit.new()
		h.setup(String(d[0]), d[1])
		h.player_ref = null  # set after player exists
		add_child(h)
		habits.append(h)


func _build_player_and_shadelet() -> void:
	player = Player.new()
	player.position = PLAYER_START
	add_child(player)
	for h in habits:
		(h as Habit).player_ref = player
	shadelet = Shadelet.new()
	shadelet.position = PLAYER_START + Vector2(-38, -14)
	shadelet.follow_target = player
	add_child(shadelet)


const APPLE_SPAWNS := [Vector2(1980, 1240), Vector2(2220, 1300), Vector2(2040, 1150),
	Vector2(1250, 1210), Vector2(1150, 1390), Vector2(600, 760), Vector2(1750, 700),
	Vector2(1300, 820), Vector2(450, 1120), Vector2(1950, 1020), Vector2(900, 420),
	Vector2(1650, 340), Vector2(1200, 1500), Vector2(240, 1350)]


func _build_apples_initial() -> void:
	for i in 3:
		_spawn_apple_at(APPLE_SPAWNS[i % APPLE_SPAWNS.size()])


func _spawn_apple_at(p: Vector2) -> void:
	var a := ApplePickup.new()
	a.is_good = _rng.randf() < Balance.d("apples.good_chance", 0.5)
	a.position = p
	add_child(a)
	apples.append(a)


func _apple_spawn_blocked(p: Vector2) -> bool:
	# Never spawn inside solid geometry (buildings, pond, castle) — playtest
	# finding v0.4: a trickle apple landed inside the Schoolhouse footprint.
	for def in buildings_data:
		var bpos: Vector2 = def["pos"]
		var bsize: Vector2 = def["size"]
		if Rect2(bpos - bsize * 0.5 - Vector2(18, 18), bsize + Vector2(36, 36)).has_point(p):
			return true
	if Rect2(1500 - 79, 620 - 66, 158, 132).has_point(p):
		return true
	if Rect2(980, 30, 440, 140).has_point(p):
		return true
	return false


func _try_spawn_apple() -> void:
	if apples.size() >= int(Balance.d("apples.max_on_ground", 5.0)):
		return
	for attempt in 8:
		var p: Vector2 = APPLE_SPAWNS[_rng.randi_range(0, APPLE_SPAWNS.size() - 1)]
		p += Vector2(_rng.randf_range(-40, 40), _rng.randf_range(-40, 40))
		if _apple_spawn_blocked(p):
			continue
		if p.distance_to(player.position) < 90.0:
			continue
		var ok := true
		for a in apples:
			if (a as Node2D).position.distance_to(p) < 60.0:
				ok = false
		if ok:
			_spawn_apple_at(p)
			return


# --------------------------------------------------------------------- draw

func _draw() -> void:
	# world ground tiles (3 zone tints)
	for ty in 34:
		for tx in 50:
			var y: float = float(ty) * 48.0
			var base: Color
			if y < 470.0:
				base = Color("#51704f") if (tx + ty) % 2 == 0 else Color("#476347")
			elif y < 1070.0:
				base = Color("#6b8a4f") if (tx + ty) % 2 == 0 else Color("#5f7f46")
			else:
				base = Color("#79a05a") if (tx + ty) % 2 == 0 else Color("#6d9450")
			draw_rect(Rect2(float(tx) * 48.0, y, 48, 48), base)
	# roads
	var road_c := Color("#a08b6d")
	var road_edge := Color("#8a765c")
	draw_rect(Rect2(1145, 0, 110, 1600), road_c)
	draw_line(Vector2(1145, 0), Vector2(1145, 1600), road_edge, 4.0)
	draw_line(Vector2(1255, 0), Vector2(1255, 1600), road_edge, 4.0)
	for ry in [210.0, 740.0, 1320.0]:
		draw_rect(Rect2(0, ry - 35, 2400, 70), road_c)
		draw_line(Vector2(0, ry - 35), Vector2(2400, ry - 35), road_edge, 3.0)
		draw_line(Vector2(0, ry + 35), Vector2(2400, ry + 35), road_edge, 3.0)
	for dx in range(60, 2400, 90):
		draw_rect(Rect2(float(dx), 808, 34, 6), Color("#c9b48a"))
	# orchard (decoration trees east of Zone 1 — plain trees, not Common Trees)
	for p in [Vector2(1980, 1240), Vector2(2140, 1360), Vector2(2040, 1150), Vector2(2220, 1220)]:
		_draw_plain_tree(p)
	# scattered decor
	for item in _decor:
		var p: Vector2 = item["pos"]
		var s: float = float(item["s"])
		match int(item["kind"]):
			0:  # grass tuft
				for j in 3:
					var gx: float = p.x + (float(j) - 1.0) * 4.0 * s
					draw_line(Vector2(gx, p.y), Vector2(gx + 2, p.y - 9 * s), Color("#557f3e"), 2.0)
			1:  # flower
				var fc: Color = [Color("#e87aa0"), Color("#f2d35c"), Color("#f5f0e6")][int(item["c"])]
				draw_circle(p, 3.5 * s, fc)
				draw_circle(p + Vector2(0, -4 * s), 2.4 * s, fc.lightened(0.25))
			_:  # rock
				draw_circle(p, 6.0 * s, Color("#9aa0a8"))
				draw_circle(p + Vector2(-3 * s, -2 * s), 3.5 * s, Color("#b0b6bf"))
	# interiors floors + rugs
	for def in buildings_data:
		var ic: Vector2 = def["interior_center"]
		var room := Vector2(640, 420)
		for ty2 in 9:
			for tx2 in 14:
				var base2: Color = Color("#b59668") if (tx2 + ty2) % 2 == 0 else Color("#a8895c")
				draw_rect(Rect2(ic.x - room.x * 0.5 + float(tx2) * 48.0, ic.y - room.y * 0.5 + float(ty2) * 48.0, 48, 48), base2)
		draw_rect(Rect2(ic.x - 130, ic.y - 60, 260, 130), Color("#8a3f4a"))
		draw_rect(Rect2(ic.x - 190, ic.y - 150, 90, 44), Color("#7a5a38"))
		draw_rect(Rect2(ic.x + 100, ic.y - 150, 90, 44), Color("#7a5a38"))
		draw_rect(Rect2(ic.x - 60, ic.y + 120, 120, 30), Color("#6e4525"))
	# castle (north, Zone 3)
	_draw_castle()


func _draw_plain_tree(p: Vector2) -> void:
	draw_circle(p + Vector2(0, 18), 18.0, Color(0, 0, 0, 0.16))
	draw_rect(Rect2(p.x - 5, p.y - 4, 10, 22), Color("#7a5230"))
	draw_circle(p + Vector2(-14, -16), 16.0, Color("#4e8a3d"))
	draw_circle(p + Vector2(14, -18), 15.0, Color("#57954a"))
	draw_circle(p, 18.0, Color("#639f52"))


func _draw_castle() -> void:
	var banner: Color = Color("#d9a441")
	if princess_names.has(current_princess):
		pass
	match current_princess:
		"brianna": banner = Color("#5d8a4a")
		"seraphine": banner = Color("#c46a7d")
	# towers
	for tx in [995.0, 1200.0, 1405.0]:
		var th: float = 130.0 if tx == 1200.0 else 105.0
		draw_rect(Rect2(tx - 30, 170 - th, 60, th), Color("#9aa0a8"))
		draw_colored_polygon(PackedVector2Array([Vector2(tx - 36, 170 - th), Vector2(tx, 170 - th - 28), Vector2(tx + 36, 170 - th)]), Color("#6b7280"))
	# main keep
	draw_rect(Rect2(1010, 60, 380, 110), Color("#aab0ba"))
	for bx in range(1024, 1390, 36):
		draw_rect(Rect2(float(bx), 48, 20, 16), Color("#9aa0a8"))
	# gate doors (south face) + windows
	draw_rect(Rect2(1172, 118, 56, 52), Color("#6e4525"))
	for wx in [1060.0, 1120.0, 1280.0, 1340.0]:
		draw_rect(Rect2(wx, 92, 20, 28), Color("#ffd97a"))
	# banners in the princess colour
	for bx2 in [1090.0, 1290.0]:
		draw_rect(Rect2(bx2, 66, 26, 52), banner)
		draw_colored_polygon(PackedVector2Array([Vector2(bx2, 118), Vector2(bx2 + 13, 128), Vector2(bx2 + 26, 118)]), banner)


# -------------------------------------------------------------------- loops

func _current_zone() -> int:
	if not current_interior.is_empty():
		return int(current_interior.get("zone", 1))
	var y: float = player.position.y
	if y < 470.0:
		return 3
	if y < 1070.0:
		return 2
	return 1


func score_now() -> int:
	var v: int = Balance.calc_score(hbp_total, collected_scriptures.size(), giveins, deaths, 0.0)
	if secret_found:
		v += int(Balance.d("scoring.secret_bonus", 50.0))
	return v


func _refresh_hud_stats() -> void:
	hud.set_stats(hbp_total, streak, collected_scriptures.size(), score_now())


func _process(delta: float) -> void:
	# hit-stop: brief slow-mo budgeted in REAL seconds
	if _hitstop_t > 0.0:
		var ts: float = maxf(Engine.time_scale, 0.01)
		_hitstop_t -= delta / ts
		if _hitstop_t <= 0.0:
			Engine.time_scale = 1.0
			_hitstop_t = 0.0
	# camera shake + zoom-punch decay
	if is_instance_valid(player) and player.camera != null:
		if _shake_t > 0.0:
			_shake_t = maxf(0.0, _shake_t - delta)
			var frac: float = _shake_t / maxf(_shake_dur, 0.01)
			player.camera.offset = _cam_base_offset() + Vector2(
				_rng.randf_range(-1.0, 1.0), _rng.randf_range(-1.0, 1.0)) * _shake_mag * frac
			if _shake_t <= 0.0:
				_shake_mag = 0.0
				player.camera.offset = _cam_base_offset()
		else:
			player.camera.offset = _cam_base_offset()
		if player.camera.zoom.x > 1.001:
			player.camera.zoom = player.camera.zoom.lerp(Vector2.ONE, minf(1.0, delta * 7.0))
	if state == GameState.PLAYING or state == GameState.ENCOUNTER or \
			state == GameState.LESSON or state == GameState.CARD:
		run_time += delta
	# habit respawns (wall-clock based; fine during panels, paused excluded)
	var now_ms: int = Time.get_ticks_msec()
	for i in range(_respawns.size() - 1, -1, -1):
		if now_ms >= int(_respawns[i]["ready_msec"]):
			var h: Habit = _respawns[i]["habit"]
			if is_instance_valid(h):
				h.respawn()
			_respawns.remove_at(i)
	# apple trickle spawns while playing
	if state == GameState.PLAYING:
		_update_tutorial()
		_check_zone_banner()
		_ambient_t -= delta
		if _ambient_t <= 0.0 and is_instance_valid(juice) and is_instance_valid(player):
			_ambient_t = 0.5
			var leaf_cols := [Color(0.45, 0.75, 0.35, 0.8), Color(0.85, 0.75, 0.3, 0.8), Color(0.9, 0.6, 0.3, 0.8)]
			juice.spawn_particle(player.position + Vector2(_rng.randf_range(-300, 300), _rng.randf_range(-220, 60)),
				Vector2(_rng.randf_range(-22, -4), _rng.randf_range(10, 26)),
				leaf_cols[_rng.randi_range(0, 2)], 3.0, 3.2, 6.0)
		_apple_spawn_t -= delta
		if _apple_spawn_t <= 0.0:
			_try_spawn_apple()
			_apple_spawn_t = _rng.randf_range(
				Balance.d("apples.spawn_interval_min_s", 12.0),
				Balance.d("apples.spawn_interval_max_s", 20.0))
	# death beat
	if state == GameState.DEAD:
		_death_t -= delta
		if _death_t <= 0.0:
			_respawn_player()
	# audio ambience/music state
	audio.zone = _current_zone() if is_instance_valid(player) else 1
	audio.music_active = state == GameState.PLAYING or state == GameState.ENCOUNTER
	audio.ambience_active = _player_in_active_aura()
	audio.danger_active = player != null and player.is_frozen() and suffocation_meter > 0.25
	_refresh_status_text()


func _check_zone_banner() -> void:
	var z: int = _current_zone()
	if z == _last_zone:
		return
	_last_zone = z
	if _zone_seen.has(z):
		return
	_zone_seen.append(z)
	audio.play("bell", -14.0)
	match z:
		2:
			hud.show_message("📚 WISDOM QUARTER\nLibrary (west) · Chapel (east, 🌟 east of it) · pond to rest your eyes", 4.2)
		3:
			hud.show_message("🏰 CASTLE HILL\nDoom-Scrollers haunt the north road; Sir Later naps en route. The Castle Gate nears!", 4.2)


func _refresh_status_text() -> void:
	if not is_instance_valid(hud):
		return
	var t: String = ""
	if state == GameState.PLAYING and is_instance_valid(player):
		if player.is_frozen():
			t = "🧊 FROZEN %.1fs — Shadelet blocks ONE hit!" % player.frozen_timer
		elif player.barrier_timer > 0.0:
			t = "🛡 Energy barrier %.0fs · %d hit(s) left" % [player.barrier_timer, player.barrier_charges]
		elif _player_in_active_aura():
			var tree := _active_aura_tree()
			if tree != null:
				t = "🌳 Common Tree — safe %.0fs · healing…" % tree.aura_timer
		elif player.slump_timer > 0.0:
			t = "😔 Slumped… speed reduced"
		elif player.grace_timer > 0.0:
			t = "✨ Safe moment…"
	hud.set_status(t)
	hud.set_objective(_objective_text())


func _objective_text() -> String:
	var g2: ZoneGate = gates.get("zone2")
	var g3: ZoneGate = gates.get("zone3")
	var gc: ZoneGate = gates.get("castle")
	if gc != null and gc.opened:
		return "👑 Meet %s at the castle (north)!" % princess_names.get(current_princess, "your princess")
	if g3 != null and g3.opened:
		return "Castle Gate needs 350 HBP + %d/5 Scriptures (HBP %d)" % [collected_scriptures.size(), hbp_total]
	if g2 != null and g2.opened:
		return "Next gate: 200 HBP for Castle Hill — you have %d" % hbp_total
	return "Next gate: 80 HBP to Wisdom Quarter — you have %d · 📖 in buildings" % hbp_total


func _player_in_active_aura() -> bool:
	return _active_aura_tree() != null


func _active_aura_tree() -> CommonTree:
	if not is_instance_valid(player):
		return null
	for t in trees:
		if t.aura_active() and player.position.distance_to(t.position) <= t.aura_radius:
			return t
	return null


func _physics_process(delta: float) -> void:
	if state != GameState.PLAYING:
		return
	player.touch_vector = hud.joy_vector if is_instance_valid(hud) else Vector2.ZERO

	# hit cooldowns
	for h in habits:
		var hh := h as Habit
		if _hit_cd.has(hh):
			_hit_cd[hh] = maxf(0.0, float(_hit_cd[hh]) - delta)

	# Common Tree auras: activate, heal, set habit repulsion
	var in_aura := false
	for t in trees:
		var d: float = player.position.distance_to(t.position)
		if d <= t.aura_radius and not t.aura_active():
			t.activate()
			last_tree_pos = t.position
			audio.play("bell", -10.0)
			audio.play("leaf_rustle", -14.0)
			if is_instance_valid(juice):
				juice.sparkle(t.position + Vector2(0, -24), Color("#9fe8a0"), 14)
				juice.ring(t.position, Color(0.6, 1.0, 0.6, 0.8), t.aura_radius, 0.6, 3.0)
			var msg: String = "🌳 Common Tree! Bad habits kept away for 15s. Rest & heal."
			if collected_scriptures.size() > 0 and _rng.randf() < 0.5:
				msg += "\n📖 Remember: " + _scripture_reminder()
			hud.show_message(msg, 4.0)
		if t.aura_active() and d <= t.aura_radius:
			in_aura = true
			if player.hp < player.max_hp:
				player.heal(Balance.d("trees.heal_per_s", 2.0) * delta)
	for h in habits:
		var hh2 := h as Habit
		var repelled := false
		if not hh2.defeated:
			for t in trees:
				if t.aura_active() and hh2.position.distance_to(t.position) < t.aura_radius + 70.0:
					hh2.repel_center = t.position
					hh2.repel_radius = t.aura_radius
					repelled = true
					break
			if not repelled:
				hh2.repel_center = Vector2.INF
			hh2.awareness_mult = 2.5 if player.is_frozen() else (0.55 if player.is_sneaking else 1.0)
			hh2.speed_boost = 1.2 if player.is_frozen() else 1.0
	shadelet.shiver = in_aura
	shadelet.panic = player.is_frozen()

	# Shadelet radar: nearest living habit
	var nearest_pos := Vector2.INF
	var nearest_d: float = 1e9
	for h in habits:
		var hh3 := h as Habit
		if hh3.defeated:
			continue
		var dd: float = hh3.position.distance_to(player.position)
		if dd < nearest_d:
			nearest_d = dd
			nearest_pos = hh3.position
	shadelet.nearest_habit_pos = nearest_pos if nearest_d < 200.0 else Vector2.INF

	# suffocation while frozen
	if player.is_frozen():
		var close_count: int = 0
		for h in habits:
			var hh4 := h as Habit
			if not hh4.defeated and hh4.position.distance_to(player.position) < 50.0:
				close_count += 1
		if close_count >= 3:
			suffocation_meter += delta
			if suffocation_meter > 0.4:
				player.hp = maxf(0.0, player.hp - 8.0 * delta)
				player.hp_changed.emit(player.hp, player.max_hp)
				if player.hp <= 0.0:
					_start_death()
					return
		else:
			suffocation_meter = maxf(0.0, suffocation_meter - delta * 2.0)
	else:
		suffocation_meter = maxf(0.0, suffocation_meter - delta * 2.0)
		if shadelet_block_ready and not player.is_frozen():
			shadelet_block_ready = false

	# encounters take precedence over contact damage
	var encounter_range: float = Balance.d("encounter.encounter_range_px", 46.0)
	for h in habits:
		var hh5 := h as Habit
		if hh5.defeated or player.is_frozen() or player.grace_timer > 0.0 or player.dead:
			continue
		if hh5.state == Habit.State.STUNNED:
			continue
		var dist: float = hh5.position.distance_to(player.position)
		if dist < encounter_range and (hh5.state == Habit.State.CHASE or dist < 38.0):
			_start_encounter(hh5)
			return

	# contact damage
	var contact_range: float = Balance.d("encounter.contact_range_px", 28.0)
	for h in habits:
		var hh6 := h as Habit
		if hh6.defeated or player.dead:
			continue
		if hh6.position.distance_to(player.position) >= contact_range:
			continue
		if float(_hit_cd.get(hh6, 0.0)) > 0.0 or player.grace_timer > 0.0:
			continue
		_hit_cd[hh6] = Balance.d("encounter.hit_cooldown_s", 0.8)
		var away: Vector2 = (hh6.position - player.position).normalized()
		if player.is_frozen() and shadelet_block_ready:
			shadelet_block_ready = false
			hh6.stun(0.6, away, 260.0)
			audio.play("pop", -4.0)
			if is_instance_valid(juice):
				juice.burst(hh6.position, Color("#b79af0"), 14, 140.0, 3.5, 0.5)
				juice.popup(shadelet.position + Vector2(0, -28), "🛡 SHIELD!", Color("#d9c8ff"), 19)
			_add_shake(2.0, 0.1)
			hud.show_message("👾 Shadelet blocks the hit!\nStay calm — thawing soon…", 2.2)
			continue
		var result: String = _damage_player(float(hh6.damage), false)
		if result == "blocked":
			audio.play("pop", -4.0)
			hh6.stun(0.7, away, 240.0)
			if is_instance_valid(juice):
				juice.burst(player.position, Color("#ffd94a"), 12, 130.0, 3.0, 0.45)
				juice.ring(player.position, Color(1.0, 0.85, 0.3, 0.9), 46.0, 0.35, 3.0)
				juice.popup(player.position + Vector2(0, -36), "BLOCKED!", Color("#ffd94a"), 19)
			hud.show_message("🛡 Barrier absorbs the hit!", 1.6)
		else:
			audio.play("hit", -4.0)
			hh6.stun(0.35, away, 160.0)
			_vibrate(40)
			if is_instance_valid(juice):
				juice.burst(player.position, Color("#ff7a5c"), 12, 140.0, 3.5, 0.5)
			hud.flash_damage()
			_add_shake(Balance.d("juice.shake_damage_px", 5.0), 0.18)
			_do_hitstop(Balance.d("juice.hitstop_hurt_s", 0.05))
		if player.hp <= 0.0:
			_start_death()
			return

	_scan_interactable()


func _scripture_reminder() -> String:
	if collected_scriptures.is_empty():
		return ""
	var sid: String = collected_scriptures[_rng.randi_range(0, collected_scriptures.size() - 1)]
	var def: Dictionary = _scripture_def(sid)
	return "\"" + String(def.get("text", "")).substr(0, 80) + "…\" — " + String(def.get("source", ""))


func _scripture_def(sid: String) -> Dictionary:
	var arr: Variant = Balance.content_at("scriptures")
	if arr is Array:
		for s in arr:
			if typeof(s) == TYPE_DICTIONARY and String(s.get("id", "")) == sid:
				return s
	return {}


# ------------------------------------------------------------------ interact

func _scan_interactable() -> void:
	_current_interact = {}
	var best_rank: int = 99
	var best_dist: float = 1e9
	var consider := func(kind: String, pos: Vector2, rank: int, label: String, ref: Variant) -> void:
		var d: float = player.position.distance_to(pos)
		if rank < best_rank or (rank == best_rank and d < best_dist):
			best_rank = rank
			best_dist = d
			_current_interact = {"kind": kind, "pos": pos, "label": label, "ref": ref}
	# scriptures
	for sid in stands.keys():
		var stand: ScriptureStand = stands[sid]
		if not stand.collected and player.position.distance_to(stand.position) < 54.0:
			consider.call("scripture", stand.position, 0, "✋ Read the Scripture", stand)
	# princess
	if castle_gate_opened and player.position.distance_to(princess_node.position) < 60.0:
		consider.call("princess", princess_node.position, 0, "👑 Meet " + String(princess_names.get(current_princess, "your princess")), princess_node)
	# doors / exits
	for def in buildings_data:
		if current_interior.is_empty():
			if player.position.distance_to(def["door_in"]) < 58.0:
				consider.call("enter", def["door_in"], 1, "🚪 Enter " + String(def["name"]), def)
		elif def["name"] == String(current_interior.get("name", "")):
			if player.position.distance_to(def["exit_pos"]) < 54.0:
				consider.call("exit", def["exit_pos"], 1, "🚪 Leave " + String(def["name"]), def)
	# apples
	for a in apples:
		var ap := a as ApplePickup
		if is_instance_valid(ap) and player.position.distance_to(ap.position) < 38.0:
			consider.call("apple", ap.position, 2, "🍎 Eat the apple? (50/50…)", ap)
	# tree shrine: switch princess (lowest priority)
	for t in trees:
		if player.position.distance_to(t.position) <= t.aura_radius:
			consider.call("shrine", t.position, 3, "🗿 Shrine — choose a different princess", t)
	hud.set_prompt(("E / USE:  " + String(_current_interact.get("label", ""))) if not _current_interact.is_empty() else "")


func _on_interact_key() -> void:
	if state != GameState.PLAYING:
		return
	if _current_interact.is_empty():
		_scan_interactable()
	if _current_interact.is_empty():
		return
	var kind: String = String(_current_interact["kind"])
	var ref: Variant = _current_interact["ref"]
	match kind:
		"scripture":
			_collect_scripture(ref as ScriptureStand)
		"enter":
			_enter_building(ref)
		"exit":
			_exit_building(ref)
		"apple":
			_eat_apple(ref as ApplePickup)
		"princess":
			_finish_game()
		"shrine":
			_cycle_princess()


func _teleport(p: Node2D, to: Vector2) -> void:
	if p is CharacterBody2D:
		(p as CharacterBody2D).velocity = Vector2.ZERO
	p.global_position = to
	p.reset_physics_interpolation()
	if p == player and is_instance_valid(player) and player.camera != null:
		player.camera.reset_smoothing()


func _enter_building(def: Dictionary) -> void:
	current_interior = def
	_teleport(player, def["entry_pos"])
	_teleport(shadelet, player.position + Vector2(-38, -14))
	last_tree_pos = player.position  # buildings are safe; respawn at door instead below
	last_tree_pos = def["door_in"]
	_apply_camera_limits()
	audio.play("ui", -8.0)
	hud.show_message("🚪 " + String(def["name"]) + " — find the glowing Scripture 📖", 2.6)


func _exit_building(def: Dictionary) -> void:
	current_interior = {}
	_apply_camera_limits()
	_teleport(player, def["door_in"] + Vector2(0, 18))
	_teleport(shadelet, player.position + Vector2(-38, -14))
	audio.play("ui", -8.0)


func _collect_scripture(stand: ScriptureStand) -> void:
	var sid: String = stand.scripture_id
	if collected_scriptures.has(sid):
		return
	stand.collected = true
	collected_scriptures.append(sid)
	var sdef: Dictionary = _scripture_def(sid)
	# permanent rewards per design doc section 10
	player.increase_max_hp(Balance.d("scoring.scripture_max_hp_bonus", 2.0),
		Balance.d("scoring.scripture_max_hp_cap", 120.0))
	if current_princess == "seraphine":
		player.heal(1.0)
	audio.play("scripture", -6.0)
	shadelet.celebrate()
	if is_instance_valid(juice):
		juice.sparkle(stand.position + Vector2(0, -16), Color("#ffd94a"), 20)
		juice.ring(stand.position, Color(1.0, 0.85, 0.3, 0.9), 56.0, 0.5, 3.0)
		juice.popup(stand.position + Vector2(0, -44), "+20 📖", Color("#ffe9a8"), 21)
	_refresh_hud_stats()
	_refresh_gates(true)
	var tie: String = String(sdef.get("tie_in", ""))
	var tie_name: String = ""
	if tie != "":
		tie_name = String(Balance.habit_def(tie).get("display_name", tie))
	state = GameState.CARD
	player.controls_enabled = false
	_set_habits_active(false)
	hud.set_prompt("")
	var body: String = "\"" + String(sdef.get("text", "")) + "\"\n— " + String(sdef.get("source", ""))
	body += "\n\n📖 Scripture %d collected!  +20 score · +2 max Life Energy (permanent)%s%s" % [
		collected_scriptures.size(),
		"\n+2% HBP on every solve, forever (stacks)" if collected_scriptures.size() > 0 else "",
		"\nHelps against: " + tie_name if tie_name != "" else ""]
	panel.show_lesson("📖 " + String(sdef.get("title", "Scripture")), body, "Pocket this wisdom ➜")


func _eat_apple(a: ApplePickup) -> void:
	if not is_instance_valid(a):
		return
	apples.erase(a)
	a.queue_free()
	_apples_eaten += 1
	if a.is_good:
		player.give_barrier(Balance.d("apples.barrier_s", 15.0), int(Balance.d("apples.barrier_charges", 3.0)))
		audio.play("good_apple", -4.0)
		if is_instance_valid(juice):
			juice.burst(player.position, Color("#ffd94a"), 16, 130.0, 3.5, 0.55)
			juice.ring(player.position, Color(1.0, 0.85, 0.3, 0.95), 54.0, 0.45, 3.5)
			juice.popup(player.position + Vector2(0, -38), "🍎 BARRIER!", Color("#ffd94a"), 20)
		hud.show_message("🍎 GOOD apple!\nEnergy barrier for 15s — absorbs 3 hits. ✨", 3.0)
		if a.golden and not secret_found:
			secret_found = true
			audio.play("scripture", -6.0)
			_refresh_hud_stats()
			if is_instance_valid(juice):
				juice.ring(player.position, Color(1.0, 0.9, 0.4, 1.0), 80.0, 0.6, 4.0)
				juice.popup(player.position + Vector2(0, -56), "🌟 SECRET +50", Color("#ffe27a"), 24)
			hud.show_message("🌟 SECRET FOUND — the STAR FRUIT!\n+50 score. East of the Chapel indeed glitters…", 3.8)
	else:
		player.freeze()
		shadelet_block_ready = true
		suffocation_meter = 0.0
		audio.play("bad_apple", -4.0)
		_vibrate(90)
		if is_instance_valid(juice):
			juice.burst(player.position, Color("#7fd4ff"), 18, 110.0, 4.0, 0.6)
			juice.popup(player.position + Vector2(0, -38), "🧊 FROZEN!", Color("#7fd4ff"), 21)
		_add_shake(3.0, 0.15)
		hud.show_message("🤢 BAD apple! FROZEN for 6 seconds!\nBad habits swarm — Shadelet guards ONE hit. Don't let 3 crowd you!", 3.6)
	_scan_interactable()


func _cycle_princess() -> void:
	var idx: int = PRINCESS_ORDER.find(current_princess)
	var next_id: String = PRINCESS_ORDER[(idx + 1) % PRINCESS_ORDER.size()]
	_set_princess(next_id, true)
	audio.play("bell", -10.0)


func _set_princess(pid: String, announce: bool) -> void:
	# names/colors from content, with safe fallbacks
	var arr: Variant = Balance.content_at("princesses")
	var entries: Array = arr if arr is Array else []
	for entry in entries:
		if typeof(entry) == TYPE_DICTIONARY and String(entry.get("id", "")) == pid:
			princess_names[pid] = String(entry.get("name", pid))
			if is_instance_valid(princess_node):
				princess_node.apply_princess(pid, String(entry.get("name", pid)), String(entry.get("color", "#d9a441")))
			current_princess = pid
			if announce:
				hud.show_message("👑 Your goal is now %s (%s)!" % [String(entry.get("name", pid)), String(entry.get("virtue", ""))], 2.6)
			queue_redraw()
			return
	current_princess = pid
	princess_names[pid] = pid.capitalize()


# -------------------------------------------------------------------- combat

func _damage_player(amount: float, bypass_barrier: bool) -> String:
	var eff: float = amount * Balance.d("princesses." + current_princess + ".damage_taken_multiplier", 1.0)
	if bypass_barrier:
		player.hp = maxf(0.0, player.hp - eff)
		player.hp_changed.emit(player.hp, player.max_hp)
		return "hit"
	return player.take_damage(eff)


func _on_slash() -> void:
	_slashes_done += 1
	audio.play("slash", -8.0, _rng.randf_range(0.95, 1.08))
	if is_instance_valid(juice) and is_instance_valid(player):
		juice.slash_arc(player.position + Vector2(0, -2), player.facing.angle())
	var reach: float = Balance.d("player.slash_range_px", 58.0)
	var stun_s: float = Balance.d("player.slash_stun_s", 1.2)
	var hit_any := false
	var hit_pos := Vector2.ZERO
	for h in habits:
		var hh := h as Habit
		if hh.defeated:
			continue
		var to_h: Vector2 = hh.position - player.position
		if to_h.length() <= reach and to_h.normalized().dot(player.facing) > -0.15:
			hh.stun(stun_s, to_h.normalized(), 230.0)
			hit_pos = hh.position
			hit_any = true
	if hit_any:
		audio.play("hit", -10.0, 1.3)
		if is_instance_valid(juice):
			juice.burst(hit_pos, Color(1.0, 0.95, 0.75), 10, 150.0, 3.0, 0.4)
			juice.popup(hit_pos + Vector2(0, -34), "💥 STUN!", Color("#ffe9a8"), 18)
		_do_hitstop(Balance.d("juice.hitstop_hit_s", 0.04))
		_add_shake(1.5, 0.08)


func _schedule_respawn(h: Habit) -> void:
	var zone_factor: float = [1.0, 0.9, 0.8][clampi(h.home_zone, 1, 3) - 1] if h.home_zone >= 1 else 1.0
	_respawns.append({"habit": h,
		"ready_msec": Time.get_ticks_msec() + int(20000.0 * zone_factor)})


func _lose_habit(h: Habit) -> void:
	h.defeat()
	_schedule_respawn(h)


# ----------------------------------------------------------------- encounters

func _encounter_tier() -> int:
	var z: int = _current_zone()
	var r: float = _rng.randf()
	if z <= 1:
		return 1 if r < 0.7 else 2
	if z == 2:
		return 1 if r < 0.4 else (2 if r < 0.75 else 3)
	return 2 if r < 0.4 else 3


func _start_encounter(h: Habit) -> void:
	state = GameState.ENCOUNTER
	current_encounter = h
	player.controls_enabled = false
	_set_habits_active(false)
	hud.set_prompt("")
	var tier: int = _encounter_tier()
	var time_s: float = Balance.d("encounter.timer_s_zone12", 15.0) if _current_zone() < 3 \
		else Balance.d("encounter.timer_s_zone3", 12.0)
	var hc: Dictionary = Balance.habit_content(h.habit_id)
	var flavor: String = String(hc.get("flavor", ""))
	if flavor == "" and hc.has("flavor_fail"):
		flavor = String(hc["flavor_fail"])
	panel.show_encounter(h.habit_id, h.display_name, flavor, tier, time_s)
	var sting_pitch: float = 1.0
	match h.habit_id:
		"doomscroller": sting_pitch = 0.82
		"procrastinator": sting_pitch = 0.9
		"junkmonger": sting_pitch = 1.15
		"gambler": sting_pitch = 1.05
		"worrywisp": sting_pitch = 0.95
	audio.play("encounter", -6.0, sting_pitch)
	if is_instance_valid(juice):
		juice.ring(h.position, Color(1.0, 0.35, 0.3, 0.85), 52.0, 0.4, 3.0)
	panel.set_meta("tier", tier)


func _pick_lesson(habit_id: String, solved_it: bool) -> String:
	var hc: Dictionary = Balance.habit_content(habit_id)
	var pool: Array = hc.get("solve_lessons", []) if solved_it else hc.get("givein_lessons", [])
	if pool is Array and not pool.is_empty():
		return String(pool[_rng.randi_range(0, pool.size() - 1)])
	return ""


func _on_gave_in(habit_id: String) -> void:
	var h: Habit = current_encounter
	giveins += 1
	streak = 0
	player.slump_timer = 4.0
	_damage_player(Balance.d("scoring.givein_hp_loss", 20.0), true)
	audio.play("givein", -5.0)
	audio.play("poof", -12.0)
	if is_instance_valid(juice) and is_instance_valid(h):
		juice.burst(h.position, _habit_color(habit_id), 18, 130.0, 4.0, 0.6)
		juice.popup(player.position + Vector2(0, -38), "-20 HP", Color("#ff7a5c"), 21)
	hud.flash_damage()
	_add_shake(Balance.d("juice.shake_damage_px", 5.0), 0.2)
	_do_hitstop(Balance.d("juice.hitstop_hurt_s", 0.05))
	shadelet.shiver = false
	if is_instance_valid(h):
		_lose_habit(h)
	_refresh_hud_stats()
	var lesson: String = _pick_lesson(habit_id, false)
	state = GameState.LESSON
	panel.show_lesson("🎲 You gave in…",
		lesson + "\n\n−20 Life Energy · 🔥 streak lost · −15 score\nThe shortcut always sends the bill.", "I understand ➜")


func _on_solved(habit_id: String, tier: int, _hearts_left: int, _time_left: float) -> void:
	var h: Habit = current_encounter
	var hpos: Vector2 = h.position if is_instance_valid(h) else player.position
	var gain: int = Balance.calc_hbp(tier, streak, collected_scriptures.size(), current_princess)
	hbp_total += gain
	streak += 1
	solved_count += 1
	player.heal(Balance.d("scoring.solve_heal", 6.0))
	if is_instance_valid(h):
		_lose_habit(h)
	audio.play("fanfare", -5.0)
	_vibrate(25)
	audio.play("poof", -14.0)
	shadelet.celebrate()
	if is_instance_valid(juice):
		juice.burst(hpos, _habit_color(habit_id), 24, 160.0, 4.0, 0.7)
		juice.ring(hpos, Color(1.0, 0.85, 0.3, 0.95), 72.0, 0.5, 3.5)
		juice.popup(hpos + Vector2(0, -36), "+%d HBP" % gain, Color("#ffd94a"), 24)
		juice.popup(player.position + Vector2(0, -40), "+6 HP", Color("#9fe8a0"), 17)
	var every: int = maxi(1, int(Balance.d("juice.streak_every", 5.0)))
	if streak > 0 and streak % every == 0:
		audio.play("streak_up", -6.0)
		if is_instance_valid(player) and player.camera != null:
			player.camera.zoom = Vector2.ONE * 1.06
		if is_instance_valid(juice):
			juice.popup(player.position + Vector2(0, -56), "🔥 STREAK x%.1f!" % Balance.streak_multiplier(streak), Color("#ffb020"), 23)
			juice.ring(player.position, Color(1.0, 0.7, 0.15, 0.9), 64.0, 0.5, 4.0)
	_do_hitstop(Balance.d("juice.hitstop_solve_s", 0.12))
	_add_shake(Balance.d("juice.shake_solve_px", 2.0), 0.12)
	_refresh_hud_stats()
	var opened_gate: bool = _refresh_gates(true)
	var lesson: String = _pick_lesson(habit_id, true)
	state = GameState.LESSON
	var mult: float = Balance.streak_multiplier(streak)
	panel.show_lesson("🧩 Habit beaten!  +%d HBP" % gain,
		lesson + "\n\n🔥 Streak %d (x%.1f) · +6 Life Energy%s" % [streak, mult,
			"\n🚪 A gate opened!" if opened_gate else ""], "Onward ➜")


func _on_solve_failed(habit_id: String) -> void:
	var h: Habit = current_encounter
	streak = maxi(0, streak - 2)
	_damage_player(Balance.d("scoring.fail_solve_hp_loss", 12.0), true)
	if is_instance_valid(h):
		h.flee_from(player.position, 0.4)
	audio.play("hit", -6.0)
	audio.play("givein", -10.0, 1.15)
	if is_instance_valid(juice):
		juice.burst(player.position, Color("#ff7a5c"), 12, 130.0, 3.5, 0.5)
		juice.popup(player.position + Vector2(0, -38), "-12 HP", Color("#ff7a5c"), 20)
	hud.flash_damage()
	_add_shake(Balance.d("juice.shake_damage_px", 5.0) * 0.8, 0.16)
	_do_hitstop(Balance.d("juice.hitstop_hurt_s", 0.05))
	_refresh_hud_stats()
	var lesson_text: String = String(Balance.content_at("fail_lesson") if Balance.content_at("fail_lesson") is String else "")
	if lesson_text == "":
		lesson_text = "The habit slips away laughing — this time. Regroup at a Common Tree, breathe, and try the next one."
	state = GameState.LESSON
	panel.show_lesson("💔 The habit slips away…",
		lesson_text + "\n\n−12 Life Energy · 🔥 streak lowered", "Regroup ➜")


func _on_lesson_dismissed() -> void:
	if state != GameState.LESSON and state != GameState.CARD:
		return
	current_encounter = null
	if player.hp <= 0.0:
		_start_death()
		return
	state = GameState.PLAYING
	player.controls_enabled = true
	_set_habits_active(true)
	if not _pending_messages.is_empty():
		var m: String = _pending_messages[0]
		_pending_messages.remove_at(0)
		hud.show_message(m, 3.6)
	_refresh_hud_stats()


# ---------------------------------------------------------------------- death

func _start_death() -> void:
	if state == GameState.DEAD:
		return
	if state == GameState.LESSON or state == GameState.CARD:
		panel.hide_panel()
	state = GameState.DEAD
	_death_t = 1.8
	deaths += 1
	streak = 0
	player.dead = true
	player.controls_enabled = false
	_set_habits_active(false)
	shadelet.panic = false
	audio.play("death", -5.0)
	if is_instance_valid(juice):
		juice.burst(player.position, Color("#b79af0"), 30, 180.0, 4.5, 0.8)
		juice.burst(player.position, Color(0.6, 0.6, 0.65), 18, 120.0, 4.0, 0.7)
		juice.ring(player.position, Color(0.72, 0.6, 0.95, 0.9), 90.0, 0.6, 4.0)
		juice.popup(player.position + Vector2(0, -44), "😵 SUFFOCATED!", Color("#d9c8ff"), 23)
	hud.flash_damage(1.0)
	_add_shake(7.0, 0.3)
	_do_hitstop(Balance.d("juice.hitstop_hurt_s", 0.05) * 2.0)
	hud.show_message("😵 SUFFOCATED BY BAD HABITS!\nShadelet drags you to the last Common Tree… (−25 score)", 3.6)
	_refresh_hud_stats()


func _respawn_player() -> void:
	var back: Vector2 = last_tree_pos + Vector2(0, 46)
	# if the respawn point is an interior door, go to its exterior door instead
	_teleport(player, back)
	_teleport(shadelet, player.position + Vector2(-38, -14))
	current_interior = {}
	_apply_camera_limits()
	player.revive(50.0)
	suffocation_meter = 0.0
	shadelet_block_ready = false
	state = GameState.PLAYING
	player.controls_enabled = true
	_set_habits_active(true)
	hud.show_message("🌳 You wake under a Common Tree. Life Energy 50.\nChoose a better road this time, hero.", 3.6)
	_refresh_hud_stats()


# ---------------------------------------------------------------------- gates

func _refresh_gates(announce: bool) -> bool:
	var any_opened := false
	for gid in gates.keys():
		var g := gates[gid] as ZoneGate
		if g.opened:
			g.set_sign("🚪 OPEN!")
			continue
		if g.try_open(hbp_total, collected_scriptures.size()):
			any_opened = true
			if String(gid) == "castle":
				castle_gate_opened = true
			g.set_sign("🚪 OPEN!")
			if announce:
				audio.play("gate", -5.0)
				if is_instance_valid(juice):
					var gpos := Vector2(1200.0, g.position.y)
					juice.burst(gpos, Color("#ffd94a"), 26, 170.0, 4.0, 0.7)
					juice.ring(gpos, Color(1.0, 0.85, 0.3, 0.95), 96.0, 0.6, 4.0)
					juice.popup(gpos + Vector2(0, -52), "🚪 OPEN!", Color("#ffd94a"), 24)
				var msg: String = _gate_open_message(String(gid))
				if state == GameState.LESSON or state == GameState.CARD:
					_pending_messages.append(msg)
				else:
					hud.show_message(msg, 4.0)
		else:
			if String(gid) == "castle":
				g.set_sign("🔒 %d HBP + %d/5 📖\n(you: %d HBP)" % [g.required_hbp, collected_scriptures.size(), hbp_total])
			else:
				g.set_sign("🔒 %d HBP\n(you: %d)" % [g.required_hbp, hbp_total])
	return any_opened


func _gate_open_message(gid: String) -> String:
	match gid:
		"zone2":
			return "🚪 Wisdom Quarter OPEN! The Library, Chapel and Market Hall await north."
		"zone3":
			return "🚪 Castle Hill OPEN! The castle draws near… collect Scriptures for its gate."
		"castle":
			return "👑 THE CASTLE GATE IS OPEN! Go north and meet " + String(princess_names.get(current_princess, "your princess")) + "!"
	return "🚪 A gate opened!"


# ---------------------------------------------------------------------- ending

func _format_time(sec: float) -> String:
	var s: int = int(sec)
	return "%d:%02d" % [s / 60, s % 60]


func _finish_game() -> void:
	state = GameState.ENDING
	player.controls_enabled = false
	_set_habits_active(false)
	hud.set_prompt("")
	var time_bonus: float = maxf(0.0, 1800.0 - run_time) * 0.1
	var final_score: int = score_now() + int(round(time_bonus))
	var rank: String = Balance.rank_for_score(final_score)
	var is_new_best: bool = _record_run(final_score, rank)
	audio.play("fanfare", -4.0)
	audio.play("bell", -8.0)
	shadelet.celebrate()
	if is_instance_valid(juice) and is_instance_valid(princess_node):
		juice.sparkle(princess_node.position + Vector2(0, -20), Color("#ffd94a"), 24)
		juice.ring(princess_node.position, Color(1.0, 0.85, 0.3, 0.95), 84.0, 0.7, 4.0)
		juice.popup(princess_node.position + Vector2(0, -58), "👑", Color("#ffd94a"), 30)
	var pname: String = String(princess_names.get(current_princess, "your princess"))
	var stats: String = "%s welcomes you,\nhero of the open road!\n\nHabit-Beat Points: %d\n📖 Scriptures: %d\n🧩 Habits solved: %d  ·  🎲 gave in: %d\n😵 Falls: %d\n⏱ Time: %s  ·  ⏰ time bonus +%d\n\nFINAL SCORE: %d%s%s%s" % [
		pname, hbp_total, collected_scriptures.size(), solved_count, giveins, deaths,
		_format_time(run_time), int(round(time_bonus)), final_score,
		"\n🏆 NEW PERSONAL BEST!" if is_new_best else "",
		"\n📅 Daily challenge complete!" if daily_mode else "",
		"\n🌟 Secret Star Fruit found!" if secret_found else ""]
	hud.show_ending(rank, stats)


# ----------------------------------------------------------------------- input

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and (event as InputEventKey).echo:
		return
	if event.is_action_pressed("interact"):
		_on_interact_key()
	elif event.is_action_pressed("pause"):
		_toggle_pause()
	elif event.is_action_pressed("mute"):
		_muted = not _muted
		AudioServer.set_bus_mute(0, _muted)
		hud.show_message("🔇 Sound %s" % ("muted" if _muted else "on"), 1.4)


func _notification(what: int) -> void:
	# mobile-games skill: interruptions pause the game (call, notification,
	# home button). Android back button toggles pause instead of quitting.
	if what == NOTIFICATION_APPLICATION_FOCUS_OUT and state == GameState.PLAYING:
		_toggle_pause()
		_save_game(current_princess)  # playbook §4/§6: flush save on backgrounding
	elif what == NOTIFICATION_WM_GO_BACK_REQUEST:
		if state == GameState.PLAYING:
			_toggle_pause()
		elif state == GameState.PAUSED:
			_toggle_pause()


func _vibrate(duration_ms: int) -> void:
	if OS.has_feature("mobile"):
		Input.vibrate_handheld(duration_ms)


func _toggle_pause() -> void:
	if state == GameState.PLAYING:
		_reset_time_effects()
		state = GameState.PAUSED
		player.controls_enabled = false
		_set_habits_active(false)
		hud.show_pause(true)
	elif state == GameState.PAUSED:
		state = GameState.PLAYING
		player.controls_enabled = true
		_set_habits_active(true)
		hud.show_pause(false)


# ------------------------------------------------------------------------ save

func _load_save() -> void:
	# save-systems skill: try main file, then .bak; refuse newer-than-known
	# versions; unversioned legacy saves are v1 and migrate forward (defaults).
	for path in [SAVE_PATH, SAVE_PATH + ".bak"]:
		if not FileAccess.file_exists(path):
			continue
		var f := FileAccess.open(path, FileAccess.READ)
		if f == null:
			continue
		var parsed: Variant = JSON.parse_string(f.get_as_text())
		f.close()
		if typeof(parsed) != TYPE_DICTIONARY:
			continue
		var version: int = int(parsed.get("version", 1))
		if version > SAVE_VERSION:
			push_warning("Save version %d is newer than this build (%d) — ignoring %s" % [version, SAVE_VERSION, path])
			continue
		# migration v1 -> v2: identity (new fields default via .get below)
		_saved_best = int(parsed.get("best_score", 0))
		_saved_best_rank = String(parsed.get("best_rank", ""))
		_saved_princess = String(parsed.get("princess_id", "aurelia"))
		if not PRINCESS_ORDER.has(_saved_princess):
			_saved_princess = "aurelia"
		var daily_v: Variant = parsed.get("daily_results", {})
		if typeof(daily_v) == TYPE_DICTIONARY:
			_daily_results = daily_v
		var board_v: Variant = parsed.get("leaderboard", [])
		if board_v is Array:
			_leaderboard = board_v
		motion_reduced = bool(parsed.get("reduce_motion", false))
		graphics_quality = String(parsed.get("graphics_quality", "balanced"))
		return


func _save_game(pid: String) -> void:
	_saved_princess = pid
	var data := {
		"version": SAVE_VERSION,
		"best_score": _saved_best,
		"best_rank": _saved_best_rank,
		"princess_id": pid,
		"daily_results": _daily_results,
		"leaderboard": _leaderboard,
		"reduce_motion": motion_reduced,
		"graphics_quality": graphics_quality,
	}
	# Atomic write (save-systems skill): tmp -> .bak keeps last good -> rename.
	var tmp: String = SAVE_PATH + ".tmp"
	var f := FileAccess.open(tmp, FileAccess.WRITE)
	if f == null:
		push_warning("Save failed: cannot open temp file (%d)" % FileAccess.get_open_error())
		return
	f.store_string(JSON.stringify(data))
	if f.get_error() != OK:
		push_warning("Save failed: cannot write temp file (error %d)" % f.get_error())
		f.close()
		return
	f.close()
	if FileAccess.file_exists(SAVE_PATH):
		DirAccess.rename_absolute(SAVE_PATH, SAVE_PATH + ".bak")
	var err: Error = DirAccess.rename_absolute(tmp, SAVE_PATH)
	if err != OK:
		push_warning("Save failed: rename temp -> save error %d" % err)


## Record a finished run: personal leaderboard (local, this device) + best
## daily result for today. Returns true if this beat the all-time best score.
func _record_run(final_score: int, rank: String) -> bool:
	var is_new_best: bool = final_score > _saved_best and final_score > 0
	var entry := {
		"mode": "daily" if daily_mode else "normal",
		"date": daily_date if daily_mode else Time.get_date_string_from_system(),
		"princess": current_princess,
		"score": final_score,
		"rank": rank,
		"hbp": hbp_total,
		"scriptures": collected_scriptures.size(),
		"solved": solved_count,
		"giveins": giveins,
		"deaths": deaths,
		"time_sec": int(run_time),
		"completed": true,
	}
	_leaderboard.append(entry)
	while _leaderboard.size() > 30:
		_leaderboard.remove_at(0)
	if daily_mode:
		var existing: Variant = _daily_results.get(daily_date)
		if typeof(existing) != TYPE_DICTIONARY or final_score > int((existing as Dictionary).get("score", -1)):
			_daily_results[daily_date] = entry
	if is_new_best:
		_saved_best = final_score
		_saved_best_rank = rank
	_save_game(current_princess)
	return is_new_best


func _leaderboard_text() -> String:
	var today: String = Time.get_date_string_from_system()
	var lines: Array[String] = []
	var daily_best: Variant = _daily_results.get(today)
	if typeof(daily_best) == TYPE_DICTIONARY:
		lines.append("📅 Today (%s): %d pts · Rank %s — beat it!" % [
			today, int(daily_best.get("score", 0)), String(daily_best.get("rank", "?"))])
	if _leaderboard.is_empty():
		if lines.is_empty():
			return "🏆 Local leaderboard: finish a run to set your first score!"
		return "\n".join(lines)
	var sorted_board: Array = _leaderboard.duplicate()
	sorted_board.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return int(a.get("score", 0)) > int(b.get("score", 0)))
	lines.append("🏆 Local leaderboard (this device):")
	var top_n: int = mini(5, sorted_board.size())
	for i in top_n:
		var e: Dictionary = sorted_board[i]
		lines.append("%d. %d pts · %s · %s · %s" % [
			i + 1, int(e.get("score", 0)), String(e.get("rank", "?")),
			"📅 daily" if String(e.get("mode", "")) == "daily" else "🎒 journey",
			String(e.get("date", "")).substr(5)])
	return "\n".join(lines)
