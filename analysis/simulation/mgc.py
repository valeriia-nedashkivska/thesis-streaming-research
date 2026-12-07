"""M/G/c дискретно-подієва імітаційна модель на SimPy.

Узагальнює одноканальну M/G/1 (mg1.py) на c паралельних каналів
обслуговування. Кількість каналів оцінюється за законом Літтла, що усуває
нестійкість моделі за конкурентного обслуговування кількох клієнтів.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import simpy

from analysis.simulation.mg1 import ServiceTimeParams


def estimate_c_little(throughput_msg_s: float, mean_service_s: float) -> int:
    """Оцінка числа каналів за законом Літтла: c ≈ ceil(X · E[S])."""
    return max(1, math.ceil(throughput_msg_s * mean_service_s))


class MGC:
    def __init__(self, env, lambda_rate, service, c, seed=42):
        self.env = env
        self.lambda_rate = lambda_rate
        self.service = service
        self.server = simpy.Resource(env, capacity=c)
        self.rng = np.random.default_rng(seed)
        self.events = []

    def _serve(self, msg_id, t_arrival):
        with self.server.request() as req:
            yield req
            t_start = self.env.now
            t_service = self.service.sample(self.rng)
            yield self.env.timeout(t_service)
            self.events.append({
                "msg_id": msg_id,
                "wait_ms": (t_start - t_arrival) * 1000,
                "sojourn_ms": (self.env.now - t_arrival) * 1000,
                "t_arrival": t_arrival,
            })

    def _generator(self, duration):
        msg_id = 0
        while self.env.now < duration:
            self.env.process(self._serve(msg_id, self.env.now))
            msg_id += 1
            yield self.env.timeout(self.rng.exponential(1.0 / self.lambda_rate))


def run_mgc(lambda_rate: float, service: ServiceTimeParams, c: int,
            duration_s: float = 60.0, warmup_s: float = 10.0,
            seed: int = 42) -> pd.DataFrame:
    """Запускає M/G/c, повертає DataFrame із sojourn-часом (після прогріву)."""
    env = simpy.Environment()
    sim = MGC(env, lambda_rate, service, c, seed)
    env.process(sim._generator(duration_s))
    env.run(until=duration_s + 30.0)
    df = pd.DataFrame(sim.events)
    if df.empty:
        return df
    return df[df["t_arrival"] >= warmup_s].reset_index(drop=True)


def percentiles(df: pd.DataFrame) -> dict:
    s = df["sojourn_ms"]
    return {
        "p50_ms": float(s.quantile(0.50)),
        "p95_ms": float(s.quantile(0.95)),
        "p99_ms": float(s.quantile(0.99)),
        "rho_eff": float(len(df) / max(df["t_arrival"].max(), 1e-9)),
    }
