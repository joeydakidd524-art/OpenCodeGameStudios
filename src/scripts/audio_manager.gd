class_name AudioManager
extends Node
## Procedural placeholder audio: every sound is synthesized to an AudioStreamWAV
## in code (no copyrighted audio). Swap streams later with licensed/CC0 files of
## the same names — gameplay calls play(name) only.
## Buses: Master(0) / Music(1) / SFX(2), created at runtime if missing.

const SR := 22050

var music_active: bool = false
var zone: int = 1
var ambience_active: bool = false  # inside a Common Tree aura (birdsong)
var danger_active: bool = false    # suffocation meter rising (heartbeat)

var _players: Array[AudioStreamPlayer] = []
var _streams: Dictionary = {}
var _beat_timer: float = 0.0
var _beat_index: int = 0
var _heart_timer: float = 0.0
var _chirp_timer: float = 0.0
var _rng := RandomNumberGenerator.new()

const MELODY := [60, 64, 67, 64, 62, 65, 69, 65, 60, 64, 67, 72, 71, 69, 67, 64,
	60, 64, 67, 64, 62, 65, 69, 65, 67, 69, 71, 72, 69, 67, 64, 62]
const BASS := [36, 43, 41, 36, 38, 41, 43, 36]


func _ready() -> void:
	_rng.seed = 424242
	_ensure_buses()
	for i in 10:
		var p := AudioStreamPlayer.new()
		p.bus = "SFX"
		add_child(p)
		_players.append(p)
	_build_streams()


func _ensure_buses() -> void:
	var names := ["Music", "SFX"]
	for n in names:
		if AudioServer.get_bus_index(n) == -1:
			var idx := AudioServer.bus_count
			AudioServer.add_bus(idx)
			AudioServer.set_bus_name(idx, n)
			AudioServer.set_bus_send(idx, "Master")


func set_music_volume_db(db: float) -> void:
	var i := AudioServer.get_bus_index("Music")
	if i >= 0:
		AudioServer.set_bus_volume_db(i, db)


func set_sfx_volume_db(db: float) -> void:
	var i := AudioServer.get_bus_index("SFX")
	if i >= 0:
		AudioServer.set_bus_volume_db(i, db)


func play(sound_name: String, volume_db: float = 0.0, pitch: float = 1.0) -> void:
	var stream: AudioStream = _streams.get(sound_name)
	if stream == null:
		return
	for p in _players:
		if not p.playing:
			p.stream = stream
			p.volume_db = volume_db
			p.pitch_scale = pitch
			p.play()
			return


# --------------------------------------------------------------- synthesis

func _midi_freq(midi: int) -> float:
	return 440.0 * pow(2.0, float(midi - 69) / 12.0)


func _wav_from_samples(samples: PackedFloat32Array) -> AudioStreamWAV:
	var bytes := PackedByteArray()
	bytes.resize(samples.size())
	for i in samples.size():
		var v: float = clampf(0.5 + samples[i] * 0.5, 0.0, 1.0)
		bytes[i] = int(v * 255.0)
	var w := AudioStreamWAV.new()
	w.format = AudioStreamWAV.FORMAT_8_BITS
	w.mix_rate = SR
	w.stereo = false
	w.data = bytes
	return w


## Sum of sine segments [freq, seconds, decay_exp]; gentle attack, exponential decay.
func _seq_stream(notes: Array, harmonics: float = 0.25) -> AudioStreamWAV:
	var samples := PackedFloat32Array()
	for entry in notes:
		var freq: float = float(entry[0])
		var dur: float = float(entry[1])
		var n := int(dur * SR)
		var start := samples.size()
		samples.resize(start + n)
		for i in n:
			var t := float(i) / SR
			var env: float = exp(-3.0 * t / dur) * minf(1.0, t * 40.0)
			var s: float = sin(TAU * freq * t) + harmonics * sin(TAU * freq * 2.0 * t)
			samples[start + i] = s * env * 0.55
	return _wav_from_samples(samples)


func _sweep_stream(f0: float, f1: float, dur: float, noise_mix: float = 0.0) -> AudioStreamWAV:
	var n := int(dur * SR)
	var samples := PackedFloat32Array()
	samples.resize(n)
	var phase := 0.0
	for i in n:
		var frac := float(i) / float(maxi(n, 1))
		var f: float = lerpf(f0, f1, frac)
		phase += TAU * f / SR
		var env: float = (1.0 - frac) * minf(1.0, frac * 30.0 + 0.15)
		var s: float = sin(phase)
		if noise_mix > 0.0:
			s = lerpf(s, _rng.randf_range(-1.0, 1.0), noise_mix)
		samples[i] = s * env * 0.6
	return _wav_from_samples(samples)


func _note_stream(midi: int, dur: float) -> AudioStreamWAV:
	return _seq_stream([[ _midi_freq(midi), dur ]], 0.3)


func _build_streams() -> void:
	_streams["step"] = _seq_stream([[170.0, 0.07]], 0.1)
	_streams["slash"] = _sweep_stream(950.0, 220.0, 0.18, 0.45)
	_streams["hit"] = _seq_stream([[135.0, 0.16]], 0.5)
	_streams["pop"] = _sweep_stream(650.0, 1250.0, 0.12)
	_streams["good_apple"] = _seq_stream([[523.0, 0.09], [659.0, 0.09], [784.0, 0.09], [1046.0, 0.16]])
	_streams["bad_apple"] = _seq_stream([[392.0, 0.13], [330.0, 0.13], [262.0, 0.13], [196.0, 0.28]])
	_streams["thaw"] = _sweep_stream(320.0, 980.0, 0.22, 0.2)
	_streams["encounter"] = _seq_stream([[220.0, 0.11], [220.0, 0.11], [311.0, 0.2]])
	_streams["correct"] = _seq_stream([[659.0, 0.08], [880.0, 0.14]])
	_streams["fanfare"] = _seq_stream([[523.0, 0.11], [659.0, 0.11], [784.0, 0.11], [1046.0, 0.16], [784.0, 0.1], [1046.0, 0.26]])
	_streams["givein"] = _seq_stream([[330.0, 0.18], [294.0, 0.18], [262.0, 0.34]])
	_streams["scripture"] = _seq_stream([[392.0, 0.16], [523.0, 0.16], [659.0, 0.16], [784.0, 0.34]], 0.15)
	_streams["bell"] = _seq_stream([[880.0, 0.3], [1174.0, 0.45]], 0.1)
	_streams["gate"] = _seq_stream([[262.0, 0.12], [392.0, 0.12], [523.0, 0.12], [659.0, 0.3]])
	_streams["death"] = _seq_stream([[392.0, 0.22], [330.0, 0.22], [262.0, 0.22], [196.0, 0.5]])
	_streams["heart"] = _seq_stream([[70.0, 0.13]], 0.1)
	_streams["ui"] = _seq_stream([[800.0, 0.05]], 0.1)
	_streams["poof"] = _sweep_stream(500.0, 120.0, 0.25, 0.75)
	_streams["chirp"] = _sweep_stream(2400.0, 3100.0, 0.09)
	_streams["streak_up"] = _seq_stream([[659.0, 0.09], [784.0, 0.09], [988.0, 0.09], [1318.0, 0.2]])
	_streams["leaf_rustle"] = _sweep_stream(900.0, 280.0, 0.35, 0.8)


func _play_on_bus(stream: AudioStream, bus: String, volume_db: float, pitch: float) -> void:
	for p in _players:
		if not p.playing:
			p.bus = bus
			p.stream = stream
			p.volume_db = volume_db
			p.pitch_scale = pitch
			p.play()
			var used_bus := bus
			p.bus = used_bus
			return


func _process(delta: float) -> void:
	if music_active:
		_beat_timer += delta
		var beat_dur: float = 0.38
		if _beat_timer >= beat_dur:
			_beat_timer = fmod(_beat_timer, beat_dur)
			var midi: int = int(MELODY[_beat_index % MELODY.size()])
			var shift: float = [1.0, 1.059, 1.122][clampi(zone - 1, 0, 2)]
			var key := "note_%d" % midi
			if not _streams.has(key):
				_streams[key] = _note_stream(midi, 0.36)
			_play_on_bus(_streams[key], "Music", -14.0, shift)
			if _beat_index % 8 == 4:  # soft harmony fifth every other bar
				var hkey := "note_%d" % (midi + 7)
				if not _streams.has(hkey):
					_streams[hkey] = _note_stream(midi + 7, 0.36)
				_play_on_bus(_streams[hkey], "Music", -20.0, shift)
			if _beat_index % 4 == 0:
				var bass_midi: int = int(BASS[(_beat_index / 4) % BASS.size()])
				var bkey := "bass_%d" % bass_midi
				if not _streams.has(bkey):
					_streams[bkey] = _note_stream(bass_midi, 0.7)
				_play_on_bus(_streams[bkey], "Music", -11.0, shift)
			_beat_index += 1
	if ambience_active:
		_chirp_timer += delta
		if _chirp_timer > _rng.randf_range(1.2, 3.0):
			_chirp_timer = 0.0
			play("chirp", -16.0, _rng.randf_range(0.9, 1.25))
	if danger_active:
		_heart_timer += delta
		if _heart_timer > 0.55:
			_heart_timer = 0.0
			play("heart", -4.0)
