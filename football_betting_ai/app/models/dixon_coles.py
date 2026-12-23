from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from math import exp, log
from typing import Iterable

import numpy as np
from scipy.optimize import minimize
from scipy.special import gammaln
from scipy.stats import poisson

MODEL_VERSION = "dc-poisson-0.1.0"


@dataclass(frozen=True)
class HistoricalMatch:
    date: datetime
    home_team: str
    away_team: str
    home_goals: int
    away_goals: int


@dataclass
class DixonColesModel:
    teams: list[str]
    attack: dict[str, float]
    defence: dict[str, float]
    baseline_log_rate: float
    home_advantage: float
    rho: float
    trained_until: datetime
    training_matches: int
    version: str = MODEL_VERSION

    def expected_goals(self, home_team: str, away_team: str) -> tuple[float, float]:
        if home_team not in self.attack or away_team not in self.attack:
            raise KeyError("Brak drużyny w wytrenowanym modelu; potrzebna historia lub jawny fallback.")
        mu_h = exp(self.baseline_log_rate + self.home_advantage + self.attack[home_team] - self.defence[away_team])
        mu_a = exp(self.baseline_log_rate + self.attack[away_team] - self.defence[home_team])
        return max(0.05, min(mu_h, 5.0)), max(0.05, min(mu_a, 5.0))

    def score_matrix(self, home_team: str, away_team: str, max_goals: int = 10) -> np.ndarray:
        lam_h, lam_a = self.expected_goals(home_team, away_team)
        hg = np.arange(max_goals + 1)
        ag = np.arange(max_goals + 1)
        matrix = np.outer(poisson.pmf(hg, lam_h), poisson.pmf(ag, lam_a))
        # Dixon-Coles low-score dependence correction.
        matrix[0, 0] *= max(1e-8, 1.0 - lam_h * lam_a * self.rho)
        matrix[0, 1] *= max(1e-8, 1.0 + lam_h * self.rho)
        matrix[1, 0] *= max(1e-8, 1.0 + lam_a * self.rho)
        matrix[1, 1] *= max(1e-8, 1.0 - self.rho)
        total = matrix.sum()
        if total <= 0 or not np.isfinite(total):
            raise ArithmeticError("Model wygenerował niepoprawny rozkład wyników.")
        return matrix / total

    def markets(self, home_team: str, away_team: str) -> dict[tuple[str, str], float]:
        m = self.score_matrix(home_team, away_team)
        home = float(np.tril(m, -1).sum())
        draw = float(np.trace(m))
        away = float(np.triu(m, 1).sum())
        btts_yes = float(m[1:, 1:].sum())
        over_25 = float(sum(m[i, j] for i in range(m.shape[0]) for j in range(m.shape[1]) if i + j >= 3))
        return {
            ("1X2", "HOME"): home,
            ("1X2", "DRAW"): draw,
            ("1X2", "AWAY"): away,
            ("BTTS", "YES"): btts_yes,
            ("BTTS", "NO"): 1.0 - btts_yes,
            ("TOTAL_GOALS_2.5", "OVER"): over_25,
            ("TOTAL_GOALS_2.5", "UNDER"): 1.0 - over_25,
        }


def _tau(home_goals: np.ndarray, away_goals: np.ndarray, lam_h: np.ndarray, lam_a: np.ndarray, rho: float) -> np.ndarray:
    tau = np.ones_like(lam_h)
    mask = (home_goals == 0) & (away_goals == 0)
    tau[mask] = 1.0 - lam_h[mask] * lam_a[mask] * rho
    mask = (home_goals == 0) & (away_goals == 1)
    tau[mask] = 1.0 + lam_h[mask] * rho
    mask = (home_goals == 1) & (away_goals == 0)
    tau[mask] = 1.0 + lam_a[mask] * rho
    mask = (home_goals == 1) & (away_goals == 1)
    tau[mask] = 1.0 - rho
    return tau


def fit_dixon_coles(
    matches: Iterable[HistoricalMatch],
    as_of: datetime | None = None,
    half_life_days: float = 540.0,
    regularization: float = 0.12,
    min_matches: int = 30,
) -> DixonColesModel:
    as_of = as_of or datetime.now(timezone.utc)
    rows = [m for m in matches if m.date < as_of and m.home_goals >= 0 and m.away_goals >= 0]
    if len(rows) < min_matches:
        raise ValueError(f"Za mało historii: {len(rows)} meczów; wymagane minimum {min_matches}.")
    teams = sorted({m.home_team for m in rows} | {m.away_team for m in rows})
    if len(teams) < 4:
        raise ValueError("Za mało różnych drużyn do estymacji siły ligi.")
    index = {team: i for i, team in enumerate(teams)}
    hi = np.array([index[m.home_team] for m in rows], dtype=int)
    ai = np.array([index[m.away_team] for m in rows], dtype=int)
    hg = np.array([m.home_goals for m in rows], dtype=float)
    ag = np.array([m.away_goals for m in rows], dtype=float)
    age_days = np.array([max(0.0, (as_of - m.date).total_seconds() / 86400.0) for m in rows])
    weights = np.exp(-np.log(2.0) * age_days / half_life_days)
    n = len(teams)

    mean_rate = max(0.5, (hg.sum() + ag.sum()) / (2 * len(rows)))
    initial = np.zeros(2 + 2 * n + 1, dtype=float)
    initial[0] = log(mean_rate)
    initial[1] = 0.10
    initial[-1] = -0.05
    bounds = [(log(0.35), log(2.5)), (-0.5, 0.7)] + [(-1.4, 1.4)] * (2 * n) + [(-0.15, 0.15)]

    def objective(params: np.ndarray) -> float:
        baseline, home_adv = params[0], params[1]
        attack_raw = params[2:2+n]
        defence_raw = params[2+n:2+2*n]
        attack = attack_raw - attack_raw.mean()
        defence = defence_raw - defence_raw.mean()
        rho = params[-1]
        lam_h = np.exp(baseline + home_adv + attack[hi] - defence[ai])
        lam_a = np.exp(baseline + attack[ai] - defence[hi])
        tau = _tau(hg, ag, lam_h, lam_a, rho)
        if np.any(tau <= 0) or not np.all(np.isfinite(lam_h + lam_a)):
            return 1e12
        log_p_h = hg * np.log(lam_h) - lam_h - gammaln(hg + 1)
        log_p_a = ag * np.log(lam_a) - lam_a - gammaln(ag + 1)
        log_likelihood = np.sum(weights * (log_p_h + log_p_a + np.log(tau)))
        penalty = regularization * (np.sum(attack**2) + np.sum(defence**2))
        return float(-log_likelihood + penalty)

    result = minimize(objective, initial, method="L-BFGS-B", bounds=bounds, options={"maxiter": 1500, "ftol": 1e-10})
    if not result.success and not np.isfinite(result.fun):
        raise RuntimeError(f"Nie udało się dopasować modelu: {result.message}")
    params = result.x
    attack_raw = params[2:2+n]
    defence_raw = params[2+n:2+2*n]
    attack = attack_raw - attack_raw.mean()
    defence = defence_raw - defence_raw.mean()
    return DixonColesModel(
        teams=teams,
        attack={t: float(attack[i]) for i, t in enumerate(teams)},
        defence={t: float(defence[i]) for i, t in enumerate(teams)},
        baseline_log_rate=float(params[0]),
        home_advantage=float(params[1]),
        rho=float(params[-1]),
        trained_until=as_of,
        training_matches=len(rows),
    )
