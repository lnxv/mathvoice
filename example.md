# The Black-Scholes equation

The price $V(S, t)$ of an option on a stock with price $S$ satisfies

$$\frac{\partial V}{\partial t} + \frac{1}{2}\sigma^2 S^2 \frac{\partial^2 V}{\partial S^2} + r S \frac{\partial V}{\partial S} - r V = 0$$

where $\sigma$ is the volatility and $r$ is the risk-free rate.

# Geometric Brownian motion

The stock follows $dS_t = \mu S_t \, dt + \sigma S_t \, dW_t$, so its expected value grows like $\mathbb{E}[S_t] = S_0 e^{\mu t}$.

# A classic

The quadratic formula says $x = \frac{-b \pm \sqrt{b^2-4ac}}{2a}$, and $\sum_{i=1}^{n} i = \frac{n(n+1)}{2}$.
