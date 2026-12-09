class_name Habit
extends Node2D
## A bad-habit character. Roams patrol points, chases the player in its
## awareness radius, is repelled by Common Tree auras, stuns/knockback from the
## sword. Damage/encounters are adjudicated centrally by Main (single authority).
## Defeat happens only by SOLVING its problem in the encounter panel.

enum State { PATROL, CHASE, STUNNED, FLEE, DEFEATED }

var habit_id: String = "gambler"
var display_name: String = "Gambler Gremlin"
var damage: int = 10
var chase_speed: float = 120.0
var awareness: float = 175.0
var awareness_mult: float = 1.0  # Main sets 2.5 while player frozen
var patrol_points: Array[Vector2] = []
var patrol_idx: int = 0
var home_zone: int = 1
var active: bool = true  # world-active flag set by Main (title/encounter/pause)
var defeated: bool = false
var state: State = State.PATROL
var player_ref: Node2D = null
var repel_center: Vector2 = Vector2.INF  # Vector2.INF x = no repel
var repel_radius: float = 0.0
var chase_enabled: bool = true
var speed_boost: float = 1.0  # Main: 1.2 while player frozen
var flash_timer: float = 0.0

var _stun_t: float = 0.0
var _squash_t: float = 0.0
var _knockback: Vector2 = Vector2.ZERO
var _phase: float = 0.0
var _notice_t: float = 0.0
var _notice_label: WorldLabel
var _name_label: WorldLabel
var _was_chasing: bool = false
var _rng := RandomNumberGenerator.new()


func _init() -> void:
	_rng.randomize()


func setup(p_habit_id: String, points: Array) -> void:
	habit_id = p_habit_id
	var def: Dictionary = Balance.habit_def(habit_id)
	display_name = String(def.get("display_name", habit_id))
	damage = int(def.get("damage", 10))
	chase_speed = float(def.get("speed", 115.0))
	awareness = float(def.get("awareness", 175.0))
	patrol_points.clear()
	for pt in points:
		patrol_points.append(pt)
	if patrol_points.size() > 0:
		position = patrol_points[0]
		home_zone = zone_of(position)
		patrol_idx = 1 % patrol_points.size()


func _ready() -> void:
	add_to_group("habits")
	_notice_label = WorldLabel.new()
	_notice_label.text = "!"
	_notice_label.font_color = Color("#ffb020")
	_notice_label.font_size = 30
	_notice_label.position = Vector2(0, -44)
	_notice_label.visible = false
	add_child(_notice_label)
	_name_label = WorldLabel.new()
	_name_label.font_color = Color.WHITE
	_name_label.font_size = 15
	_name_label.position = Vector2(0, -34)
	_name_label.visible = false
	add_child(_name_label)


func stun(duration: float, knockback_dir: Vector2, knockback_power: float = 200.0) -> void:
	if defeated:
		return
	state = State.STUNNED
	_stun_t = duration
	_squash_t = 0.18  # game-feel: squash on hit, springs back in _process
	scale = Vector2(1.18, 0.82)
	_knockback = knockback_dir.normalized() * knockback_power
	flash_timer = 0.18
	queue_redraw()


func flee_from(feared_pos: Vector2, duration: float = 0.1) -> void:
	state = State.FLEE
	_knockback = (position - feared_pos).normalized() * 240.0
	_stun_t = duration


func defeat() -> void:
	defeated = true
	state = State.DEFEATED
	visible = false
	_notice_label.visible = false
	_name_label.visible = false


func respawn() -> void:
	defeated = false
	state = State.PATROL
	visible = true
	if patrol_points.size() > 0:
		position = patrol_points[_rng.randi_range(0, patrol_points.size() - 1)]


## Reseed this habit's RNG (daily-challenge determinism; Main calls per run).
func reseed(value: int) -> void:
	_rng.seed = value


func zone_of(pos: Vector2) -> int:
	if pos.y < 470.0:
		return 3
	if pos.y < 1070.0:
		return 2
	return 1


func _process(delta: float) -> void:
	flash_timer = maxf(0.0, flash_timer - delta)
	if defeated or not active:
		# still offer name label refresh cheaply when active toggles back
		queue_redraw()
		return
	_phase += delta * 6.0
	if _squash_t > 0.0:
		_squash_t = maxf(0.0, _squash_t - delta)
		var sf: float = _squash_t / 0.18
		scale = Vector2(1.0 + 0.18 * sf, 1.0 - 0.18 * sf)
	elif scale != Vector2.ONE:
		scale = Vector2.ONE
	_notice_t = maxf(0.0, _notice_t - delta)
	if _notice_label.visible and _notice_t <= 0.0:
		_notice_label.visible = false

	var to_player: Vector2 = Vector2.ZERO
	var dist_player: float = 99999.0
	if is_instance_valid(player_ref):
		to_player = player_ref.position - position
		dist_player = to_player.length()

	# Tree aura repulsion overrides everything (except stun).
	var repelled := repel_center.x < 9000.0
	if repelled:
		var d_tree: float = position.distance_to(repel_center)
		if d_tree < repel_radius + 60.0:
			var away: Vector2 = (position - repel_center).normalized()
			if away == Vector2.ZERO:
				away = Vector2.RIGHT
			position += away * 170.0 * chase_speed / 120.0 * delta
			state = State.PATROL
			_was_chasing = false
	_name_label.text = display_name
	_name_label.visible = dist_player < 230.0 and not repelled

	if _stun_t > 0.0:
		_stun_t -= delta
		position += _knockback * delta
		_knockback = _knockback.move_toward(Vector2.ZERO, 600.0 * delta)
		if _stun_t <= 0.0 and state == State.STUNNED:
			state = State.PATROL
		queue_redraw()
		return

	# Chase / patrol decision
	var in_awareness: bool = dist_player < awareness * awareness_mult and chase_enabled and not repelled
	if in_awareness:
		if state != State.CHASE:
			state = State.CHASE
		if not _was_chasing:
			_notice_label.visible = true
			_notice_t = 0.9
			_was_chasing = true
		if dist_player > 30.0:
			position += to_player.normalized() * chase_speed * speed_boost * delta
	elif state == State.FLEE:
		position += _knockback * delta
		_knockback = _knockback.move_toward(Vector2.ZERO, 500.0 * delta)
		if _knockback.length() < 20.0:
			state = State.PATROL
	else:
		_was_chasing = false
		state = State.PATROL
		if patrol_points.size() > 0:
			var target: Vector2 = patrol_points[patrol_idx % patrol_points.size()]
			var d: float = position.distance_to(target)
			if d < 12.0:
				patrol_idx = (patrol_idx + 1) % patrol_points.size()
			else:
				position += (target - position).normalized() * chase_speed * 0.5 * delta

	# gentle separation from sibling habits
	for other in get_tree().get_nodes_in_group("habits"):
		if other == self:
			continue
		var o := other as Node2D
		if o.visible and position.distance_squared_to(o.position) < 900.0 and position.distance_squared_to(o.position) > 0.01:
			position += (position - o.position).normalized() * 26.0 * delta

	# stay inside the world bounds (interiors are habit-free)
	position.x = clampf(position.x, 30.0, 2370.0)
	position.y = clampf(position.y, 30.0, 1570.0)
	queue_redraw()


func _draw() -> void:
	if defeated:
		return
	var bob: float = sin(_phase) * 2.0
	var flash: bool = flash_timer > 0.0
	draw_circle(Vector2(0, 16), 13.0, Color(0, 0, 0, 0.25))
	match habit_id:
		"gambler":
			_draw_gambler(bob, flash)
		"smoky":
			_draw_smoky(bob, flash)
		"pinkslip":
			_draw_pinkslip(bob, flash)
		"junkmonger":
			_draw_junkmonger(bob, flash)
		"doomscroller":
			_draw_doomscroller(bob, flash)
		"procrastinator":
			_draw_sir_later(bob, flash)
		"worrywisp":
			_draw_worrywisp(bob, flash)
		_:
			draw_circle(Vector2(0, bob), 16.0, Color("#44aa66"))
	# chase telegraph ring (pulsing) + orbiting stars while stunned
	if state == State.CHASE and not defeated:
		var pulse: float = 0.30 + 0.18 * sin(_phase * 3.0)
		draw_arc(Vector2(0, 4), 27.0, 0, TAU, 36, Color(1.0, 0.32, 0.2, pulse), 2.5)
	if state == State.STUNNED and not defeated:
		for i in 3:
			var ang: float = _phase * 2.2 + float(i) * TAU / 3.0
			var sp: Vector2 = Vector2(cos(ang) * 11.0, -30.0 + sin(ang) * 3.5)
			draw_circle(sp, 3.0, Color("#ffd94a"))
			draw_line(sp + Vector2(-4, 0), sp + Vector2(4, 0), Color("#ffd94a"), 1.5)
			draw_line(sp + Vector2(0, -4), sp + Vector2(0, 4), Color("#ffd94a"), 1.5)


func _body(c: Color) -> void:
	draw_circle(Vector2(0, 0), 16.0, c)


func _eyes(y: float = -2.0, gap: float = 6.0) -> void:
	if fmod(_phase, 23.4) < 0.7:  # blink ~every 4s
		draw_line(Vector2(-gap - 2.5, y), Vector2(-gap + 2.5, y), Color("#180f08"), 1.8)
		draw_line(Vector2(gap - 2.5, y), Vector2(gap + 2.5, y), Color("#180f08"), 1.8)
		return
	draw_circle(Vector2(-gap, y), 2.6, Color.WHITE)
	draw_circle(Vector2(gap, y), 2.6, Color.WHITE)
	draw_circle(Vector2(-gap, y), 1.3, Color("#180f08"))
	draw_circle(Vector2(gap, y), 1.3, Color("#180f08"))


func _draw_gambler(bob: float, flash: bool) -> void:
	var c: Color = Color("#7fb069") if not flash else Color.WHITE
	_body(c)
	# waistcoat + dice pattern
	draw_rect(Rect2(-9, 2 + bob * 0.3, 18, 12), Color("#2e3b2e"))
	for dx in [-5.0, 0.0, 5.0]:
		draw_circle(Vector2(dx, 7 + bob * 0.3), 1.6, Color.WHITE)
	# coin hat
	draw_rect(Rect2(-8, -19 + bob, 16, 5), Color("#d9a441"))
	draw_circle(Vector2(0, -19 + bob), 7.0, Color("#e8bc55"))
	draw_circle(Vector2(0, -19 + bob), 4.0, Color("#c9972f"))
	_eyes(-4 + bob)
	# grin
	draw_arc(Vector2(0, 2 + bob), 7.0, 0.3, PI - 0.3, 10, Color("#22301c"), 2.0)
	# dice in hands
	for sx in [-1.0, 1.0]:
		var hand := Vector2(sx * 17, 6 + bob)
		draw_rect(Rect2(hand - Vector2(5, 5), Vector2(10, 10)), Color.WHITE)
		draw_circle(hand, 1.8, Color("#141414"))
		draw_circle(hand + Vector2(-3, -3), 1.4, Color("#141414"))
		draw_circle(hand + Vector2(3, 3), 1.4, Color("#141414"))


func _draw_smoky(bob: float, flash: bool) -> void:
	var c: Color = Color(0.55, 0.55, 0.6, 0.92) if not flash else Color.WHITE
	draw_circle(Vector2(0, bob), 17.0, c)
	draw_circle(Vector2(-11, 5 + bob), 10.0, c)
	draw_circle(Vector2(11, 5 + bob), 10.0, c)
	draw_circle(Vector2(0, 8 + bob), 12.0, c)
	draw_circle(Vector2(0, bob), 10.0, Color(0.38, 0.38, 0.42, 0.9))
	_eyes(-3 + bob, 5.5)
	# sly smirk + stubby tail
	draw_line(Vector2(-5, 5 + bob), Vector2(4, 7 + bob), Color("#222226"), 2.0)
	draw_rect(Rect2(13, 10 + bob, 12, 4), Color("#8a6a4a"))
	# cough puffs drifting up
	for i in 3:
		var p: float = fmod(_phase * 0.35 + float(i) * 0.37, 1.0)
		draw_circle(Vector2(-8 + p * 10.0, -14 - p * 16.0 + bob), 3.0 + p * 4.0, Color(0.75, 0.75, 0.8, 0.55 * (1.0 - p)))


func _draw_pinkslip(bob: float, flash: bool) -> void:
	var suit: Color = Color("#3c4a6b") if not flash else Color.WHITE
	# slouched suit body (trapezoid)
	draw_colored_polygon(PackedVector2Array([Vector2(-11, -8 + bob), Vector2(11, -8 + bob), Vector2(13, 16), Vector2(-13, 16)]), suit)
	# oversized pink slip head
	draw_rect(Rect2(-11, -26 + bob, 22, 20), Color("#e88ca0") if not flash else Color.WHITE)
	draw_rect(Rect2(-11, -26 + bob, 22, 5), Color("#c95d78"))
	for i in 3:
		draw_line(Vector2(-8, -17 + float(i) * 4.0 + bob), Vector2(8, -17 + float(i) * 4.0 + bob), Color("#7a3347"), 1.6)
	# droopy eyes under the paper edge
	draw_circle(Vector2(-4, -8 + bob), 1.8, Color("#1a1220"))
	draw_circle(Vector2(4, -8 + bob), 1.8, Color("#1a1220"))
	# tie + chained briefcase
	draw_colored_polygon(PackedVector2Array([Vector2(-2, -6 + bob), Vector2(2, -6 + bob), Vector2(0, 4 + bob)]), Color("#8c2f39"))
	draw_line(Vector2(9, 12), Vector2(18, 20), Color("#555560"), 2.0)
	draw_rect(Rect2(14, 19, 16, 11), Color("#8a5a33"))
	draw_rect(Rect2(19, 16, 6, 4), Color("#6e4525"))


func _draw_junkmonger(bob: float, flash: bool) -> void:
	var skin: Color = Color("#b7a06a") if not flash else Color.WHITE
	# shopping bags piled around the body
	draw_rect(Rect2(-18, -4 + bob, 13, 18), Color("#c96f4a"))
	draw_rect(Rect2(6, -2 + bob, 14, 17), Color("#4a7fc9"))
	draw_rect(Rect2(-8, 6, 18, 13), Color("#c9b44a"))
	_body(skin)
	# goblin ears with price tags
	for sx in [-1.0, 1.0]:
		draw_colored_polygon(PackedVector2Array([Vector2(sx * 13, -8 + bob), Vector2(sx * 24, -13 + bob), Vector2(sx * 14, -2 + bob)]), skin)
		draw_rect(Rect2(sx * 20 - 3, -13 + bob, 7, 5), Color.WHITE)
	_eyes(-3 + bob, 5.0)
	# huge grin
	draw_arc(Vector2(0, 1 + bob), 8.0, 0.25, PI - 0.25, 14, Color("#2c2114"), 2.5)
	# sparkle tag on head bag
	draw_line(Vector2(-14, -16 + bob), Vector2(-14, -8 + bob), Color("#8a5a33"), 2.0)
	draw_rect(Rect2(-19, -19 + bob, 10, 7), Color("#e06a8a"))


func _draw_doomscroller(bob: float, flash: bool) -> void:
	var hoodie: Color = Color("#4a4266") if not flash else Color.WHITE
	# hunched hoodie body, head bowed toward the phone
	draw_circle(Vector2(2, 6 + bob), 17.0, hoodie)
	draw_circle(Vector2(4, -6 + bob), 12.0, hoodie)
	# hood points
	draw_colored_polygon(PackedVector2Array([Vector2(-6, -16 + bob), Vector2(0, -24 + bob), Vector2(6, -16 + bob)]), hoodie.darkened(0.15))
	# face glow from the screen
	draw_circle(Vector2(4, -4 + bob), 7.0, Color(0.75, 0.85, 1.0, 0.85))
	# phone held up front
	var px: float = -4.0
	var py: float = -10.0 + bob
	draw_rect(Rect2(px - 10, py - 15, 20, 30), Color("#1c1c24"))
	draw_rect(Rect2(px - 8, py - 12, 16, 24), Color("#bfe0f2") if not flash else Color.WHITE)
	# endlessly scrolling feed lines on the screen
	for i in 4:
		var ly: float = py - 9.0 + fmod(float(i) * 7.0 + _phase * 6.0, 22.0)
		draw_line(Vector2(px - 5, ly), Vector2(px + 5 - float(i % 2) * 3.0, ly), Color("#5a7f9e"), 2.0)
	# glowing eyes on the screen + tiny mouth
	draw_circle(Vector2(px - 3, py - 6 + bob * 0.2), 1.6, Color("#101820"))
	draw_circle(Vector2(px + 3, py - 6 + bob * 0.2), 1.6, Color("#101820"))
	# thumb mid-scroll
	draw_circle(Vector2(px + 9, py + 4 + sin(_phase * 2.0) * 2.0), 3.4, Color("#d9a066"))
	# notification badge
	draw_circle(Vector2(px + 11, py - 14), 5.0, Color("#e03a3a"))
	draw_circle(Vector2(px + 11, py - 14), 1.8, Color.WHITE)
	# feet shuffling
	draw_rect(Rect2(-12, 16, 9, 5), Color("#2c2838"))
	draw_rect(Rect2(8, 16, 9, 5), Color("#2c2838"))


func _draw_sir_later(bob: float, flash: bool) -> void:
	var pajama: Color = Color("#b8a6d9") if not flash else Color.WHITE
	# droopy pajama-knight body (slow bob = always sleepy)
	draw_rect(Rect2(-13, -6 + bob * 0.4, 26, 24), pajama)
	for i in 3:
		draw_circle(Vector2(-6 + float(i) * 6.0, 4 + bob * 0.4), 1.8, Color("#8b76b8"))
	# round helmet dome + feather drooping forward
	draw_circle(Vector2(0, -12 + bob * 0.4), 11.0, Color("#aeb6c2") if not flash else Color.WHITE)
	draw_arc(Vector2(0, -12 + bob * 0.4), 11.0, PI, TAU, 16, Color("#8a93a3"), 3.0)
	var feather_sway: float = sin(_phase * 0.8) * 3.0
	draw_line(Vector2(6, -20 + bob * 0.4), Vector2(16 + feather_sway, -12 + bob * 0.4), Color("#e87aa0"), 3.5)
	# sleepy face: half-lid eyes + big yawn
	draw_circle(Vector2(-4, -11 + bob * 0.4), 1.7, Color("#241a30"))
	draw_circle(Vector2(4, -11 + bob * 0.4), 1.7, Color("#241a30"))
	draw_line(Vector2(-7, -14 + bob * 0.4), Vector2(-1, -14 + bob * 0.4), Color("#6b5a8a"), 2.0)
	draw_line(Vector2(1, -14 + bob * 0.4), Vector2(7, -14 + bob * 0.4), Color("#6b5a8a"), 2.0)
	var yawn: float = 0.5 + 0.5 * sin(_phase * 1.1)
	draw_circle(Vector2(0, -5 + bob * 0.4), 2.0 + yawn * 2.6, Color("#4a2c3a"))
	# clock shield held low, hands creeping (never quite on time)
	var shield_c := Vector2(-17, 4 + bob * 0.4)
	draw_circle(shield_c, 10.0, Color("#e8bc55") if not flash else Color.WHITE)
	draw_circle(shield_c, 7.5, Color("#f5eedd"))
	var hour_ang: float = _phase * 0.15
	var min_ang: float = _phase * 0.5 + 2.2
	draw_line(shield_c, shield_c + Vector2(cos(hour_ang), sin(hour_ang)) * 4.0, Color("#3a2c14"), 2.0)
	draw_line(shield_c, shield_c + Vector2(cos(min_ang), sin(min_ang)) * 6.0, Color("#3a2c14"), 1.6)
	# drooping dragged sword
	draw_line(Vector2(13, 8 + bob * 0.4), Vector2(20, 24), Color("#c9cfda"), 3.5)
	# snail squire at his feet (even slower)
	var snail_x: float = 14.0 + sin(_phase * 0.4) * 2.0
	draw_circle(Vector2(snail_x, 20), 4.5, Color("#d9a441"))
	draw_circle(Vector2(snail_x - 3, 17), 3.0, Color("#b57f2e"))


func _draw_worrywisp(bob: float, flash: bool) -> void:
	var tremble: float = sin(_phase * 9.0) * 1.6
	var c: Color = Color(0.62, 0.72, 0.82, 0.92) if not flash else Color.WHITE
	var cx: float = tremble
	# wavy wispy body
	draw_circle(Vector2(cx, bob), 16.0, c)
	draw_rect(Rect2(cx - 16, bob - 4, 32, 18), c)
	for i in 4:
		var x0: float = cx - 16.0 + float(i) * 8.0
		var tip_y: float = 14.0 + bob + (sin(_phase * 7.0 + float(i)) * 3.0)
		draw_colored_polygon(PackedVector2Array([Vector2(x0, 12 + bob), Vector2(x0 + 8, 12 + bob), Vector2(x0 + 4, tip_y + 3.0)]), c)
	# spiral worried eyes + small wavy mouth
	for sx in [-6.0, 6.0]:
		draw_arc(Vector2(cx + sx, -4 + bob), 4.2, _phase * 2.0, _phase * 2.0 + PI * 1.6, 14, Color("#1d2c3a"), 1.8)
	draw_arc(Vector2(cx, 6 + bob), 5.0, PI + 0.4, TAU - 0.4, 12, Color("#1d2c3a"), 2.0)
	# sweat drop
	draw_circle(Vector2(cx + 13, -6 + bob + sin(_phase * 3.0) * 2.0), 2.6, Color("#7fd4ff"))
	# magnifying glass held up to worries
	var lg := Vector2(cx + 17, 8 + bob)
	draw_arc(lg, 7.0, 0, TAU, 20, Color("#8a5a33"), 2.5)
	draw_line(lg + Vector2(5, 5), lg + Vector2(11, 11), Color("#8a5a33"), 3.0)
	# floating question scribbles (dots + arcs)
	for i in 2:
		var qp := Vector2(cx - 14 + float(i) * 26.0, -20 + bob + sin(_phase * 4.0 + float(i) * 2.0) * 2.0)
		draw_arc(qp, 4.0, -0.4, PI * 1.2, 10, Color(0.35, 0.5, 0.7, 0.9), 2.0)
		draw_circle(qp + Vector2(-1, 7), 1.4, Color(0.35, 0.5, 0.7, 0.9))
