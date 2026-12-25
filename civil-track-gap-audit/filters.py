"""Linear and interacting extended Kalman models for the offline replay."""
import math
from dataclasses import dataclass

import numpy as np

STEP = 5.0
TRANSITION = np.array([[0.97, 0.03], [0.08, 0.92]])
TURN_NOISE = math.radians(0.12)
MEASURE = np.eye(5)[:2]
IDENTITY = np.eye(5)


@dataclass
class Belief:
    mean: np.ndarray
    covariance: np.ndarray


def prior(positions, noise):
    velocity = (positions[1] - positions[0]) / STEP
    diagonals = (noise ** 2, noise ** 2, 2 * noise ** 2 / STEP ** 2,
                 2 * noise ** 2 / STEP ** 2, math.radians(0.8) ** 2)
    return Belief(np.r_[positions[1], velocity, 0], np.diag(diagonals))


def motion(mean, dt, turning):
    _, _, vx, vy, omega = mean
    angle = omega * dt if turning else 0.0
    sine, cosine = math.sin(angle), math.cos(angle)
    if abs(angle) < 1e-3:
        sinc = 1 - angle ** 2 / 6
        cosc = angle / 2 - angle ** 3 / 24
        sinc_prime = -angle / 3
        cosc_prime = 0.5 - angle ** 2 / 8
    else:
        one_minus_cos = 1 - cosine
        sinc = sine / angle
        cosc = one_minus_cos / angle
        sinc_prime = (angle * cosine - sine) / angle ** 2
        cosc_prime = (angle * sine - one_minus_cos) / angle ** 2
    drift = dt * np.array([[sinc, -cosc], [cosc, sinc]])
    rotation = np.array([[cosine, -sine], [sine, cosine]])
    jacobian = np.zeros((5, 5))
    jacobian[:2, :2] = np.eye(2)
    jacobian[:2, 2:4] = drift
    jacobian[2:4, 2:4] = rotation
    if turning:
        jacobian[:2, 4] = dt ** 2 * np.array([
            sinc_prime * vx - cosc_prime * vy,
            cosc_prime * vx + sinc_prime * vy,
        ])
        jacobian[2:4, 4] = dt * np.array([-sine * vx - cosine * vy, cosine * vx - sine * vy])
        jacobian[4, 4] = 1
    predicted = np.r_[mean[:2] + drift @ mean[2:4], rotation @ mean[2:4], omega if turning else 0]
    return predicted, jacobian


def predict(state, acceleration, turning=False, dt=STEP):
    mean, jacobian = motion(state.mean, dt, turning)
    displacement = np.vstack([np.eye(2) * dt ** 2 / 2, np.eye(2) * dt, np.zeros((1, 2))])
    covariance = (jacobian @ state.covariance @ jacobian.T
                  + acceleration ** 2 * (displacement @ displacement.T))
    covariance[4, 4] += TURN_NOISE ** 2 * dt / STEP if turning else 1e-12
    return Belief(mean, (covariance + covariance.T) / 2)


def adjust(state, position, noise):
    residual = position - state.mean[:2]
    sensor = np.eye(2) * noise ** 2
    covariance = state.covariance[:2, :2] + sensor
    cross_covariance = state.covariance[:, :2]
    gain = np.linalg.solve(covariance, cross_covariance.T).T
    mean = state.mean + gain @ residual
    remainder = IDENTITY - gain @ MEASURE
    updated = remainder @ state.covariance @ remainder.T + gain @ sensor @ gain.T
    likelihood = -0.5 * (
        residual @ np.linalg.solve(covariance, residual) + np.linalg.slogdet(covariance)[1]
    )
    return Belief(mean, (updated + updated.T) / 2), likelihood


def mixture(states, weights):
    mean = sum(weight * state.mean for state, weight in zip(states, weights))
    covariance = np.zeros((5, 5))
    for state, weight in zip(states, weights):
        delta = state.mean - mean
        covariance += weight * (state.covariance + np.outer(delta, delta))
    return Belief(mean, covariance)


def imm_step(states, weights, acceleration, noise, position=None):
    joint = weights[:, None] * TRANSITION
    next_weights = joint.sum(axis=0)
    mixed = [mixture(states, joint[:, model] / next_weights[model]) for model in range(2)]
    predicted = [predict(state, acceleration, turning=(index == 1))
                 for index, state in enumerate(mixed)]
    if position is None:
        return predicted, next_weights
    pairs = [adjust(state, position, noise) for state in predicted]
    log_weights = np.log(next_weights) + [item[1] for item in pairs]
    posterior = np.exp(log_weights - log_weights.max())
    return [item[0] for item in pairs], posterior / posterior.sum()


def rolling_velocity(positions, horizon):
    latest = np.asarray(positions[-7:])
    time = STEP * np.arange(1 - len(latest), 1)
    centered = time - time.mean()
    velocity = centered @ latest / (centered @ centered)
    return latest.mean(axis=0) + velocity * (horizon - time.mean())
