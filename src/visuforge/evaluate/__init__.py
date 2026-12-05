"""Provider-agnostic frontier-model evaluation layer.

Models only ever see ``<dataset>/public`` (PNG bytes + question + answer_format). Private records are read
exclusively by :mod:`visuforge.evaluate.scoring` after responses have been collected.
"""

from visuforge.evaluate.prompt import PROMPT_VERSION, prompt_sha256

__all__ = ["PROMPT_VERSION", "prompt_sha256"]
