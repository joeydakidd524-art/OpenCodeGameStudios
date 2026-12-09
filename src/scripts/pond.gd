class_name Pond
extends Node2D
## Decorative animated pond (Zone 2). Main adds the blocking collision body;
## this node only draws: layered water ellipses (approximated with circles),
## expanding ripples, drifting lily pads, and sparkle glints.

var radius: float = 64.0
var _t: float = 0.0


func _process(delta: float) -> void:
	_t += delta
	queue_redraw()


func _draw() -> void:
	# sandy bank
	draw_circle(Vector2.ZERO, radius + 10.0, Color("#cbb590"))
	draw_circle(Vector2.ZERO, radius + 4.0, Color("#b8a888"))
	# water body (flattened look via stacked circles)
	draw_circle(Vector2(0, -8), radius * 0.82, Color("#4a90c9"))
	draw_circle(Vector2(0, 4), radius * 0.92, Color("#549fd6"))
	draw_circle(Vector2(-radius * 0.25, 10), radius * 0.55, Color("#5eabd8"))
	# moving highlight band
	var hl_x: float = sin(_t * 0.7) * radius * 0.4
	draw_circle(Vector2(hl_x, -14), radius * 0.28, Color(1, 1, 1, 0.10))
	# ripples: rings expanding from two fish spots
	for i in 3:
		var phase: float = fmod(_t * 0.45 + float(i) * 0.37, 1.0)
		var cpos := Vector2(-radius * 0.35, -6) if i % 2 == 0 else Vector2(radius * 0.3, 12)
		draw_arc(cpos, 4.0 + phase * 22.0, 0, TAU, 24, Color(1, 1, 1, 0.45 * (1.0 - phase)), 2.0)
	# lily pads drifting slowly in circles
	for i in 4:
		var ang: float = _t * 0.12 + float(i) * TAU / 4.0
		var lp := Vector2(cos(ang) * radius * 0.48, 4.0 + sin(ang) * radius * 0.34)
		draw_circle(lp, 8.0, Color("#5da24a"))
		draw_circle(lp + Vector2(2, -2), 5.5, Color("#6fae5e"))
		if i == 0:
			draw_circle(lp + Vector2(3, -3), 2.8, Color("#f2d35c"))
	# sparkle glints
	for i in 3:
		var tw: float = sin(_t * 2.4 + float(i) * 2.2)
		if tw > 0.55:
			var sp := Vector2(sin(float(i) * 7.3) * radius * 0.5, -12.0 + float(i) * 12.0)
			draw_line(sp + Vector2(-5, 0), sp + Vector2(5, 0), Color(1, 1, 1, 0.8), 1.6)
			draw_line(sp + Vector2(0, -5), sp + Vector2(0, 5), Color(1, 1, 1, 0.8), 1.6)
