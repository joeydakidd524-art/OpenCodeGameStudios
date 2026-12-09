class_name Player
extends CharacterBody2D
## The schoolboy hero. Well-dressed (placeholder code-drawn art; swap atlas via
## CharacterVisual contract described in src/README.md), bright shiny sword.
## Movement is manual CharacterBody2D; Main feeds `touch_vector` each frame and
## controls `controls_enabled` (encounters/title/pause freeze input, not physics).

signal stepped
signal slash_requested
signal hp_changed(hp: float, max_hp: float)

var max_hp: float = 100.0
var hp: float = 100.0
var base_speed: float = 200.0
var touch_vector: Vector2 = Vector2.ZERO
var controls_enabled: bool = false
var frozen_timer: float = 0.0
var barrier_timer: float = 0.0
var barrier_charges: int = 0
var slump_timer: float = 0.0
var grace_timer: float = 0.0
var dead: bool = false

var facing: Vector2 = Vector2.DOWN
var camera: Camera2D = null
var cam_look_offset: Vector2 = Vector2(0, -24)
var stamina: float = 100.0
var exhausted: bool = false
var is_sprinting: bool = false
var is_sneaking: bool = false
var _buffer_t: float = 0.0
var _slash_buffer_until: float = -1.0
const CAM_BASE_OFF := Vector2(0, -24)
var _walk_phase: float = 0.0
var _step_accum: float = 0.0
var _slash_cd: float = 0.0
var _swing_t: float = -1.0
var _invuln_flash: float = 0.0

const FREEZE_S := 6.0


func _ready() -> void:
	add_to_group("player")
	collision_layer = 2  # player body layer; walls stay layer 1 (mask below)
	collision_mask = 1
	var shape := CollisionShape2D.new()
	var circle := CircleShape2D.new()
	circle.radius = 13.0
	shape.shape = circle
	shape.position = Vector2(0, 6)
	add_child(shape)
	var cam := Camera2D.new()
	camera = cam
	cam.enabled = true
	cam.position_smoothing_enabled = true
	cam.position_smoothing_speed = 7.0
	cam.offset = CAM_BASE_OFF
	cam_look_offset = CAM_BASE_OFF
	add_child(cam)
	max_hp = Balance.d("player.max_hp", 100.0)
	hp = max_hp
	base_speed = Balance.d("player.speed", 200.0)


func is_frozen() -> bool:
	return frozen_timer > 0.0


func effective_speed() -> float:
	var s: float = base_speed
	if barrier_timer > 0.0:
		s *= 1.1
	if slump_timer > 0.0:
		s *= 0.7
	return s


func heal(amount: float) -> void:
	if dead:
		return
	hp = minf(max_hp, hp + amount)
	hp_changed.emit(hp, max_hp)
	queue_redraw()


func increase_max_hp(amount: float, cap: float) -> void:
	max_hp = minf(cap, max_hp + amount)
	hp_changed.emit(hp, max_hp)


## Returns "blocked" if a barrier charge absorbed the hit, else "hit".
## Princess damage modifiers are applied by Main before calling.
func take_damage(amount: float) -> String:
	if dead:
		return "hit"
	if barrier_charges > 0 and barrier_timer > 0.0 and not is_frozen():
		barrier_charges -= 1
		_invuln_flash = 0.5
		if barrier_charges <= 0:
			barrier_timer = 0.0
		queue_redraw()
		return "blocked"
	hp = maxf(0.0, hp - amount)
	_invuln_flash = 0.35
	hp_changed.emit(hp, max_hp)
	queue_redraw()
	return "hit"


func revive(full_hp_to: float) -> void:
	dead = false
	hp = clampf(full_hp_to, 1.0, max_hp)
	frozen_timer = 0.0
	barrier_timer = 0.0
	barrier_charges = 0
	slump_timer = 0.0
	grace_timer = Balance.d("player.grace_after_thaw_s", 2.0)
	hp_changed.emit(hp, max_hp)
	queue_redraw()


func freeze() -> void:
	frozen_timer = Balance.d("apples.freeze_s", FREEZE_S)
	velocity = Vector2.ZERO
	queue_redraw()


func give_barrier(duration: float, charges: int) -> void:
	barrier_timer = duration
	barrier_charges = charges
	queue_redraw()


func try_slash() -> bool:
	if not controls_enabled or is_frozen() or dead:
		return false
	if _slash_cd > 0.0:
		# input-systems skill: buffer the press briefly (game-time window)
		_slash_buffer_until = _buffer_t + 0.15
		return false
	_slash_cd = Balance.d("player.slash_cooldown_s", 0.45)
	_slash_buffer_until = -1.0
	_swing_t = 0.0
	slash_requested.emit()
	queue_redraw()
	return true


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("slash"):
		try_slash()


func _physics_process(delta: float) -> void:
	_slash_cd = maxf(0.0, _slash_cd - delta)
	_buffer_t += delta
	_invuln_flash = maxf(0.0, _invuln_flash - delta)
	grace_timer = maxf(0.0, grace_timer - delta)
	slump_timer = maxf(0.0, slump_timer - delta)
	if barrier_timer > 0.0:
		barrier_timer = maxf(0.0, barrier_timer - delta)
		if barrier_timer <= 0.0:
			barrier_charges = 0
	var was_frozen := is_frozen()
	if was_frozen:
		frozen_timer = maxf(0.0, frozen_timer - delta)
		velocity = Vector2.ZERO
		if frozen_timer <= 0.0 and was_frozen:
			grace_timer = Balance.d("player.grace_after_thaw_s", 2.0)
	elif dead or not controls_enabled:
		velocity = Vector2.ZERO
	else:
		if _slash_buffer_until >= 0.0:
			if _buffer_t > _slash_buffer_until:
				_slash_buffer_until = -1.0
			elif _slash_cd <= 0.0:
				try_slash()
		var dir: Vector2 = Input.get_vector("move_left", "move_right", "move_up", "move_down")
		dir += touch_vector
		if dir.length() > 1.0:
			dir = dir.normalized()
		var input_mag: float = clampf(dir.length(), 0.0, 1.0)
		is_sneaking = Input.is_action_pressed("sneak") or (input_mag > 0.05 and input_mag < 0.35)
		var sprint_wanted: bool = Input.is_action_pressed("sprint") or input_mag > 0.9
		is_sprinting = sprint_wanted and not is_sneaking and not exhausted and input_mag > 0.1
		if is_sprinting:
			stamina = maxf(0.0, stamina - 28.0 * delta)
			if stamina <= 0.0:
				exhausted = true
		else:
			stamina = minf(100.0, stamina + 18.0 * delta)
			if exhausted and stamina >= 25.0:
				exhausted = false
		if dir.length() > 0.05:
			facing = dir.normalized()
			_walk_phase += delta * 11.0
			_step_accum += dir.length() * effective_speed() * delta
			if _step_accum >= 30.0:
				_step_accum = 0.0
				stepped.emit()
		var move_speed: float = effective_speed() * (1.35 if is_sprinting else (0.55 if is_sneaking else 1.0))
		velocity = dir * move_speed
		scale = Vector2(1.08, 0.86) if is_sneaking else Vector2.ONE
	# camera look-ahead (camera-systems skill): eased toward travel direction,
	# frame-rate independent exponential smoothing. Main applies this offset
	# plus any shake each frame.
	var look_target: Vector2 = CAM_BASE_OFF
	if velocity.length() > 20.0:
		look_target += velocity.normalized() * 16.0
	cam_look_offset = cam_look_offset.lerp(look_target, 1.0 - exp(-4.0 * delta))
	move_and_slide()
	if _swing_t >= 0.0:
		_swing_t += delta * 3.2
		if _swing_t >= 1.0:
			_swing_t = -1.0
	queue_redraw()


func _draw() -> void:
	var bob: float = sin(_walk_phase) * 1.6 if velocity.length() > 5.0 else 0.0
	var slump: float = 3.0 if slump_timer > 0.0 else 0.0
	# shadow
	draw_circle(Vector2(0, 20), 13.0, Color(0, 0, 0, 0.25))
	# legs / shoes
	var leg_swing: float = sin(_walk_phase) * 4.0 if velocity.length() > 5.0 else 0.0
	draw_rect(Rect2(-9 + leg_swing * 0.4, 12, 7, 10), Color("#3a3f4a"))
	draw_rect(Rect2(3 - leg_swing * 0.4, 12, 7, 10), Color("#3a3f4a"))
	draw_rect(Rect2(-10 + leg_swing * 0.4, 20, 9, 4), Color("#5a3a22"))
	draw_rect(Rect2(3 - leg_swing * 0.4, 20, 9, 4), Color("#5a3a22"))
	# shorts + blazer
	draw_rect(Rect2(-11, 4 + bob * 0.3, 22, 10), Color("#7a7f8a"))
	draw_rect(Rect2(-12, -8 + bob * 0.3, 24, 15), Color("#26355e"))
	# shirt + tie
	draw_colored_polygon(PackedVector2Array([Vector2(-5, -8 + bob * 0.3), Vector2(5, -8 + bob * 0.3), Vector2(0, 4 + bob * 0.3)]), Color("#f2efe4"))
	draw_colored_polygon(PackedVector2Array([Vector2(-2, -7 + bob * 0.3), Vector2(2, -7 + bob * 0.3), Vector2(0, 3 + bob * 0.3)]), Color("#b33a3a"))
	# satchel
	draw_rect(Rect2(10, -2 + bob * 0.3, 9, 11), Color("#8a5a33"))
	draw_rect(Rect2(10, 1 + bob * 0.3, 9, 3), Color("#6e4525"))
	# head
	var head_y: float = -16.0 + bob + slump
	draw_circle(Vector2(0, head_y), 10.0, Color("#f0c297"))
	# hair (side part)
	draw_circle(Vector2(-3, head_y - 5), 7.0, Color("#5a4030"))
	draw_circle(Vector2(4, head_y - 6), 6.0, Color("#5a4030"))
	draw_rect(Rect2(-9, head_y - 9, 18, 5), Color("#5a4030"))
	# deep-blue hair streak + ribbon bow (reference art accent, v0.7)
	draw_line(Vector2(2, head_y - 8), Vector2(7, head_y - 1), Color("#5a8fe8"), 2.5)
	draw_colored_polygon(PackedVector2Array([Vector2(-9, head_y - 5), Vector2(-17, head_y - 10), Vector2(-17, head_y)]), Color("#3a6fd8"))
	draw_colored_polygon(PackedVector2Array([Vector2(-9, head_y - 5), Vector2(-1, head_y - 10), Vector2(-1, head_y)]), Color("#3a6fd8"))
	draw_circle(Vector2(-9, head_y - 5), 2.6, Color("#274b96"))
	# eyes by facing flavour
	var look := Vector2(facing.x * 1.5, facing.y * 1.0)
	draw_circle(Vector2(-4, head_y + 1) + look, 1.4, Color("#241a12"))
	draw_circle(Vector2(4, head_y + 1) + look, 1.4, Color("#241a12"))
	# sword arm: angle from facing, sweeps during swing
	var base_ang: float = facing.angle()
	# faint "slash ready" arc telegraph (only while a slash is available)
	if controls_enabled and not is_frozen() and not dead and _slash_cd <= 0.0:
		draw_arc(Vector2(0, -2), 46.0, base_ang - 0.65, base_ang + 0.65, 20, Color(1, 1, 1, 0.10), 7.0)
		draw_arc(Vector2(0, -2), 54.0, base_ang - 0.65, base_ang + 0.65, 20, Color(1, 1, 1, 0.05), 3.0)
	var sword_ang: float = base_ang + 0.5
	if _swing_t >= 0.0:
		sword_ang = base_ang - 1.3 + _swing_t * 2.4
	var hand := Vector2(cos(base_ang), sin(base_ang)) * 12.0 + Vector2(0, -2 + bob * 0.3)
	var tip := hand + Vector2(cos(sword_ang), sin(sword_ang)) * 26.0
	var guard := hand + Vector2(cos(sword_ang), sin(sword_ang)) * 5.0
	draw_line(hand, guard, Color("#8a5a33"), 4.0)
	draw_line(guard, tip, Color("#dfe6ee"), 5.0)
	draw_line(guard, tip, Color("#ffffff"), 2.0)
	# sparkle at tip (the "bright shiny" part)
	var tw: float = 0.5 + 0.5 * sin(Time.get_ticks_msec() * 0.008)
	if tw > 0.72:
		var s: float = 4.0
		draw_line(tip + Vector2(-s, 0), tip + Vector2(s, 0), Color(1, 1, 0.85, 0.9), 1.5)
		draw_line(tip + Vector2(0, -s), tip + Vector2(0, s), Color(1, 1, 0.85, 0.9), 1.5)
	# invulnerability / grace flash ring
	if _invuln_flash > 0.0:
		draw_arc(Vector2(0, 2), 22.0, 0, TAU, 32, Color(1, 1, 1, 0.55), 2.0)
	# good-apple energy barrier bubble
	if barrier_timer > 0.0:
		draw_circle(Vector2(0, 0), 27.0, Color(1.0, 0.84, 0.3, 0.16))
		draw_arc(Vector2(0, 0), 27.0, 0, TAU, 40, Color(1.0, 0.84, 0.3, 0.9), 2.5)
	# frozen in ice
	if is_frozen():
		var ice := Color(0.62, 0.85, 1.0, 0.55)
		draw_colored_polygon(PackedVector2Array([Vector2(-16, -26), Vector2(14, -30), Vector2(18, 18), Vector2(-14, 22)]), ice)
		draw_line(Vector2(-16, -26), Vector2(18, 18), Color(1, 1, 1, 0.7), 2.0)
		draw_line(Vector2(14, -30), Vector2(-14, 22), Color(1, 1, 1, 0.5), 1.5)
		draw_circle(Vector2(-6, -12), 3.0, Color(1, 1, 1, 0.8))
		draw_circle(Vector2(8, 4), 2.4, Color(1, 1, 1, 0.8))
