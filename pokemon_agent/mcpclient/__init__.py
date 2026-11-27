"""MCP 客户端、世界门面与 memlab 记忆及知识门面。"""

from pokemon_agent.mcpclient.client import (
    HEALTH_PATH,
    MCP_PATH,
    McpCallTimeout,
    McpClient,
    McpToolError,
    McpTransportError,
    assert_mcp_server_ready,
    health_url,
    mcp_endpoint,
)

__all__ = [
    "HEALTH_PATH",
    "MCP_PATH",
    "McpCallTimeout",
    "MemlabMcpTool",
    "MemlabTool",
    "McpClient",
    "McpToolError",
    "McpTransportError",
    "assert_mcp_server_ready",
    "health_url",
    "mcp_endpoint",
]


def __getattr__(name: str) -> type:
    """按需加载动态记忆门面。"""
    if name == "MemlabMcpTool":
        from .memlab_tool import MemlabMcpTool

        implementation = MemlabMcpTool
    elif name == "MemlabTool":
        from .memlab_local import MemlabTool

        implementation = MemlabTool
    else:
        raise AttributeError(name)
    globals()[name] = implementation
    return implementation
