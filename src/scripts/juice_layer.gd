class_name JuiceLayer
extends Node2D
## Lightweight juice: particles, expanding rings, slash arcs, floating text.
## World-space, z_index above entities. Purely cosmetic — gameplay never
## reads this layer. Caps keep mobile draw cheap (<=300 particles).

const MAX_PARTICLES := 300
const MAX_POPUPS := 24

var _particles: Array = []  # {pos, vel, life, max_life, color, size, gravity}
var effects_enabled: bool = true  # ui-ux-pro-max: reduced-motion accessibility gate
var quality_scale: float = 1.0  # graphics preset (WuWa tiers): scales particle counts
var _rings: Array = []      # {pos, max_r, life, max_life, color, width}
var _arcs: Array = []       # {pos, angle, life, max_life}
var _popups: Array = []     # {pos, text, color, life, max_life, font_size}
var _rng := RandomNumberGenerator.new()


func _ready() -> void:
	z_index = 50
	_rng.randomize()


func particle_count() -> int:
	return _particles.size()


func popup_count() -> int:
	return _popups.size()


func arc_count() -> int:
	return _arcs.size()


func spawn_particle(pos: Vector2, vel: Vector2, color: Color, size: float, life: float, gravity: float = 60.0) -> void:
	if not effects_enabled:
		return
	if _particles.size() >= MAX_PARTICLES:
		_particles.pop_front()
	_particles.append({"pos": pos, "vel": vel, "life": life, "max_life": life,
		"color": color, "size": size, "gravity": gravity})


func burst(pos: Vector2, color: Color, count: int = 14, speed: float = 120.0,
		size: float = 3.5, life: float = 0.55) -> void:
	var eff_count: int = maxi(1, int(round(float(count) * quality_scale)))
	for i in eff_count:
		var ang: float = _rng.randf() * TAU
		var sp: float = speed * _rng.randf_range(0.35, 1.15)
		spawn_particle(pos, Vector2(cos(ang), sin(ang)) * sp, color,
			size * _rng.randf_range(0.6, 1.4), life * _rng.randf_range(0.6, 1.2))


func dust(pos: Vector2) -> void:
	if quality_scale < 0.75 and _rng.randf() > 0.5:
		return
	spawn_particle(pos + Vector2(_rng.randf_range(-6, 6), 0),
		Vector2(_rng.randf_range(-14, 14), _rng.randf_range(-26, -8)),
		Color(0.85, 0.78, 0.6, 0.55), _rng.randf_range(2.0, 3.5), 0.5, -30.0)


func sparkle(pos: Vector2, color: Color, count: int = 16) -> void:
	var eff_count: int = maxi(1, int(round(float(count) * quality_scale)))
	for i in eff_count:
		var ang: float = _rng.randf() * TAU
		var dist: float = _rng.randf_range(6.0, 26.0)
		spawn_particle(pos + Vector2(cos(ang), sin(ang)) * dist,
			Vector2(0, _rng.randf_range(-46, -18)), color,
			_rng.randf_range(2.0, 4.0), _rng.randf_range(0.5, 0.95), -120.0)


func ring(pos: Vector2, color: Color, max_r: float = 64.0, life: float = 0.45, width: float = 3.5) -> void:
	if not effects_enabled:
		return
	_rings.append({"pos": pos, "max_r": max_r, "life": life, "max_life": life,
		"color": color, "width": width})


func slash_arc(pos: Vector2, angle: float) -> void:
	if not effects_enabled:
		return
	_arcs.append({"pos": pos, "angle": angle, "life": 0.18, "max_life": 0.18})


func popup(pos: Vector2, text: String, color: Color = Color.WHITE, font_size: int = 22) -> void:
	if not effects_enabled:
		return
	if _popups.size() >= MAX_POPUPS:
		_popups.pop_front()
	_popups.append({"pos": pos, "text": text, "color": color,
		"life": 1.25, "max_life": 1.25, "font_size": font_size})


func clear_all() -> void:
	_particles.clear()
	_rings.clear()
	_arcs.clear()
	_popups.clear()


func _process(delta: float) -> void:
	if _particles.is_empty() and _rings.is_empty() and _arcs.is_empty() and _popups.is_empty():
		return
	for i in range(_particles.size() - 1, -1, -1):
		var p: Dictionary = _particles[i]
		p["life"] = float(p["life"]) - delta
		if float(p["life"]) <= 0.0:
			_particles.remove_at(i)
			continue
		var vel: Vector2 = p["vel"]
		vel.y += float(p["gravity"]) * delta
		vel = vel.move_toward(Vector2.ZERO, 180.0 * delta)
		p["vel"] = vel
		p["pos"] = (p["pos"] as Vector2) + vel * delta
	for i in range(_rings.size() - 1, -1, -1):
		_rings[i]["life"] = float(_rings[i]["life"]) - delta
		if float(_rings[i]["life"]) <= 0.0:
			_rings.remove_at(i)
	for i in range(_arcs.size() - 1, -1, -1):
		_arcs[i]["life"] = float(_arcs[i]["life"]) - delta
		if float(_arcs[i]["life"]) <= 0.0:
			_arcs.remove_at(i)
	for i in range(_popups.size() - 1, -1, -1):
		var pu: Dictionary = _popups[i]
		pu["life"] = float(pu["life"]) - delta
		if float(pu["life"]) <= 0.0:
			_popups.remove_at(i)
			continue
		pu["pos"] = (pu["pos"] as Vector2) + Vector2(0, -38.0 * delta)
	queue_redraw()


func _draw() -> void:
	for a in _arcs:
		var pos: Vector2 = a["pos"]
		var center_ang: float = float(a["angle"])
		var frac: float = 1.0 - float(a["life"]) / float(a["max_life"])
		var sweep_end: float = lerpf(center_ang - 1.15, center_ang + 1.15, clampf(frac * 1.6, 0.0, 1.0))
		var alpha: float = (1.0 - frac) * 0.85
		draw_arc(pos, 52.0, center_ang - 1.15, sweep_end, 24, Color(1, 1, 1, alpha), 7.0)
		draw_arc(pos, 38.0, center_ang - 1.15, sweep_end, 24, Color(1.0, 0.9, 0.55, alpha * 0.8), 3.5)
	for r in _rings:
		var frac_r: float = 1.0 - float(r["life"]) / float(r["max_life"])
		var ease_r: float = 1.0 - pow(1.0 - frac_r, 2.0)
		var c: Color = r["color"]
		c.a *= (1.0 - frac_r)
		draw_arc(r["pos"], float(r["max_r"]) * ease_r, 0, TAU, 40, c, float(r["width"]))
	for p in _particles:
		var frac_p: float = clampf(float(p["life"]) / float(p["max_life"]), 0.0, 1.0)
		var c2: Color = p["color"]
		c2.a *= frac_p
		draw_circle(p["pos"], float(p["size"]) * (0.4 + 0.6 * frac_p), c2)
	var font: Font = ThemeDB.fallback_font
	if font == null:
		return
	for pu in _popups:
		var age_frac: float = 1.0 - float(pu["life"]) / float(pu["max_life"])
		var pop_scale: float = 1.3 - 0.3 * minf(1.0, age_frac / 0.16)
		var fs: int = int(float(pu["font_size"]) * pop_scale)
		var alpha_p: float = clampf(float(pu["life"]) / 0.4, 0.0, 1.0)
		var text: String = String(pu["text"])
		var w: float = font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
		var pos2: Vector2 = (pu["pos"] as Vector2) + Vector2(-w * 0.5, 0)
		var col: Color = pu["color"]
		col.a = alpha_p
		draw_string_outline(font, pos2, text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, 6, Color(0, 0, 0, 0.85 * alpha_p))
		draw_string(font, pos2, text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, col)
