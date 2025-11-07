def discord_reply(text: str, in_reply_to: str) -> str:
    """
    Send a discord message in reply.

    Args:
        text: Text content of the message to send (max 2000 characters)
        in_reply_to: ID of the message to reply to (e.g. '1393281741908611082')

    Returns:
        String confirming the message has been queued for posting
    """

    if len(text) > 2000:
        raise ValueError(f"Text exceeds 2000 character limit (current: {len(text)} characters)")
    try:
        int(in_reply_to)
    except:
        return f"in_reply_to is not a valid message ID"

    # Return confirmation - the actual posting is handled by main.py
    return f"Reply queued for posting: {text[:50]}{'...' if len(text) > 50 else ''}"
