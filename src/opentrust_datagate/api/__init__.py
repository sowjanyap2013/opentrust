"""Optional local read-only HTTP summary."""
from fastapi import FastAPI, HTTPException

from ..cli import summary
from ..provenance import latest, read_evaluation

app = FastAPI(title="OpenTrust DataGate", docs_url=None, redoc_url=None)


@app.get("/evaluation")
def evaluation() -> dict[str, object]:
    try:
        run = read_evaluation(latest("evaluated")[1])
    except Exception:
        raise HTTPException(404, "evaluation unavailable") from None
    return {k: v for k, v in summary(run).items() if k != "candidate"}
