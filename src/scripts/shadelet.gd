class_name Shadelet
extends Node2D
## The silent purple-ghost sidekick (original character, Gasly-family silhouette).
## Follows the boy, drifts toward the nearest habit as a living radar, shivers
## near Common Trees, orbits in panic while he is frozen, spins when he wins.
## Main owns the "block first frozen hit" rule; this node reports readiness.

var follow_target: Node2D = null
var nearest_habit_pos: Vector2 = Vector2.INF
var panic: bool = false        # player frozen
var shiver: bool = false       # near a Common Tree
var victory_timer: float = 0.0
var radar_strength: float = 0.0  # 0..1 how close the nearest habit is

var _t: float = 0.0
var _spin: float = 0.0
var _history: Array[Vector2] = []


func _process(delta: float) -> void:
	_t += delta
	victory_timer = maxf(0.0, victory_timer - delta)
	if victory_timer > 0.0:
		_spin += delta * 10.0
	else:
		_spin = 0.0
	if not is_instance_valid(follow_target):
		return
	var anchor: Vector2
	if panic:
		var ang: float = _t * 5.0
		anchor = follow_target.position + Vector2(cos(ang), sin(ang) * 0.6) * 34.0 + Vector2(0, -16)
	else:
		var desired: Vector2 = follow_target.position + Vector2(-38, -14)
		# radar drift toward the nearest habit (max 22px of pull)
		if nearest_habit_pos.x < 9000.0:
			var to_h: Vector2 = (nearest_habit_pos - follow_target.position)
			var d: float = to_h.length()
			radar_strength = clampf(1.0 - d / 200.0, 0.0, 1.0)
			if d > 1.0:
				desired += to_h.normalized() * 22.0 * radar_strength
		else:
			radar_strength = 0.0
		anchor = desired
	anchor.y += sin(_t * 2.6) * 4.0
	var jitter := Vector2.ZERO
	if shiver:
		jitter = Vector2(sin(_t * 47.0), cos(_t * 53.0)) * 1.6
	position = position.lerp(anchor + jitter, minf(1.0, delta * 6.0))
	_history.push_front(position)
	while _history.size() > 6:
		_history.pop_back()
	queue_redraw()


func celebrate() -> void:
	victory_timer = 0.8


func _draw() -> void:
	var body_c: Color = Color("#8e6cc8")
	if radar_strength > 0.35:
		body_c = body_c.lerp(Color("#d9d2f2"), radar_strength * 0.55)
	if panic:
		body_c = Color("#b79af0")
	if shiver:
		body_c = Color("#9a86d8")
	var bob: float = sin(_t * 3.2) * 2.0
	var rot: float = _spin
	draw_set_transform(Vector2.ZERO, rot, Vector2.ONE)
	var cx: float = 0.0
	# stubby arms
	draw_circle(Vector2(-19, 2 + bob), 6.0, body_c)
	draw_circle(Vector2(19, 2 + bob), 6.0, body_c)
	# body: round top, wavy bottom
	draw_circle(Vector2(cx, -4 + bob), 17.0, body_c)
	draw_rect(Rect2(-17, -4 + bob, 34, 16), body_c)
	var wave: float = sin(_t * 7.0) * 2.0
	for i in 4:
		var x0: float = -17.0 + float(i) * 8.5
		var tip_y: float = 12.0 + bob + (wave if i % 2 == 0 else -wave)
		draw_colored_polygon(PackedVector2Array([Vector2(x0, 10 + bob), Vector2(x0 + 8.5, 10 + bob), Vector2(x0 + 4.25, tip_y + 4.0)]), body_c)
	# lighter belly
	draw_circle(Vector2(cx, 7 + bob), 9.0, Color(1, 1, 1, 0.16))
	# eyes: wide, mischievous
	var look_x: float = clampf((follow_target.position.x - position.x) * 0.01 if is_instance_valid(follow_target) else 0.0, -2.0, 2.0)
	draw_circle(Vector2(-7 + look_x, -6 + bob), 4.6, Color.WHITE)
	draw_circle(Vector2(7 + look_x, -6 + bob), 4.6, Color.WHITE)
	draw_circle(Vector2(-7 + look_x, -5 + bob), 2.1, Color("#20122e"))
	draw_circle(Vector2(7 + look_x, -5 + bob), 2.1, Color("#20122e"))
	# grin with two fangs
	draw_colored_polygon(PackedVector2Array([Vector2(-9, 2 + bob), Vector2(9, 2 + bob), Vector2(6, 10 + bob), Vector2(-6, 10 + bob)]), Color("#38205c"))
	draw_colored_polygon(PackedVector2Array([Vector2(-7, 2 + bob), Vector2(-3, 2 + bob), Vector2(-5, 7 + bob)]), Color.WHITE)
	draw_colored_polygon(PackedVector2Array([Vector2(3, 2 + bob), Vector2(7, 2 + bob), Vector2(5, 7 + bob)]), Color.WHITE)
	draw_set_transform(Vector2.ZERO, 0.0, Vector2.ONE)
	# sparkles
	for i in 3:
		var sp: Vector2 = Vector2(sin(_t * 2.0 + float(i) * 2.1) * 20.0, 10.0 + cos(_t * 2.4 + float(i) * 2.1) * 6.0)
		draw_circle(sp, 1.8, Color(0.85, 0.75, 1.0, 0.8))
