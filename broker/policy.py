import os

try:
    import joblib
except Exception:
    joblib = None

from broker.decision_tree import FEATURES, SCEN_CODE, INCUMBENT

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_MODEL = os.path.join(REPO, "analysis", "figs", "final_v2", "broker_model.joblib")


class BrokerPolicy:
    """Адаптивний брокер вибору протоколу біля мікросервісу.

    Приймає поточний стан (сценарій, інтенсивність, профіль мережі, поточний p99)
    і повертає протокол на наступне вікно. За наявності навченого дерева рішень
    використовує його; інакше — консервативне евристичне правило.
    """

    def __init__(self, model_path: str = DEFAULT_MODEL):
        self.model = None
        self.features = FEATURES
        if joblib is not None and os.path.exists(model_path):
            bundle = joblib.load(model_path)
            self.model = bundle["model"]
            self.features = bundle["features"]

    def choose_protocol(self, state: dict) -> str:
        if self.model is not None:
            row = [[state.get(f, 0) for f in self.features]]
            return str(self.model.predict(row)[0])
        return self._fallback(state)

    @staticmethod
    def _fallback(state: dict) -> str:
        loss = state.get("loss_pct", 0.0)
        delay = state.get("d_ms", 0.0)
        if loss >= 0.5 or delay >= 20:
            return "webtransport"
        return INCUMBENT


def features_from_context(scenario: str, n: int, f: int, b: int,
                          d_ms: float, j_ms: float, loss_pct: float, cur_p99: float) -> dict:
    return {
        "scenario_code": SCEN_CODE.get(scenario, 0),
        "n": n, "f": f, "b": b, "intensity": n * f,
        "d_ms": d_ms, "j_ms": j_ms, "loss_pct": loss_pct, "cur_p99": cur_p99,
    }
