"""Conditional choice among legal sets. Features see predictions only."""
from itertools import combinations

import numpy as np


class Alternatives:
    def __init__(self, vocab):
        self.answers = ([(vocab[-1],)] + [(v,) for v in vocab[:-1]]
                        + list(combinations(vocab[:-1], 2)))
        self.index = {frozenset(values): k for k, values in enumerate(self.answers)}
        self.active = np.array([[float(v in row) for v in vocab] for row in self.answers])
        self.card = np.eye(3)[self.active[:, :-1].sum(axis=1).astype(int)]
        intersection = self.active @ self.active.T
        sizes = self.active.sum(axis=1)
        self.payoff = intersection / (sizes[:, None] + sizes[None, :] - intersection)
        # Each alternative gets a label prior, a size prior and a shrunken set prior.
        self.columns = np.column_stack([.65 * self.active, self.card, .4 * np.eye(len(sizes))])

    def encode(self, votes):
        return np.array([self.index[frozenset(row)] for row in votes], dtype=int)

    def features(self, votes, other=None):
        """All transforms are row-local and independent of fit/evaluation membership."""
        n, sources = votes.shape
        exact = votes[:, :, None] == np.arange(len(self.answers))
        jaccard = self.payoff[votes]
        member = self.active[votes]
        overlap = member @ self.active.T
        equal_size = self.card[votes] @ self.card.T
        match = ((member[:, :, -1, None] == self.active[:, -1]).astype(float))
        # Share evidence across rare labels, allowing each source distinct reliability.
        in_common = np.concatenate([exact, jaccard, .65 * overlap, .6 * equal_size, .5 * match], axis=1)
        specific = np.concatenate([member[:, k, :-1, None] * self.active.T[None, :-1]
                                   for k in range(sources)], axis=1)
        z = np.ascontiguousarray(np.concatenate([in_common, .55 * specific], axis=1)
                                 .transpose(0, 2, 1)).reshape(n * len(self.answers), -1)
        inputs = [np.ones((n, 1)), .65 * member.mean(axis=1), .55 * self.card[votes].mean(axis=1)]
        if other is not None:
            opposite, votes_other = other
            members = opposite.active[votes_other]
            inputs.extend([.8 * members.mean(axis=1), .6 * opposite.card[votes_other].mean(axis=1),
                           .6 * members[:, :, -1]])
        return np.column_stack(inputs), z

    def fit_predict(self, train, targets, test):
        """Regularized multinomial likelihood, then Bayes action for set Jaccard."""
        from scipy.optimize import minimize
        from scipy.special import softmax, logsumexp

        x, z = train
        y = self.columns
        k = len(self.answers)
        rows = np.arange(len(targets))
        assert len(targets) == len(x) and len(z) == len(targets) * k

        def logits(beta, features):
            a, b = features
            weight = beta[b.shape[1]:].reshape(a.shape[1], y.shape[1])
            return (b @ beta[:b.shape[1]]).reshape(-1, k) + (a @ weight) @ y.T

        def loss(beta):
            scores = logits(beta, train)
            logp = scores - logsumexp(scores, axis=1, keepdims=True)
            value = -logp[rows, targets].sum() + .5 * (beta @ beta)
            error = np.exp(logp)
            error[rows, targets] -= 1
            grad = np.concatenate([z.T @ error.ravel(), (x.T @ error @ y).ravel()])
            return value, grad + beta

        width = z.shape[1] + x.shape[1] * y.shape[1]
        fit = minimize(loss, np.zeros(width), jac=True, method="L-BFGS-B",
                       options={"maxiter": 400, "ftol": 1e-9})
        if not fit.success:
            raise ValueError(f"Conditional fit failed: {fit.message}")
        return softmax(logits(fit.x, test), axis=1) @ self.payoff
