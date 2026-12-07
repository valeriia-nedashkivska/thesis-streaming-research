"""M/G/1 дискретно-подійна імітаційна модель на SimPy."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import simpy


@dataclass
class ServiceTimeParams:
    """Параметри логнормального розподілу часу обслуговування.
    Час у секундах. Калібруємо з емпіричних RTT (мс)."""
    mu_log: float
    sigma_log: float

    def sample(self, rng: np.random.Generator) -> float:
        return float(rng.lognormal(self.mu_log, self.sigma_log))

    @property
    def mean_service_s(self) -> float:
        return float(np.exp(self.mu_log + self.sigma_log**2 / 2))


def calibrate_from_rtt_ms(rtt_ms: np.ndarray) -> ServiceTimeParams:
    """Підганяє логнормальний розподіл методом моментів у лог-просторі."""
    rtt_s = rtt_ms / 1000.0
    rtt_s = rtt_s[rtt_s > 0]
    log_s = np.log(rtt_s)
    return ServiceTimeParams(mu_log=float(log_s.mean()), sigma_log=float(log_s.std()))


# === Сама імітаційна модель ===
class MG1:
    def __init__(
        self,
        env: simpy.Environment,
        lambda_rate: float,
        service: ServiceTimeParams,
        seed: int = 42,
    ):
        self.env = env
        self.lambda_rate = lambda_rate
        self.service = service
        self.server = simpy.Resource(env, capacity=1)
        self.rng = np.random.default_rng(seed)
        self.events: list[dict] = []

    def _serve(self, msg_id: int, t_arrival: float):
        with self.server.request() as req:
            yield req
            t_start = self.env.now
            t_service = self.service.sample(self.rng)
            yield self.env.timeout(t_service)
            t_finish = self.env.now
            self.events.append({
                "msg_id": msg_id,
                "t_arrival": t_arrival,
                "wait_ms": (t_start - t_arrival) * 1000,
                "service_ms": t_service * 1000,
                "sojourn_ms": (t_finish - t_arrival) * 1000,
            })

    def _generator(self, duration: float):
        msg_id = 0
        while self.env.now < duration:
            self.env.process(self._serve(msg_id, self.env.now))
            msg_id += 1
            yield self.env.timeout(self.rng.exponential(1.0 / self.lambda_rate))


def run_mg1(
    lambda_rate: float,
    service: ServiceTimeParams,
    duration_s: float = 60.0,
    warmup_s: float = 10.0,
    seed: int = 42,
) -> pd.DataFrame:
    """Запускає M/G/1, повертає DataFrame з sojourn-часом."""
    env = simpy.Environment()
    sim = MG1(env, lambda_rate, service, seed)
    env.process(sim._generator(duration_s))
    # Додаємо буфер часу, щоб дочекати завершення обслуговування
    env.run(until=duration_s + 30.0)
    df = pd.DataFrame(sim.events)
    df = df[df["t_arrival"] >= warmup_s]
    return df.reset_index(drop=True)