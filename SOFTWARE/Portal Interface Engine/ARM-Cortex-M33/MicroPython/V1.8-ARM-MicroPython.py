# SPDX-License-Identifier: GPL-3.0-only
""" 
LAMOKA1 DEV-BRAIN — PORTAL INTERFACE ENGINE v1.8 (MicroPython port)

Target: RP2354A, either Cortex-M33 or Hazard3 RISC-V MicroPython firmware.
Board I/O:
  GPIO11: 10 x WS2812B, GRB wire order (NeoPixel accepts RGB tuples)
  GPIO0 : active-low SW1; board external pull-up fitted
  GPIO5 : entropy input
  GPIO26..29: ADC entropy inputs

BUTTON_BACKEND selects the pin-bias configuration. Button input uses a
five-sample, 300 us majority read plus a time-based integrator filter.
Short bounce pulses add or subtract only their actual duration instead of
restarting a full debounce timer. Short taps therefore release faster than
long holds, while brief release glitches during a hold do not end the press.

Install this source on the board as /main.py after installing a compatible
RP2 MicroPython firmware build for the RP2350. This is a source port, not a
UF2 firmware image.
"""

import math
import machine
import neopixel
import time
from machine import ADC, Pin


# ---------------------------------------------------------------------------
# Hardware and timing
# ---------------------------------------------------------------------------
LED_PIN = 11
NUM_LEDS = 10
BUTTON_PIN = 0
ENTROPY_PIN = 5
ADC_PINS = (26, 27, 28, 29)

DEFAULT_BRIGHTNESS = 6
DEFAULT_SPEED = 100
FRAME_MS = 16
MENU_TIMEOUT_MS = 16000
# Adaptive time-integrator debounce. LOW evidence accumulates; HIGH evidence
# subtracts from it. A press is accepted at 7 ms of LOW evidence. A release
# requires the accumulated evidence to drain, up to 14 ms after a long hold.
# A short tap therefore does not always pay the full long-hold release delay.
BUTTON_PRESS_FILTER_MS = 7
BUTTON_RELEASE_FILTER_MS = 14
BUTTON_TAP_MIN_MS = 12
BUTTON_HOLD_MS = 500
TRACE_BUTTON_EVENTS = True
TRACE_RAW_EDGES = False

# Match the selected original C++ implementation. The currently installed
# DEV-Brain MicroPython firmware is ARM Secure, so use "arm". For a RISC-V
# MicroPython firmware build, change this to "riscv".
BUTTON_BACKEND = "arm"
if BUTTON_BACKEND not in ("arm", "riscv"):
    raise ValueError("BUTTON_BACKEND must be 'arm' or 'riscv'")

MASK32 = 0xFFFFFFFF


# ---------------------------------------------------------------------------
# FastLED-compatible arithmetic helpers
# ---------------------------------------------------------------------------
def clamp8(value):
    if value < 0:
        return 0
    if value > 255:
        return 255
    return int(value)


def qadd8(a, b):
    value = a + b
    if value > 255:
        return 255
    return value


def qsub8(a, b):
    value = a - b
    if value < 0:
        return 0
    return value


def scale8(value, scale):
    # FastLED's fixed-point scale8 convention (scale + 1) / 256.
    return (int(value) * (int(scale) + 1)) >> 8


def lerp8by8(a, b, amount):
    if b >= a:
        return a + scale8(b - a, amount)
    return a - scale8(a - b, amount)


def blend_color(a, b, amount):
    return (
        lerp8by8(a[0], b[0], amount),
        lerp8by8(a[1], b[1], amount),
        lerp8by8(a[2], b[2], amount),
    )


def hsv_to_rgb(hue, saturation, value):
    """Compact HSV wheel, compatible in appearance with FastLED CHSV."""
    hue &= 255
    saturation = clamp8(saturation)
    value = clamp8(value)
    if saturation == 0:
        return (value, value, value)

    scaled_hue = hue * 6
    sector = scaled_hue >> 8
    fraction = scaled_hue & 255
    chroma = scale8(value, saturation)
    low = value - chroma
    falling = value - scale8(chroma, fraction)
    rising = value - scale8(chroma, 255 - fraction)

    if sector == 0:
        return (value, rising, low)
    if sector == 1:
        return (falling, value, low)
    if sector == 2:
        return (low, value, rising)
    if sector == 3:
        return (low, falling, value)
    if sector == 4:
        return (rising, low, value)
    return (value, low, falling)


def beat_sin8(bpm, low, high, now_ms):
    phase = (now_ms * bpm * 2.0 * math.pi) / 60000.0
    wave = (math.sin(phase) + 1.0) * 0.5
    return int(low + (high - low) * wave)


def _hash8(value):
    value &= MASK32
    value ^= value >> 16
    value = (value * 0x7FEB352D) & MASK32
    value ^= value >> 15
    value = (value * 0x846CA68B) & MASK32
    value ^= value >> 16
    return value & 255


def inoise8(q8_position):
    """Small one-dimensional smooth noise substitute for FastLED inoise8."""
    cell = int(q8_position) >> 8
    fraction = int(q8_position) & 255
    eased = (fraction * fraction * (765 - 2 * fraction)) >> 16
    return lerp8by8(_hash8(cell), _hash8(cell + 1), eased)


# ---------------------------------------------------------------------------
# LED output
# ---------------------------------------------------------------------------
class LedStrip:
    def __init__(self):
        self.pin = Pin(LED_PIN, Pin.OUT)
        self.driver = neopixel.NeoPixel(self.pin, NUM_LEDS, bpp=3, timing=1)
        self.pixels = [(0, 0, 0)] * NUM_LEDS
        self.brightness = DEFAULT_BRIGHTNESS

    def set_brightness(self, brightness):
        self.brightness = clamp8(brightness)

    def clear(self):
        for index in range(NUM_LEDS):
            self.pixels[index] = (0, 0, 0)

    def fill(self, color):
        for index in range(NUM_LEDS):
            self.pixels[index] = color

    def set(self, index, color):
        if 0 <= index < NUM_LEDS:
            self.pixels[index] = color

    def show(self):
        brightness = self.brightness
        if brightness == 0:
            scaled_black = (0, 0, 0)
            for index in range(NUM_LEDS):
                self.driver[index] = scaled_black
        else:
            for index in range(NUM_LEDS):
                color = self.pixels[index]
                self.driver[index] = (
                    scale8(color[0], brightness),
                    scale8(color[1], brightness),
                    scale8(color[2], brightness),
                )
        self.driver.write()


# ---------------------------------------------------------------------------
# Entropy service
# ---------------------------------------------------------------------------
class EntropyService:
    def __init__(self, button_entropy_pin, adc_channels):
        self.state = 1
        self.pin = button_entropy_pin
        self.adcs = adc_channels

    def _mix(self):
        a = self.adcs[0].read_u16()
        b = self.adcs[1].read_u16()
        c = self.adcs[2].read_u16()
        d = self.adcs[3].read_u16()
        micros = time.ticks_us() & MASK32
        pin_value = self.pin.value()

        state = self.state
        state ^= (a << 16) & MASK32
        state ^= b
        state ^= (c << 8) & MASK32
        state ^= d
        state ^= micros
        state ^= (pin_value << 23) & MASK32
        state ^= (state << 13) & MASK32
        state &= MASK32
        state ^= state >> 17
        state ^= (state << 5) & MASK32
        state = (state + 0x9E3779B9) & MASK32
        self.state = state

    def begin(self):
        self.state ^= time.ticks_us() & MASK32
        # Keep the original startup mixing depth; this is only done once.
        for _ in range(300):
            self._mix()

    def update(self):
        self._mix()

    def next32(self):
        self._mix()
        state = self.state
        state ^= (state << 13) & MASK32
        state &= MASK32
        state ^= state >> 17
        state ^= (state << 5) & MASK32
        self.state = state & MASK32
        return self.state

    def next8(self):
        return self.next32() & 255

    def range(self, maximum):
        if maximum <= 0:
            return 0
        return self.next32() % (int(maximum) + 1)

    def coin(self):
        return (self.next32() & 1) != 0


# ---------------------------------------------------------------------------
# Button service: one event per physical press
# ---------------------------------------------------------------------------
class ButtonService:
    NONE = 0
    TAP = 1
    HOLD = 2

    def __init__(self, pin):
        self.pin = pin
        self.last_raw = 1
        self.filter_level = 0
        self.button_pressed = False
        self.hold_sent = False
        self.ignore_until_release = False
        self.last_sample_at = time.ticks_ms()
        self.press_candidate_at = None
        self.press_start = 0
        self.release_candidate_at = None

    def read_raw(self):
        """Majority sample GPIO0 to reject very short low-going glitches."""
        high_count = 0
        for _ in range(5):
            if self.pin.value():
                high_count += 1
            time.sleep_us(300)
        return 1 if high_count >= 3 else 0

    def begin(self):
        if BUTTON_BACKEND == "arm":
            self.pin.init(Pin.IN, Pin.PULL_UP)
        else:
            self.pin.init(Pin.IN)

        now = time.ticks_ms()
        raw = self.read_raw()
        self.last_raw = raw
        self.filter_level = BUTTON_RELEASE_FILTER_MS if raw == 0 else 0
        self.button_pressed = False
        self.hold_sent = False
        self.ignore_until_release = raw == 0
        self.last_sample_at = now
        self.press_candidate_at = None
        self.press_start = now
        self.release_candidate_at = None

    def poll(self):
        raw = self.read_raw()
        now = time.ticks_ms()

        # Use elapsed time rather than one counter step per loop, because the
        # LED refresh and ADC work make loop spacing slightly variable.
        elapsed = time.ticks_diff(now, self.last_sample_at)
        self.last_sample_at = now
        if elapsed <= 0:
            elapsed = 1
        elif elapsed > 8:
            # Do not let one unusually long loop iteration instantly qualify
            # a transition that was not observed continuously.
            elapsed = 8

        if raw != self.last_raw:
            self.last_raw = raw
            if raw == 0:
                if not self.button_pressed and self.press_candidate_at is None:
                    self.press_candidate_at = now
                self.release_candidate_at = None
            else:
                self.release_candidate_at = now
            if TRACE_BUTTON_EVENTS and TRACE_RAW_EDGES:
                print("PIE_RAW,%d,%s" % (now, "LOW" if raw == 0 else "HIGH"))

        if raw == 0:
            self.filter_level += elapsed
            if self.filter_level > BUTTON_RELEASE_FILTER_MS:
                self.filter_level = BUTTON_RELEASE_FILTER_MS
        else:
            self.filter_level -= elapsed
            if self.filter_level < 0:
                self.filter_level = 0

        # A button held during boot is ignored until the filter has fully
        # returned to the released state.
        if self.ignore_until_release:
            if raw == 1 and self.filter_level == 0:
                self.ignore_until_release = False
                self.press_candidate_at = None
                self.release_candidate_at = None
                if TRACE_BUTTON_EVENTS:
                    print("PIE_STABLE,%d,HIGH,boot-release" % now)
            return self.NONE

        # Accept a press after a short accumulation of LOW evidence. Brief
        # HIGH bounce pulses only subtract their duration; they do not reset
        # the complete press qualification timer.
        if not self.button_pressed and self.filter_level >= BUTTON_PRESS_FILTER_MS:
            self.button_pressed = True
            self.hold_sent = False
            if self.press_candidate_at is None:
                self.press_candidate_at = now
            self.press_start = self.press_candidate_at
            if TRACE_BUTTON_EVENTS:
                print("PIE_STABLE,%d,LOW,filter=%d" % (now, self.filter_level))

        # A release is accepted only when all accumulated LOW evidence has
        # drained. A short release glitch during a hold cannot split the hold
        # into multiple taps/cursor movements.
        if self.button_pressed and self.filter_level == 0 and raw == 1:
            self.button_pressed = False
            release_at = self.release_candidate_at
            if release_at is None:
                release_at = now
            held_ms = time.ticks_diff(release_at, self.press_start)
            if TRACE_BUTTON_EVENTS:
                print("PIE_STABLE,%d,HIGH,held=%d" % (now, held_ms))

            was_hold = self.hold_sent or held_ms >= BUTTON_HOLD_MS
            self.hold_sent = False
            self.press_candidate_at = None
            self.release_candidate_at = None
            if was_hold:
                return self.NONE
            if held_ms >= BUTTON_TAP_MIN_MS:
                return self.TAP
            if TRACE_BUTTON_EVENTS:
                print("PIE_REJECTED_TAP,%d,held=%d" % (now, held_ms))
            return self.NONE

        # A hold is generated once, based on the first accepted low edge.
        # It stays latched until a fully qualified release occurs.
        if (self.button_pressed and not self.hold_sent and
                time.ticks_diff(now, self.press_start) >= BUTTON_HOLD_MS):
            self.hold_sent = True
            if TRACE_BUTTON_EVENTS:
                print("PIE_HOLD_LATCHED,%d" % now)
            return self.HOLD

        # If no press was accepted, discard an incomplete LOW candidate once
        # the evidence has returned completely to zero.
        if not self.button_pressed and self.filter_level == 0 and raw == 1:
            self.press_candidate_at = None

        return self.NONE


# ---------------------------------------------------------------------------
# Modes
# ---------------------------------------------------------------------------
class ModeStatus:
    def __init__(self, leds, settings, clock):
        self.leds = leds
        self.settings = settings
        self.clock = clock
        self.position = 0
        self.direction = 1
        self.last_step = 0

    def enter(self):
        self.position = 0
        self.direction = 1
        self.last_step = time.ticks_ms()

    def update(self, gesture):
        pass

    def render(self, now):
        self.leds.clear()
        interval = 28 + 8000 // (self.settings["speed"] + 50)
        if time.ticks_diff(now, self.last_step) >= interval:
            self.last_step = now
            self.position += self.direction
            if self.position >= NUM_LEDS - 1:
                self.position = NUM_LEDS - 1
                self.direction = -1
            if self.position <= 0:
                self.position = 0
                self.direction = 1

        for trail in range(3):
            led_index = self.position - self.direction * trail
            if 0 <= led_index < NUM_LEDS:
                self.leds.set(led_index, (0, 25 + trail * 35, 70 + trail * 55))
        self.leds.set(self.position, (0, 70, 255))


class ModeFire:
    def __init__(self, leds, entropy):
        self.leds = leds
        self.entropy = entropy
        self.heat = [0] * NUM_LEDS
        self.source = 4
        self.target = 4
        self.source_velocity = 0
        self.last_move = 0
        self.flare = 0

    def choose_target(self):
        self.target = 1 + self.entropy.range(6)

    def enter(self):
        self.heat = [0] * NUM_LEDS
        self.source = 4
        self.target = 4
        self.source_velocity = 0
        self.last_move = time.ticks_ms()
        self.flare = 0
        for index in range(NUM_LEDS):
            self.heat[index] = 30 + self.entropy.range(50)

    def update(self, gesture):
        if gesture == ButtonService.TAP:
            self.flare = 160

    def render(self, now):
        if time.ticks_diff(now, self.last_move) > 180 + self.entropy.range(220):
            self.choose_target()
            self.last_move = now
            self.source_velocity = self.entropy.range(3) - 1

        if self.source < self.target:
            self.source += 1
        elif self.source > self.target:
            self.source -= 1

        self.source += self.source_velocity
        if self.source < 1:
            self.source = 1
            self.source_velocity = 0
        if self.source > 8:
            self.source = 8
            self.source_velocity = 0
        if self.source_velocity:
            if self.source_velocity > 0:
                self.source_velocity -= 1
            else:
                self.source_velocity += 1

        wind1 = inoise8((now * 256) // 70)
        wind2 = inoise8((now * 256) // 140 + 50 * 256)
        drift = int((wind1 - 128) / 28) + int((wind2 - 128) / 40)

        for index in range(NUM_LEDS):
            cooling = 2 + self.entropy.range(3) + (index * 3) // 8
            self.heat[index] = self.heat[index] - cooling if self.heat[index] > cooling else 0

        raw_source = self.source + drift
        if raw_source < 0:
            raw_source = 0
        if raw_source > NUM_LEDS - 1:
            raw_source = NUM_LEDS - 1
        source_position = raw_source

        fuel = 120 + self.entropy.range(70) + (40 if self.flare else 0)
        self.heat[source_position] = qadd8(self.heat[source_position], fuel)
        if source_position > 0:
            self.heat[source_position - 1] = qadd8(self.heat[source_position - 1], fuel // 2)
        if source_position < NUM_LEDS - 1:
            self.heat[source_position + 1] = qadd8(self.heat[source_position + 1], fuel // 3)

        old_heat = self.heat[:]
        for index in range(1, NUM_LEDS - 1):
            average = old_heat[index - 1] + old_heat[index] * 2 + old_heat[index + 1]
            self.heat[index] = lerp8by8(old_heat[index], average // 4, 160)

        for index in range(NUM_LEDS - 1, 0, -1):
            rising = self.heat[index - 1] * 3 // 2
            if index >= 2:
                rising += self.heat[index - 2] // 2
            if rising > 255:
                rising = 255
            self.heat[index] = lerp8by8(self.heat[index], rising, 180)

        if self.entropy.next8() > 200:
            spark_position = source_position + self.entropy.range(4) - 1
            if spark_position < 1:
                spark_position = 1
            if spark_position > 8:
                spark_position = 8
            spark_heat = 70 + self.entropy.range(120)
            self.heat[spark_position] = qadd8(self.heat[spark_position], spark_heat)
            if spark_position < 9:
                self.heat[spark_position + 1] = qadd8(
                    self.heat[spark_position + 1], spark_heat // 2)
            if spark_position < 8 and self.entropy.coin():
                self.heat[spark_position + 2] = qadd8(
                    self.heat[spark_position + 2], spark_heat // 4)

        if self.entropy.next8() > 245:
            spark = 5 + self.entropy.range(4)
            self.heat[spark] = qadd8(self.heat[spark], 100 + self.entropy.range(80))

        if self.flare:
            self.heat[source_position] = qadd8(self.heat[source_position], self.flare)
            if source_position < NUM_LEDS - 1:
                self.heat[source_position + 1] = qadd8(
                    self.heat[source_position + 1], self.flare * 2 // 3)
            if source_position < 8:
                self.heat[source_position + 2] = qadd8(
                    self.heat[source_position + 2], self.flare // 3)
            self.flare = self.flare - 9 if self.flare > 9 else 0

        if self.heat[0] < 40:
            self.heat[0] = 40 + self.entropy.range(20)

        for index in range(NUM_LEDS):
            noise = inoise8((now * 256) // 32 + index * 41 * 256)
            heat = scale8(self.heat[index], 210 + (noise >> 4))
            if heat < 20:
                color = blend_color((4, 0, 0), (30, 1, 0), heat * 12)
            elif heat < 55:
                color = blend_color((30, 1, 0), (120, 8, 0), scale8(heat - 20, 255))
            elif heat < 100:
                color = blend_color((120, 8, 0), (255, 40, 0), scale8(heat - 55, 255))
            elif heat < 155:
                color = blend_color((255, 40, 0), (255, 140, 10), scale8(heat - 100, 255))
            elif heat < 210:
                color = blend_color((255, 140, 10), (255, 220, 60), scale8(heat - 155, 255))
            else:
                color = blend_color((255, 220, 60), (255, 250, 200), scale8(heat - 210, 255))
            self.leds.set(index, color)


class ModeSaber:
    def __init__(self, leds, entropy, settings):
        self.leds = leds
        self.entropy = entropy
        self.settings = settings
        self.hue = 0
        self.last_hue = 255
        self.saturation = 220
        self.pattern = 0
        self.instability = 30
        self.power = 0
        self.clash = 0
        self.extending = True
        self.ignition = 0

    def launch(self):
        self.hue = self.entropy.next8()
        while self.hue == self.last_hue:
            self.hue = self.entropy.next8()
        self.last_hue = self.hue
        self.saturation = 175 + self.entropy.range(65)
        self.pattern = self.entropy.range(6)
        self.instability = 20 + self.entropy.range(80)
        self.power = 0
        self.extending = True
        self.ignition = time.ticks_ms()

    def enter(self):
        self.launch()

    def update(self, gesture):
        if gesture == ButtonService.TAP:
            if self.extending:
                self.extending = False
            else:
                self.launch()

    def render(self, now):
        self.leds.clear()
        rate = 7 + self.settings["speed"] // 30
        if self.pattern == 1:
            rate += 4
        if self.pattern == 3 and rate > 2:
            rate -= 1

        if self.extending:
            self.power = qadd8(self.power, rate)
        else:
            self.power = qsub8(self.power, 10)

        length = scale8(self.power, 10)
        for index in range(length):
            brightness = qsub8(255, index * 11)
            if self.pattern == 3 and self.entropy.next8() < self.instability:
                brightness = scale8(brightness, 120)
            if self.pattern == 5 and self.entropy.next8() > 220:
                brightness = 255
            if self.pattern == 4:
                brightness = scale8(brightness, beat_sin8(12, 145, 255, now))
            if self.pattern == 2:
                brightness = scale8(brightness, beat_sin8(9, 185, 255, now))
            if self.pattern == 1 and index == 0:
                brightness = 255

            color = hsv_to_rgb(self.hue, self.saturation, brightness)
            if index < 2:
                color = blend_color(color, (255, 255, 255), 95 if self.pattern == 1 else 75)
            self.leds.set(index, color)

        if self.extending and time.ticks_diff(now, self.ignition) < 170 and length:
            self.leds.set(0, blend_color(self.leds.pixels[0], (255, 255, 255), 180))

        if self.clash:
            for index in range(length):
                if self.entropy.next8() > 90:
                    self.leds.set(index, blend_color(self.leds.pixels[index], (255, 255, 255), 210))
            self.clash -= 1

        if length and self.entropy.next8() > 220:
            position = self.entropy.next8() % length
            self.leds.set(position, blend_color(self.leds.pixels[position], (255, 255, 255), 150))


class ModeRainbow:
    def __init__(self, leds, entropy, settings):
        self.leds = leds
        self.entropy = entropy
        self.settings = settings
        self.hue = 0
        self.speed = 3

    def enter(self):
        self.hue = self.entropy.next8()

    def update(self, gesture):
        if gesture == ButtonService.TAP:
            self.speed = self.speed % 10 + 1

    def render(self, now):
        step = self.speed * (self.settings["speed"] + 40) // 75
        if step == 0:
            step = 1
        self.hue = (self.hue + step) & 255
        for index in range(NUM_LEDS):
            self.leds.set(index, hsv_to_rgb((self.hue + index * 16) & 255, 255, 255))


# ---------------------------------------------------------------------------
# Fireball game
# ---------------------------------------------------------------------------
class AppFireball:
    TARGET_LED = 0
    START_SPEED = 115
    SPEEDUP = 10
    MIN_SPEED = 30

    RUNNING = 0
    BLAST = 1
    SCORE = 2
    MISSED = 3
    GAME_OVER = 4

    def __init__(self, leds):
        self.leds = leds
        self.state = self.RUNNING
        self.score = 0
        self.lives = 3
        self.fire_position = NUM_LEDS - 1
        self.fire_speed = self.START_SPEED
        self.last_move = 0
        self.state_start = 0

    def displayed_score(self):
        return NUM_LEDS if self.score > NUM_LEDS else self.score

    def draw_game(self):
        self.leds.clear()
        self.leds.set(self.TARGET_LED, (0, 180, 40))
        if 0 <= self.fire_position < NUM_LEDS:
            self.leds.set(self.fire_position, (255, 255, 255))
        if self.fire_position + 1 < NUM_LEDS:
            self.leds.set(self.fire_position + 1, (255, 130, 10))
        if self.fire_position + 2 < NUM_LEDS:
            self.leds.set(self.fire_position + 2, (255, 45, 0))
        if self.fire_position + 3 < NUM_LEDS:
            self.leds.set(self.fire_position + 3, (150, 0, 0))

    def begin_round(self):
        self.fire_position = NUM_LEDS - 1
        self.last_move = time.ticks_ms()
        self.state = self.RUNNING

    def start_blast(self):
        self.state_start = time.ticks_ms()
        self.state = self.BLAST

    def catch_fireball(self):
        self.score += 1
        self.fire_speed -= self.SPEEDUP
        if self.fire_speed < self.MIN_SPEED:
            self.fire_speed = self.MIN_SPEED
        self.start_blast()

    def miss_fireball(self):
        if self.lives > 0:
            self.lives -= 1
        self.state_start = time.ticks_ms()
        self.state = self.GAME_OVER if self.lives == 0 else self.MISSED

    def render_blast(self, now):
        self.leds.clear()
        elapsed = time.ticks_diff(now, self.state_start)
        frame = elapsed // 45
        if frame > 7:
            frame = 7
        for index in range(NUM_LEDS):
            distance = abs(index - self.TARGET_LED)
            if distance <= frame:
                level = 255 - distance * 50 - frame * 18
                if level < 10:
                    level = 10
                self.leds.set(index, (level, level // 2, level // 12))

    def render_score(self):
        self.leds.clear()
        shown = self.displayed_score()
        for index in range(NUM_LEDS):
            if shown & (1 << index):
                self.leds.set(index, (0, 90, 18))

    def enter(self):
        self.score = 0
        self.lives = 3
        self.fire_speed = self.START_SPEED
        self.fire_position = NUM_LEDS - 1
        self.last_move = time.ticks_ms()
        self.state = self.RUNNING
        self.state_start = time.ticks_ms()

    def update(self, gesture):
        if self.state == self.GAME_OVER:
            if gesture == ButtonService.TAP:
                self.enter()
            return
        if self.state in (self.BLAST, self.SCORE, self.MISSED):
            return
        if (self.state == self.RUNNING and gesture == ButtonService.TAP and
                self.fire_position == self.TARGET_LED):
            self.catch_fireball()

    def render(self, now):
        if self.state == self.RUNNING:
            if time.ticks_diff(now, self.last_move) >= self.fire_speed:
                self.last_move = now
                self.fire_position -= 1
                if self.fire_position < self.TARGET_LED:
                    self.miss_fireball()
            if self.state == self.RUNNING:
                self.draw_game()
            return

        if self.state == self.BLAST:
            elapsed = time.ticks_diff(now, self.state_start)
            self.render_blast(now)
            if elapsed >= 360:
                self.state = self.SCORE
                self.state_start = time.ticks_ms()
            return

        if self.state == self.SCORE:
            self.render_score()
            if time.ticks_diff(now, self.state_start) >= 750:
                self.begin_round()
            return

        if self.state == self.MISSED:
            self.leds.clear()
            elapsed = time.ticks_diff(now, self.state_start)
            if elapsed < 70:
                self.leds.fill((150, 0, 0))
            if elapsed >= 140:
                self.begin_round()
            return

        if self.state == self.GAME_OVER:
            pulse = beat_sin8(4, 30, 180, now)
            self.leds.fill((pulse, 0, 0))
            shown = self.displayed_score()
            for index in range(NUM_LEDS):
                if shown & (1 << index):
                    self.leds.set(index, (0, 90, 18))


# ---------------------------------------------------------------------------
# Main PIE application / UI state machine
# ---------------------------------------------------------------------------
class PIE:
    UI_MODE = 0
    UI_MENU_MAIN = 1
    UI_MENU_GAMES = 2
    UI_MENU_SETTINGS = 3
    UI_BRIGHTNESS = 4
    UI_SPEED = 5
    UI_INFO = 6
    UI_IN_GAME = 7
    UI_SLEEP = 8

    COLOR_CACTUS = (0, 90, 18)
    COLOR_HOT_PINK = (255, 40, 160)
    COLOR_GAMES = (255, 90, 0)
    COLOR_SETTINGS = (0, 50, 100)

    BRIGHTNESS_VALUES = (6, 12, 20, 30, 42, 56, 72, 88, 106, 125)
    SPEED_VALUES = (40, 55, 70, 85, 100, 120, 145, 170, 200, 240)

    def __init__(self):
        self.leds = LedStrip()
        self.button_pin = Pin(BUTTON_PIN, Pin.IN)
        self.entropy_pin = Pin(ENTROPY_PIN, Pin.IN)
        self.adcs = tuple(ADC(Pin(pin)) for pin in ADC_PINS)
        self.entropy = EntropyService(self.entropy_pin, self.adcs)
        self.button = ButtonService(self.button_pin)

        self.settings = {"brightness": DEFAULT_BRIGHTNESS, "speed": DEFAULT_SPEED}
        self.mode_status = ModeStatus(self.leds, self.settings, self.entropy)
        self.mode_fire = ModeFire(self.leds, self.entropy)
        self.mode_saber = ModeSaber(self.leds, self.entropy, self.settings)
        self.mode_rainbow = ModeRainbow(self.leds, self.entropy, self.settings)
        self.main_modes = (self.mode_status, self.mode_fire, self.mode_saber, self.mode_rainbow)
        self.game = AppFireball(self.leds)

        self.main_cursor = 0
        self.games_cursor = 0
        self.settings_cursor = 0
        self.current_main_mode = 0
        self.settings_return_cursor = 0
        self.menu_last_activity = 0
        self.ui_state = self.UI_MODE
        self.bright_level = 0
        self.speed_level = 4
        self.info_page = 0
        self.sleep_wait_release = True
        self.sleep_start = 0
        self.last_frame = time.ticks_ms()

    def apply_brightness(self):
        brightness = self.settings["brightness"]
        if brightness < 6:
            brightness = 6
        self.leds.set_brightness(brightness)

    def touch_menu(self):
        self.menu_last_activity = time.ticks_ms()

    def in_any_menu(self):
        return self.ui_state in (
            self.UI_MENU_MAIN, self.UI_MENU_GAMES, self.UI_MENU_SETTINGS,
            self.UI_BRIGHTNESS, self.UI_SPEED, self.UI_INFO,
        )

    def return_to_idle(self):
        self.ui_state = self.UI_MODE
        self.current_main_mode = 0
        self.main_cursor = 0
        self.mode_status.enter()

    def render_cursor(self, index):
        if index < NUM_LEDS:
            self.leds.set(index, self.COLOR_HOT_PINK)

    def render_main_menu(self):
        self.leds.clear()
        for index in range(4):
            self.leds.set(index, self.COLOR_CACTUS)
        self.leds.set(4, self.COLOR_GAMES)
        self.leds.set(5, self.COLOR_SETTINGS)
        self.render_cursor(self.main_cursor)

    def render_games_menu(self):
        self.leds.clear()
        self.leds.set(0, (255, 100, 0))
        self.leds.set(1, (255, 0, 0))
        self.render_cursor(self.games_cursor)

    def render_settings_menu(self):
        self.leds.clear()
        self.leds.set(0, self.COLOR_SETTINGS)
        self.leds.set(1, self.COLOR_CACTUS)
        self.leds.set(2, self.COLOR_CACTUS)
        self.leds.set(3, self.COLOR_CACTUS)
        self.leds.set(4, (180, 120, 0))
        self.leds.set(5, (255, 0, 0))
        self.render_cursor(self.settings_cursor)

    def render_brightness(self):
        for index in range(NUM_LEDS):
            self.leds.set(index, self.COLOR_HOT_PINK if index <= self.bright_level else self.COLOR_CACTUS)

    def render_speed(self):
        for index in range(NUM_LEDS):
            self.leds.set(index, self.COLOR_HOT_PINK if index <= self.speed_level else self.COLOR_CACTUS)

    def render_info(self, now):
        self.leds.clear()
        if self.info_page == 0:
            self.leds.fill(self.COLOR_CACTUS)
            self.leds.set(0, self.COLOR_HOT_PINK)
        elif self.info_page == 1:
            count = (now // 1000) % (NUM_LEDS + 1)
            for index in range(NUM_LEDS):
                self.leds.set(index, self.COLOR_CACTUS if index < count else (0, 0, 0))
        else:
            self.leds.fill(self.COLOR_CACTUS)

    def enter_shutdown(self):
        self.ui_state = self.UI_SLEEP
        self.sleep_wait_release = True
        self.sleep_start = 0
        self.leds.clear()
        self.leds.set_brightness(0)
        self.leds.show()

    def update_shutdown(self):
        self.leds.clear()
        self.leds.set_brightness(0)
        self.leds.show()

        raw = self.button.read_raw()
        now = time.ticks_ms()
        if self.sleep_wait_release:
            if raw == 1:
                self.sleep_wait_release = False
            return

        if raw == 0:
            if not self.sleep_start:
                self.sleep_start = now
            if time.ticks_diff(now, self.sleep_start) >= BUTTON_HOLD_MS:
                self.sleep_start = 0
                self.apply_brightness()
                self.ui_state = self.UI_MODE
                self.current_main_mode = 0
                self.main_cursor = 0
                self.mode_status.enter()
                self.sleep_wait_release = True
        else:
            self.sleep_start = 0

    def enter_bootsel(self):
        self.leds.clear()
        self.leds.set_brightness(0)
        self.leds.show()
        time.sleep_ms(40)
        bootloader = getattr(machine, "bootloader", None)
        if bootloader is not None:
            bootloader()
            while True:
                time.sleep_ms(1000)
        # Older/non-RP2 MicroPython builds may not expose machine.bootloader().
        # Keep the UI alive and signal the unavailable operation instead of
        # silently resetting into the same firmware.
        print("PIE: machine.bootloader() is unavailable on this MicroPython build")
        self.leds.set_brightness(self.settings["brightness"])
        self.leds.fill((120, 0, 0))
        self.leds.show()
        time.sleep_ms(500)
        self.leds.clear()
        self.ui_state = self.UI_MENU_SETTINGS

    def handle_ui(self, gesture):
        if gesture == ButtonService.NONE:
            return
        if self.in_any_menu():
            self.touch_menu()

        if self.ui_state == self.UI_IN_GAME:
            if gesture == ButtonService.HOLD:
                self.ui_state = self.UI_MENU_GAMES
                self.touch_menu()
                return
            self.game.update(gesture)
            return

        if self.ui_state == self.UI_MODE:
            if (gesture == ButtonService.HOLD or
                    (gesture == ButtonService.TAP and self.current_main_mode == 0)):
                self.main_cursor = self.current_main_mode
                self.ui_state = self.UI_MENU_MAIN
                self.touch_menu()
                return
            self.main_modes[self.current_main_mode].update(gesture)
            return

        if self.ui_state == self.UI_MENU_MAIN:
            if gesture == ButtonService.TAP:
                self.main_cursor = (self.main_cursor + 1) % 6
                return
            if gesture == ButtonService.HOLD:
                if self.main_cursor == 0:
                    self.current_main_mode = 0
                    self.mode_status.enter()
                    self.ui_state = self.UI_MODE
                    return
                if self.main_cursor == 1:
                    self.current_main_mode = 1
                    self.mode_fire.enter()
                    self.ui_state = self.UI_MODE
                    return
                if self.main_cursor == 2:
                    self.current_main_mode = 2
                    self.mode_saber.enter()
                    self.ui_state = self.UI_MODE
                    return
                if self.main_cursor == 3:
                    self.current_main_mode = 3
                    self.mode_rainbow.enter()
                    self.ui_state = self.UI_MODE
                    return
                if self.main_cursor == 4:
                    self.ui_state = self.UI_MENU_GAMES
                    self.touch_menu()
                    return
                if self.main_cursor == 5:
                    self.ui_state = self.UI_MENU_SETTINGS
                    self.touch_menu()
                    return
            return

        if self.ui_state == self.UI_MENU_GAMES:
            if gesture == ButtonService.TAP:
                self.games_cursor = (self.games_cursor + 1) % 2
                return
            if gesture == ButtonService.HOLD:
                if self.games_cursor == 0:
                    self.ui_state = self.UI_MENU_MAIN
                    self.main_cursor = 4
                    self.touch_menu()
                    return
                self.game.enter()
                self.ui_state = self.UI_IN_GAME
                self.touch_menu()
                return
            return

        if self.ui_state == self.UI_MENU_SETTINGS:
            if gesture == ButtonService.TAP:
                self.settings_cursor = (self.settings_cursor + 1) % 6
                return
            if gesture == ButtonService.HOLD:
                if self.settings_cursor == 0:
                    self.ui_state = self.UI_MENU_MAIN
                    self.main_cursor = 5
                    self.touch_menu()
                    return
                if self.settings_cursor == 1:
                    self.settings_return_cursor = 1
                    best_difference = 256
                    for index in range(10):
                        difference = abs(self.BRIGHTNESS_VALUES[index] - self.settings["brightness"])
                        if difference < best_difference:
                            best_difference = difference
                            self.bright_level = index
                    self.ui_state = self.UI_BRIGHTNESS
                    self.touch_menu()
                    return
                if self.settings_cursor == 2:
                    self.settings_return_cursor = 2
                    best_difference = 256
                    for index in range(10):
                        difference = abs(self.SPEED_VALUES[index] - self.settings["speed"])
                        if difference < best_difference:
                            best_difference = difference
                            self.speed_level = index
                    self.ui_state = self.UI_SPEED
                    self.touch_menu()
                    return
                if self.settings_cursor == 3:
                    self.settings_return_cursor = 3
                    self.info_page = 0
                    self.ui_state = self.UI_INFO
                    self.touch_menu()
                    return
                if self.settings_cursor == 4:
                    self.enter_bootsel()
                    return
                if self.settings_cursor == 5:
                    self.enter_shutdown()
                    return
            return

        if self.ui_state == self.UI_BRIGHTNESS:
            if gesture == ButtonService.TAP:
                self.bright_level = (self.bright_level + 1) % 10
                self.settings["brightness"] = self.BRIGHTNESS_VALUES[self.bright_level]
                self.apply_brightness()
                self.touch_menu()
                return
            if gesture == ButtonService.HOLD:
                self.ui_state = self.UI_MENU_SETTINGS
                self.settings_cursor = self.settings_return_cursor
                self.touch_menu()
                return

        if self.ui_state == self.UI_SPEED:
            if gesture == ButtonService.TAP:
                self.speed_level = (self.speed_level + 1) % 10
                self.settings["speed"] = self.SPEED_VALUES[self.speed_level]
                self.touch_menu()
                return
            if gesture == ButtonService.HOLD:
                self.ui_state = self.UI_MENU_SETTINGS
                self.settings_cursor = self.settings_return_cursor
                self.touch_menu()
                return

        if self.ui_state == self.UI_INFO:
            if gesture == ButtonService.TAP:
                self.info_page = (self.info_page + 1) % 3
                self.touch_menu()
                return
            if gesture == ButtonService.HOLD:
                self.ui_state = self.UI_MENU_SETTINGS
                self.settings_cursor = self.settings_return_cursor
                self.touch_menu()
                return

    def render_ui(self, now):
        if self.ui_state == self.UI_MODE:
            self.main_modes[self.current_main_mode].render(now)
        elif self.ui_state == self.UI_MENU_MAIN:
            self.render_main_menu()
        elif self.ui_state == self.UI_MENU_GAMES:
            self.render_games_menu()
        elif self.ui_state == self.UI_MENU_SETTINGS:
            self.render_settings_menu()
        elif self.ui_state == self.UI_BRIGHTNESS:
            self.render_brightness()
        elif self.ui_state == self.UI_SPEED:
            self.render_speed()
        elif self.ui_state == self.UI_INFO:
            self.render_info(now)
        elif self.ui_state == self.UI_IN_GAME:
            self.game.render(now)
        elif self.ui_state == self.UI_SLEEP:
            self.leds.clear()

    def setup(self):
        self.apply_brightness()
        self.leds.clear()
        self.leds.show()
        self.entropy.begin()
        self.button.begin()

        # Startup colour sweep, matching PIE v1.8.
        for index in range(NUM_LEDS):
            self.leds.set(index, hsv_to_rgb(index * 25, 230, 210))
            self.leds.show()
            time.sleep_ms(18)
        time.sleep_ms(70)
        self.leds.clear()
        self.leds.show()

        self.current_main_mode = 0
        self.main_cursor = 0
        self.ui_state = self.UI_MODE
        self.mode_status.enter()

    def run(self):
        self.setup()
        if TRACE_BUTTON_EVENTS:
            print("PIE_READY,filter=majority5x300us+integrator,press=%dms,release_max=%dms,tap_min=%dms,hold=%dms,brightness=%d" % (
                BUTTON_PRESS_FILTER_MS, BUTTON_RELEASE_FILTER_MS,
                BUTTON_TAP_MIN_MS, BUTTON_HOLD_MS, DEFAULT_BRIGHTNESS))
        while True:
            now = time.ticks_ms()

            if self.ui_state == self.UI_SLEEP:
                self.update_shutdown()
                time.sleep_ms(5)
                continue

            self.entropy.update()

            if (self.in_any_menu() and
                    time.ticks_diff(now, self.menu_last_activity) > MENU_TIMEOUT_MS):
                self.return_to_idle()

            gesture = self.button.poll()
            if gesture != ButtonService.NONE:
                old_ui_state = self.ui_state
                old_main_cursor = self.main_cursor
                old_main_mode = self.current_main_mode
                if TRACE_BUTTON_EVENTS:
                    gesture_name = "TAP" if gesture == ButtonService.TAP else "HOLD"
                    print("PIE_GESTURE,%s,ui=%d,cursor=%d,mode=%d" % (
                        gesture_name, self.ui_state, self.main_cursor,
                        self.current_main_mode))
                self.handle_ui(gesture)
                if TRACE_BUTTON_EVENTS:
                    print("PIE_UI,%d>%d,cursor=%d>%d,mode=%d>%d" % (
                        old_ui_state, self.ui_state,
                        old_main_cursor, self.main_cursor,
                        old_main_mode, self.current_main_mode))

            if time.ticks_diff(now, self.last_frame) >= FRAME_MS:
                self.last_frame = now
                self.render_ui(now)
                self.leds.show()

            # Yield briefly rather than busy-spinning at full CPU utilization.
            time.sleep_ms(1)


def main():
    try:
        PIE().run()
    except Exception:
        # Fail dark if an exception occurs during normal execution.
        try:
            pin = Pin(LED_PIN, Pin.OUT)
            driver = neopixel.NeoPixel(pin, NUM_LEDS, bpp=3, timing=1)
            driver.fill((0, 0, 0))
            driver.write()
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
