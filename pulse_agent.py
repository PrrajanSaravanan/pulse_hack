"""Entry point for evaluate.py:

    python ps1-anticipatory-commerce/evaluate.py --agent pulse_agent.py --log outputs/dev_results.jsonl
"""
from pulse import Config, PulseAgent


class Agent(PulseAgent):
    def __init__(self, tools):
        super().__init__(tools, Config())
