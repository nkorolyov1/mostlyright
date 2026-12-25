"""Physics of a first year: mechanics, liquids, circuits and heat.

Every answer is a number with a unit.  Every question gives its values with three
significant figures and states the constants that its answer depends on.
"""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Any

import sympy as sp
from mpmath import mp

from ...prng import Rng
from ..base import Draft, Retry, rational, unit_template
from .tools import GRAVITY, G, Value, agree, degrees, mpf, pick, quantity, root, rounded

SUBJECT = "physics"
_AIR = "Neglect air resistance."
_g = rational(G)


def _share(rng: Rng, low: int, high: int) -> Fraction:
    """Draw a share in hundredths, which a question does not show."""
    return Fraction(rng.randint(low, high), 100)


# --------------------------------------------------------------------------
# Braking distances
# --------------------------------------------------------------------------


_UNTIL_THEN = "Until then the car keeps its speed"


def _car(rng: Rng) -> tuple[Value, Fraction, str]:
    speed = pick(rng, 450, 990, 1, 5)
    return (
        speed,
        speed.exact * Fraction(10, 36),
        f"A car travels along a straight, level road at {speed.text} km/h.",
    )


def _braking(rng: Rng) -> Draft:
    _, v, start = _car(rng)
    slowing = pick(rng, 450, 850, 2, 5)
    a = slowing.exact
    prompt = (
        f"{start} The driver brakes, and the car slows down at a constant {slowing.text} m/s² "
        "until it stops. How far, in metres, does the car travel while it brakes?"
    )
    answer = v**2 / (2 * a)

    def verify() -> str:
        agree(answer, mp.quad(lambda t: mpf(v) - mpf(a) * t, [0, mpf(v / a)]))
        return "v²/(2a) against the integral of the speed over the braking time"

    return quantity(prompt, answer, "m", verify)


def _stopping(rng: Rng) -> Draft:
    _, v, start = _car(rng)
    slowing = pick(rng, 450, 850, 2, 5)
    reaction = pick(rng, 600, 1500, 3, 50)
    a, wait = slowing.exact, reaction.exact
    prompt = (
        f"{start} The driver sees a hazard and starts to brake {reaction.text} s later. "
        f"{_UNTIL_THEN}; then it slows down at a constant {slowing.text} m/s² until it stops. "
        "How far, in metres, does the car travel from the moment the driver sees the hazard "
        "until it stops?"
    )
    answer = v * wait + v**2 / (2 * a)

    def verify() -> str:
        def speed(t: Any) -> Any:
            return mpf(v) if t < mpf(wait) else mpf(v) - mpf(a) * (t - mpf(wait))

        agree(answer, mp.quad(speed, [0, mpf(wait), mpf(wait + v / a)]))
        return "vt + v²/(2a) against the integral of the speed over the whole time"

    return quantity(prompt, answer, "m", verify)


def _obstacle(rng: Rng) -> Draft:
    _, v, start = _car(rng)
    reaction = pick(rng, 600, 1500, 3, 50)
    wait = reaction.exact
    if rng.chance(1, 2):
        slowing = pick(rng, 450, 850, 2, 5)
        a = slowing.exact
        ahead = rounded(v * wait + _share(rng, 40, 90) * v**2 / (2 * a))
        left = ahead.exact - v * wait
        if left <= 0 or v**2 - 2 * a * left <= 1:
            raise Retry  # the brakes act before the obstacle, and the car does not stop before it
        prompt = (
            f"{start} The driver sees an obstacle {ahead.text} m ahead and starts to brake "
            f"{reaction.text} s later. {_UNTIL_THEN}; then it slows down at a constant "
            f"{slowing.text} m/s². With what speed, in m/s, does the car reach the obstacle?"
        )
        answer = sp.sqrt(rational(v**2 - 2 * a * left))

        def verify() -> str:
            time = root(lambda t: mpf(v) * t - mpf(a) * t**2 / 2 - mpf(left), 0, v / a)
            agree(answer, mpf(v) - mpf(a) * time)
            return "v² − 2ad against the speed at the time when the car has covered the distance"

        return quantity(prompt, answer, "m/s", verify)
    hidden = Fraction(rng.randint(400, 850), 100)
    ahead = rounded(v * wait + v**2 / (2 * hidden))
    left = ahead.exact - v * wait
    if left <= 0:
        raise Retry  # the brakes must act before the car is at the obstacle
    prompt = (
        f"{start} The driver sees an obstacle {ahead.text} m ahead and starts to brake "
        f"{reaction.text} s later. {_UNTIL_THEN}. What constant deceleration, in m/s², brings "
        "the car to rest just as it reaches the obstacle?"
    )
    answer = v**2 / (2 * left)

    def verify_needed() -> str:
        found = root(
            lambda a: mpf(v) * mpf(wait) + mpf(v) ** 2 / (2 * a) - mpf(ahead.exact), 1, 100
        )
        agree(answer, found)
        return "v²/(2d) against the root of the stopping distance as a function of the deceleration"

    return quantity(prompt, answer, "m/s^2", verify_needed)


@unit_template(SUBJECT, "stopping_distance")
def stopping_distance(rng: Rng, level: int) -> Draft:
    """A car that brakes: its braking distance, its stopping distance, an obstacle ahead."""
    return (_braking, _stopping, _obstacle)[level - 1](rng)


# --------------------------------------------------------------------------
# Projectile motion
# --------------------------------------------------------------------------


#: A ball or a stone leaves the hand that throws it at so many m/s at most (a kick can be
#: faster), and a ball hits the wall of a question so many metres above the ground at most.
_FASTEST_THROW, _HIGHEST_HIT = 25, 20


def _launch(rng: Rng, fastest: int = 35) -> tuple[Value, Value, Any, Any]:
    speed = pick(rng, 120, 10 * fastest, 1, 5)
    angle = pick(rng, 200, 700, 1, 5)
    theta = degrees(angle)
    return speed, angle, speed.sym * sp.cos(theta), speed.sym * sp.sin(theta)


def _rise_and_fall(vy: Any, start: Any = 0) -> tuple[Any, Any]:
    """Return the time of a flight and its greatest height, as a rise and a free fall."""
    upward, g = mpf(vy), mpf(G)
    rise = upward / g
    top = mpf(start) + mp.quad(lambda t: upward - g * t, [0, rise])
    return rise + mp.sqrt(2 * top / g), top


def _level_ground(rng: Rng) -> Draft:
    speed, angle, vx, vy = _launch(rng)
    asked = rng.choice(("range", "time", "height"))
    start = (
        f"A ball is kicked from level ground with a speed of {speed.text} m/s at {angle.text}° "
        f"above the horizontal. {_AIR} {GRAVITY}"
    )
    question, answer, unit = {
        "range": (
            "How far from its starting point, in metres, does the ball land?",
            2 * vx * vy / _g,
            "m",
        ),
        "time": ("For how long, in seconds, is the ball in the air?", 2 * vy / _g, "s"),
        "height": (
            "What is the greatest height above the ground, in metres, that the ball reaches?",
            vy**2 / (2 * _g),
            "m",
        ),
    }[asked]

    def verify() -> str:
        time, top = _rise_and_fall(vy)
        agree(answer, {"range": mpf(vx) * time, "time": time, "height": top}[asked], 1e-20)
        return "the closed formula against the flight taken as a rise and a free fall"

    return quantity(f"{start} {question}", answer, unit, verify)


def _from_a_cliff(rng: Rng) -> Draft:
    speed, angle, vx, vy = _launch(rng, _FASTEST_THROW)
    height = pick(rng, 150, 600, 1, 5)
    h = height.sym
    asked = rng.choice(("time", "distance", "speed"))
    start = (
        f"A stone is thrown from the top of a cliff, {height.text} m above the sea, with a speed "
        f"of {speed.text} m/s at {angle.text}° above the horizontal. {_AIR} {GRAVITY}"
    )
    time = (vy + sp.sqrt(vy**2 + 2 * _g * h)) / _g
    question, answer, unit = {
        "time": ("After how many seconds does the stone hit the sea?", time, "s"),
        "distance": (
            "How far from the foot of the cliff, measured horizontally in metres, does the "
            "stone hit the sea?",
            vx * time,
            "m",
        ),
        "speed": (
            "With what speed, in m/s, does the stone hit the sea?",
            sp.sqrt(speed.sym**2 + 2 * _g * h),
            "m/s",
        ),
    }[asked]

    def verify() -> str:
        flight, top = _rise_and_fall(vy, h)
        fall = mp.sqrt(2 * top / mpf(G))
        found = {
            "time": flight,
            "distance": mpf(vx) * flight,
            "speed": mp.sqrt(mpf(vx) ** 2 + (mpf(G) * fall) ** 2),
        }[asked]
        agree(answer, found, 1e-20)
        return "the closed formula against the flight taken as a rise and a free fall"

    return quantity(f"{start} {question}", answer, unit, verify)


def _at_a_wall(rng: Rng) -> Draft:
    speed, angle, vx, vy = _launch(rng, _FASTEST_THROW)
    start_height = pick(rng, 100, 250, 2, 5)
    away = rounded(_share(rng, 25, 85) * 2 * vx * vy / _g)
    h, d = start_height.sym, away.sym
    theta = degrees(angle)
    hit = h + d * sp.tan(theta) - _g * d**2 / (2 * speed.sym**2 * sp.cos(theta) ** 2)
    if not mpf(h) < mpf(hit) <= _HIGHEST_HIT:
        raise Retry  # the ball reaches the wall in the air, before it lands, and not too high
    start = (
        f"A ball is thrown from a point {start_height.text} m above level ground with a speed of "
        f"{speed.text} m/s at {angle.text}° above the horizontal, towards a tall vertical wall "
        f"that stands {away.text} m away. {_AIR} {GRAVITY}"
    )
    time = d / vx
    if rng.chance(1, 2):
        prompt = f"{start} At what height above the ground, in metres, does the ball hit the wall?"

        def verify() -> str:
            agree(hit, mpf(h) + mpf(vy) * mpf(time) - mpf(G) * mpf(time) ** 2 / 2)
            return "the equation of the path against the position at the time of the hit"

        return quantity(prompt, hit, "m", verify)
    prompt = f"{start} With what speed, in m/s, does the ball hit the wall?"
    answer = sp.sqrt(vx**2 + (vy - _g * time) ** 2)

    def verify_speed() -> str:
        agree(answer, mp.sqrt(mpf(speed.sym) ** 2 - 2 * mpf(G) * (mpf(hit) - mpf(h))))
        return "the two parts of the velocity at the hit against the conservation of energy"

    return quantity(prompt, answer, "m/s", verify_speed)


@unit_template(SUBJECT, "projectile_motion")
def projectile_motion(rng: Rng, level: int) -> Draft:
    """A projectile: from level ground, from a cliff, and at a wall on its way."""
    return (_level_ground, _from_a_cliff, _at_a_wall)[level - 1](rng)


# --------------------------------------------------------------------------
# Motion on an incline
# --------------------------------------------------------------------------


def _plane(rng: Rng) -> tuple[str, Any, Any, Any, Any]:
    """Draw a rough plane: its words, the two accelerations, the angle and the friction."""
    angle = pick(rng, 200, 400, 1, 5)
    friction = pick(rng, 100, 350, 3, 5)
    theta, mu = degrees(angle), friction.sym
    if mpf(sp.tan(theta)) < mpf(mu) + mp.mpf("0.1"):
        raise Retry  # the block must slide down by a clear margin
    words = (
        f"a rough plane inclined at {angle.text}° to the horizontal. The coefficient of kinetic "
        f"friction between the block and the plane is {friction.text}."
    )
    down = _g * (sp.sin(theta) - mu * sp.cos(theta))
    up = _g * (sp.sin(theta) + mu * sp.cos(theta))
    return words, down, up, theta, mu


def _acceleration_in_level_axes(theta: Any, mu: Any, upward: bool) -> Any:
    """Return the acceleration down a rough plane from the forces along level and upright axes."""
    sign = 1 if upward else -1
    sine, cosine, friction = mp.sin(mpf(theta)), mp.cos(mpf(theta)), mpf(mu)
    forces = mp.matrix([
        [cosine, -(sine + sign * friction * cosine)],
        [-sine, -(cosine - sign * friction * sine)],
    ])
    return mp.lu_solve(forces, mp.matrix([0, -mpf(G)]))[0]


def _on_the_plane(rng: Rng) -> Draft:
    words, down, up, theta, mu = _plane(rng)
    upward = rng.chance(1, 2)
    if upward:
        prompt = (
            f"A block is sliding up {words} {GRAVITY} What is the magnitude of the block's "
            "acceleration, in m/s², while it moves up the plane?"
        )
    else:
        prompt = (
            f"A block slides down {words} {GRAVITY} What is the magnitude of the block's "
            "acceleration, in m/s²?"
        )
    answer = up if upward else down

    def verify() -> str:
        agree(answer, _acceleration_in_level_axes(theta, mu, upward))
        return "axes along the plane against forces along level and upright axes"

    return quantity(prompt, answer, "m/s^2", verify)


def _along_the_plane(rng: Rng) -> Draft:
    words, down, up, theta, mu = _plane(rng)
    asked = rng.choice(("distance", "speed", "time"))

    def per_metre() -> tuple[Any, Any]:
        """Return the work of the weight and of the friction on a kilogram along a metre."""
        return mpf(G) * mp.sin(mpf(theta)), mpf(G) * mp.cos(mpf(theta)) * mpf(mu)

    if asked == "distance":
        launch = pick(rng, 250, 800, 2, 5)
        prompt = (
            f"A block is given a speed of {launch.text} m/s up {words} {GRAVITY} How far along "
            "the plane, in metres, does the block travel before it comes to rest?"
        )
        answer = launch.sym**2 / (2 * up)

        def verify() -> str:
            energy = mpf(launch.sym) ** 2 / 2
            agree(answer, root(lambda d: energy - sum(per_metre()) * d, 1))
            return "v²/(2a) against the root of the balance of energy"

        return quantity(prompt, answer, "m", verify)
    length = pick(rng, 120, 480, 2, 5)
    start = f"A block is released from rest on {words} It slides down. {GRAVITY}"
    speed = sp.sqrt(2 * down * length.sym)
    question, answer, unit = {
        "speed": (
            f"What is its speed, in m/s, after it has slid {length.text} m along the plane?",
            speed,
            "m/s",
        ),
        "time": (
            f"How long, in seconds, does it take to slide the first {length.text} m along "
            "the plane?",
            sp.sqrt(2 * length.sym / down),
            "s",
        ),
    }[asked]

    def verify_down() -> str:
        drop, loss = per_metre()
        gained = (drop - loss) * mpf(length.sym)
        reached = root(lambda u: u**2 / 2 - gained, 0, 100)
        agree(answer, reached if asked == "speed" else 2 * mpf(length.sym) / reached)
        return "motion with constant acceleration against the balance of energy"

    return quantity(f"{start} {question}", answer, unit, verify_down)


def _up_and_back(rng: Rng) -> Draft:
    words, down, up, theta, mu = _plane(rng)
    launch = pick(rng, 250, 800, 2, 5)
    v = launch.sym
    start = (
        f"A block is given a speed of {launch.text} m/s up {words} It slides up, comes to rest "
        f"for an instant, and slides back down. {GRAVITY}"
    )
    reach = v**2 / (2 * up)
    back = v * sp.sqrt(down / up)
    returns = rng.chance(1, 2)
    if returns:
        prompt = (
            f"{start} With what speed, in m/s, does the block pass its starting point on the "
            "way down?"
        )
        answer = back
    else:
        prompt = (
            f"{start} How long, in seconds, after its start does the block pass its starting "
            "point again?"
        )
        answer = v / up + sp.sqrt(2 * reach / down)

    def verify() -> str:
        loss = mpf(G) * mp.cos(mpf(theta)) * mpf(mu)
        climb = root(
            lambda d: mpf(v) ** 2 / 2 - (mpf(G) * mp.sin(mpf(theta)) + loss) * d, mpf(reach)
        )
        speed = mp.sqrt(mpf(v) ** 2 - 4 * loss * climb)
        agree(answer, speed if returns else 2 * climb / mpf(v) + 2 * climb / speed)
        return "motion with constant accelerations against the balance of energy and mean speeds"

    return quantity(prompt, answer, "m/s" if returns else "s", verify)


@unit_template(SUBJECT, "incline_with_friction")
def incline_with_friction(rng: Rng, level: int) -> Draft:
    """A block on a rough plane: its acceleration, a slide, and the way up and back."""
    return (_on_the_plane, _along_the_plane, _up_and_back)[level - 1](rng)


# --------------------------------------------------------------------------
# Conservation of energy
# --------------------------------------------------------------------------


def _spring_or_track(rng: Rng) -> Draft:
    if rng.chance(1, 2):
        mass = pick(rng, 150, 900, 0, 10)
        stiffness = pick(rng, 150, 900, 0, 10)
        squeeze = pick(rng, 400, 1500, 2, 10)
        m, k, x = mass.sym / 1000, stiffness.sym, squeeze.sym / 100
        prompt = (
            f"A block of mass {mass.text} g is pressed against a horizontal spring of spring "
            f"constant {stiffness.text} N/m, which it compresses by {squeeze.text} cm, "
            "and is released from rest on a frictionless horizontal surface. With what speed, "
            "in m/s, does the block leave the spring?"
        )
        answer = x * sp.sqrt(k / m)

        def verify() -> str:
            stiff = mpf(k)
            work = mp.quad(lambda s: stiff * s, [0, mpf(x)])
            agree(answer, mp.sqrt(2 * work / mpf(m)))
            return "x·√(k/m) against the work of the spring as an integral of its force"

        return quantity(prompt, answer, "m/s", verify)
    high = pick(rng, 120, 400, 1, 5)
    low = pick(rng, 20, 100, 1, 5)
    speed = pick(rng, 200, 900, 2, 10)
    prompt = (
        f"A roller-coaster car passes a point {high.text} m above the ground with a speed of "
        f"{speed.text} m/s and rolls on along a frictionless track. Treat the car as a "
        f"particle. {GRAVITY} What is the car's speed, in m/s, at a point {low.text} m above "
        "the ground?"
    )
    answer = sp.sqrt(speed.sym**2 + 2 * _g * (high.sym - low.sym))

    def verify_track() -> str:
        before = mpf(speed.sym) ** 2 / 2 + mpf(G) * mpf(high.sym)
        agree(answer, root(lambda u: u**2 / 2 + mpf(G) * mpf(low.sym) - before, 0, 200))
        return "√(v² + 2gΔh) against the root of the balance of energy"

    return quantity(prompt, answer, "m/s", verify_track)


_SMOOTH_JOIN = "The slope joins the floor smoothly, so that no speed is lost there."


def _still_moving(height: Any, friction: Any, strip: Value) -> None:
    """Require a block from a slope to cross a rough stretch of floor with speed to spare.

    Raises:
        Retry: the friction takes nine tenths of its energy or more.
    """
    if mpf(friction * strip.sym) >= mpf(height) * 9 / 10:
        raise Retry


def _slope_and_floor(rng: Rng) -> Draft:
    height = pick(rng, 80, 300, 2, 5)
    friction = pick(rng, 150, 450, 3, 5)
    h, mu = height.sym, friction.sym
    floor = (
        f"a frictionless slope, {height.text} m above a horizontal floor. {_SMOOTH_JOIN} The "
        "block slides on across the floor, where the coefficient of kinetic friction between "
        f"the block and the floor is {friction.text}. {GRAVITY}"
    )
    if rng.chance(1, 2):
        strip = rounded(_share(rng, 30, 80) * h / mu)
        _still_moving(h, mu, strip)
        prompt = (
            f"A block starts from rest at the top of {floor} What is the block's speed, in m/s, "
            f"after it has slid {strip.text} m across the floor?"
        )
        answer = sp.sqrt(2 * _g * (h - mu * strip.sym))

        def verify() -> str:
            bottom = mp.sqrt(2 * mpf(G) * mpf(h))
            agree(answer, mp.sqrt(bottom**2 - 2 * mpf(mu) * mpf(G) * mpf(strip.sym)))
            return "one balance of energy against the speed at the bottom and a constant slowing"

        return quantity(prompt, answer, "m/s", verify)
    speed = pick(rng, 100, 500, 2, 10)
    prompt = (
        f"A block passes the top of {floor} At the top its speed is {speed.text} m/s. How far "
        "across the floor, in metres, does the block slide before it stops?"
    )
    answer = (speed.sym**2 / 2 + _g * h) / (mu * _g)

    def verify_distance() -> str:
        bottom = mp.sqrt(mpf(speed.sym) ** 2 + 2 * mpf(G) * mpf(h))
        agree(answer, bottom**2 / (2 * mpf(mu) * mpf(G)))
        return "one balance of energy against the speed at the bottom and a constant slowing"

    return quantity(prompt, answer, "m", verify_distance)


def _spring_at_the_end(rng: Rng) -> Draft:
    mass = pick(rng, 150, 900, 0, 10)
    stiffness = pick(rng, 150, 900, 0, 10)
    friction = pick(rng, 150, 450, 3, 5)
    m, k, mu = mass.sym / 1000, stiffness.sym, friction.sym
    if rng.chance(1, 2):
        height = pick(rng, 80, 300, 2, 5)
        h = height.sym
        strip = rounded(_share(rng, 20, 70) * h / mu)
        _still_moving(h, mu, strip)
        prompt = (
            f"A block of mass {mass.text} g starts from rest at the top of a frictionless slope, "
            f"{height.text} m above a horizontal floor. {_SMOOTH_JOIN} On the floor the block "
            f"first crosses a rough strip {strip.text} m long, where the coefficient of kinetic "
            f"friction is {friction.text}, and then runs over a frictionless part into a "
            f"horizontal spring of spring constant {stiffness.text} N/m. {GRAVITY} By how much, "
            "in cm, is the spring compressed at most?"
        )
        answer = 100 * sp.sqrt(2 * m * _g * (h - mu * strip.sym) / k)

        def verify() -> str:
            bottom = mp.sqrt(2 * mpf(G) * mpf(h))
            after = mp.sqrt(bottom**2 - 2 * mpf(mu) * mpf(G) * mpf(strip.sym))
            agree(answer, 100 * after * mp.sqrt(mpf(m) / mpf(k)))
            return "one balance of energy against the speeds after the slope and after the strip"

        return quantity(prompt, answer, "cm", verify)
    angle = pick(rng, 200, 400, 1, 5)
    squeeze = pick(rng, 400, 1500, 2, 10)
    theta, x = degrees(angle), squeeze.sym / 100
    slowing = _g * (sp.sin(theta) + mu * sp.cos(theta))
    answer = k * x**2 / (2 * m * slowing)
    if mpf(answer) < 1.2 * mpf(x):
        raise Retry  # the block must leave the spring
    prompt = (
        f"A block of mass {mass.text} g rests against a spring of spring constant "
        f"{stiffness.text} N/m at the bottom of a rough plane inclined at {angle.text}° to the "
        f"horizontal. The spring lies along the plane and is compressed by {squeeze.text} cm; the "
        "block is not attached to it. The coefficient of kinetic friction between the block and "
        f"the plane is {friction.text}. The block is released from rest. {GRAVITY} How far along "
        "the plane, in metres, does the block travel from its point of release before it first "
        "comes to rest?"
    )

    def verify_plane() -> str:
        leaving = mpf(k) * mpf(x) ** 2 / mpf(m) - 2 * mpf(slowing) * mpf(x)
        agree(answer, mpf(x) + leaving / (2 * mpf(slowing)))
        return "one balance of energy against the speed on leaving the spring and a slowing"

    return quantity(prompt, answer, "m", verify_plane)


@unit_template(SUBJECT, "energy_conservation")
def energy_conservation(rng: Rng, level: int) -> Draft:
    """Energy that is kept or lost to friction: a spring, a track, a rough floor, a rough plane."""
    return (_spring_or_track, _slope_and_floor, _spring_at_the_end)[level - 1](rng)


# --------------------------------------------------------------------------
# Collisions
# --------------------------------------------------------------------------


def _carts(rng: Rng) -> tuple[str, Fraction, Fraction, Fraction, Fraction]:
    """Draw two carts that stick together: the words, the masses and the velocities."""
    first = pick(rng, 120, 480, 2, 5)
    second = pick(rng, 120, 480, 2, 5)
    speed = pick(rng, 200, 900, 2, 10)
    kind = rng.choice(("rest", "same", "opposite"))
    other = Fraction(0)
    if kind == "rest":
        words = "which is at rest"
    elif kind == "same":
        slower = pick(rng, 50, 150, 2, 10)
        if slower.exact >= speed.exact:
            raise Retry  # cart A must catch up with cart B
        other, words = slower.exact, f"which moves in the same direction at {slower.text} m/s"
    else:
        coming = pick(rng, 100, 600, 2, 10)
        other, words = -coming.exact, f"which moves towards it at {coming.text} m/s"
    total = first.exact * speed.exact + second.exact * other
    if abs(total) < (first.exact * speed.exact + second.exact * abs(other)) / 10:
        raise Retry  # the carts must move on with a clear speed
    start = (
        "Two carts move on a straight, frictionless track. Cart A, of mass "
        f"{first.text} kg, moves at {speed.text} m/s and runs into cart B, of mass "
        f"{second.text} kg, {words}. The carts stick together."
    )
    return start, first.exact, speed.exact, second.exact, other


def _common_speed(rng: Rng) -> Draft:
    start, m1, v1, m2, v2 = _carts(rng)
    answer = abs(m1 * v1 + m2 * v2) / (m1 + m2)

    def verify() -> str:
        found = root(lambda u: mpf(m1) * (u - mpf(v1)) + mpf(m2) * (u - mpf(v2)), 1)
        agree(answer, abs(found))
        return "the momentum divided by the mass against the root of the balance of impulses"

    prompt = f"{start} What is their common speed, in m/s, after the collision?"
    return quantity(prompt, answer, "m/s", verify)


def _energy_lost(rng: Rng) -> Draft:
    start, m1, v1, m2, v2 = _carts(rng)
    after = (m1 * v1 + m2 * v2) / (m1 + m2)
    answer = (m1 * v1**2 + m2 * v2**2 - (m1 + m2) * after**2) / 2

    def verify() -> str:
        agree(answer, m1 * m2 / (m1 + m2) * (v1 - v2) ** 2 / 2)
        return "the kinetic energies before and after against ½ of the reduced mass times v²"

    prompt = f"{start} How much kinetic energy, in joules, is lost in the collision?"
    return quantity(prompt, answer, "J", verify)


#: A block on a string rises by so many centimetres at most, and one on a table slides so
#: many metres at most: what a laboratory has room for.
_HIGHEST_RISE, _LONGEST_SLIDE = 30, 2


def _bullet_and_block(rng: Rng) -> Draft:
    bullet = pick(rng, 800, 2000, 2, 10)
    block = pick(rng, 150, 500, 2, 5)
    speed = pick(rng, 250, 600, 0, 10)
    m, big, v = bullet.sym / 1000, block.sym, speed.sym
    after = m * v / (m + big)
    hangs = (
        f"a wooden block of mass {block.text} kg that hangs at rest on a long string, and stays "
        "in it."
    )
    asked = rng.choice(("rise", "slide", "speed"))
    if asked == "rise":
        prompt = (
            f"A bullet of mass {bullet.text} g, moving horizontally at {speed.text} m/s, hits "
            f"{hangs} {GRAVITY} How high, in cm, does the block rise above its starting position?"
        )
        answer = 100 * after**2 / (2 * _g)
        if mpf(answer) > _HIGHEST_RISE:
            raise Retry

        def verify() -> str:
            agree(answer, 100 * root(lambda h: mpf(after) ** 2 / 2 - mpf(G) * h, 0.1))
            return "v²/(2g) after the hit against the root of the balance of energy"

        return quantity(prompt, answer, "cm", verify)
    if asked == "slide":
        friction = pick(rng, 200, 600, 3, 10)
        prompt = (
            f"A bullet of mass {bullet.text} g, moving horizontally at {speed.text} m/s, hits a "
            f"wooden block of mass {block.text} kg that lies at rest on a horizontal table, and "
            "stays in it. The coefficient of kinetic friction between the block and the table is "
            f"{friction.text}. {GRAVITY} How far, in metres, does the block slide before it stops?"
        )
        answer = after**2 / (2 * friction.sym * _g)
        if mpf(answer) > _LONGEST_SLIDE:
            raise Retry

        def verify_slide() -> str:
            slowing = mpf(friction.sym) * mpf(G)
            agree(answer, root(lambda d: mpf(after) ** 2 / 2 - slowing * d, 1))
            return "v²/(2μg) after the hit against the root of the balance of energy"

        return quantity(prompt, answer, "m", verify_slide)
    rise = rounded(100 * after**2 / (2 * _g))
    if rise.exact > _HIGHEST_RISE:
        raise Retry
    prompt = (
        f"A bullet of mass {bullet.text} g, moving horizontally, hits {hangs} The block rises "
        f"{rise.text} cm above its starting position. {GRAVITY} What was the speed of the bullet, "
        "in m/s, just before it hit the block?"
    )
    answer = (m + big) / m * sp.sqrt(2 * _g * rise.sym / 100)

    def verify_speed() -> str:
        common = mpf(m) * mpf(answer) / (mpf(m) + mpf(big))
        agree(rise.sym, 100 * common**2 / (2 * mpf(G)))
        return "the speed from the rise against the rise that this speed gives"

    return quantity(prompt, answer, "m/s", verify_speed)


@unit_template(SUBJECT, "inelastic_collision")
def inelastic_collision(rng: Rng, level: int) -> Draft:
    """Bodies that stick together: the common speed, the energy lost, a bullet in a block."""
    return (_common_speed, _energy_lost, _bullet_and_block)[level - 1](rng)


# --------------------------------------------------------------------------
# Circular motion
# --------------------------------------------------------------------------


def _flat_curve(rng: Rng) -> Draft:
    friction = pick(rng, 300, 900, 3, 10)
    mu = friction.sym
    grip = f"The coefficient of static friction between the tyres and the road is {friction.text}."
    if rng.chance(1, 2):
        radius = pick(rng, 350, 990, 1, 5)
        prompt = (
            f"A car takes a flat, horizontal curve of radius {radius.text} m. {grip} {GRAVITY} "
            "What is the greatest speed, in m/s, at which the car can take the curve without "
            "sliding?"
        )
        answer = sp.sqrt(mu * _g * radius.sym)

        def verify() -> str:
            agree(answer, root(lambda u: mpf(mu) * mpf(G) - u**2 / mpf(radius.sym), 0, 200))
            return "√(μgr) against the root of the equation of the forces"

        return quantity(prompt, answer, "m/s", verify)
    speed = pick(rng, 450, 990, 1, 5)
    v = speed.sym * sp.Rational(10, 36)
    prompt = (
        f"A car travels at {speed.text} km/h on a flat, horizontal road. {grip} {GRAVITY} What "
        "is the radius, in metres, of the tightest curve that the car can take at this speed "
        "without sliding?"
    )
    answer = v**2 / (mu * _g)

    def verify_radius() -> str:
        agree(answer, root(lambda r: mpf(mu) * mpf(G) - mpf(v) ** 2 / r, 1, 10000))
        return "v²/(μg) against the root of the equation of the forces"

    return quantity(prompt, answer, "m", verify_radius)


def _vertical_circle(rng: Rng) -> Draft:
    asked = rng.choice(("lowest", "highest", "hill"))
    if asked == "hill":
        mass = pick(rng, 800, 995, 0, 5)
        radius = pick(rng, 400, 990, 1, 5)
        speed = pick(rng, 360, 720, 1, 5)
        m, r, v = mass.sym, radius.sym, speed.sym * sp.Rational(10, 36)
        answer = m * (_g - v**2 / r)
        if mpf(answer) < mpf(m * _g) / 10:
            raise Retry  # the car must stay on the road by a clear margin
        prompt = (
            f"A car of mass {mass.text} kg drives at {speed.text} km/h over the top of a hill, "
            f"where the road is an arc of a vertical circle of radius {radius.text} m. {GRAVITY} "
            "With what force, in newtons, does the road push up on the car at the top of the hill?"
        )
        pull = -1
    else:
        mass = pick(rng, 150, 600, 0, 10)
        radius = pick(rng, 600, 1500, 3, 50)
        speed = pick(rng, 300, 800, 2, 10)
        m, r, v = mass.sym / 1000, radius.sym, speed.sym
        pull = 1 if asked == "lowest" else -1
        answer = m * (v**2 / r + pull * _g)
        if mpf(answer) < mpf(m * _g) / 5:
            raise Retry  # the string must stay taut by a clear margin
        prompt = (
            f"A ball of mass {mass.text} g on a string moves in a vertical circle of radius "
            f"{radius.text} m. At the {asked} point of the circle its speed is {speed.text} m/s. "
            f"{GRAVITY} What is the tension in the string, in newtons, at that point?"
        )

    def verify() -> str:
        weight, needed = mpf(m) * mpf(G), mpf(m) * mpf(v) ** 2 / mpf(r)
        if asked == "hill":
            found = root(lambda force: weight - force - needed, weight)
        else:
            found = root(lambda force: force - pull * weight - needed, weight)
        agree(answer, found)
        return "m(v²/r ± g) against the root of the equation of the forces towards the centre"

    return quantity(prompt, answer, "N", verify)


def _banked_curve(rng: Rng) -> Draft:
    radius = pick(rng, 400, 990, 1, 5)
    angle = pick(rng, 100, 300, 1, 5)
    friction = pick(rng, 100, 400, 3, 10)
    theta, mu, r = degrees(angle), friction.sym, radius.sym
    fastest = rng.chance(1, 2)
    sign = 1 if fastest else -1
    if not fastest and mpf(sp.tan(theta)) < mpf(mu) + mp.mpf("0.05"):
        raise Retry  # without a least speed there is nothing to ask
    start = (
        f"A curve of radius {radius.text} m is banked at {angle.text}° to the horizontal. The "
        f"coefficient of static friction between the tyres and the road is {friction.text}. "
        f"{GRAVITY}"
    )
    question = (
        "What is the greatest speed, in m/s, at which a car can take the curve without sliding "
        "up the bank?"
        if fastest
        else "What is the smallest speed, in m/s, at which a car can take the curve without "
        "sliding down the bank?"
    )
    answer = sp.sqrt(
        r
        * _g
        * (sp.sin(theta) + sign * mu * sp.cos(theta))
        / (sp.cos(theta) - sign * mu * sp.sin(theta))
    )

    def verify() -> str:
        sine, cosine, grip = mp.sin(mpf(theta)), mp.cos(mpf(theta)), sign * mpf(mu)
        # The unknowns are the push of the road and the acceleration towards the centre.
        forces = mp.matrix([[cosine - grip * sine, 0], [sine + grip * cosine, -1]])
        inward = mp.lu_solve(forces, mp.matrix([mpf(G), 0]))[1]
        agree(answer, mp.sqrt(inward * mpf(r)))
        return "the closed formula against the two equations of the forces solved as a system"

    return quantity(f"{start} {question}", answer, "m/s", verify)


@unit_template(SUBJECT, "circular_motion")
def circular_motion(rng: Rng, level: int) -> Draft:
    """Motion in a circle: a flat curve, a vertical circle, a banked curve with friction."""
    return (_flat_curve, _vertical_circle, _banked_curve)[level - 1](rng)


# --------------------------------------------------------------------------
# Oscillations
# --------------------------------------------------------------------------


def _period(ratio: Any) -> Any:
    """Return the period of an oscillation with x'' + ratio·x = 0, from a quarter of a swing."""
    quarter = mp.quad(lambda s: 1 / mp.sqrt(1 - s * s), [0, 1])
    return 4 * quarter / mp.sqrt(mpf(ratio))


def _simple_period(rng: Rng) -> Draft:
    if rng.chance(1, 2):
        mass = pick(rng, 100, 800, 0, 10)
        stiffness = pick(rng, 200, 900, 1, 5)
        ratio = stiffness.sym / (mass.sym / 1000)
        prompt = (
            f"A block of mass {mass.text} g hangs on a spring of spring constant "
            f"{stiffness.text} N/m and oscillates up and down. What is the period of the "
            "oscillations, in seconds?"
        )
    else:
        length = pick(rng, 250, 990, 1)
        ratio = _g / (length.sym / 100)
        prompt = (
            f"A simple pendulum is {length.text} cm long and swings through small angles. "
            f"{GRAVITY} What is its period, in seconds?"
        )
    answer = 2 * sp.pi / sp.sqrt(ratio)

    def verify() -> str:
        agree(answer, _period(ratio), 1e-15)
        return "2π/ω against four times the time of a quarter swing, found as an integral"

    return quantity(prompt, answer, "s", verify)


def _from_the_period(rng: Rng) -> Draft:
    asked = rng.choice(("constant", "length", "sag"))
    if asked == "sag":
        stretch = pick(rng, 200, 990, 2)
        ratio = _g / (stretch.sym / 100)
        prompt = (
            f"When a block is hung on a spring, the spring stretches by {stretch.text} cm before "
            f"the block rests in equilibrium. {GRAVITY} What is the period, in seconds, of the "
            "block's vertical oscillations on this spring?"
        )
        answer = 2 * sp.pi / sp.sqrt(ratio)

        def verify() -> str:
            agree(answer, _period(ratio), 1e-15)
            return "2π√(x/g) against four times the time of a quarter swing, found as an integral"

        return quantity(prompt, answer, "s", verify)
    count = rng.choice((10, 20, 25))
    if asked == "constant":
        mass = pick(rng, 100, 800, 0, 10)
        time = pick(rng, 4 * count, 15 * count, 1)
        period = time.sym / count
        prompt = (
            f"A block of mass {mass.text} g on a spring makes {count} complete oscillations in "
            f"{time.text} s. What is the spring constant, in N/m?"
        )
        answer = 4 * sp.pi**2 * (mass.sym / 1000) / period**2
        ratio = answer / (mass.sym / 1000)
        unit = "N/m"
    else:
        time = pick(rng, 10 * count, 25 * count, 1)
        period = time.sym / count
        prompt = (
            f"A simple pendulum that swings through small angles makes {count} complete "
            f"oscillations in {time.text} s. {GRAVITY} How long is the pendulum, in metres?"
        )
        answer = _g * period**2 / (4 * sp.pi**2)
        ratio = _g / answer
        unit = "m"

    def verify_back() -> str:
        agree(period, _period(ratio), 1e-15)
        return "the formula solved for the unknown against the period that the answer gives"

    return quantity(prompt, answer, unit, verify_back)


def _during_a_swing(rng: Rng) -> Draft:
    mass = pick(rng, 100, 800, 0, 10)
    stiffness = pick(rng, 200, 900, 1, 5)
    amplitude = pick(rng, 300, 990, 2, 5)
    place = rounded(_share(rng, 20, 90) * amplitude.sym)
    if place.exact >= amplitude.exact:
        raise Retry  # the block never is farther out than its amplitude
    omega = sp.sqrt(stiffness.sym / (mass.sym / 1000))
    size, x = amplitude.sym / 100, place.sym / 100
    start = (
        f"A block of mass {mass.text} g on a spring of spring constant {stiffness.text} N/m "
        f"oscillates on a frictionless horizontal surface with an amplitude of {amplitude.text} cm."
    )
    reach = sp.asin(x / size) / omega
    if rng.chance(1, 2):
        prompt = (
            f"{start} What is the block's speed, in m/s, when it is {place.text} cm from its "
            "equilibrium position?"
        )
        answer = omega * sp.sqrt(size**2 - x**2)

        def verify() -> str:
            agree(answer, mpf(size) * mpf(omega) * mp.cos(mpf(omega) * mpf(reach)))
            return "the conservation of energy against the derivative of A·sin(ωt)"

        return quantity(prompt, answer, "m/s", verify)
    prompt = (
        f"{start} At a certain instant the block passes through its equilibrium position. How "
        f"long, in seconds, does it take from that instant to first reach a point {place.text} cm "
        "from the equilibrium position?"
    )

    def verify_time() -> str:
        quarter = mp.pi / (2 * mpf(omega))
        found = root(lambda t: mpf(size) * mp.sin(mpf(omega) * t) - mpf(x), 0, quarter)
        agree(reach, found)
        return "arcsin(x/A)/ω against the root of A·sin(ωt) = x"

    return quantity(prompt, reach, "s", verify_time)


@unit_template(SUBJECT, "oscillation_period")
def oscillation_period(rng: Rng, level: int) -> Draft:
    """Oscillations of a spring and a pendulum: the period, what gives it, and a swing in detail."""
    return (_simple_period, _from_the_period, _during_a_swing)[level - 1](rng)


# --------------------------------------------------------------------------
# Pressure in a liquid
# --------------------------------------------------------------------------

_LIQUIDS = (("water", "1.00"), ("sea water", "1.03"), ("glycerine", "1.26"), ("ethanol", "0.789"))


def _liquid(rng: Rng) -> tuple[str, Any]:
    """Draw a liquid: its words with the density, and the density in kg/m³."""
    name, density = rng.choice(_LIQUIDS)
    return f"{name} of density {density} g/cm³", sp.Rational(density) * 1000


def _air(rng: Rng) -> Value:
    return pick(rng, 98, 103, 0)


def _at_a_depth(rng: Rng) -> Draft:
    absolute = rng.chance(1, 2)
    if absolute:
        # Deep enough for the liquid to count as much as the air above it.
        place, text = rng.choice((("a lake", "1.00"), ("the sea", "1.03")))
        density = sp.Rational(text) * 1000
        depth = pick(rng, 100, 900, 1, 5)
        air = _air(rng)
        prompt = (
            f"The water of {place} has a density of {text} g/cm³, and the atmospheric pressure "
            f"at its surface is {air.text} kPa. {GRAVITY} What is the absolute pressure, in kPa, "
            f"at a depth of {depth.text} m?"
        )
        above = air.sym
    else:
        words, density = _liquid(rng)
        depth = pick(rng, 50, 990, 2, 5)
        prompt = (
            f"An open tank holds {words}. {GRAVITY} By how much, in kPa, is the pressure at a "
            f"depth of {depth.text} m below the surface greater than the pressure at the surface?"
        )
        above = sp.Integer(0)
    answer = density * _g * depth.sym / 1000 + above

    def verify() -> str:
        heavy = mpf(density) * mpf(G)
        weight = mp.quad(lambda _: heavy, [0, mpf(depth.sym)]) / 1000
        agree(answer, weight + mpf(above))
        return "ρgh against the weight of the liquid above a square metre, as an integral"

    return quantity(prompt, answer, "kPa", verify)


def _layers_and_columns(rng: Rng) -> Draft:
    asked = rng.choice(("layers", "depth", "column"))
    if asked == "layers":
        oil = pick(rng, 800, 920, 3, 5)
        thick = pick(rng, 100, 800, 1, 5)
        below = pick(rng, 100, 900, 1, 5)
        prompt = (
            "An open tank holds water of density 1.00 g/cm³ with a layer of oil of density "
            f"{oil.text} g/cm³, {thick.text} cm thick, floating on it. {GRAVITY} By how much, in "
            f"kPa, is the pressure at a point {below.text} cm below the boundary between the oil "
            "and the water greater than the atmospheric pressure at the surface of the oil?"
        )
        answer = _g * (oil.sym * thick.sym + below.sym) / 100

        def verify() -> str:
            edge, light, g = mpf(thick.sym) / 100, mpf(oil.sym), mpf(G)
            weight = mp.quad(
                lambda y: (light if y < edge else 1) * 1000 * g,
                [0, edge, edge + mpf(below.sym) / 100],
            )
            agree(answer, weight / 1000)
            return "the sum of ρgh of the two layers against an integral over the depth"

        return quantity(prompt, answer, "kPa", verify)
    air = _air(rng)
    if asked == "depth":
        words, density = _liquid(rng)
        pressure = rounded(air.sym + density * _g * rng.randint(30, 400) / 10000)
        prompt = (
            f"An open reservoir holds {words}. The atmospheric pressure is {air.text} kPa. "
            f"{GRAVITY} At what depth below the surface, in metres, is the absolute pressure "
            f"{pressure.text} kPa?"
        )
        answer = (pressure.sym - air.sym) * 1000 / (density * _g)
        if mpf(answer) < 1:
            raise Retry

        def verify_depth() -> str:
            found = root(
                lambda h: mpf(air.sym) + mpf(density) * mpf(G) * h / 1000 - mpf(pressure.sym), 5
            )
            agree(answer, found)
            return "(p − p₀)/(ρg) against the root of the pressure as a function of the depth"

        return quantity(prompt, answer, "m", verify_depth)
    excess = pick(rng, 100, 600, 1, 5)
    prompt = (
        f"The pressure of a gas in a vessel is {excess.text} kPa above the atmospheric pressure. "
        f"A tube of mercury, of density 13.6 g/cm³, connects the vessel with the open air. "
        f"{GRAVITY} What difference in height, in mm, between the two mercury levels balances "
        "this excess pressure?"
    )
    answer = excess.sym * 1000 / (13600 * _g) * 1000

    def verify_column() -> str:
        found = root(lambda h: 13600 * mpf(G) * h / 1000 - mpf(excess.sym) * 1000, 100)
        agree(answer, found)
        return "Δp/(ρg) against the root of the weight of the column"

    return quantity(prompt, answer, "mm", verify_column)


def _force_of_a_liquid(rng: Rng) -> Draft:
    if rng.chance(1, 2):
        depth = pick(rng, 200, 990, 1, 5)
        width = pick(rng, 500, 990, 1, 5)
        prompt = (
            f"A flat, horizontal, circular hatch on top of a submarine is {width.text} cm in "
            f"diameter and lies {depth.text} m below the surface of the sea. The density of sea "
            "water is 1.03 g/cm³. The air inside the submarine is at atmospheric pressure, the "
            f"same as at the surface of the sea. {GRAVITY} What is the magnitude, in kN, of the "
            "net force that the water outside and the air inside together exert on the hatch?"
        )
        area = sp.pi * (width.sym / 100) ** 2 / 4
        answer = 1030 * _g * depth.sym * area / 1000

        def verify() -> str:
            volume = mp.pi * (mpf(width.sym) / 200) ** 2 * mpf(depth.sym)
            agree(answer, 1030 * volume * mpf(G) / 1000)
            return "the pressure times the area against the weight of the water above the hatch"

        return quantity(prompt, answer, "kN", verify)
    wide = pick(rng, 100, 400, 2, 5)
    tall = pick(rng, 100, 300, 2, 5)
    top = pick(rng, 100, 900, 2, 10)
    prompt = (
        f"A vertical rectangular gate in the wall of a reservoir is {wide.text} m wide and "
        f"{tall.text} m high. Its upper edge lies {top.text} m below the surface of the water, "
        "of density 1.00 g/cm³. The same atmospheric pressure acts on the surface of the water "
        f"and on the dry side of the gate. {GRAVITY} What net force, in kN, acts on the gate?"
    )
    answer = 1000 * _g * wide.sym * tall.sym * (top.sym + tall.sym / 2) / 1000

    def verify_gate() -> str:
        per_metre = 1000 * mpf(G) * mpf(wide.sym)
        found = mp.quad(lambda y: per_metre * y, [mpf(top.sym), mpf(top.sym + tall.sym)])
        agree(answer, found / 1000)
        return "the pressure at the middle of the gate times its area against an integral"

    return quantity(prompt, answer, "kN", verify_gate)


@unit_template(SUBJECT, "hydrostatic_pressure")
def hydrostatic_pressure(rng: Rng, level: int) -> Draft:
    """Pressure in a liquid at rest: at a depth, under two layers, and as a force on a wall."""
    return (_at_a_depth, _layers_and_columns, _force_of_a_liquid)[level - 1](rng)


# --------------------------------------------------------------------------
# Resistor circuits
# --------------------------------------------------------------------------


def _circuit(rng: Rng, places: int, inner: bool = False) -> tuple[str, Any, Any, Any, Any, Any]:
    """Draw a battery with a resistor in series with a parallel pair.

    The internal resistance of a battery that has one is 3% to 12% of the resistance
    outside it, and 0.500 Ω to 5.00 Ω: an answer that leaves it out is clearly wrong.
    """
    emf = pick(rng, 60, 240, 1, 5)
    first, second, third = (pick(rng, 100, 990, places, 10) for _ in range(3))
    inside = None
    if inner:
        outside = first.exact + second.exact * third.exact / (second.exact + third.exact)
        # In steps of 0.05 Ω.
        low, high = math.ceil(outside * 3 / 5), math.floor(outside * 12 / 5)
        inside = pick(rng, 5 * max(10, low), 5 * min(100, high), 2, 5)
    source = (
        "negligible internal resistance"
        if inside is None
        else f"internal resistance {inside.text} Ω"
    )
    words = (
        f"A battery of EMF {emf.text} V and {source} is connected to three resistors: "
        f"R₁ = {first.text} Ω is in series with the parallel combination of R₂ = {second.text} Ω "
        f"and R₃ = {third.text} Ω."
    )
    series = first.sym + (inside.sym if inside is not None else 0)
    return words, emf.sym, first.sym, second.sym, third.sym, series


def _pair_voltage(emf: Any, series: Any, second: Any, third: Any) -> Any:
    """Return the voltage across the parallel pair from the currents at its node."""
    return root(
        lambda u: (mpf(emf) - u) / mpf(series) - u / mpf(second) - u / mpf(third), mpf(emf) / 2
    )


def _whole_circuit(rng: Rng) -> Draft:
    words, emf, first, second, third, series = _circuit(rng, 0)
    current = emf / (series + second * third / (second + third))
    through = rng.chance(1, 2)
    question, answer, unit = (
        ("What is the current through the battery, in mA?", 1000 * current, "mA")
        if through
        else ("What is the voltage across R₁, in volts?", current * first, "V")
    )

    def verify() -> str:
        across = _pair_voltage(emf, series, second, third)
        found = (mpf(emf) - across) / mpf(series)
        agree(answer, 1000 * found if through else found * mpf(first))
        return "the series and parallel rules against the currents at the node of the pair"

    return quantity(f"{words} {question}", answer, unit, verify)


def _one_resistor(rng: Rng) -> Draft:
    words, emf, first, second, third, series = _circuit(rng, 0)
    pair = second * third / (second + third)
    current = emf / (series + pair)
    asked = rng.choice(("branch", "pair", "power"))
    question, answer, unit = {
        "branch": (
            "What is the current through R₂, in mA?",
            1000 * current * third / (second + third),
            "mA",
        ),
        "pair": ("What is the voltage across R₃, in volts?", current * pair, "V"),
        "power": ("What power, in mW, is dissipated in R₁?", 1000 * current**2 * first, "mW"),
    }[asked]

    def verify() -> str:
        across = _pair_voltage(emf, series, second, third)
        found = {
            "branch": 1000 * across / mpf(second),
            "pair": across,
            "power": 1000 * (mpf(emf) - across) ** 2 / mpf(first),
        }[asked]
        agree(answer, found)
        return "the series and parallel rules against the currents at the node of the pair"

    return quantity(f"{words} {question}", answer, unit, verify)


def _real_battery(rng: Rng) -> Draft:
    words, emf, first, second, third, series = _circuit(rng, 1, inner=True)
    pair = second * third / (second + third)
    current = emf / (series + pair)
    asked = rng.choice(("power", "terminal", "energy"))
    minutes = pick(rng, 100, 900, 2, 10)
    question, answer, unit = {
        "power": ("What power, in watts, is dissipated in R₃?", (current * pair) ** 2 / third, "W"),
        "terminal": (
            "What is the voltage between the terminals of the battery, in volts?",
            emf - current * (series - first),
            "V",
        ),
        "energy": (
            f"How much energy, in joules, is dissipated in R₂ in {minutes.text} min?",
            (current * pair) ** 2 / second * 60 * minutes.sym,
            "J",
        ),
    }[asked]

    def verify() -> str:
        across = _pair_voltage(emf, series, second, third)
        flow = (mpf(emf) - across) / mpf(series)
        found = {
            "power": across**2 / mpf(third),
            "terminal": across + flow * mpf(first),
            "energy": across**2 / mpf(second) * 60 * mpf(minutes.sym),
        }[asked]
        agree(answer, found)
        return "the series and parallel rules against the currents at the node of the pair"

    return quantity(f"{words} {question}", answer, unit, verify)


@unit_template(SUBJECT, "resistor_circuit")
def resistor_circuit(rng: Rng, level: int) -> Draft:
    """A resistor in series with a parallel pair: the circuit, one resistor, a real battery."""
    return (_whole_circuit, _one_resistor, _real_battery)[level - 1](rng)


# --------------------------------------------------------------------------
# Heating and melting
# --------------------------------------------------------------------------

_C_WATER, _C_ICE, _FUSION = sp.Rational(418, 100), sp.Rational(209, 100), sp.Integer(334)
_WATER = "The specific heat capacity of water is 4.18 J/(g·°C)."
_ICE = "The specific latent heat of fusion of ice is 334 J/g."
_METALS = (
    ("aluminium", "0.900"),
    ("copper", "0.385"),
    ("iron", "0.449"),
    ("lead", "0.128"),
    ("silver", "0.235"),
    ("brass", "0.380"),
)


def _hot_block(rng: Rng) -> Value:
    """Draw the temperature of a hot block of metal, from 100 °C to 200 °C.

    Every metal of the list is solid there: lead, the first to melt, does so near 327 °C.
    """
    return pick(rng, 100, 200, 0, 5)


def _warming(rng: Rng) -> Draft:
    mass = pick(rng, 150, 950, 0, 10)
    cold = pick(rng, 100, 300, 1, 5)
    if rng.chance(1, 2):
        hot = pick(rng, 450, 950, 1, 5)
        capacity = _C_WATER
        prompt = (
            f"How much heat, in kJ, is needed to warm {mass.text} g of water from {cold.text} °C "
            f"to {hot.text} °C? {_WATER}"
        )
    else:
        metal, text = rng.choice(_METALS)
        hot = pick(rng, 500, 995, 1, 5) if rng.chance(1, 2) else _hot_block(rng)
        capacity = sp.Rational(text)
        prompt = (
            f"How much heat, in kJ, is needed to warm a block of {metal} of mass {mass.text} g "
            f"from {cold.text} °C to {hot.text} °C? The specific heat capacity of {metal} is "
            f"{text} J/(g·°C)."
        )
    answer = mass.sym * capacity * (hot.sym - cold.sym) / 1000

    def verify() -> str:
        zero = mp.mpf("273.15")
        joules = (mpf(mass.sym) / 1000) * (mpf(capacity) * 1000)
        agree(answer, joules * ((mpf(hot.sym) + zero) - (mpf(cold.sym) + zero)) / 1000, 1e-20)
        return "grams and degrees Celsius against kilograms and kelvins"

    return quantity(prompt, answer, "kJ", verify)


def _heat_content(temperature: Any) -> Any:
    """Return the heat that takes a gram of ice at 0 °C to a temperature, in joules."""
    level = mpf(temperature)
    return mpf(_C_ICE) * level if level < 0 else mpf(_FUSION) + mpf(_C_WATER) * level


def _melting(rng: Rng) -> Draft:
    mass = pick(rng, 100, 900, 0, 10)
    warm = pick(rng, 100, 600, 1, 5)
    if rng.chance(1, 2):
        start = sp.Integer(0)
        prompt = (
            f"How much heat, in kJ, is needed to turn {mass.text} g of ice at its melting point, "
            f"0 °C, into water at {warm.text} °C? {_ICE} {_WATER}"
        )
        answer = mass.sym * (_FUSION + _C_WATER * warm.sym) / 1000
    else:
        frost = pick(rng, 50, 250, 1, 5)
        start = -frost.sym
        prompt = (
            f"How much heat, in kJ, is needed to turn {mass.text} g of ice at \u2212{frost.text} "
            f"°C into water at {warm.text} °C? Ice melts at 0 °C. The specific heat capacity of "
            f"ice is 2.09 J/(g·°C). {_ICE} {_WATER}"
        )
        answer = mass.sym * (_C_ICE * frost.sym + _FUSION + _C_WATER * warm.sym) / 1000

    def verify() -> str:
        first = _heat_content(start) if start != 0 else 0
        agree(answer, mpf(mass.sym) * (_heat_content(warm.sym) - first) / 1000)
        return "the sum of the stages against the difference of the heat content of the two states"

    return quantity(prompt, answer, "kJ", verify)


def _final_temperature(rng: Rng) -> Draft:
    water = pick(rng, 200, 900, 0, 10)
    vessel = "in an insulated container of negligible heat capacity"
    if rng.chance(1, 2):
        ice = pick(rng, 200, 990, 1, 5)
        warm = pick(rng, 300, 900, 1, 5)
        answer = (water.sym * _C_WATER * warm.sym - ice.sym * _FUSION) / (
            (water.sym + ice.sym) * _C_WATER
        )
        if mpf(answer) < 5:
            raise Retry  # all the ice must melt by a clear margin
        prompt = (
            f"{ice.text} g of ice at its melting point, 0 °C, is put into {water.text} g of water "
            f"at {warm.text} °C {vessel}. All the ice melts. {_ICE} {_WATER} What is the final "
            "temperature of the water, in °C?"
        )

        def verify() -> str:
            def balance(final: Any) -> Any:
                gained = mpf(ice.sym) * (mpf(_FUSION) + mpf(_C_WATER) * final)
                return gained - mpf(water.sym) * mpf(_C_WATER) * (mpf(warm.sym) - final)

            agree(answer, root(balance, 20))
            return "the closed formula against the root of heat gained = heat lost"

        return quantity(prompt, answer, "degC", verify)
    metal, text = rng.choice(_METALS)
    block = pick(rng, 100, 900, 0, 10)
    hot = _hot_block(rng)
    cool = pick(rng, 100, 300, 1, 5)
    capacity = sp.Rational(text)
    answer = (block.sym * capacity * hot.sym + water.sym * _C_WATER * cool.sym) / (
        block.sym * capacity + water.sym * _C_WATER
    )
    if mpf(answer) > 90:
        raise Retry  # the water must stay well below its boiling point
    if mpf(answer) < mpf(cool.sym) + 3:
        raise Retry  # the block must warm the water by a clear margin
    prompt = (
        f"A block of {metal} of mass {block.text} g at {hot.text} °C is dropped into "
        f"{water.text} g of water at {cool.text} °C {vessel}. No water turns into steam. The "
        f"specific heat capacity of {metal} is {text} J/(g·°C). {_WATER} What is the final "
        "temperature, in °C?"
    )

    def verify_block() -> str:
        def balance(final: Any) -> Any:
            lost = mpf(block.sym) * mpf(capacity) * (mpf(hot.sym) - final)
            return lost - mpf(water.sym) * mpf(_C_WATER) * (final - mpf(cool.sym))

        agree(answer, root(balance, 30))
        return "the closed formula against the root of heat lost = heat gained"

    return quantity(prompt, answer, "degC", verify_block)


@unit_template(SUBJECT, "heating_and_melting")
def heating_and_melting(rng: Rng, level: int) -> Draft:
    """Heat: warming a body, melting ice, and the temperature that a mixture settles at."""
    return (_warming, _melting, _final_temperature)[level - 1](rng)
