class_name ApplePickup
extends Node2D
## Ground apple. GOOD and BAD apples are drawn by the exact same code path
## (identical bob/shadow/highlight) — the 50/50 kind is rolled at spawn and
## only revealed on eating. Do not add per-kind visual differences.

var is_good: bool = true
## v0.4 secret: the golden Star Fruit. Always good, grants the secret bonus.
## Drawn distinctly gold (it is a hidden reward, not part of the 50/50 trick).
var golden: bool = false
var _t: float = 0.0


func _ready() -> void:
	_t = randf() * TAU


func _process(delta: float) -> void:
	_t += delta
	queue_redraw()


func _draw() -> void:
	var bob: float = sin(_t * 2.2) * 2.0
	draw_circle(Vector2(0, 10), 8.0, Color(0, 0, 0, 0.22))
	# stem + leaf
	draw_line(Vector2(0, -9 + bob), Vector2(2, -14 + bob), Color("#6e4525"), 2.5)
	draw_colored_polygon(PackedVector2Array([Vector2(2, -13 + bob), Vector2(10, -15 + bob), Vector2(4, -9 + bob)]), Color("#5da24a"))
	# body (ordinary apples: identical code path for good/bad)
	if golden:
		draw_circle(Vector2(0, bob), 11.0, Color("#e8bc55"))
		draw_circle(Vector2(-3, 2 + bob), 8.0, Color("#f2d35c"))
		var tw: float = sin(_t * 3.2)
		if tw > 0.4:
			draw_line(Vector2(9, -8 + bob), Vector2(13, -8 + bob), Color(1, 1, 0.8, 0.9), 1.6)
			draw_line(Vector2(11, -10 + bob), Vector2(11, -6 + bob), Color(1, 1, 0.8, 0.9), 1.6)
	else:
		draw_circle(Vector2(0, bob), 10.0, Color("#c93a3a"))
		draw_circle(Vector2(-3, 2 + bob), 7.0, Color("#d64545"))
	# highlight
	draw_circle(Vector2(-4, -4 + bob), 3.0, Color(1, 1, 1, 0.65))
