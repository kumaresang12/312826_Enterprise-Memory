"""
LiteLLM Team Info for Tenant Isolation
Manages per-tenant team creation and configuration
"""

import logging
import requests
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)


class LiteLLMTeamInfo:
    """Service to manage LiteLLM teams for tenant isolation"""
    
    def __init__(self, proxy_url: str, api_key: str):
        """
        Initialize LiteLLM team info
        
        Args:
            proxy_url: LiteLLM proxy URL (e.g., http://localhost:4000)
            api_key: LiteLLM master API key
        """
        self.proxy_url = proxy_url.rstrip('/')
        self.api_key = api_key
        
        logger.info(f"Initialized LiteLLMTeamInfo with proxy: {self.proxy_url}")
    
    
    def get_team_info(self, team_id: str) -> Optional[Dict[str, Any]]:
        """
        Get team information from LiteLLM. This method is used to check if a team exists and retrieve its configuration according to the tenant.
        
        Args:
            team_id: Team identifier
            
        Returns:
            Team information or None if not found
        """
        try:
            url = f"{self.proxy_url}/team/info"
            
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            params = {"team_id": team_id}
            
            response = requests.get(url, params=params, headers=headers, timeout=30)
            
            if response.status_code != 200:
                logger.warning(f"Team {team_id} not found: {response.status_code}")
                return None
            
            return response.json()
            
        except Exception as e:
            logger.error(f"Error retrieving team {team_id}: {e}", exc_info=True)
            return None
    