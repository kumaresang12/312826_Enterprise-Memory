"""
Data loader for Mem0 implementation.

Flattens Context Frames into semantic text and loads into Mem0.
"""

from mem0_impl.memory_service import MemoryService
from common.sample_data import CONTEXT_FRAMES


def flatten_frame(frame: dict) -> str:
    """
    Flatten a context frame into a semantic text representation.

    Args:
        frame: Context frame dictionary

    Returns:
        Flattened text string
    """
    tags_str = ", ".join(frame.get("tags", []))
    text = (
        f"Context Frame: {frame['name']}. "
        f"Type: {frame['type']}. "
        f"Description: {frame['description']}. "
        f"Tags: {tags_str}."
    )
    return text


def load_context_frames_to_memory(service: MemoryService):
    """
    Load all Context Frames into Mem0 memory.

    Args:
        service: MemoryService instance
    """
    print("\n📦 Loading Context Frames into Mem0+Milvus...")
    for i, frame in enumerate(CONTEXT_FRAMES, 1):
        text = flatten_frame(frame)
        memory_id = service.add_memory(text)
        if memory_id:
            print(f"  ✓ Added {i}/{len(CONTEXT_FRAMES)}: {frame['name']}")
        else:
            print(f"  ✗ Failed to add: {frame['name']}")

    print(f"✓ Loaded {len(CONTEXT_FRAMES)} ContextFrames to Mem0")


def load_all(service: MemoryService):
    """
    Load all data into Mem0.

    Args:
        service: MemoryService instance
    """
    print("\n" + "=" * 60)
    print("MEM0 + MILVUS DATA LOADER")
    print("=" * 60)

    # Load context frames
    load_context_frames_to_memory(service)

    # Print summary
    stats = service.get_memory_stats()
    print(f"\n📊 Memory Service Status:")
    for key, value in stats.items():
        print(f"  {key}: {value}")
