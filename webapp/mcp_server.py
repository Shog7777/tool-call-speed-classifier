"""MCP server: lets an AI agent (Claude Code, Codex CLI, ...) use the tool-call speed models.

Run from the project root so the relative paths and the Helper package resolve:
    python -m webapp.mcp_server
Register it with an agent, for example Claude Code:
    claude mcp add tool-speed -- python -m webapp.mcp_server
"""
from mcp.server.mcpserver import MCPServer

from webapp import agent_tools

mcp = MCPServer("tool-speed", instructions=(
    "Predict whether an AI coding agent's tool call will be fast (under 100 ms), medium (up to 1 s) or slow "
    "(over 1 s) with three trained classification models. Calls are example calls numbered 0 to 299."))


@mcp.tool()
def list_examples(limit: int = 10) -> dict:
    """List example tool calls (numbered 0 to 299) from sessions the models never saw."""
    return agent_tools.list_examples(limit)


@mcp.tool()
def predict_tool_speed(example_id: int, model: str = agent_tools.DEFAULT_MODEL) -> dict:
    """Predict whether one example call will be fast, medium or slow, with the probability of each class."""
    return agent_tools.predict_tool_speed(example_id, model)


@mcp.tool()
def scheduling_advice(example_id: int) -> dict:
    """Short advice: run this call in the foreground or in the background."""
    return agent_tools.scheduling_advice(example_id)


@mcp.tool()
def compare_models() -> dict:
    """Accuracy and macro F1 of the three models and the two baselines on held-out sessions."""
    return agent_tools.compare_models()


if __name__ == "__main__":
    mcp.run()
