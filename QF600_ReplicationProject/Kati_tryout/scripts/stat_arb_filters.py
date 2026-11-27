"""Daily residual-path signals for the monthly Iteration 3 experiment.

The OU rule uses the paper's published fit and displacement thresholds. The
two learned signals use its time-series representations, but are trained to
forecast next-month residual returns with MSE. Iteration 3 learns trade weights
and pays costs in a later step. The paper learns daily portfolio weights with a
trading objective and trades explicit residual portfolios.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


PATH_COLUMNS = [f"path_{i:02d}" for i in range(30)]
ANNUAL_YEARS = range(2005, 2026)
TRAIN_MONTHS = 48
MAX_TRAIN_ROWS = 12_288
BATCH_SIZE = 512
EPOCHS = 4
SEED = 3862004


def ou_threshold(paths: np.ndarray) -> np.ndarray:
    """Estimate an affine AR(1) path per row and apply the OU trading rule."""
    left, right = paths[:, :-1], paths[:, 1:]
    left_mean = left.mean(axis=1)
    right_mean = right.mean(axis=1)
    left_centered = left - left_mean[:, None]
    right_centered = right - right_mean[:, None]
    left_ss = np.einsum("ij,ij->i", left_centered, left_centered)
    right_ss = np.einsum("ij,ij->i", right_centered, right_centered)
    cross = np.einsum("ij,ij->i", left_centered, right_centered)
    slopes = np.divide(cross, left_ss, out=np.zeros_like(cross), where=left_ss > 0)
    residual_ss = np.maximum(right_ss - slopes * cross, 0.0)
    r_squared = np.divide(slopes * cross, right_ss, out=np.zeros_like(cross), where=right_ss > 0)
    valid = (slopes > 0) & (slopes < 1) & (r_squared > 0.25) & (residual_ss > 0)
    equilibrium = (right_mean[valid] - slopes[valid] * left_mean[valid]) / (1.0 - slopes[valid])
    innovation_variance = residual_ss[valid] / (right.shape[1] - 2)
    equilibrium_sd = np.sqrt(innovation_variance / (1.0 - slopes[valid] ** 2))
    z = (paths[valid, -1] - equilibrium) / equilibrium_sd
    scores = np.zeros(len(paths))
    scores[valid] = np.where(abs(z) > 1.25, -np.sign(z), 0.0)
    return scores


def fourier_basis(paths: np.ndarray) -> np.ndarray:
    """Keep all 30 real degrees of freedom, including phase, DC and Nyquist."""
    coeffs = np.fft.rfft(paths, axis=1, norm="ortho")
    return np.column_stack((coeffs.real, coeffs[:, 1:-1].imag)).astype(np.float32)


def _networks(torch):
    nn = torch.nn

    class CnnTransformer(nn.Module):
        def __init__(self):
            super().__init__()
            self.conv1 = nn.Conv1d(1, 8, kernel_size=2)
            self.conv2 = nn.Conv1d(8, 8, kernel_size=2)
            self.attention = nn.MultiheadAttention(8, 4, batch_first=True)
            self.attention_norm = nn.LayerNorm(8)
            self.mlp = nn.Sequential(nn.Linear(8, 16), nn.ReLU(), nn.Linear(16, 8))
            self.mlp_norm = nn.LayerNorm(8)
            self.output = nn.Linear(8, 1)

        def forward(self, paths):
            x = paths.unsqueeze(1)
            x = self.conv1(nn.functional.pad(x, (1, 0))).relu()
            x = self.conv2(nn.functional.pad(x, (1, 0))).relu().transpose(1, 2)
            # The final day's query can attend to every day in the observed window.
            terminal = x[:, -1:]
            attended, _ = self.attention(terminal, x, x, need_weights=False)
            context = self.attention_norm(terminal + attended).squeeze(1)
            context = self.mlp_norm(context + self.mlp(context))
            return self.output(context)

    fourier = nn.Sequential(nn.Linear(30, 16), nn.ReLU(), nn.Linear(16, 8), nn.ReLU(), nn.Linear(8, 1))
    return fourier, CnnTransformer()


def _fit_predict(torch, model, train_x, train_y, pred_x, order):
    x, y, pred = (torch.from_numpy(v) for v in (train_x, train_y, pred_x))
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.001)
    for epoch in order:
        for offset in range(0, len(epoch), BATCH_SIZE):
            idx = epoch[offset:offset + BATCH_SIZE]
            optimizer.zero_grad()
            loss = (model(x[idx]).squeeze(-1) - y[idx]).square().mean()
            loss.backward()
            optimizer.step()
    model.eval()
    with torch.no_grad():
        predictions = [model(batch).numpy().ravel() for batch in pred.split(BATCH_SIZE)]
    return np.concatenate(predictions)


def predict_scores(monthly: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """Return the three model scores and the training-date audit for yearly folds."""
    import torch

    torch.set_num_threads(2)
    data = monthly.sort_values(["eom", "id"]).reset_index(drop=True)
    if data.duplicated(["id", "eom"]).any():
        raise ValueError("Residual paths require unique (id, eom) keys")
    dates = pd.to_datetime(data.eom)
    if dates.isna().any() or not dates.dt.is_month_end.all():
        raise ValueError("Signal formations must be dated at month-end")
    paths = data[PATH_COLUMNS].to_numpy(dtype=np.float64)
    labels = data.label.to_numpy(dtype=np.float64)
    has_path = np.isfinite(paths).all(axis=1)
    result = data[["id", "eom"]].copy()
    result["ou_threshold"] = np.nan
    result.loc[has_path, "ou_threshold"] = ou_threshold(paths[has_path])
    result["fourier_ffn"] = np.nan
    result["cnn_transformer"] = np.nan
    folds = []
    for year in ANNUAL_YEARS:
        forecast = (dates.dt.year == year).to_numpy() & has_path
        if not forecast.any():
            continue
        prior_november = pd.Timestamp(year - 1, 11, 30)
        first_formation = prior_november - pd.offsets.MonthEnd(TRAIN_MONTHS - 1)
        train = dates.between(first_formation, prior_november).to_numpy() & has_path & np.isfinite(labels)
        available = np.flatnonzero(train)
        if len(available) < 30 or dates[train].nunique() < 12:
            raise ValueError(f"Insufficient completed residual labels for the {year} forecast fold")
        rng = np.random.default_rng(SEED + year)
        selected = np.sort(rng.choice(available, min(MAX_TRAIN_ROWS, len(available)), replace=False))
        mean_path = paths[selected].mean()
        scale_path = paths[selected].std()
        mean_label = labels[selected].mean()
        scale_label = labels[selected].std()
        if min(scale_path, scale_label) <= 1e-12:
            raise ValueError(f"Degenerate training input scale for {year}")
        train_path = ((paths[selected] - mean_path) / scale_path).astype(np.float32)
        pred_path = ((paths[forecast] - mean_path) / scale_path).astype(np.float32)
        train_label = ((labels[selected] - mean_label) / scale_label).astype(np.float32)
        torch.manual_seed(SEED + year)
        fourier, cnn = _networks(torch)
        order = [rng.permutation(len(selected)) for _ in range(EPOCHS)]
        for name, model, tx, px in (
            ("fourier_ffn", fourier, fourier_basis(train_path), fourier_basis(pred_path)),
            ("cnn_transformer", cnn, train_path, pred_path),
        ):
            scores = mean_label + scale_label * _fit_predict(torch, model, tx, train_label, px, order)
            if not np.isfinite(scores).all():
                raise ValueError(f"Nonfinite {name} score for {year}")
            result.loc[forecast, name] = scores
        last_train = dates.iloc[selected].max()
        last_outcome = last_train + pd.offsets.MonthEnd(1)
        assert last_outcome < pd.Timestamp(year, 1, 1)
        folds.append(dict(forecast_year=year, first_train_formation=str(dates.iloc[selected].min().date()),
                          last_train_formation=str(last_train.date()), last_train_outcome=str(last_outcome.date()),
                          available_rows=len(available), train_rows=len(selected), score_rows=int(forecast.sum()),
                          epochs=EPOCHS, batch_size=BATCH_SIZE, seed=SEED + year))
    return result, folds
