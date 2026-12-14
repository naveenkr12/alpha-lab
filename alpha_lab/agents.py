"""Thin agent wrappers: each role = (system prompt, structured-output schema, context-building). All numbers in the
context come from deterministic code; agents interpret, they do not compute."""
from __future__ import annotations
import json
from . import prompts as P
from .llm import LLMError


class Agent:
    def __init__(self, llm, cfg, budget):
        self.llm, self.cfg, self.budget = llm, cfg, budget
        self.last_usage = (0, 0)

    def _call(self, role, system, user, schema, ctx=None):
        try:
            res = self.llm.complete_json(role, system, user, schema, ctx=ctx)
        except LLMError as e:
            if e.tokens_in or e.tokens_out:
                self.budget.add_llm(role, e.tokens_in, e.tokens_out)      # billed even though unusable
            raise
        self.budget.add_llm(role, res.tokens_in, res.tokens_out)
        self.last_usage = (res.tokens_in, res.tokens_out)
        return res.parsed


class HypothesisAgent(Agent):
    def propose(self, memory_summary: str, revise_of: dict | None = None) -> dict:
        if revise_of:
            user = ("REVISE the candidate below. Fix what the diagnosis says is wrong while keeping the economic idea. "
                    "Set revision_of to the parent's name and explain revision_reason.\n\nPARENT CANDIDATE AND EVIDENCE:\n" + P.j(revise_of)
                    + "\n\nRESEARCH MEMORY (all candidates so far):\n" + memory_summary)
            ctx = {"mode": "revise", "parent_name": revise_of["thesis"]["name"], "diagnosis": revise_of.get("diagnosis")}
        else:
            user = ("Propose ONE new signal idea that is meaningfully different from everything in the research memory.\n\n"
                    "RESEARCH MEMORY (all candidates so far):\n" + memory_summary)
            ctx = {"mode": "new"}
        return self._call("hypothesis", P.hypothesis_system(self.cfg), user, P.THESIS_SCHEMA, ctx)


class ThesisCritic(Agent):
    def review(self, thesis: dict, memory_summary: str) -> dict:
        user = "THESIS UNDER REVIEW:\n" + P.j(thesis) + "\n\nRESEARCH MEMORY:\n" + memory_summary
        schema = P.CRITIC_THESIS_FIX_SCHEMA if self.cfg.get("llm", {}).get("thesis_fix") else P.CRITIC_THESIS_SCHEMA
        return self._call("critic_thesis", P.critic_thesis_system(self.cfg), user, schema,
                          {"thesis": thesis})


class ImplementationAgent(Agent):
    def write(self, thesis: dict, prev_code: str | None = None, error: str | None = None, attempt: int = 1) -> dict:
        user = "APPROVED THESIS:\n" + P.j(thesis)
        if error:
            user += ("\n\nYOUR PREVIOUS CODE:\n" + (prev_code or "") + "\n\nIT FAILED WITH (fix exactly this, keep the thesis):\n" + error)
        return self._call("implement", P.implement_system(self.cfg), user, P.IMPLEMENT_SCHEMA,
                          {"thesis_name": thesis.get("name"), "attempt": attempt, "error": error})


class ResultsCritic(Agent):
    def review(self, bundle: dict) -> dict:
        user = "EVIDENCE BUNDLE (deterministic, dev sample only):\n" + P.j(bundle)
        return self._call("critic_results", P.critic_results_system(self.cfg), user, P.CRITIC_RESULTS_SCHEMA, {"bundle": bundle})


class SingleAgent(Agent):
    def first(self, memory_summary: str, revise_of: dict | None = None) -> dict:
        if revise_of:
            user = ("REVISE the candidate below (fix what the diagnosis says is wrong, keep the idea).\n\n" + P.j(revise_of)
                    + "\n\nRESEARCH MEMORY:\n" + memory_summary)
            ctx = {"mode": "revise", "parent_name": revise_of["thesis"]["name"], "attempt": 1}
        else:
            user = "Propose and implement ONE new idea, different from everything in memory.\n\nRESEARCH MEMORY:\n" + memory_summary
            ctx = {"mode": "new", "attempt": 1}
        return self._call("single", P.single_system(self.cfg), user, P.SINGLE_SCHEMA, ctx)

    def repair(self, thesis: dict, code: str, error: str, attempt: int) -> dict:
        user = ("YOUR IDEA:\n" + P.j(thesis) + "\n\nYOUR PREVIOUS CODE:\n" + code + "\n\nIT FAILED WITH (fix exactly this; return the same idea):\n" + error)
        return self._call("single", P.single_system(self.cfg), user, P.SINGLE_SCHEMA,
                          {"mode": "repair", "thesis_name": thesis.get("name"), "attempt": attempt, "error": error})
