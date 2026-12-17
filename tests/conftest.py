import copy
import json
from pathlib import Path

import pytest

from agent_harness import Harness, Policy
from agent_harness.scenarios import default_policy_path

ANALYST = "agent-analyst-1"
OPERATOR = "agent-operator-1"


@pytest.fixture
def policy_dict():
    return copy.deepcopy(json.loads(Path(default_policy_path()).read_text()))


@pytest.fixture
def harness(policy_dict):
    return Harness(Policy.from_dict(policy_dict))


def calls(h: Harness) -> dict[str, int]:
    return {n: t.call_count for n, t in h.tools.items()}
