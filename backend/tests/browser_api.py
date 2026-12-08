"""Only the browser test harness invokes this ASGI app."""

import os

from projectpilot.api import create_app
from projectpilot.embedding import LocalEncoder
from projectpilot.seed import seed
from .support import FixtureEncoder, FixtureRepository, roster

model = LocalEncoder() if os.environ.get("PP_MODEL_TEST") == "1" else FixtureEncoder()
repository = FixtureRepository()
seed(repository, model, roster())
app = create_app(repository, model)
