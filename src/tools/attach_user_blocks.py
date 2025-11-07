from typing import List, Dict, Any

def attach_user_blocks(users: List[str], agent_state: "AgentState") -> str:
    """
    Attach user-specific memory blocks to the agent. Creates blocks if they don't exist.

    Args:
        users: List of user Discord IDs (e.g. ['169175121037099008', '139497941411823616'])
        agent_state: The agent state object containing agent information

    Returns:
        String with attachment results for each user
    """

    try:
        import os
        from letta_client import Letta, LettaEnvironment
        client = Letta(token=os.environ["LETTA_SERVER_PASSWORD"], environment=LettaEnvironment.SELF_HOSTED)
        results = []

        # Get currently attached blocks using the API
        current_blocks = client.agents.blocks.list(agent_id=str(agent_state.id))
        current_block_labels = set()

        for block in current_blocks:
            current_block_labels.add(block.label)

        for user_id in users:
            block_label = f"user_{user_id}"

            # Skip if already attached
            if block_label in current_block_labels:
                results.append(f"✓ {user_id}: Already attached")
                continue

            # Check if block exists or create new one
            try:
                blocks = client.blocks.list(label=block_label)
                if blocks and len(blocks) > 0:
                    block = blocks[0]
                else:
                    block = client.blocks.create(
                        label=block_label,
                        value=f"# User: {user_id}\n\n",
                        limit=5000
                    )

                # Attach block atomically
                client.agents.blocks.attach(
                    agent_id=str(agent_state.id),
                    block_id=str(block.id)
                )

                results.append(f"✓ {user_id}: Block attached")
            except Exception as e:
                results.append(f"✗ {user_id}: Error - {str(e)}")

        return f"Attachment results:\n" + "\n".join(results)
    except Exception as e:
        raise Exception(f"Error attaching user blocks: {str(e)}")

