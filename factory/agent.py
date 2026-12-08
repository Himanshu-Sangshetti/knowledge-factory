"""The curator, deployed as a Managed Deep Agent. Pick a hosted model with KF_MODEL.
Its instructions and skills are copied next to this file by scripts/sync_factory.py.
"""

from managed_deepagents import define_deep_agent

from knowledge_factory.curator import make_tools
from knowledge_factory.models import make_model

agent = define_deep_agent(
    name="knowledge-curator",
    model=make_model(),
    tools=make_tools()[0],
)
