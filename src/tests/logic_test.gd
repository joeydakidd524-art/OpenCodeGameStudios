extends SceneTree
## Headless logic tests (run: godot --headless --path src --script res://tests/logic_test.gd)
## Exits 0 on all-pass, 1 otherwise. No SceneTree node available in _init, so
## Balance is instantiated manually and loaded directly.

var failures: int = 0
var checks: int = 0


func _check(cond: bool, label: String) -> void:
	checks += 1
	if cond:
		print("PASS  ", label)
	else:
		failures += 1
		print("FAIL  ", label)


func _init() -> void:
	var bal = load("res://scripts/balance.gd").new()
	bal._ready()

	# --- gates / balance read from shipped JSON
	_check(int(bal.d("gates.zone2_hbp", -1)) == 80, "zone2 gate = 80 HBP")
	_check(int(bal.d("gates.zone3_hbp", -1)) == 200, "zone3 gate = 200 HBP")
	_check(int(bal.d("gates.castle_hbp", -1)) == 350, "castle gate = 350 HBP")
	_check(int(bal.d("gates.castle_scriptures", -1)) == 5, "castle needs 5 scriptures")
	_check(absf(bal.d("apples.good_chance", -1.0) - 0.5) < 0.001, "apple good chance = 50%")
	_check(absf(bal.d("apples.freeze_s", -1.0) - 6.0) < 0.001, "bad apple freeze = 6s")
	_check(absf(bal.d("apples.barrier_s", -1.0) - 15.0) < 0.001, "good apple barrier = 15s")
	_check(absf(bal.d("trees.aura_s", -1.0) - 15.0) < 0.001, "common tree aura = 15s")
	_check(int(bal.d("player.max_hp", -1)) == 100, "player HP = 100")
	_check(int(bal.d("scoring.givein_hp_loss", -1)) == 20, "give-in = -20 HP")

	# --- HBP formula (design doc 9b/13)
	_check(bal.calc_hbp(1, 0, 0, "brianna") == 10, "T1 streak0 = 10 HBP")
	_check(bal.calc_hbp(3, 0, 0, "brianna") == 20, "T3 streak0 = 20 HBP")
	_check(bal.calc_hbp(1, 10, 0, "brianna") == 20, "streak caps at x2.0")
	_check(bal.calc_hbp(2, 0, 5, "aurelia") == 18, "T2 +5 scriptures +Aurelia: 10*1.5*1.1*1.1=18")
	_check(bal.streak_multiplier(5) > 1.49 and bal.streak_multiplier(5) < 1.51, "streak x1.5 at 5")

	# --- score formula
	_check(bal.calc_score(100, 5, 0, 0, 0.0) == 200, "score: 100 HBP + 5x20 = 200")
	_check(bal.calc_score(100, 0, 2, 1, 0.0) == 45, "score penalties: 100-30-25 = 45")
	_check(bal.calc_score(0, 0, 5, 5, 0.0) == 0, "score floors at 0")
	_check(bal.rank_for_score(600) == "S" and bal.rank_for_score(449) == "B", "rank thresholds")

	# --- princess damage modifier
	_check(absf(bal.d("princesses.brianna.damage_taken_multiplier", 1.0) - 0.9) < 0.001, "Brianna -10% damage")

	# --- v0.3 juice tuning present + sane
	_check(bal.d("juice.hitstop_solve_s", 0.0) > 0.05 and bal.d("juice.hitstop_solve_s", 0.0) < 0.35, "hitstop_solve in sane range")
	_check(bal.d("juice.hitstop_hurt_s", 0.0) > 0.0, "hitstop_hurt > 0")
	_check(bal.d("juice.shake_damage_px", 0.0) >= 3.0, "shake_damage_px >= 3")
	_check(int(bal.d("juice.streak_every", 0.0)) == 5, "streak milestone every 5")

	# --- content loads
	var scriptures: Variant = bal.content_at("scriptures")
	_check(scriptures is Array and scriptures.size() >= 8, "scripture pool >= 8 (got %s)" % str(scriptures.size() if scriptures is Array else -1))
	var placed_ok := true
	if scriptures is Array:
		for s in scriptures:
			if typeof(s) != TYPE_DICTIONARY or String(s.get("text", "")) == "" or String(s.get("source", "")) == "":
				placed_ok = false
	_check(placed_ok, "every scripture has text + source")

	# --- v0.2: doomscroller habit (balance + content)
	var doom_def: Dictionary = bal.habit_def("doomscroller")
	_check(String(doom_def.get("display_name", "")) == "Doom-Scroller", "doomscroller in balance")
	_check(int(doom_def.get("damage", -1)) == 14, "doomscroller damage 14")
	_check(absf(float(doom_def.get("speed", -1.0)) - 125.0) < 0.01, "doomscroller speed 125")
	var doom_content: Dictionary = bal.habit_content("doomscroller")
	_check(String(doom_content.get("flavor", "")) != "", "doomscroller flavor line")
	_check((doom_content.get("givein_lessons", []) as Array).size() >= 2, "doomscroller give-in lessons")
	_check((doom_content.get("solve_lessons", []) as Array).size() >= 2, "doomscroller solve lessons")

	# --- v0.4: sir later (procrastinator) + secret bonus
	var pro_def: Dictionary = bal.habit_def("procrastinator")
	_check(String(pro_def.get("display_name", "")) == "Sir Later (Procrastination)", "procrastinator in balance")
	_check(int(pro_def.get("damage", -1)) == 10, "procrastinator damage 10")
	var pro_content: Dictionary = bal.habit_content("procrastinator")
	_check(String(pro_content.get("flavor", "")) != "", "procrastinator flavor line")
	_check((pro_content.get("givein_lessons", []) as Array).size() >= 2, "procrastinator give-in lessons")
	_check((pro_content.get("solve_lessons", []) as Array).size() >= 2, "procrastinator solve lessons")
	var worry_def: Dictionary = bal.habit_def("worrywisp")
	_check(String(worry_def.get("display_name", "")) == "Worry Wisp", "worrywisp in balance")
	_check(int(worry_def.get("damage", -1)) == 11, "worrywisp damage 11")
	var worry_content: Dictionary = bal.habit_content("worrywisp")
	_check(String(worry_content.get("flavor", "")) != "", "worrywisp flavor line")
	_check((worry_content.get("givein_lessons", []) as Array).size() >= 2, "worrywisp give-in lessons")
	_check((worry_content.get("solve_lessons", []) as Array).size() >= 2, "worrywisp solve lessons")
	_check(int(bal.d("scoring.secret_bonus", -1)) == 50, "secret star fruit bonus = 50")

	# --- v0.2: every scripture placed exactly once (incl. former spares)
	# NOTE: main.gd can't be loaded in --script mode (it references the Balance
	# autoload, which only exists when a scene runs) — so scan its source here
	# and verify actual stand placement in integration_test.gd instead.
	var main_src: String = ""
	var mf := FileAccess.open("res://scripts/main.gd", FileAccess.READ)
	if mf != null:
		main_src = mf.get_as_text()
	_check(main_src.contains("\"aristotle_1\""), "aristotle_1 referenced in main building defs")
	_check(main_src.contains("\"lincoln_1\""), "lincoln_1 referenced in main building defs")
	_check(main_src.contains("\"prov_27_1\""), "prov_27_1 (workshop) referenced")
	_check(main_src.contains("\"franklin_3\""), "franklin_3 (workshop) referenced")
	_check(main_src.contains("Maker's Workshop"), "workshop building defined")

	# --- v0.2: daily seed determinism
	_check(bal.date_seed("2026-12-09") == bal.date_seed("2026-12-09"), "date_seed deterministic")
	_check(bal.date_seed("2026-12-09") != bal.date_seed("2026-12-10"), "date_seed varies by day")
	_check(bal.date_seed("2026-12-09") > 0, "date_seed positive")

	# --- apple 50/50 statistical sanity (same RNG call shape as spawn)
	var rng := RandomNumberGenerator.new()
	rng.seed = 777
	var good := 0
	var n := 4000
	for i in n:
		if rng.randf() < bal.d("apples.good_chance", 0.5):
			good += 1
	var frac: float = float(good) / float(n)
	_check(frac > 0.46 and frac < 0.54, "apple split ~50/50 over %d rolls (%.3f)" % [n, frac])

	print("---")
	print("%d checks, %d failures" % [checks, failures])
	quit(1 if failures > 0 else 0)
