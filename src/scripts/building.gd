class_name Building
extends Node2D
## Exterior of an enterable building (placeholder code-drawn art).
## Main owns the footprint collision body and the door teleport/interact.

var building_name: String = "Schoolhouse"
var footprint_size: Vector2 = Vector2(260, 170)
var wall_color: Color = Color("#cbb590")
var roof_color: Color = Color("#9a4a3a")
var is_chapel: bool = false

var _sign: WorldLabel
var _t: float = 0.0


func _process(delta: float) -> void:
	_t += delta
	queue_redraw()


func setup(p_name: String, size: Vector2, wall: Color, roof: Color, chapel: bool = false) -> void:
	building_name = p_name
	footprint_size = size
	wall_color = wall
	roof_color = roof
	is_chapel = chapel
	if is_instance_valid(_sign):
		_sign.text = p_name
	queue_redraw()


func _ready() -> void:
	_sign = WorldLabel.new()
	_sign.text = building_name
	_sign.font_size = 21
	_sign.font_color = Color("#fff6d8")
	_sign.position = Vector2(0, -footprint_size.y * 0.5 - 34)
	add_child(_sign)


func _draw() -> void:
	var w: float = footprint_size.x
	var h: float = footprint_size.y
	var x0: float = -w * 0.5
	var y0: float = -h * 0.5
	# shadow
	draw_rect(Rect2(x0 + 8, y0 + 10, w, h), Color(0, 0, 0, 0.18))
	# walls
	draw_rect(Rect2(x0, y0, w, h), wall_color)
	draw_rect(Rect2(x0, y0, w, 10), wall_color.darkened(0.15))
	# roof: trapezoid cap over the top third
	var roof_h: float = h * 0.42
	draw_colored_polygon(PackedVector2Array([
		Vector2(x0 - 12, y0 + roof_h), Vector2(x0 + w * 0.18, y0 - 26),
		Vector2(x0 + w * 0.82, y0 - 26), Vector2(x0 + w + 12, y0 + roof_h)]), roof_color)
	draw_line(Vector2(x0 + w * 0.18, y0 - 26), Vector2(x0 + w * 0.82, y0 - 26), roof_color.lightened(0.18), 5.0)
	# chapel cross on the peak
	if is_chapel:
		draw_rect(Rect2(-2, y0 - 48, 4, 20), Color("#e8bc55"))
		draw_rect(Rect2(-8, y0 - 42, 16, 4), Color("#e8bc55"))
	# chimney
	draw_rect(Rect2(x0 + w * 0.72, y0 - 34, 16, 26), Color("#9a7a5c"))
	# windows with warm light (gentle flicker)
	var flicker: float = 0.92 + 0.08 * sin(_t * 2.3 + w * 0.01)
	for i in 3:
		var wx: float = x0 + 26.0 + float(i) * (w - 90.0) / 2.0
		var wy: float = y0 + roof_h + 22.0
		draw_rect(Rect2(wx, wy, 34, 40), Color("#6e4525"))
		draw_rect(Rect2(wx + 4, wy + 4, 26, 32), Color(1.0, 0.85, 0.48 * flicker + 0.1))
		draw_line(Vector2(wx + 17, wy + 4), Vector2(wx + 17, wy + 36), Color("#6e4525"), 3.0)
	# chimney smoke puffs rising (deterministic loop)
	for i in 3:
		var sp: float = fmod(_t * 0.32 + float(i) * 0.36, 1.0)
		var smoke_pos := Vector2(x0 + w * 0.72 + 8.0 + sp * 18.0, y0 - 42.0 - sp * 42.0)
		draw_circle(smoke_pos, 4.0 + sp * 8.0, Color(0.9, 0.9, 0.92, 0.5 * (1.0 - sp)))
	# door (bottom centre) — Main teleports on interact in front of it
	draw_rect(Rect2(-17, h * 0.5 - 46, 34, 46), Color("#7a5230"))
	draw_rect(Rect2(-13, h * 0.5 - 42, 26, 38), Color("#8a5f38"))
	draw_circle(Vector2(8, h * 0.5 - 22), 3.0, Color("#e8bc55"))
	# step stone
	draw_rect(Rect2(-24, h * 0.5, 48, 8), Color("#9aa0a8"))
