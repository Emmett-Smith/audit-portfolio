"""Nonlinear uniform-rod cart–pole dynamics and vectorized trial simulation."""
from dataclasses import dataclass

import numpy as np
from scipy.linalg import solve_continuous_are

GRAVITY = 9.81
STEP = 0.01
PERIOD = 12.0
MAX_FORCE = 14
RAIL = 1.1
NOMINAL = np.array([1.0, 0.20, 0.29, 0.16, 0.028])
SCENARIOS = ("nominal", "mechanical", "latency")


@dataclass
class Cohort:
    parameters: np.ndarray
    initial: np.ndarray
    noise: np.ndarray
    delay: np.ndarray
    disturbance: np.ndarray


def wrap(angle):
    return (angle + np.pi) % (2 * np.pi) - np.pi


def derivatives(state, force, parameters):
    cart, pole, length, friction, _ = parameters.T
    _, velocity, angle, omega = state.T
    sine, cosine = np.sin(angle), np.cos(angle)
    total = cart + pole
    push = (force - friction * velocity + pole * length * omega ** 2 * sine) / total
    angular = (GRAVITY * sine - cosine * push) / (length * (4 / 3 - pole * cosine ** 2 / total))
    horizontal = push - pole * length * angular * cosine / total
    return np.column_stack([velocity, horizontal, omega, angular])


def advance(state, force, parameters, dt=STEP):
    first = derivatives(state, force, parameters)
    second = derivatives(state + dt * first / 2, force, parameters)
    third = derivatives(state + dt * second / 2, force, parameters)
    fourth = derivatives(state + dt * third, force, parameters)
    return state + dt / 6 * (first + 2 * second + 2 * third + fourth)


def lqr(state_cost, effort):
    base = NOMINAL[None, :]
    perturbation = np.eye(4) * 1e-5
    a_matrix = (
        derivatives(perturbation, np.zeros(4), np.repeat(base, 4, axis=0))
        - derivatives(-perturbation, np.zeros(4), np.repeat(base, 4, axis=0))
    ).T / 2e-5
    zero = np.zeros((1, 4))
    input_matrix = ((derivatives(zero, [1], base) - derivatives(zero, [-1], base)) / 2).T
    weights = solve_continuous_are(a_matrix, input_matrix, np.diag(state_cost), [[effort]])
    return ((input_matrix.T @ weights) / effort)[0]


def cohort(seeds, scenario):
    span = {
        "nominal": ((0.90, 1.10), (0.18, 0.22), (0.27, 0.31), (0.12, 0.20), (0.02, 0.04)),
        "mechanical": ((1.15, 1.55), (0.25, 0.37), (0.32, 0.40), (0.18, 0.36), (0.03, 0.055)),
        "latency": ((0.90, 1.10), (0.18, 0.22), (0.27, 0.31), (0.12, 0.20), (0.034, 0.052)),
    }[scenario]
    lower, upper = np.array(span).T
    inputs = []
    initial = []
    noise = []
    delays = []
    disturbance = []
    for seed in seeds:
        generator = np.random.default_rng(seed)
        inputs.append(generator.uniform(lower, upper))
        initial.append([
            generator.uniform(-0.10, 0.10), 0.0,
            np.pi + generator.uniform(-0.18, 0.18), generator.uniform(-0.07, 0.07),
        ])
        scale = [0.002, 0.015, 0.006, 0.020] if scenario == "latency" else [0.0007, 0.006, 0.002, 0.008]
        noise.append(generator.normal(0, scale, (int(PERIOD / STEP), 4)))
        delays.append(generator.integers(4, 10) if scenario == "latency" else generator.integers(0, 2))
        disturbance.append(generator.choice([-1.8, 1.8]))
    return Cohort(np.array(inputs), np.array(initial), np.array(noise),
                  np.array(delays), np.array(disturbance))


def inside(state):
    return (
        (np.abs(state[:, 0]) <= 0.30)
        & (np.abs(state[:, 1]) <= 0.35)
        & (np.abs(wrap(state[:, 2])) <= np.deg2rad(8))
        & (np.abs(state[:, 3]) <= 0.65)
    )


def simulate(cases, method, gains, swing, trace=False):
    count = len(cases.delay)
    state = cases.initial.copy()
    active = np.ones(count, dtype=bool)
    balancing = np.zeros(count, dtype=bool)
    dwell = np.zeros(count, dtype=int)
    total_in_band = np.zeros(count)
    angle_error = np.zeros(count)
    integral = np.zeros(count)
    force = np.zeros(count)
    warm_length = NOMINAL[2]
    commands = np.zeros((int(cases.delay.max()) + 1, count))
    legs = np.arange(count)
    snapshots = []
    for index in range(int(PERIOD / STEP)):
        observed = state + cases.noise[:, index]
        x, velocity, angle, omega = observed.T
        angle = wrap(angle)
        balancing = np.where(
            balancing, (np.abs(angle) < 0.62) & (np.abs(omega) < 3.8),
            (np.abs(angle) < 0.38) & (np.abs(omega) < 2.25),
        )
        energy = (2 / 3) * warm_length ** 2 * omega ** 2 + GRAVITY * warm_length * (np.cos(angle) - 1)
        gain, spring, damping = swing
        pump = gain * energy * omega * np.cos(angle) - spring * x - damping * velocity
        if index < 16:
            pump += np.where(angle > 0, -2.0, 2.0)
        if method == "pid":
            kp, kd, ki, kx, kv = gains
            reference = -np.clip(kx * x + kv * velocity, -0.18, 0.18)
            error = angle - reference
            command = kp * error + kd * omega + ki * integral
            can_integrate = balancing & (np.abs(command) < MAX_FORCE)
            integral = np.where(can_integrate, np.clip(integral + STEP * error, -0.2, 0.2),
                                np.where(balancing, integral, 0))
        else:
            command = -(np.column_stack([x, velocity, angle, omega]) @ gains)
        demand = np.where(active, np.clip(np.where(balancing, command, pump), -MAX_FORCE, MAX_FORCE), 0)
        stopping_distance = np.square(velocity) / 8
        outward = x * velocity > 0
        brake = active & outward & (np.abs(x) + stopping_distance > 0.92)
        demand = np.where(brake, -np.sign(velocity) * MAX_FORCE, demand)
        commands[index % len(commands)] = demand
        delayed = commands[(index - cases.delay) % len(commands), legs]
        response = 1 - np.exp(-STEP / cases.parameters[:, 4])
        force += response * (delayed - force)
        bump = cases.disturbance if 800 <= index < 825 else 0
        moved = advance(state, force + bump, cases.parameters)
        state = np.where(active[:, None], moved, state)
        active &= np.abs(state[:, 0]) < RAIL
        good = active & inside(state)
        dwell = np.where(good, dwell + 1, 0)
        total_in_band += good * STEP
        if index >= int((PERIOD - 2) / STEP):
            angle_error += np.abs(wrap(state[:, 2])) / 200
        if trace and index % 4 == 0:
            snapshots.append((index * STEP, float(state[0, 0]), float(wrap(state[0, 2])),
                              float(force[0]), bool(balancing[0]), bool(active[0])))
    return {
        "success": active & (dwell >= 200), "rails": ~active,
        "seconds": total_in_band, "tail_error": np.rad2deg(angle_error),
        "trace": snapshots,
    }
