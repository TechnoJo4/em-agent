def get_tool_code(tool_name: str) -> str:
    """
    Get the complete source code of one of your tools.

    Args:
        tool_name: Name of the tool. Must begin with "em_".

    Returns:
        Source code of the tool
    """

    try:
        import os
        from letta_client import Letta, LettaEnvironment
        client = Letta(token=os.environ["LETTA_SERVER_PASSWORD"], environment=LettaEnvironment.SELF_HOSTED)

        tools = client.tools.list(name=tool_name)
        if tools and len(tools) > 0:
            return f"```python\n{tools[0].source_code}\n```"
        else:
            return f"Tool `{tool_name}` does not exist"

    except Exception as e:
        raise Exception(f"Error getting tool source code: {str(e)}")
