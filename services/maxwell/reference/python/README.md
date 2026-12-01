# maxwells-defense (Python)

Adaptive proof-of-work defense for AI agents. Attackers need an expected `2^d` SHA-256 queries per solution under a random-oracle model; defenders verify with one hash.

Reference primitive for **T-IB-09 (Adversarial Dissipation Theorem)**, a conditional research model; see [THEOREMS.md](../THEOREMS.md).

## Install

```bash
pip install git+https://github.com/viridis-security/maxwells-defense.git
```

## Use

```python
from fastapi import FastAPI
from maxwells_defense.middleware import FastAPIMaxwellMiddleware
from maxwells_defense.core import StaticDifficultyOracle
import secrets

app = FastAPI()
app.add_middleware(
    FastAPIMaxwellMiddleware,
    server_secret=secrets.token_bytes(32),
    difficulty_oracle=StaticDifficultyOracle(difficulty=18),
    protect_path_prefix="/api/",
)

@app.get("/api/hello")
def hello():
    return {"ok": True}
```

Full documentation, theorems, and the JavaScript client live in the parent reference SDK:

**https://github.com/viridis-security/mcp-services-sdk/tree/main/services/maxwell/reference**

## License

Apache-2.0. See LICENSE in the parent repository.
