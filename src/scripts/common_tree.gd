class_name CommonTree
extends Node2D
## "Common Tree": rest point. While aura_timer > 0, habits are repelled from
## aura_radius and the player heals. Main activates/owns timers; tree draws
## the trunk/canopy, shrine stone, aura ring and countdown. Distinct sprite
## (big canopy + shrine) from ordinary decoration trees.

var aura_radius: float = 90.0
var aura_timer: float = 0.0
var aura_duration: float = 15.0
var is_home_respawn: bool = false

var _t: float = 0.0


func _process(delta: float) -> void:
	_t += delta
	if aura_timer > 0.0:
		aura_timer = maxf(0.0, aura_timer - delta)
	queue_redraw()


func aura_active() -> bool:
	return aura_timer > 0.0


func activate() -> void:
	aura_timer = aura_duration
	queue_redraw()


func _draw() -> void:
	# aura
	if aura_active():
		var frac: float = aura_timer / maxf(aura_duration, 0.01)
		draw_circle(Vector2.ZERO, aura_radius, Color(0.75, 1.0, 0.75, 0.10))
		draw_arc(Vector2.ZERO, aura_radius, -PI / 2.0, -PI / 2.0 + TAU * frac, 48, Color(0.8, 1.0, 0.8, 0.85), 3.0)
	else:
		draw_arc(Vector2.ZERO, aura_radius, 0, TAU, 48, Color(1, 1, 1, 0.14), 1.5)
	# shadow + trunk
	draw_circle(Vector2(0, 26), 26.0, Color(0, 0, 0, 0.18))
	draw_rect(Rect2(-8, -6, 16, 34), Color("#7a5230"))
	draw_rect(Rect2(-5, -18, 6, 18), Color("#8a5f38"))
	draw_rect(Rect2(2, -22, 6, 20), Color("#6e4525"))
	# canopy (three lobes, gentle sway)
	var sway: float = sin(_t * 1.3) * 1.5
	draw_circle(Vector2(-24 + sway, -34), 24.0, Color("#4e8a3d"))
	draw_circle(Vector2(24 - sway, -36), 23.0, Color("#57954a"))
	draw_circle(Vector2(0 + sway * 0.5, -52), 28.0, Color("#639f52"))
	draw_circle(Vector2(-10 + sway, -44), 8.0, Color("#6fae5e"))
	# fruit dots (decoration only — Common Tree fruit is NOT an apple pickup)
	var fruit_pts := [Vector2(-20, -30), Vector2(16, -42), Vector2(4, -56), Vector2(-6, -26), Vector2(22, -24)]
	for p in fruit_pts:
		draw_circle(p + Vector2(sway * 0.5, 0), 3.2, Color("#e8a13c"))
	# shrine stone at the base (princess-switch point)
	draw_rect(Rect2(-9, 20, 18, 14), Color("#9aa0a8"))
	draw_rect(Rect2(-9, 20, 18, 4), Color("#b8bec6"))
	draw_line(Vector2(0, 23), Vector2(0, 31), Color("#5d636c"), 2.0)
	if is_home_respawn:
		draw_line(Vector2(0, 12), Vector2(0, 2), Color("#e8bc55"), 2.0)
		draw_colored_polygon(PackedVector2Array([Vector2(0, 2), Vector2(12, 5), Vector2(0, 9)]), Color("#e8bc55"))
