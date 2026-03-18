from typing import List, Optional
import uvicorn
from mcp.server.fastmcp import FastMCP
from models.memory_models import Lineage
from services.store import store_memory, get_memory, all_memories
from services.policy import apply_policy, check_create_permission, check_access_permission
from services.vector_store import search_index

mcp = FastMCP(name="memory-mcp")

@mcp.tool()
def memory_store(
    content: str,
    owner: str,
    lineage: dict,
    tags: Optional[List[str]] = None,
    user: Optional[str] = None
):
    """
    Store a new memory with semantic embedding and lineage.
    
    Args:
        content: Memory content to store
        owner: Owner of the memory (who it belongs to)
        lineage: Lineage information with source and parent_id
        tags: Optional list of tags
        user: User making the request (required for policy check)
    
    Returns:
        Stored memory object or error message
    """
    if not user:
        return {"error": "user parameter is required for policy enforcement"}
    
    tags = tags or []
    lineage_obj = Lineage(**lineage)
    
    permission = check_create_permission(content, owner, lineage_obj, user, is_admin=False)
    if not permission.allowed:
        return {"error": f"Policy denied: {permission.reason}", "status": "forbidden"}
    
    memory = store_memory(content, owner, tags, lineage_obj)
    return {
        "success": True,
        "memory": memory.model_dump(),
        "policy_check": f"Stored with lineage source: {lineage_obj.source}"
    }

@mcp.tool()
def memory_get(memory_id: str, user: str):
    """
    Get memory by ID with access control.
    
    Args:
        memory_id: ID of the memory to retrieve
        user: User making the request
    
    Returns:
        Memory object if user has access, error otherwise
    """
    memory = get_memory(memory_id)
    if not memory:
        return {"error": "Memory not found"}
    
    permission = check_access_permission(memory, user, is_admin=False)
    if not permission.allowed:
        return {"error": f"Access denied: {permission.reason}", "status": "forbidden"}
    
    return memory.model_dump()


@mcp.tool()
def memory_search(query: str, user: str, top_k: int = 5):
    """
    Search memories using semantic similarity with policy-filtered results.
    
    The search applies OPA policy checks - users only see their own memories.
    
    Args:
        query: Search query string
        user: User making the request (for policy filtering)
        top_k: Maximum number of results to return
    
    Returns:
        List of memories matching query that user can access, with similarity scores
    """
    print(f"Searching for: '{query}' from user: {user}")
    
    search_results = search_index(query, k=top_k)
    print(f"FAISS returned {len(search_results)} results")
    
    matches = [memory for memory, score in search_results]
    
    allowed = apply_policy(matches, user, is_admin=False)
    
    results = []
    for memory in allowed:
        memory_dict = memory.model_dump()
        for m, score in search_results:
            if m.id == memory.id:
                memory_dict["similarity_score"] = score
                break
        results.append(memory_dict)
    
    print(f"Policy-filtered results: {len(results)} accessible memories")
    return {
        "results": results,
        "total_found": len(search_results),
        "accessible": len(results),
        "policy": "User can only see own memories"
    }


@mcp.tool()
def memory_lineage(memory_id: str, user: str):
    """
    Get lineage pointers for a memory with access control.
    
    Args:
        memory_id: ID of the memory
        user: User making the request
    
    Returns:
        Lineage information if user has access, error otherwise
    """
    memory = get_memory(memory_id)

    if not memory:
        return {"error": "Memory not found"}
    
    permission = check_access_permission(memory, user, is_admin=False)
    if not permission.allowed:
        return {"error": f"Lineage access denied: {permission.reason}", "status": "forbidden"}

    return {
        "memory_id": memory_id,
        "content": memory.content,
        "owner": memory.owner,
        "lineage": memory.lineage.model_dump() if memory.lineage else None,
        "lineage_source": memory.lineage.source if memory.lineage else None,
        "parent_reference": memory.lineage.parent_id if memory.lineage else None
    }

@mcp.resource("memory://{memory_id}")
def memory_resource(memory_id: str):
    """
    Access memory via memory:// resource URI.
    
    Direct resource access that returns memory contents.
    """
    memory = get_memory(memory_id)
    if not memory:
        return {"error": "Memory not found"}
    return memory.model_dump()

if __name__ == "__main__":
    uvicorn.run(mcp.streamable_http_app, host="0.0.0.0", port=2000)