import types

def set_tool_code(tool_name: str, source_code: str, args: dict) -> str:
    """
    Set the source code of one of your tools. Creates the tool if it does not exist.

    Args:
        tool_name: Name of the tool. Must begin with "em_".
        source_code: New python source code for the tool.
        args: Descriptions of the arguments. Example: {"tool_name": "Name of the tool.", "source_code": "New python source code for the tool."}

    Returns:
        Confirmation
    """

    if not tool_name.startswith("em_"):
        return f"Error: tool name {tool_name} does not begin with `em_`"

    mod = dict()
    try:
        exec(source_code, mod)
    except:
        return f"Invalid python source code"

    if tool_name not in mod:
        return f"Source code does not contain a {tool_name} function"

    props = dict()
    for name, t in mod[tool_name].__annotations__.items():
        if name not in args:
            return f"Argument mismatch: no description provided for argument {name}"

        props[name] = {
            "type": str(t) if "<" not in str(t) else t.__name__, # avoid <class ''>, prefer dict[str, str] over dict
            "description": args[name]
        }

    import os
    from letta_client import Letta, LettaEnvironment
    client = Letta(token=os.environ["LETTA_SERVER_PASSWORD"], environment=LettaEnvironment.SELF_HOSTED)

    json_schema = {
        "name": tool_name,
        "description": "",
        "parameters": {
            "type": "object",
            "properties": props,
            "required": list(args.keys())
        }
    }

    existing = client.tools.list(name=tool_name)
    if existing and list(existing) > 0:
        client.tools.modify(tool_id=existing[0].id, source_code=source_code, json_schema=json_schema)
        return f"Tool {tool_name} modified"
    else:
        tool = client.tools.upsert(source_code=source_code, tags=["em"])
        return f"Tool {tool.name} created"

