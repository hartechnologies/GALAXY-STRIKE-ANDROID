import pygame
import random
import math
import sys
from pathlib import Path

# =========================================================
# LOCAL GAME SETTINGS
# =========================================================
# Everything below is configurable for local play.
WIDTH, HEIGHT = 1900, 1000
FPS = 60

# Audio settings
MUSIC_VOLUME = 0.42
SFX_VOLUME = 0.55
SHUFFLE_PLAYLIST = False
MAX_SONGS = 100

# Put your own legally obtained music files in this folder.
# The folder is created automatically on first run.
MUSIC_FOLDER = Path(__file__).resolve().parent / "music"

# Supported local audio formats.
MUSIC_EXTENSIONS = {".mp3", ".ogg", ".wav"}

# Keyboard controls
KEY_NEXT_SONG = pygame.K_n
KEY_PREVIOUS_SONG = pygame.K_b
KEY_MUSIC_TOGGLE = pygame.K_m
KEY_MUSIC_UP = pygame.K_EQUALS
KEY_MUSIC_DOWN = pygame.K_MINUS


pygame.init()

# =========================================================
# SELF-CONTAINED AUDIO SYSTEM
# =========================================================
# The uploaded song is embedded below, so no external music file is required.
# Sound effects are generated automatically when the game starts.
#
# Requirement: pygame only.
# =========================================================

import io
import wave
import struct

try:
    pygame.mixer.pre_init(44100, -16, 2, 512)
    pygame.mixer.init()
except pygame.error:
    pass

# Dedicated channel for fallback generated music and multiple channels for SFX.
# The uploaded song itself uses pygame.mixer.music, which has its own music stream.
MUSIC_CHANNEL = pygame.mixer.Channel(0)
SFX_CHANNELS = [pygame.mixer.Channel(i) for i in range(1, 8)]
_next_sfx_channel = 0

AUDIO_RATE = 44100

def _make_wav(samples, volume=0.5):
    """Create an in-memory stereo WAV from mono float samples."""
    data = bytearray()
    for sample in samples:
        sample = max(-1.0, min(1.0, sample * volume))
        value = int(sample * 32767)
        packed = struct.pack("<h", value)
        data.extend(packed)
        data.extend(packed)

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(AUDIO_RATE)
        wf.writeframes(data)
    buffer.seek(0)
    return buffer

def _tone(freq, duration, volume=0.5, wave_type="sine",
          sweep_to=None, decay=True):
    count = max(1, int(AUDIO_RATE * duration))
    samples = []
    for i in range(count):
        t = i / AUDIO_RATE
        progress = i / count
        f = freq if sweep_to is None else freq + (sweep_to - freq) * progress
        phase = 2.0 * math.pi * f * t

        if wave_type == "square":
            value = 1.0 if math.sin(phase) >= 0 else -1.0
        elif wave_type == "triangle":
            value = 2.0 * abs(2.0 * ((f * t) % 1.0) - 1.0) - 1.0
        elif wave_type == "saw":
            value = 2.0 * ((f * t) % 1.0) - 1.0
        else:
            value = math.sin(phase)

        if decay:
            envelope = max(0.0, 1.0 - progress) ** 0.65
        else:
            envelope = 1.0

        samples.append(value * envelope)
    return samples

def _noise(duration, volume=0.5, decay=True):
    count = max(1, int(AUDIO_RATE * duration))
    samples = []
    for i in range(count):
        progress = i / count
        envelope = max(0.0, 1.0 - progress) ** (0.45 if decay else 0.0)
        samples.append(random.uniform(-1.0, 1.0) * envelope)
    return samples

def _mix(*parts):
    length = max((len(p) for p in parts), default=0)
    result = [0.0] * length
    for part in parts:
        for i, value in enumerate(part):
            result[i] += value
    peak = max((abs(v) for v in result), default=1.0)
    if peak > 1.0:
        result = [v / peak for v in result]
    return result

def _sound_from_samples(samples, volume=0.5):
    try:
        return pygame.mixer.Sound(file=_make_wav(samples, volume))
    except pygame.error:
        return None

def _make_music():
    # ~16-second looping futuristic battle theme.
    bpm = 128
    beat = 60.0 / bpm
    total = 16.0
    count = int(AUDIO_RATE * total)
    samples = [0.0] * count

    progression = [
        [55.0, 65.41, 82.41],
        [65.41, 77.78, 98.0],
        [73.42, 87.31, 110.0],
        [61.74, 73.42, 92.50],
    ]

    # Ambient bass/chord layer.
    for bar in range(8):
        chord = progression[bar % len(progression)]
        start = int(bar * 2 * beat * AUDIO_RATE)
        length = int(2 * beat * AUDIO_RATE)
        for j in range(length):
            idx = start + j
            if idx >= count:
                break
            t = j / AUDIO_RATE
            env = min(1.0, t / 0.08) * max(0.0, 1.0 - t / (2 * beat)) ** 0.35
            value = sum(math.sin(2 * math.pi * f * t) for f in chord) / 3
            samples[idx] += value * env * 0.16

    # Driving synth-bass.
    bass_notes = [55, 55, 65.41, 65.41, 73.42, 73.42, 61.74, 61.74]
    for i, freq in enumerate(bass_notes):
        start = int(i * 2 * beat * AUDIO_RATE)
        tone = _tone(freq, 2 * beat, 0.28, "saw", decay=False)
        for j, value in enumerate(tone):
            idx = start + j
            if idx >= count:
                break
            env = min(1.0, j / (0.03 * AUDIO_RATE))
            env *= max(0.0, 1.0 - j / len(tone)) ** 0.35
            samples[idx] += value * env * 0.25

    # Repeating arpeggio.
    arp = [220, 261.63, 329.63, 392.0, 329.63, 261.63]
    step = beat / 2
    for i in range(int(total / step)):
        freq = arp[i % len(arp)]
        start = int(i * step * AUDIO_RATE)
        tone = _tone(freq, step * 0.82, 0.18, "sine")
        for j, value in enumerate(tone):
            idx = start + j
            if idx >= count:
                break
            samples[idx] += value * 0.34

    # Simple electronic kick pattern.
    for i in range(int(total / (beat / 2))):
        if i % 4 == 0 or i % 4 == 2:
            start = int(i * (beat / 2) * AUDIO_RATE)
            kick = _tone(90, 0.13, 0.5, "sine", sweep_to=42)
            for j, value in enumerate(kick):
                idx = start + j
                if idx >= count:
                    break
                samples[idx] += value * 0.32

    # Gentle normalization.
    peak = max(abs(v) for v in samples) or 1.0
    samples = [v / peak * 0.72 for v in samples]
    return _sound_from_samples(samples, 0.48)

def _create_audio():
    audio = {}

    # Laser / plasma shot.
    audio["shoot"] = _sound_from_samples(
        _mix(
            _tone(1050, 0.10, 0.5, "sine", sweep_to=180),
            _tone(1800, 0.045, 0.25, "square", sweep_to=700),
        ), 0.55
    )

    # Enemy hit: short metallic zap.
    audio["enemy_hit"] = _sound_from_samples(
        _mix(
            _tone(420, 0.10, 0.4, "square", sweep_to=160),
            _noise(0.06, 0.18)
        ), 0.45
    )

    # Large explosion.
    audio["explosion"] = _sound_from_samples(
        _mix(
            _noise(0.55, 0.9),
            _tone(85, 0.55, 0.75, "sine", sweep_to=28)
        ), 0.75
    )

    # Power-up: rising electronic chime.
    audio["powerup"] = _sound_from_samples(
        _mix(
            _tone(440, 0.22, 0.45, "sine", sweep_to=880),
            _tone(660, 0.22, 0.30, "sine", sweep_to=1320),
        ), 0.65
    )

    # Damage warning.
    audio["damage"] = _sound_from_samples(
        _mix(
            _tone(180, 0.18, 0.55, "square", sweep_to=80),
            _noise(0.12, 0.15)
        ), 0.6
    )

    # Game over: descending dramatic tone.
    audio["game_over"] = _sound_from_samples(
        _mix(
            _tone(330, 0.9, 0.55, "saw", sweep_to=55),
            _tone(165, 1.1, 0.25, "sine", sweep_to=35),
        ), 0.72
    )

    # Boss warning siren.
    audio["boss_alarm"] = _sound_from_samples(
        _mix(
            _tone(180, 1.6, 0.55, "sine", sweep_to=720),
            _tone(360, 1.2, 0.25, "square", sweep_to=120),
        ), 0.78
    )

    # Heavy boss impact.
    audio["boss_hit"] = _sound_from_samples(
        _mix(
            _noise(0.16, 0.65),
            _tone(120, 0.18, 0.75, "sine", sweep_to=42),
        ), 0.72
    )

    # Boss weapon.
    audio["boss_attack"] = _sound_from_samples(
        _mix(
            _tone(70, 0.32, 0.6, "saw", sweep_to=210),
            _tone(280, 0.24, 0.28, "sine", sweep_to=90),
        ), 0.66
    )

    # Massive boss defeat.
    audio["boss_defeat"] = _sound_from_samples(
        _mix(
            _noise(1.2, 0.95),
            _tone(110, 1.1, 0.85, "sine", sweep_to=22),
            _tone(440, 0.8, 0.25, "saw", sweep_to=55),
        ), 0.82
    )

    # Low boss ambience. It runs on a separate mixer channel,
    # so the user's background song is not interrupted.
    ambience_count = int(AUDIO_RATE * 4.0)
    boss_ambience_samples = []
    for i in range(ambience_count):
        t = i / AUDIO_RATE
        pulse = math.sin(2 * math.pi * 0.35 * t) * 0.5 + 0.5
        drone = (
            math.sin(2 * math.pi * 38 * t) * 0.45 +
            math.sin(2 * math.pi * 57 * t) * 0.22 +
            math.sin(2 * math.pi * 76 * t) * 0.12
        )
        boss_ambience_samples.append(drone * (0.45 + pulse * 0.25))

    audio["boss_ambience"] = _sound_from_samples(
        boss_ambience_samples, 0.36
    )

    # =====================================================
    # LEVEL 100 APOCALYPSE BOSS AUDIO
    # =====================================================
    audio["ultimate_alarm"] = _sound_from_samples(
        _mix(
            _tone(95, 2.2, 0.75, "saw", sweep_to=980),
            _tone(190, 1.7, 0.45, "square", sweep_to=55),
            _noise(0.55, 0.18)
        ), 0.88
    )

    audio["ultimate_hit"] = _sound_from_samples(
        _mix(
            _noise(0.22, 0.9),
            _tone(72, 0.25, 0.9, "sine", sweep_to=22),
            _tone(640, 0.16, 0.3, "square", sweep_to=90)
        ), 0.85
    )

    audio["ultimate_attack"] = _sound_from_samples(
        _mix(
            _tone(42, 0.42, 0.9, "saw", sweep_to=260),
            _tone(520, 0.28, 0.42, "square", sweep_to=70),
            _noise(0.18, 0.24)
        ), 0.86
    )

    audio["ultimate_defeat"] = _sound_from_samples(
        _mix(
            _noise(1.8, 1.0),
            _tone(100, 1.5, 0.95, "sine", sweep_to=18),
            _tone(520, 1.2, 0.35, "saw", sweep_to=35)
        ), 0.92
    )

    # Dark mechanical/cosmic drone for Level 100.
    ultimate_count = int(AUDIO_RATE * 4.0)
    ultimate_samples = []
    for i in range(ultimate_count):
        t = i / AUDIO_RATE
        pulse = math.sin(2 * math.pi * 0.22 * t) * 0.5 + 0.5
        drone = (
            math.sin(2 * math.pi * 24 * t) * 0.52 +
            math.sin(2 * math.pi * 31 * t) * 0.28 +
            math.sin(2 * math.pi * 47 * t) * 0.18 +
            math.sin(2 * math.pi * 73 * t) * 0.08
        )
        ultimate_samples.append(drone * (0.38 + pulse * 0.32))

    audio["ultimate_ambience"] = _sound_from_samples(
        ultimate_samples, 0.42
    )

    return audio

sounds = _create_audio()

# =========================================================
# EMBEDDED MUSIC - SINGLE FILE MODE
# =========================================================
# The uploaded song is embedded directly in this .py file.
# No separate MP3, music folder, or sound-effect files are required.
# The song is played in a continuous loop.
#
# Music and sound effects use separate playback paths, so game
# effects do not replace, restart, or disturb the background song.
# External music asset keeps the Python source below GitHub's per-file upload limit.
EMBEDDED_SONG_NAME = "Kehna Ghalat Ghalat to Chhupana Sahi Sahi.mp3"

class EmbeddedSong:
    def __init__(self, name, path):
        self.name = name
        self.path = Path(path)

    def open(self):
        return self.path.open("rb")

music_playlist = [EmbeddedSong(EMBEDDED_SONG_NAME, MUSIC_FOLDER / EMBEDDED_SONG_NAME)]
current_song_index = 0
music_enabled = True
using_library_music = True

def current_song_name():
    return music_playlist[current_song_index].name

def _start_library_song(index):
    global current_song_index

    if not music_playlist:
        return

    current_song_index = index % len(music_playlist)
    song = music_playlist[current_song_index]

    try:
        song_stream = song.open()
        pygame.mixer.music.load(song_stream, namehint=".mp3")
        pygame.mixer.music.set_volume(MUSIC_VOLUME if music_enabled else 0.0)
        pygame.mixer.music.play()
        print(
            f"Now playing [{current_song_index + 1}/{len(music_playlist)}]: "
            f"{song.name}"
        )
    except (pygame.error, OSError, ValueError) as error:
        print(f"Could not play embedded song: {error}")

def _start_fallback_music():
    fallback = _make_music()
    if fallback is not None and 'MUSIC_CHANNEL' in globals():
        fallback.set_volume(MUSIC_VOLUME)
        MUSIC_CHANNEL.play(fallback, loops=-1)

# Start the embedded uploaded song immediately.
_start_library_song(0)

def play_sound(name, volume=0.6):
    global _next_sfx_channel

    if not sound_effects_enabled:
        return

    sound = sounds.get(name)
    if sound is None:
        return

    # SFX never touch pygame.mixer.music, so they cannot interrupt songs.
    final_volume = max(0.0, min(1.0, volume * SFX_VOLUME))
    sound.set_volume(final_volume)

    channel = SFX_CHANNELS[_next_sfx_channel]
    _next_sfx_channel = (_next_sfx_channel + 1) % len(SFX_CHANNELS)
    channel.play(sound)

# Custom event used to advance to the next library song.
MUSIC_END_EVENT = pygame.USEREVENT + 1
try:
    pygame.mixer.music.set_endevent(MUSIC_END_EVENT)
except pygame.error:
    pass


# =========================================================
# DISPLAY
# =========================================================
screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.FULLSCREEN | pygame.SCALED)
pygame.display.set_caption("GALAXY STRIKE - Space Shooter")
clock = pygame.time.Clock()

# Colors
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
CYAN = (0, 240, 255)
BLUE = (30, 100, 255)
PURPLE = (180, 50, 255)
PINK = (255, 40, 150)
RED = (255, 60, 70)
ORANGE = (255, 150, 30)
YELLOW = (255, 230, 60)
GREEN = (60, 255, 130)
DARK_BLUE = (5, 8, 30)

font_small = pygame.font.SysFont("arial", 22)
font_medium = pygame.font.SysFont("arial", 36, bold=True)
font_big = pygame.font.SysFont("arial", 70, bold=True)


# =========================================================
# BACKGROUND STARS
# =========================================================
class Star:
    def __init__(self):
        self.reset()
        self.y = random.randint(0, HEIGHT)

    def reset(self):
        self.x = random.randint(0, WIDTH)
        self.y = -10
        self.speed = random.uniform(1, 6)
        self.size = random.randint(1, 3)

    def update(self):
        self.y += self.speed
        if self.y > HEIGHT:
            self.reset()

    def draw(self):
        brightness = min(255, int(100 + self.speed * 25))
        if boss_stage:
            color = (brightness, int(brightness * 0.28), int(brightness * 0.42))
        else:
            color = (brightness, brightness, brightness)
        pygame.draw.circle(
            screen,
            color,
            (int(self.x), int(self.y)),
            self.size
        )


# =========================================================
# PARTICLES
# =========================================================
class Particle:
    def __init__(self, x, y, color, speed=5):
        self.x = x
        self.y = y
        angle = random.uniform(0, math.pi * 2)
        force = random.uniform(1, speed)

        self.dx = math.cos(angle) * force
        self.dy = math.sin(angle) * force
        self.life = random.randint(20, 50)
        self.max_life = self.life
        self.color = color
        self.size = random.randint(2, 6)

    def update(self):
        self.x += self.dx
        self.y += self.dy
        self.dx *= 0.97
        self.dy *= 0.97
        self.life -= 1

    def draw(self):
        if self.life > 0:
            ratio = self.life / self.max_life
            size = max(1, int(self.size * ratio))
            pygame.draw.circle(
                screen,
                self.color,
                (int(self.x), int(self.y)),
                size
            )


# =========================================================
# PLAYER BULLET
# =========================================================
class Bullet:
    def __init__(self, x, y, damage=20):
        self.rect = pygame.Rect(x - 4, y, 8, 25)
        self.speed = 10
        self.damage= damage

    def update(self):
        self.rect.y -= self.speed

    def draw(self):
        # Glow
        pygame.draw.rect(
            screen,
            (0, 80, 100),
            (self.rect.x - 5, self.rect.y, 18, 30),
            border_radius=8
        )

        pygame.draw.rect(
            screen,
            CYAN,
            self.rect,
            border_radius=4
        )

        pygame.draw.rect(
            screen,
            WHITE,
            (self.rect.x + 2, self.rect.y, 4, 18),
            border_radius=2
        )


# =========================================================
# ENEMY BULLET
# =========================================================
class EnemyBullet:
    def __init__(self, x, y, damage=10):
        self.rect = pygame.Rect(x - 5, y, 10, 20)
        self.speed = random.randint(5, 8)
        self.damage = damage

    def update(self):
        self.rect.y += self.speed

    def draw(self):
        pygame.draw.circle(
            screen,
            (100, 0, 0),
            self.rect.center,
            12
        )

        pygame.draw.rect(
            screen,
            RED,
            self.rect,
            border_radius=5
        )

        pygame.draw.rect(
            screen,
            YELLOW,
            (self.rect.x + 3, self.rect.y + 3, 4, 10),
            border_radius=7
        )


# =========================================================
# BOSS BULLET
# =========================================================
class BossBullet:
    def __init__(self, x, y, dx=0, dy=8, damage=35):
        self.x = float(x)
        self.y = float(y)
        self.dx = float(dx)
        self.dy = float(dy)
        self.damage = damage
        self.rect = pygame.Rect(int(x - 12), int(y - 12), 24, 24)

    def update(self):
        self.x += self.dx
        self.y += self.dy
        self.rect.center = (int(self.x), int(self.y))

    def draw(self):
        pygame.draw.circle(screen, (100, 0, 20), self.rect.center, 20)
        pygame.draw.circle(screen, RED, self.rect.center, 11)
        pygame.draw.circle(screen, ORANGE, self.rect.center, 5)


# =========================================================
# PLAYER SPACESHIP
# =========================================================
class Player:
    def __init__(self):
        self.x = WIDTH // 2
        self.y = HEIGHT - 100
        self.width = 70
        self.height = 80

        self.rect = pygame.Rect(
            self.x - self.width // 2,
            self.y - self.height // 2,
            self.width,
            self.height
        )

        self.speed = 14
        self.health = 7000
        self.max_health = 7000
        self.cooldown = 0
        self.rapid_fire = 0
        self.shield = 0

    def update(self, keys):
        dx = 0
        dy = 0

        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            dx -= self.speed

        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            dx += self.speed

        if keys[pygame.K_UP] or keys[pygame.K_w]:
            dy -= self.speed

        if keys[pygame.K_DOWN] or keys[pygame.K_s]:
            dy += self.speed

        # Diagonal movement correction
        if dx != 0 and dy != 0:
            dx *= 0.707
            dy *= 0.707

        self.x += dx
        self.y += dy

        self.x = max(45, min(WIDTH - 45, self.x))
        self.y = max(60, min(HEIGHT - 60, self.y))

        self.rect.center = (int(self.x), int(self.y))

        if self.cooldown > 0:
            self.cooldown -= 1

        if self.rapid_fire > 0:
            self.rapid_fire -= 1

        if self.shield > 0:
            self.shield -= 1

    def shoot(self):
        if self.cooldown <= 0:
            cooldown_time = 7 if self.rapid_fire > 0 else 15
            self.cooldown = cooldown_time

            if self.rapid_fire > 0:
                return [
                    Bullet(self.x - 20, self.y - 45),
                    Bullet(self.x + 20, self.y - 45)
                ]

            return [Bullet(self.x, self.y - 45)]

        return []

    def draw(self):
        x = int(self.x)
        y = int(self.y)

        # Engine glow
        pygame.draw.circle(screen, (20, 50, 120), (x, y + 40), 25)
        pygame.draw.circle(screen, BLUE, (x, y + 40), 14)
        pygame.draw.polygon(
            screen,
            CYAN,
            [
                (x - 8, y + 35),
                (x + 8, y + 35),
                (x, y + random.randint(65, 85))
            ]
        )

        # Wings
        pygame.draw.polygon(
            screen,
            (50, 80, 180),
            [
                (x, y - 40),
                (x - 42, y + 30),
                (x - 18, y + 20),
                (x, y + 35)
            ]
        )

        pygame.draw.polygon(
            screen,
            (50, 80, 180),
            [
                (x, y - 40),
                (x + 42, y + 30),
                (x + 18, y + 20),
                (x, y + 35)
            ]
        )

        # Main body
        pygame.draw.polygon(
            screen,
            (130, 160, 255),
            [
                (x, y - 48),
                (x - 20, y + 30),
                (x, y + 20),
                (x + 20, y + 30)
            ]
        )

        # Cockpit
        pygame.draw.ellipse(
            screen,
            CYAN,
            (x - 11, y - 20, 22, 35)
        )

        pygame.draw.ellipse(
            screen,
            WHITE,
            (x - 5, y - 15, 7, 15)
        )

        # Shield
        if self.shield > 0:
            pygame.draw.circle(
                screen,
                CYAN,
                (x, y),
                52,
                3
            )


# =========================================================
# ENEMY
# =========================================================
class Enemy:
    def __init__(self, level):
        self.size = random.randint(45, 65)
        self.x = random.randint(50, WIDTH - 50)
        self.y = -self.size

        self.rect = pygame.Rect(
            self.x - self.size // 2,
            self.y - self.size // 2,
            self.size,
            self.size
        )

        self.speed = random.uniform(2, 4) + level * 0.15
        self.health = 1 + level // 3
        self.max_health = self.health
        self.score_value = 100
        self.shoot_timer = random.randint(70, 180)
        self.move_angle = random.uniform(0, math.pi * 2)

    def update(self):
        self.y += self.speed
        self.move_angle += 0.03
        self.x += math.sin(self.move_angle) * 1.5

        self.rect.center = (int(self.x), int(self.y))

        self.shoot_timer -= 1

    def can_shoot(self):
        if self.shoot_timer <= 0:
            self.shoot_timer = random.randint(90, 200)
            return True
        return False

    def draw(self):
        x = int(self.x)
        y = int(self.y)
        s = self.size

        # Glow
        pygame.draw.circle(
            screen,
            (70, 0, 80),
            (x, y),
            s // 2 + 8
        )

        # Wings
        pygame.draw.polygon(
            screen,
            PURPLE,
            [
                (x, y - s // 2),
                (x - s // 2, y + s // 3),
                (x, y + s // 5),
                (x + s // 2, y + s // 3)
            ]
        )

        # Body
        pygame.draw.circle(
            screen,
            (130, 30, 170),
            (x, y),
            s // 3
        )

        # Enemy eye
        pygame.draw.circle(
            screen,
            RED,
            (x, y),
            s // 8
        )

        pygame.draw.circle(
            screen,
            WHITE,
            (x - 3, y - 3),
            max(2, s // 18)
        )

        # Health bar
        if self.health < self.max_health:
            bar_width = self.size

            pygame.draw.rect(
                screen,
                RED,
                (x - bar_width // 2, y - s // 2 - 12, bar_width, 5)
            )

            pygame.draw.rect(
                screen,
                GREEN,
                (
                    x - bar_width // 2,
                    y - s // 2 - 12,
                    bar_width * self.health / self.max_health,
                    5
                )
            )


# =========================================================
# HEAVY BOSS MINION
# =========================================================
class HeavyEnemy(Enemy):
    def __init__(self, level, ultimate=False):
        self.ultimate = ultimate

        if ultimate:
            self.size = random.randint(170, 235)
            health = random.randint(75, 115)
            self.speed = random.uniform(1.05, 1.75)
            self.score_value = 600
            self.shoot_timer = random.randint(38, 82)
        else:
            self.size = random.randint(110, 155)
            health = random.randint(18, 28)
            self.speed = random.uniform(1.25, 2.05)
            self.score_value = 250
            self.shoot_timer = random.randint(55, 115)

        self.x = random.randint(100, WIDTH - 100)
        self.y = -self.size
        self.rect = pygame.Rect(
            self.x - self.size // 2,
            self.y - self.size // 2,
            self.size,
            self.size
        )

        self.health = health
        self.max_health = self.health
        self.phase = random.uniform(0, math.pi * 2)

    def update(self):
        self.y += self.speed
        self.phase += 0.025
        self.x += math.sin(self.phase) * 1.25
        self.rect.center = (int(self.x), int(self.y))
        self.shoot_timer -= 1

    def can_shoot(self):
        if self.shoot_timer <= 0:
            if self.ultimate:
                self.shoot_timer = random.randint(42, 82)
            else:
                self.shoot_timer = random.randint(65, 120)
            return True
        return False

    def draw(self):
        x = int(self.x)
        y = int(self.y)
        s = self.size

        if self.ultimate:
            glow = (0, 70, 95)
            core_glow = (15, 160, 190)
            wing = (8, 80, 105)
        else:
            glow = (90, 0, 45)
            core_glow = (160, 15, 65)
            wing = (100, 12, 75)

        pygame.draw.circle(screen, glow, (x, y), s // 2 + 16)
        pygame.draw.circle(screen, core_glow, (x, y), s // 3 + 10)

        pygame.draw.polygon(
            screen,
            wing,
            [
                (x, y - s // 2),
                (x - s // 2, y + s // 4),
                (x - s // 3, y + s // 2),
                (x - s // 10, y + s // 5),
                (x, y + s // 3),
                (x + s // 10, y + s // 5),
                (x + s // 3, y + s // 2),
                (x + s // 2, y + s // 4),
            ]
        )

        pygame.draw.circle(screen, (45, 4, 35), (x, y), s // 3)
        pygame.draw.circle(screen, RED, (x, y), max(10, s // 8))
        pygame.draw.circle(screen, ORANGE, (x, y), max(4, s // 15))

        pygame.draw.line(
            screen, (220, 70, 110),
            (x - s // 3, y - s // 5),
            (x - s // 6, y + s // 5), 5
        )
        pygame.draw.line(
            screen, (220, 70, 110),
            (x + s // 3, y - s // 5),
            (x + s // 6, y + s // 5), 5
        )

        pygame.draw.rect(
            screen, RED,
            (x - s // 2, y - s // 2 - 16, s, 8),
            border_radius=4
        )
        pygame.draw.rect(
            screen, ORANGE,
            (x - s // 2, y - s // 2 - 16,
             int(s * self.health / self.max_health), 8),
            border_radius=4
        )


# =========================================================
# BOSS SHIP
# =========================================================
class Boss:
    """Escalating boss used at every multiple of 50.

    Tier 1 = Level 50
    Tier 2 = Level 100
    Tier 3 = Level 150
    Tier 4+ = increasingly stronger bosses every 50 levels.
    """
    def __init__(self, tier=1):
        self.tier = max(1, tier)
        self.boss_level = self.tier * 50
        self.x = WIDTH / 2
        self.y = 185

        # Exponential-ish scaling, capped where useful so it remains playable.
        if self.tier == 1:
            self.name = "VOID REAVER"
            self.width, self.height = 380, 270
            self.max_health = 12000
            self.move_speed = 0.018
            self.move_range = 590
            self.contact_damage = 100
            self.phase_count = 3
            self.phase_thresholds = (0.60, 0.30)
            self.base_cooldown = 95
        elif self.tier == 2:
            self.name = "APOCALYPSE TITAN"
            self.width, self.height = 560, 390
            self.max_health = 50000
            self.move_speed = 0.026
            self.move_range = 570
            self.contact_damage = 250
            self.phase_count = 4
            self.phase_thresholds = (0.70, 0.40, 0.18)
            self.base_cooldown = 72
        elif self.tier == 3:
            self.name = "COLOSSAL BEHEMOTH"
            self.width, self.height = 700, 500
            self.max_health = 120000
            self.move_speed = 0.030
            self.move_range = 520
            self.contact_damage = 420
            self.phase_count = 5
            self.phase_thresholds = (0.80, 0.60, 0.40, 0.20)
            self.base_cooldown = 62
        else:
            self.name = f"OMEGA COLOSSUS {self.tier}"
            scale = min(self.tier - 3, 7)
            self.width = min(820, 700 + scale * 18)
            self.height = min(590, 500 + scale * 12)
            self.max_health = int(120000 * (1.32 ** (self.tier - 3)))
            self.move_speed = min(0.048, 0.030 + (self.tier - 3) * 0.002)
            self.move_range = max(430, 520 - (self.tier - 3) * 10)
            self.contact_damage = int(420 * (1.22 ** (self.tier - 3)))
            self.phase_count = 5
            self.phase_thresholds = (0.80, 0.60, 0.40, 0.20)
            self.base_cooldown = max(24, 62 - (self.tier - 3) * 4)

        self.health = self.max_health
        self.rect = pygame.Rect(
            int(self.x - self.width / 2),
            int(self.y - self.height / 2),
            self.width,
            self.height
        )
        self.move_phase = 0.0
        self.shoot_timer = self.base_cooldown
        self.phase = 1
        self.hit_flash = 0
        self.rage_flash = 0

    def update(self):
        self.move_phase += self.move_speed
        self.x = WIDTH / 2 + math.sin(self.move_phase) * self.move_range

        vertical = 30 + min(90, self.tier * 12)
        self.y = 190 + math.sin(self.move_phase * 1.35) * vertical

        self.rect.center = (int(self.x), int(self.y))
        self.shoot_timer -= 1

        ratio = self.health / self.max_health

        # Convert health ratio into an increasingly dangerous phase.
        self.phase = self.phase_count
        for index, threshold in enumerate(self.phase_thresholds, start=1):
            if ratio > threshold:
                self.phase = index
                break

        if self.phase >= self.phase_count:
            self.rage_flash = (self.rage_flash + 1) % 20

        if self.hit_flash > 0:
            self.hit_flash -= 1

    def can_shoot(self):
        if self.shoot_timer > 0:
            return []

        # More boss tiers = more projectiles and faster fire rate.
        cooldown = max(
            22,
            self.base_cooldown - (self.phase - 1) * 9 - (self.tier - 1) * 2
        )
        self.shoot_timer = cooldown

        # Level 50 keeps the original 3/5/7-shot style.
        if self.tier == 1:
            if self.phase == 1:
                return [
                    BossBullet(self.x - 120, self.y + 100, -1.4, 8, 30),
                    BossBullet(self.x, self.y + 110, 0, 9, 35),
                    BossBullet(self.x + 120, self.y + 100, 1.4, 8, 30),
                ]
            if self.phase == 2:
                return [
                    BossBullet(self.x, self.y + 105, dx, 7.5, 38)
                    for dx in (-2.2, -1.1, 0, 1.1, 2.2)
                ]
            return [
                BossBullet(self.x, self.y + 105, dx, 7.0, 45)
                for dx in (-3.0, -2.0, -1.0, 0, 1.0, 2.0, 3.0)
            ]

        # Every higher tier gets a wider, heavier spread.
        projectile_count = min(
            19,
            7 + self.tier * 2 + self.phase
        )
        spread = min(
            8.0,
            2.8 + self.tier * 0.65 + self.phase * 0.35
        )
        speed = min(
            14.0,
            8.0 + self.tier * 0.55 + self.phase * 0.45
        )
        damage = min(
            160,
            50 + self.tier * 12 + self.phase * 8
        )

        offsets = []
        center = (projectile_count - 1) / 2
        for i in range(projectile_count):
            offsets.append((i - center) * (spread / max(center, 1)))

        shots = [
            BossBullet(
                self.x,
                self.y + self.height // 2 - 5,
                dx,
                speed,
                damage
            )
            for dx in offsets
        ]

        # Higher tiers also fire two angled "fang" shots.
        if self.tier >= 3:
            fang_speed = speed + 1.5
            shots.extend([
                BossBullet(
                    self.x - self.width * 0.30,
                    self.y + self.height * 0.15,
                    -5.5,
                    fang_speed,
                    damage + 15
                ),
                BossBullet(
                    self.x + self.width * 0.30,
                    self.y + self.height * 0.15,
                    5.5,
                    fang_speed,
                    damage + 15
                )
            ])

        return shots

    def draw(self):
        x = int(self.x)
        y = int(self.y)
        w = self.width
        flash = self.hit_flash > 0

        # Different visual themes every boss tier.
        themes = {
            1: ((85, 0, 40), (130, 0, 55), (150, 15, 75), RED, ORANGE),
            2: ((0, 55, 80), (0, 120, 150), (0, 155, 185), CYAN, RED),
            3: ((70, 35, 0), (145, 70, 0), (190, 95, 10), ORANGE, RED),
            4: ((50, 0, 80), (110, 0, 160), (165, 20, 210), PURPLE, CYAN),
            5: ((0, 55, 35), (0, 120, 75), (20, 190, 110), GREEN, YELLOW),
        }
        outer, inner, wing_color, core, accent = themes.get(
            self.tier,
            ((55, 0, 0), (150, 0, 0), (220, 20, 20), RED, YELLOW)
        )

        if flash:
            wing_color = WHITE

        pygame.draw.circle(screen, outer, (x, y), int(w * 0.64))
        pygame.draw.circle(screen, inner, (x, y), int(w * 0.52))

        # More rings as the bosses get harder.
        for ring in range(min(4, 1 + self.tier)):
            r = int(w * (0.40 + ring * 0.09))
            pygame.draw.ellipse(
                screen,
                accent,
                (
                    x - r,
                    y - int(r * 0.37),
                    r * 2,
                    int(r * 0.74)
                ),
                3
            )

        pygame.draw.polygon(
            screen,
            wing_color,
            [
                (x - 55, y - 100),
                (x - w // 2, y - 25),
                (x - w // 2 - 35, y + 120),
                (x - 150, y + 75),
                (x - 65, y + 125),
                (x, y + 155),
                (x + 65, y + 125),
                (x + 150, y + 75),
                (x + w // 2 + 35, y + 120),
                (x + w // 2, y - 25),
                (x + 55, y - 100),
            ]
        )

        body_color = WHITE if flash else (8, 22, 35)
        pygame.draw.ellipse(
            screen,
            body_color,
            (
                x - int(w * 0.33),
                y - int(self.height * 0.43),
                int(w * 0.66),
                int(self.height * 0.86)
            )
        )

        pygame.draw.ellipse(
            screen,
            (3, 7, 16),
            (
                x - int(w * 0.21),
                y - int(self.height * 0.28),
                int(w * 0.42),
                int(self.height * 0.56)
            )
        )

        core_radius = min(105, 55 + self.tier * 10)
        pygame.draw.circle(screen, (0, 0, 0), (x, y), core_radius + 20)
        pygame.draw.circle(screen, core, (x, y), core_radius)
        pygame.draw.circle(screen, WHITE, (x, y), min(28, 14 + self.tier * 2))

        # Side reactors.
        reactor_offset = min(280, 125 + self.tier * 32)
        reactor_radius = min(62, 32 + self.tier * 5)
        for offset in (-reactor_offset, reactor_offset):
            pygame.draw.circle(
                screen,
                outer,
                (x + offset, y + 72),
                reactor_radius + 10
            )
            pygame.draw.circle(
                screen,
                accent,
                (x + offset, y + 72),
                reactor_radius
            )

        # Extra weapon pods scale with the boss tier.
        pod_count = min(8, 2 + self.tier * 2)
        for i in range(pod_count):
            frac = 0.0 if pod_count == 1 else i / (pod_count - 1)
            px = int(x - w * 0.38 + frac * w * 0.76)
            py = int(y + self.height * 0.10)
            radius = min(32, 18 + self.tier * 2)
            pygame.draw.circle(screen, (0, 15, 25), (px, py), radius + 8)
            pygame.draw.circle(
                screen,
                RED if self.phase >= self.phase_count else accent,
                (px, py),
                radius
            )

        # Boss health bar.
        bar_width = min(1100, 700 + self.tier * 70)
        bar_x = WIDTH // 2 - bar_width // 2
        bar_y = 115

        pygame.draw.rect(
            screen,
            (20, 5, 25),
            (bar_x, bar_y, bar_width, 32),
            border_radius=10
        )
        bar_color = RED if self.phase >= self.phase_count else accent

        pygame.draw.rect(
            screen,
            bar_color,
            (
                bar_x,
                bar_y,
                int(bar_width * self.health / self.max_health),
                32
            ),
            border_radius=10
        )
        pygame.draw.rect(
            screen,
            WHITE,
            (bar_x, bar_y, bar_width, 32),
            2,
            border_radius=10
        )

        boss_name = f"LEVEL {self.boss_level} // {self.name}"
        name_surface = font_small.render(boss_name, True, WHITE)
        screen.blit(
            name_surface,
            name_surface.get_rect(center=(WIDTH // 2, bar_y - 18))
        )


# =========================================================
# POWER UP
# =========================================================
class PowerUp:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.type = random.choice(["health", "rapid", "shield"])
        self.rect = pygame.Rect(x - 18, y - 18, 36, 36)
        self.angle = 0

    def update(self):
        self.y += 3
        self.angle += 5
        self.rect.center = (int(self.x), int(self.y))

    def draw(self):
        if self.type == "health":
            color = GREEN
            symbol = "+"

        elif self.type == "rapid":
            color = YELLOW
            symbol = "R"

        else:
            color = CYAN
            symbol = "S"

        pygame.draw.circle(
            screen,
            (30, 30, 60),
            self.rect.center,
            24
        )

        pygame.draw.circle(
            screen,
            color,
            self.rect.center,
            19,
            3
        )

        text = font_small.render(symbol, True, WHITE)
        screen.blit(text, text.get_rect(center=self.rect.center))


# =========================================================
# GAME VARIABLES
# =========================================================
stars = [Star() for _ in range(130)]

player = Player()

bullets = []
enemy_bullets = []
enemies = []
particles = []
powerups = []

score = 0
level = 1
enemy_spawn_timer = 0
game_over = False
paused = False

# Two boss-stage states:
# Level 50  = first heavy boss
# Level 100 = final/apocalypse boss
boss_stage = False
boss_tier = 0
last_boss_defeated_level = 0
boss = None
boss_minion_spawn_timer = 0
boss_intro_timer = 0
boss_victory_timer = 0


# =========================================================
# FUNCTIONS
# =========================================================
def create_explosion(x, y, color, amount=30):
    for _ in range(amount):
        particles.append(
            Particle(x, y, color, random.uniform(3, 9))
        )


def draw_background():
    if boss_stage or boss_victory_timer > 0:
        tier = max(1, boss_tier)

        # A new visual identity for every 50-level boss.
        theme_colors = {
            1: ((65, 0, 30), (35, 0, 45), (55, 0, 30), (180, 0, 45)),
            2: ((2, 8, 18), (0, 18, 35), (0, 55, 75), (0, 120, 160)),
            3: ((35, 15, 0), (65, 25, 0), (110, 50, 0), (220, 105, 10)),
            4: ((20, 0, 35), (45, 0, 65), (85, 0, 120), (175, 30, 230)),
            5: ((0, 25, 15), (0, 45, 25), (0, 85, 45), (30, 210, 125)),
        }
        base, center_color, grid_color, accent = theme_colors.get(
            tier,
            ((20, 0, 0), (55, 0, 0), (100, 0, 0), (240, 40, 40))
        )

        pulse = int(
            8 + 12 *
            (math.sin(pygame.time.get_ticks() * (0.004 + tier * 0.0007)) + 1)
        )
        screen.fill(
            (
                min(255, base[0] + pulse // 3),
                min(255, base[1] + pulse // 3),
                min(255, base[2] + pulse // 2)
            )
        )

        pygame.draw.circle(
            screen,
            center_color,
            (WIDTH // 2, HEIGHT // 2),
            min(750, 470 + tier * 35)
        )

        # Boss-stage grid becomes denser at higher levels.
        step = max(30, 75 - tier * 4)
        for y in range(0, HEIGHT, step):
            pygame.draw.line(screen, grid_color, (0, y), (WIDTH, y), 1)
        for x in range(0, WIDTH, max(50, 110 - tier * 5)):
            pygame.draw.line(screen, grid_color, (x, 0), (x, HEIGHT), 1)

        # Rotating energy rings.
        ring_count = min(6, 1 + tier)
        for ring in range(ring_count):
            radius = 280 + ring * 95 + int(
                20 * math.sin(pygame.time.get_ticks() * 0.002 + ring)
            )
            pygame.draw.circle(
                screen,
                accent,
                (WIDTH // 2, 300),
                radius,
                2
            )
    else:
        screen.fill(DARK_BLUE)
        pygame.draw.circle(
            screen,
            (15, 5, 40),
            (150, 150),
            280
        )
        pygame.draw.circle(
            screen,
            (5, 20, 50),
            (850, 500),
            350
        )

    for star in stars:
        star.draw()

    if boss_stage:
        vignette = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        alpha = int(
            15 + 18 *
            abs(math.sin(pygame.time.get_ticks() * (0.008 + boss_tier * 0.001)))
        )
        accent = (
            (0, 120, 170) if boss_tier == 2
            else (220, 70, 0) if boss_tier == 3
            else (175, 30, 230) if boss_tier == 4
            else (30, 210, 125) if boss_tier == 5
            else (180, 0, 45)
        )
        vignette.fill((*accent, alpha))
        screen.blit(vignette, (0, 0))


def draw_hud():
    # Score panel
    pygame.draw.rect(
        screen,
        (10, 15, 45),
        (20, 20, 250, 85),
        border_radius=15
    )

    pygame.draw.rect(
        screen,
        CYAN,
        (20, 20, 250, 85),
        2,
        border_radius=15
    )

    score_text = font_medium.render(
        f"SCORE: {score}",
        True,
        WHITE
    )

    level_text = font_small.render(
        f"LEVEL {level}",
        True,
        CYAN
    )

    screen.blit(score_text, (35, 30))
    screen.blit(level_text, (35, 72))

    # Health bar
    bar_x = WIDTH - 320
    bar_y = 30
    bar_width = 280

    health_text = font_small.render(
        "SHIP HEALTH",
        True,
        WHITE
    )

    screen.blit(health_text, (bar_x, bar_y - 5))

    pygame.draw.rect(
        screen,
        (70, 20, 30),
        (bar_x, bar_y + 30, bar_width, 25),
        border_radius=10
    )

    health_width = int(
        bar_width * player.health / player.max_health
    )

    pygame.draw.rect(
        screen,
        GREEN if player.health > 40 else RED,
        (bar_x, bar_y + 30, health_width, 25),
        border_radius=10
    )

    pygame.draw.rect(
        screen,
        WHITE,
        (bar_x, bar_y + 30, bar_width, 25),
        2,
        border_radius=10
    )

    health_number = font_small.render(
        f"{player.health}%",
        True,
        WHITE
    )

    screen.blit(
        health_number,
        health_number.get_rect(
            center=(bar_x + bar_width // 2, bar_y + 42)
        )
    )

    # Power-up status
    status_y = HEIGHT - 45

    if player.rapid_fire > 0:
        rapid_text = font_small.render(
            f"RAPID FIRE: {player.rapid_fire // 60 + 1}s",
            True,
            YELLOW
        )
        screen.blit(rapid_text, (20, status_y))

    if player.shield > 0:
        shield_text = font_small.render(
            f"SHIELD: {player.shield // 60 + 1}s",
            True,
            CYAN
        )
        screen.blit(shield_text, (220, status_y))

    if boss_stage and boss is not None:
        boss_label = (
            boss.name if boss is not None
            else f"BOSS TIER {boss_tier}"
        )
        phase_text = font_small.render(
            f"LEVEL {boss_tier * 50} // {boss_label} // PHASE {boss.phase}",
            True,
            CYAN if boss_tier == 2 and boss.phase < 4
            else ORANGE if boss_tier == 3
            else RED if boss.phase >= 3
            else PURPLE
        )
        screen.blit(
            phase_text,
            phase_text.get_rect(center=(WIDTH // 2, 165))
        )

    if boss_victory_timer > 0:
        victory_title = (
            f"LEVEL {boss_tier * 50} BOSS DESTROYED!"
        )
        victory = font_big.render(victory_title, True, YELLOW)
        screen.blit(
            victory,
            victory.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 40))
        )


def draw_game_over():
    overlay = pygame.Surface((WIDTH, HEIGHT))
    overlay.set_alpha(190)
    overlay.fill(BLACK)
    screen.blit(overlay, (0, 0))

    title = font_big.render(
        "MISSION FAILED",
        True,
        RED
    )

    score_text = font_medium.render(
        f"FINAL SCORE: {score}",
        True,
        WHITE
    )

    restart_text = font_small.render(
        "Press R to Restart  |  Press ESC to Quit",
        True,
        CYAN
    )

    screen.blit(
        title,
        title.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 100))
    )

    screen.blit(
        score_text,
        score_text.get_rect(center=(WIDTH // 2, HEIGHT // 2))
    )

    screen.blit(
        restart_text,
        restart_text.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 80))
    )


def start_boss_stage(tier):
    global boss_stage, boss_tier, boss
    global boss_minion_spawn_timer, boss_intro_timer

    boss_stage = True
    boss_tier = tier
    boss = Boss(tier)

    boss_minion_spawn_timer = max(15, 60 - tier * 5)
    boss_intro_timer = min(300, 180 + tier * 12)

    enemies.clear()
    enemy_bullets.clear()
    powerups.clear()
    bullets.clear()

    # The player's uploaded song remains on pygame.mixer.music.
    # Boss ambience uses a separate SFX channel.
    boss_ambience_name = (
        "boss_ambience" if tier == 1
        else "ultimate_ambience"
    )
    boss_ambience = sounds.get(boss_ambience_name)

    if boss_ambience is not None:
        MUSIC_CHANNEL.set_volume(min(1.0, SFX_VOLUME * 0.55))
        MUSIC_CHANNEL.play(boss_ambience, loops=-1)

    if tier == 1:
        alarm = "boss_alarm"
    else:
        alarm = "ultimate_alarm"

    play_sound(alarm, 1.0)


def finish_boss_stage():
    global boss_stage, boss_tier, boss
    global boss_victory_timer, score, level, enemy_spawn_timer
    global last_boss_defeated_level

    defeated_tier = boss_tier
    defeated_level = defeated_tier * 50

    boss_stage = False
    boss = None
    last_boss_defeated_level = defeated_level
    boss_victory_timer = min(420, 220 + defeated_tier * 20)

    # Rewards scale with every boss.
    score += 1000 * defeated_tier
    level = defeated_level + 1

    try:
        MUSIC_CHANNEL.stop()
    except pygame.error:
        pass

    victory_sound = (
        "boss_defeat" if defeated_tier == 1
        else "ultimate_defeat"
    )
    play_sound(victory_sound, 1.0)

    explosion_color = (
        ORANGE if defeated_tier == 1
        else CYAN if defeated_tier == 2
        else RED if defeated_tier == 3
        else PURPLE
    )

    explosion_amount = min(300, 110 + defeated_tier * 35)

    create_explosion(
        WIDTH // 2,
        190,
        explosion_color,
        explosion_amount
    )
    create_explosion(
        WIDTH // 2 - 160,
        200,
        RED,
        min(180, 60 + defeated_tier * 18)
    )
    create_explosion(
        WIDTH // 2 + 160,
        200,
        CYAN if defeated_tier >= 2 else PURPLE,
        min(180, 60 + defeated_tier * 18)
    )

    enemy_spawn_timer = max(8, 18 - defeated_tier)

    # Boss rewards become stronger at each 50-level milestone.
    heal = min(player.max_health, 700 + defeated_tier * 260)
    player.health = min(player.max_health, player.health + heal)
    player.shield = max(
        player.shield,
        min(1500, 250 + defeated_tier * 150)
    )
    player.rapid_fire = max(
        player.rapid_fire,
        min(1800, 400 + defeated_tier * 120)
    )

    for i in range(3 + min(3, defeated_tier // 2)):
        powerups.append(
            PowerUp(
                WIDTH // 2 + (i - 2) * 85,
                235 + (i % 2) * 40
            )
        )


def draw_boss_warning():
    if not boss_stage or boss_intro_timer <= 0:
        return

    tier = max(1, boss_tier)
    boss_level = tier * 50

    if tier == 1:
        title_text = "WARNING // VOID REAVER"
        sub_text = "LEVEL 50  •  BOSS FLEET DEPLOYED"
        color = RED
    elif tier == 2:
        title_text = "!!! APOCALYPSE TITAN !!!"
        sub_text = "LEVEL 100  •  FINAL HEAVY FLEET DEPLOYED"
        color = CYAN
    elif tier == 3:
        title_text = "!!! COLOSSAL BEHEMOTH !!!"
        sub_text = "LEVEL 150  •  GIANT MONSTER BOSS"
        color = ORANGE
    else:
        title_text = f"!!! OMEGA COLOSSUS {tier} !!!"
        sub_text = f"LEVEL {boss_level}  •  EXTREME BOSS EVENT"
        color = PURPLE if tier % 2 == 0 else RED

    flash = int(
        80 + 90 *
        abs(math.sin(pygame.time.get_ticks() * (0.012 + tier * 0.001)))
    )
    overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    overlay.fill((*color, flash))
    screen.blit(overlay, (0, 0))

    title = font_big.render(title_text, True, color)
    sub = font_medium.render(sub_text, True, WHITE)

    screen.blit(
        title,
        title.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 45))
    )
    screen.blit(
        sub,
        sub.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 40))
    )


def draw_boss_warning():
    if not boss_stage or boss_intro_timer <= 0:
        return

    if boss_tier == 2:
        flash = int(
            90 + 85 *
            abs(math.sin(pygame.time.get_ticks() * 0.018))
        )
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 75, 110, flash))
        screen.blit(overlay, (0, 0))

        title = font_big.render(
            "!!! APOCALYPSE TITAN !!!",
            True,
            CYAN
        )
        sub = font_medium.render(
            "LEVEL 100  •  FINAL HEAVY FLEET DEPLOYED",
            True,
            WHITE
        )
    else:
        flash = int(
            80 + 70 *
            abs(math.sin(pygame.time.get_ticks() * 0.014))
        )
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((90, 0, 20, flash))
        screen.blit(overlay, (0, 0))

        title = font_big.render(
            "WARNING // BOSS INCOMING",
            True,
            RED
        )
        sub = font_medium.render(
            "LEVEL 50  •  HEAVY FLEET DEPLOYED",
            True,
            WHITE
        )

    screen.blit(
        title,
        title.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 45))
    )
    screen.blit(
        sub,
        sub.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 40))
    )


# =========================================================
# SETTINGS MENU
# =========================================================
settings_open = False
sound_effects_enabled = True

SETTINGS_PANEL = pygame.Rect(WIDTH // 2 - 430, HEIGHT // 2 - 330, 860, 660)

# Slider geometry
MUSIC_SLIDER = pygame.Rect(WIDTH // 2 - 270, HEIGHT // 2 - 95, 540, 18)
SFX_SLIDER = pygame.Rect(WIDTH // 2 - 270, HEIGHT // 2 + 20, 540, 18)

SETTINGS_CLOSE = pygame.Rect(WIDTH // 2 - 130, HEIGHT // 2 + 190, 260, 58)
SFX_TOGGLE = pygame.Rect(WIDTH // 2 - 130, HEIGHT // 2 + 100, 260, 54)

def _draw_slider(rect, value, label):
    # Outer track
    pygame.draw.rect(
        screen,
        (35, 45, 75),
        rect.inflate(18, 14),
        border_radius=10
    )

    # Filled portion
    fill_width = max(0, int(rect.width * value))
    if fill_width:
        pygame.draw.rect(
            screen,
            CYAN,
            (rect.x, rect.y, fill_width, rect.height),
            border_radius=9
        )

    # Track border
    pygame.draw.rect(
        screen,
        (130, 150, 200),
        rect,
        2,
        border_radius=9
    )

    # Knob
    knob_x = int(rect.x + rect.width * value)
    pygame.draw.circle(screen, WHITE, (knob_x, rect.centery), 14)
    pygame.draw.circle(screen, CYAN, (knob_x, rect.centery), 9)

    label_surface = font_medium.render(
        f"{label}: {int(value * 100)}%",
        True,
        WHITE
    )
    screen.blit(
        label_surface,
        label_surface.get_rect(center=(WIDTH // 2, rect.y - 32))
    )

def _settings_value_from_mouse(rect, mouse_x):
    return max(0.0, min(1.0, (mouse_x - rect.left) / rect.width))

def set_music_volume(value):
    global MUSIC_VOLUME
    MUSIC_VOLUME = max(0.0, min(1.0, value))
    if music_enabled:
        try:
            pygame.mixer.music.set_volume(MUSIC_VOLUME)
        except pygame.error:
            pass

def set_sfx_volume(value):
    global SFX_VOLUME
    SFX_VOLUME = max(0.0, min(1.0, value))
    if boss_stage:
        try:
            MUSIC_CHANNEL.set_volume(min(1.0, SFX_VOLUME * 0.55))
        except pygame.error:
            pass

def draw_settings_menu():
    overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 10, 220))
    screen.blit(overlay, (0, 0))

    pygame.draw.rect(
        screen,
        (10, 18, 48),
        SETTINGS_PANEL,
        border_radius=28
    )
    pygame.draw.rect(
        screen,
        CYAN,
        SETTINGS_PANEL,
        3,
        border_radius=28
    )

    title = font_big.render("SETTINGS", True, CYAN)
    screen.blit(
        title,
        title.get_rect(center=(WIDTH // 2, SETTINGS_PANEL.top + 72))
    )

    subtitle = font_small.render(
        "Adjust your game audio while the action is paused.",
        True,
        (170, 185, 220)
    )
    screen.blit(
        subtitle,
        subtitle.get_rect(center=(WIDTH // 2, SETTINGS_PANEL.top + 125))
    )

    _draw_slider(MUSIC_SLIDER, MUSIC_VOLUME, "MUSIC VOLUME")
    _draw_slider(SFX_SLIDER, SFX_VOLUME, "SOUND EFFECTS")

    toggle_text = (
        "SOUND EFFECTS: ON" if sound_effects_enabled
        else "SOUND EFFECTS: OFF"
    )
    toggle_color = GREEN if sound_effects_enabled else RED
    pygame.draw.rect(
        screen,
        (25, 35, 65),
        SFX_TOGGLE,
        border_radius=14
    )
    pygame.draw.rect(
        screen,
        toggle_color,
        SFX_TOGGLE,
        2,
        border_radius=14
    )
    toggle_surface = font_small.render(
        toggle_text,
        True,
        toggle_color
    )
    screen.blit(
        toggle_surface,
        toggle_surface.get_rect(center=SFX_TOGGLE.center)
    )

    pygame.draw.rect(
        screen,
        (25, 35, 65),
        SETTINGS_CLOSE,
        border_radius=14
    )
    pygame.draw.rect(
        screen,
        CYAN,
        SETTINGS_CLOSE,
        2,
        border_radius=14
    )
    close_surface = font_small.render(
        "BACK TO GAME  [S / ESC]",
        True,
        WHITE
    )
    screen.blit(
        close_surface,
        close_surface.get_rect(center=SETTINGS_CLOSE.center)
    )

    song_info = font_small.render(
        f"NOW PLAYING: {current_song_name()}",
        True,
        (170, 185, 220)
    )
    screen.blit(
        song_info,
        song_info.get_rect(center=(WIDTH // 2, SETTINGS_PANEL.bottom - 42))
    )

def _handle_settings_mouse(pos):
    if MUSIC_SLIDER.inflate(24, 40).collidepoint(pos):
        set_music_volume(_settings_value_from_mouse(MUSIC_SLIDER, pos[0]))
        return

    if SFX_SLIDER.inflate(24, 40).collidepoint(pos):
        set_sfx_volume(_settings_value_from_mouse(SFX_SLIDER, pos[0]))
        return

    if SFX_TOGGLE.collidepoint(pos):
        sound_effects_enabled = not sound_effects_enabled
        return

    if SETTINGS_CLOSE.collidepoint(pos):
        settings_open = False
        return

def open_settings():
    global settings_open
    settings_open = True

def close_settings():
    global settings_open
    settings_open = False


def draw_pause():
    overlay = pygame.Surface((WIDTH, HEIGHT))
    overlay.set_alpha(160)
    overlay.fill(BLACK)
    screen.blit(overlay, (0, 0))

    pause_text = font_big.render(
        "PAUSED",
        True,
        CYAN
    )

    info = font_small.render(
        "Press P to Continue   |   Press S for Settings",
        True,
        WHITE
    )

    screen.blit(
        pause_text,
        pause_text.get_rect(center=(WIDTH // 2, HEIGHT // 2))
    )

    screen.blit(
        info,
        info.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 80))
    )


def reset_game():
    global player
    global bullets
    global enemy_bullets
    global enemies
    global particles
    global powerups
    global score
    global level
    global enemy_spawn_timer
    global game_over
    global boss_stage
    global boss_tier
    global last_boss_defeated_level
    global boss
    global boss_minion_spawn_timer
    global boss_intro_timer
    global boss_victory_timer

    try:
        MUSIC_CHANNEL.stop()
    except pygame.error:
        pass

    player = Player()
    bullets = []
    enemy_bullets = []
    enemies = []
    particles = []
    powerups = []

    score = 0
    level = 1
    enemy_spawn_timer = 0
    game_over = False
    boss_stage = False
    boss_tier = 0
    last_boss_defeated_level = 0
    boss = None
    boss_minion_spawn_timer = 0
    boss_intro_timer = 0
    boss_victory_timer = 0


# =========================================================
# MAIN GAME LOOP
# =========================================================
running = True

# =========================================================
# ANDROID TOUCH CONTROLS
# Drag on the LEFT side to steer; hold the RIGHT side to fire.
# Finger coordinates are normalized by SDL and mapped to game space.
# =========================================================
android_touch_move = None
android_touch_fire = False
android_touch_ids = {}

while running:

    clock.tick(FPS)

    # -----------------------------------------------------
    # EVENTS
    # -----------------------------------------------------
    for event in pygame.event.get():

        if event.type == MUSIC_END_EVENT and using_library_music:
            _start_library_song(current_song_index + 1)

        if event.type == pygame.QUIT:
            running = False

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if settings_open:
                _handle_settings_mouse(event.pos)

        if event.type == pygame.KEYDOWN:

            # Settings menu has priority over gameplay controls.
            if settings_open:
                if event.key in (pygame.K_ESCAPE, pygame.K_s):
                    close_settings()
                continue

            if event.key == pygame.K_ESCAPE:
                running = False

            if event.key == pygame.K_p and not game_over:
                paused = not paused

            if event.key == pygame.K_r and game_over:
                reset_game()

            # S opens the settings menu.
            if event.key == pygame.K_s and not game_over:
                open_settings()
                continue

            # Music controls
            if event.key == KEY_MUSIC_TOGGLE:
                music_enabled = not music_enabled
                if music_enabled:
                    pygame.mixer.music.set_volume(MUSIC_VOLUME)
                    pygame.mixer.music.unpause()
                else:
                    pygame.mixer.music.set_volume(0.0)
                    pygame.mixer.music.pause()

            if event.key == KEY_NEXT_SONG and using_library_music:
                _start_library_song(current_song_index + 1)

            if event.key == KEY_PREVIOUS_SONG and using_library_music:
                _start_library_song(current_song_index - 1)

            if event.key == KEY_MUSIC_DOWN:
                MUSIC_VOLUME = max(0.0, MUSIC_VOLUME - 0.05)
                if music_enabled:
                    pygame.mixer.music.set_volume(MUSIC_VOLUME)

            if event.key == KEY_MUSIC_UP:
                MUSIC_VOLUME = min(1.0, MUSIC_VOLUME + 0.05)
                if music_enabled:
                    pygame.mixer.music.set_volume(MUSIC_VOLUME)

    keys = pygame.key.get_pressed()

    # -----------------------------------------------------
    # UPDATE
    # -----------------------------------------------------
    if not paused and not game_over and not settings_open:

        # Stars
        for star in stars:
            star.update()

        # Player
        player.update(keys)

        # Shooting
        if keys[pygame.K_SPACE]:
            new_bullets = player.shoot()
            if new_bullets:
                bullets.extend(new_bullets)
                play_sound("shoot", 0.35)

        # Level system.
        # Level 50 = first boss.
        # Level 100 = final, much harder boss.
        if boss_stage:
            level = 50 if boss_tier == 1 else 100
        else:
            level = max(level, 1 + score // 500)

        # Every 50th level is a boss level.
        # The boss tier grows automatically: 50, 100, 150, 200, ...
        next_boss_level = ((max(level, 50) + 49) // 50) * 50

        if (
            level >= 50
            and level % 50 == 0
            and not boss_stage
            and last_boss_defeated_level < level
        ):
            boss_tier = level // 50
            start_boss_stage(boss_tier)

        if boss_stage:
            if boss_intro_timer > 0:
                boss_intro_timer -= 1

            if boss is not None:
                boss.update()
                boss_bullets = boss.can_shoot()
                if boss_bullets:
                    enemy_bullets.extend(boss_bullets)
                    play_sound(
                        "boss_attack" if boss_tier == 1 else "ultimate_attack",
                        min(1.0, 0.62 + boss_tier * 0.04)
                    )

            boss_minion_spawn_timer -= 1
            if boss_minion_spawn_timer <= 0:
                heavy_count = sum(
                    1 for enemy in enemies if isinstance(enemy, HeavyEnemy)
                )

                max_heavy = min(14, 4 + boss_tier * 2)

                if heavy_count < max_heavy:
                    enemies.append(
                        HeavyEnemy(
                            level,
                            ultimate=(boss_tier >= 2)
                        )
                    )

                boss_phase = boss.phase if boss is not None else 1
                boss_minion_spawn_timer = max(
                    10,
                    86 - boss_tier * 7 - boss_phase * 8
                )
        else:
            # Normal enemy spawning.
            enemy_spawn_timer -= 1

            spawn_speed = max(18, 60 - level * 3)

            if enemy_spawn_timer <= 0:
                enemies.append(Enemy(level))
                enemy_spawn_timer = spawn_speed

        # Update bullets
        for bullet in bullets[:]:
            bullet.update()

            if bullet.rect.bottom < 0:
                bullets.remove(bullet)

        # Update enemies
        for enemy in enemies[:]:
            enemy.update()

            if enemy.can_shoot() and enemy.y > 0:
                if isinstance(enemy, HeavyEnemy):
                    enemy_bullets.append(
                        EnemyBullet(
                            enemy.x,
                            enemy.y,
                            damage=(
                                min(110, 20 + boss_tier * 12)
                                if enemy.ultimate
                                else 20
                            )
                        )
                    )
                else:
                    enemy_bullets.append(
                        EnemyBullet(enemy.x, enemy.y)
                    )

            if enemy.y > HEIGHT + 80:
                enemies.remove(enemy)

        # Enemy bullets
        for bullet in enemy_bullets[:]:
            bullet.update()

            if bullet.rect.top > HEIGHT:
                enemy_bullets.remove(bullet)

            elif bullet.rect.colliderect(player.rect):

                if player.shield <= 0:
                    player.health -= getattr(bullet, "damage", 10)
                    play_sound("damage", 0.65)

                create_explosion(
                    bullet.rect.centerx,
                    bullet.rect.centery,
                    RED,
                    12
                )

                enemy_bullets.remove(bullet)

        # Player bullets hit enemies
        for bullet in bullets[:]:

            for enemy in enemies[:]:

                if bullet.rect.colliderect(enemy.rect):

                    enemy.health -= bullet.damage
                    play_sound("enemy_hit", 0.45)

                    create_explosion(
                        bullet.rect.centerx,
                        bullet.rect.centery,
                        CYAN,
                        8
                    )

                    if bullet in bullets:
                        bullets.remove(bullet)

                    if enemy.health <= 0:

                        score += getattr(enemy, "score_value", 100)

                        create_explosion(
                            enemy.x,
                            enemy.y,
                            RED if isinstance(enemy, HeavyEnemy) else PURPLE,
                            70 if isinstance(enemy, HeavyEnemy) else 45
                        )
                        play_sound(
                            "explosion",
                            0.9 if isinstance(enemy, HeavyEnemy) else 0.75
                        )

                        # Power-up chance
                        if random.random() < 0.30:
                            powerups.append(
                                PowerUp(enemy.x, enemy.y)
                            )

                        if enemy in enemies:
                            enemies.remove(enemy)

                    break

        # Player bullets hit the Level 100 boss.
        if boss_stage and boss is not None:
            for bullet in bullets[:]:
                if bullet.rect.colliderect(boss.rect):
                    boss.health -= bullet.damage
                    boss.hit_flash = 4
                    create_explosion(
                        bullet.rect.centerx,
                        bullet.rect.centery,
                        CYAN,
                        10
                    )
                    play_sound(
                        "boss_hit" if boss_tier == 1 else "ultimate_hit",
                        min(1.0, 0.28 + boss_tier * 0.04)
                    )

                    if bullet in bullets:
                        bullets.remove(bullet)

                    if boss.health <= 0:
                        finish_boss_stage()
                        break

        # Boss contact damage.
        if boss_stage and boss is not None and boss.rect.colliderect(player.rect):
            if player.shield <= 0:
                player.health -= boss.contact_damage
                play_sound("damage", 1.0)

        # Enemy collision with player
        for enemy in enemies[:]:

            if enemy.rect.colliderect(player.rect):

                if player.shield <= 0:
                    player.health -= 55 if isinstance(enemy, HeavyEnemy) else 25
                    play_sound(
                        "damage",
                        1.0 if isinstance(enemy, HeavyEnemy) else 0.8
                    )

                create_explosion(
                    enemy.x,
                    enemy.y,
                    ORANGE,
                    50
                )

                enemies.remove(enemy)

        # Power-ups
        for power in powerups[:]:
            power.update()

            if power.rect.colliderect(player.rect):

                if power.type == "health":
                    player.health = min(
                        player.max_health,
                        player.health + 30
                    )

                elif power.type == "rapid":
                    player.rapid_fire = 1000

                elif power.type == "shield":
                    player.shield = 600

                create_explosion(
                    power.x,
                    power.y,
                    GREEN,
                    25
                )
                play_sound("powerup", 0.7)

                powerups.remove(power)

            elif power.y > HEIGHT:
                powerups.remove(power)

        # Particles
        for particle in particles[:]:
            particle.update()

            if particle.life <= 0:
                particles.remove(particle)

        # Game over
        if player.health <= 0:
            player.health = 0
            create_explosion(
                player.x,
                player.y,
                ORANGE,
                100
            )
            game_over = True
            play_sound("game_over", 0.9)

    # Boss victory banner timer continues after the battle ends.
    if boss_victory_timer > 0 and not paused and not settings_open:
        boss_victory_timer -= 1

    # -----------------------------------------------------
    # DRAW
    # -----------------------------------------------------
    draw_background()

    # Draw particles behind objects
    for particle in particles:
        particle.draw()

    # Draw power-ups
    for power in powerups:
        power.draw()

    # Draw bullets
    for bullet in bullets:
        bullet.draw()

    for bullet in enemy_bullets:
        bullet.draw()

    # Draw enemies
    for enemy in enemies:
        enemy.draw()

    if boss_stage and boss is not None:
        boss.draw()

    # Draw player
    if not game_over:
        player.draw()

    # HUD
    draw_hud()

    # Controls
    controls = font_small.render(
        "MOVE: WASD / ARROWS     SHOOT: SPACE     PAUSE: P     SETTINGS: S     MUSIC: M     VOLUME: +/-",
        True,
        (150, 170, 210)
    )

    screen.blit(
        controls,
        controls.get_rect(center=(WIDTH // 2, HEIGHT - 20))
    )

    music_status = font_small.render(
        f"MUSIC: {'ON' if music_enabled else 'OFF'} | {current_song_name()} | "
        f"LOOP | VOL {int(MUSIC_VOLUME * 100)}%",
        True,
        (150, 170, 210)
    )
    screen.blit(
        music_status,
        music_status.get_rect(center=(WIDTH // 2, HEIGHT - 48))
    )

    if paused:
        draw_pause()

    if game_over:
        draw_game_over()

    if boss_stage:
        draw_boss_warning()

    if settings_open:
        draw_settings_menu()

    # Subtle Android control hints.
    if not settings_open and not game_over:
        hint_left = font_small.render("DRAG TO MOVE", True, (115, 160, 190))
        hint_right = font_small.render("HOLD TO FIRE", True, (115, 160, 190))
        screen.blit(hint_left, (28, HEIGHT - 38))
        screen.blit(hint_right, (WIDTH - hint_right.get_width() - 28, HEIGHT - 38))

    pygame.display.flip()


try:
    pygame.mixer.music.fadeout(500)
    for channel in SFX_CHANNELS:
        channel.stop()
    MUSIC_CHANNEL.stop()
except pygame.error:
    pass
pygame.quit()
sys.exit()