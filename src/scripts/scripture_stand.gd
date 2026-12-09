class_name ScriptureStand
extends Node2D
## Pedestal with a glowing open book inside a building. Interact collects the
## Scripture (Main owns rewards/cards). Collected stands stay dimmed.

var scripture_id: String = ""
var collected: bool = false
var _t: float = 0.0


func _process(delta: float) -> void:
	_t += delta
	queue_redraw()


func _draw() -> void:
	var glow_a: float = 0.0 if collected else 0.16 + 0.08 * sin(_t * 2.4)
	if glow_a > 0.0:
		draw_circle(Vector2(0, -22), 26.0, Color(1.0, 0.85, 0.4, glow_a))
	draw_circle(Vector2(0, 14), 14.0, Color(0, 0, 0, 0.22))
	# pedestal
	draw_colored_polygon(PackedVector2Array([Vector2(-12, 14), Vector2(12, 14), Vector2(8, -10), Vector2(-8, -10)]), Color("#8d929c"))
	draw_rect(Rect2(-14, -13, 28, 5), Color("#a8aeb8"))
	# open book
	var page_c: Color = Color("#f5eedd") if not collected else Color("#cfc8b4")
	draw_colored_polygon(PackedVector2Array([Vector2(0, -20), Vector2(-15, -24), Vector2(-15, -12), Vector2(0, -9)]), page_c)
	draw_colored_polygon(PackedVector2Array([Vector2(0, -20), Vector2(15, -24), Vector2(15, -12), Vector2(0, -9)]), page_c)
	for i in 3:
		var y: float = -19.0 + float(i) * 3.5
		draw_line(Vector2(-12, y), Vector2(-2, y + 2), Color("#9a8f74"), 1.2)
		draw_line(Vector2(2, y + 2), Vector2(12, y), Color("#9a8f74"), 1.2)
	# ribbon bookmark
	draw_colored_polygon(PackedVector2Array([Vector2(-2, -10), Vector2(3, -10), Vector2(1, -2), Vector2(-1, -4)]), Color("#b33a3a"))
	if not collected:
		for i in 3:
			var a: float = _t * 1.4 + float(i) * TAU / 3.0
			var sp: Vector2 = Vector2(cos(a) * 18.0, -22 + sin(a) * 8.0)
			draw_circle(sp, 2.0, Color(1.0, 0.9, 0.5, 0.9))
