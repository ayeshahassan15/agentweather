import copy
import time

import torch
from torch import nn

from lstm_data import build_sequences

EPOCHS = 40
BATCH = 64
PATIENCE = 5   # stop if the validation loss does not improve for 5 epochs


class WeatherLSTM(nn.Module):
    def __init__(self, n_features, n_outputs, hidden=64):
        super().__init__()
        self.lstm = nn.LSTM(n_features, hidden, batch_first=True)
        self.head = nn.Linear(hidden, n_outputs)

    def forward(self, x):
        out, _ = self.lstm(x)
        return self.head(out[:, -1, :])   # memory after the last hour


def train_lstm(d, verbose=True):
    """Train with early stopping. Returns (best_weights, best_val_loss, best_epoch)."""
    torch.manual_seed(42)
    X_tr, Y_tr = torch.from_numpy(d["X_train"]), torch.from_numpy(d["Y_train"])
    X_va, Y_va = torch.from_numpy(d["X_val"]), torch.from_numpy(d["Y_val"])

    model = WeatherLSTM(X_tr.shape[2], Y_tr.shape[1])
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    loss_fn = nn.MSELoss()

    best_val, best_state, best_epoch, wait = float("inf"), None, 0, 0
    t0 = time.time()
    for epoch in range(1, EPOCHS + 1):
        model.train()
        order = torch.randperm(len(X_tr))
        total = 0.0
        for start in range(0, len(order), BATCH):
            idx = order[start:start + BATCH]
            optimizer.zero_grad()
            loss = loss_fn(model(X_tr[idx]), Y_tr[idx])
            loss.backward()
            optimizer.step()
            total += loss.item() * len(idx)

        model.eval()
        with torch.no_grad():
            val_loss = loss_fn(model(X_va), Y_va).item()
        if verbose:
            print(f"epoch {epoch:2d} | train loss {total / len(X_tr):.4f} | "
                  f"val loss {val_loss:.4f} | {time.time() - t0:.0f}s")

        if val_loss < best_val:
            best_val, best_epoch, wait = val_loss, epoch, 0
            best_state = copy.deepcopy(model.state_dict())
        else:
            wait += 1
            if wait >= PATIENCE:
                break
    return best_state, best_val, best_epoch


if __name__ == "__main__":
    d = build_sequences()
    state, val_loss, epoch = train_lstm(d)
    torch.save(state, "training_pipeline/lstm_weights.pt")
    print(f"saved best weights: epoch {epoch}, val loss {val_loss:.4f}")