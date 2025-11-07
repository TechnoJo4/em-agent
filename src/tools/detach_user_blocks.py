from typing import List, Dict, Any

def detach_user_blocks(users: List[str], agent_state: "AgentState") -> str:
    """
    Detach user-specific memory blocks from the agent. Blocks are preserved for later use.

    Args:
        users: List of user Discord IDs (e.g. ['169175121037099008', '139497941411823616'])
        agent_state: The agent state object containing agent information

    Returns:
        String with detachment results for each user
    """

    try:
        import os
        from letta_client import Letta, LettaEnvironment
        client = Letta(token=os.environ["LETTA_SERVER_PASSWORD"], environment=LettaEnvironment.SELF_HOSTED)
        results = []

        # Get currently attached blocks using the API
        current_blocks = client.agents.blocks.list(agent_id=str(agent_state.id))
        block_label_to_id = {block.label: str(block.id) for block in current_blocks}

        for user_id in users:
            block_label = f"user_{user_id}"

            if block_label in current_block_labels:
                results.append(f"✓ {user_id}: Was attached")
                try:
                    client.agents.blocks.detach(
                        agent_id=str(agent_state.id),
                        block_id=block_label_to_id[block_label]
                    )
                    results.append(f"✓ {handle}: Detached")
                except Exception as e:
                    results.append(f"✗ {handle}: Error during detachment - {str(e)}")
            else:
                results.append(f"✗ {handle}: Not attached")

        return f"Detachment results:\n" + "\n".join(results)
    except Exception as e:
        raise Exception(f"Error attaching user blocks: {str(e)}")

