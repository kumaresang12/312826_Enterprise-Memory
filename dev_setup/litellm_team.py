"""
LiteLLM Team Info for Tenant Isolation
Manages per-tenant team creation and configuration
"""

import logging
import requests
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)


class LiteLLMTeam:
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
    
    def verify_connection(self) -> bool:
        """
        Verify connection to LiteLLM proxy
        
        Returns:
            True if proxy is reachable, False otherwise
        """
        try:
            url = f"{self.proxy_url}/health"
            response = requests.get(url, timeout=10)
            
            if response.status_code == 200:
                logger.info(f"LiteLLM proxy is healthy: {response.status_code}")
                return True
            else:
                logger.warning(f"LiteLLM proxy returned status {response.status_code}")
                return False
                
        except requests.exceptions.ConnectionError as e:
            logger.error(f"Failed to connect to LiteLLM proxy at {self.proxy_url}: {str(e)}")
            return False
        except Exception as e:
            logger.error(f"Error verifying LiteLLM proxy connection: {str(e)}", exc_info=True)
            return False
    
    def create_team(
        self,
        tenant_id: str,
        team_alias: Optional[str] = None,
        max_budget: Optional[float] = None,
        budget_duration: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        tpm_limit: Optional[int] = None,
        rpm_limit: Optional[int] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Create a new team in LiteLLM for tenant isolation
        
        Args:
            tenant_id: Tenant identifier (used as team_id)
            team_alias: User-friendly team name
            max_budget: Maximum budget for the team
            budget_duration: Budget duration (e.g., "1d", "1mo")
            metadata: Additional metadata for the team
            tpm_limit: Tokens per minute limit
            rpm_limit: Requests per minute limit
            
        Returns:
            Team creation response or None if failed
        """
        try:
            team_alias = team_alias or f"tenant-{tenant_id}"
            
            # Prepare request
            url = f"{self.proxy_url}/team/new"
            
            payload = {
                "team_id": tenant_id,  # Use tenant_id as team_id for consistency
                "team_alias": team_alias,
            }
            
            # Add optional parameters
            if max_budget is not None:
                payload["max_budget"] = max_budget
            
            if budget_duration is not None:
                payload["budget_duration"] = budget_duration
            
            if metadata:
                payload["metadata"] = metadata
            
            if tpm_limit is not None:
                payload["tpm_limit"] = tpm_limit
            
            if rpm_limit is not None:
                payload["rpm_limit"] = rpm_limit
            
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            response = requests.post(url, json=payload, headers=headers, timeout=30)
            
            logger.debug(f"Response status code: {response.status_code}")
            logger.debug(f"Response body: {response.text}")
            
            if response.status_code not in [200, 201]:
                logger.error(
                    f"Failed to create team for tenant {tenant_id}: "
                    f"{response.status_code} - {response.text}"
                )
                return None
            
            team_data = response.json()
            logger.info(f"Successfully created team for tenant {tenant_id}: {team_data.get('team_id')}")
            logger.debug(f"Team data: {team_data}")
            
            return team_data
            
        except Exception as e:
            logger.error(f"Error creating team for tenant {tenant_id}: {e}", exc_info=True)
            return None
    
    def get_team_info(self, team_id: str) -> Optional[Dict[str, Any]]:
        """
        Get team information from LiteLLM
        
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
    
    def update_team(
        self,
        team_id: str,
        **kwargs
    ) -> Optional[Dict[str, Any]]:
        """
        Update team configuration
        
        Args:
            team_id: Team identifier
            **kwargs: Fields to update (max_budget, tpm_limit, rpm_limit, etc.)
            
        Returns:
            Updated team info or None if failed
        """
        try:
            url = f"{self.proxy_url}/team/update"
            
            payload = {"team_id": team_id}
            payload.update(kwargs)
            
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            logger.info(f"Updating team {team_id}")
            logger.debug(f"Update payload: {payload}")
            
            response = requests.post(url, json=payload, headers=headers, timeout=30)
            
            if response.status_code != 200:
                logger.error(f"Failed to update team {team_id}: {response.status_code} - {response.text}")
                return None
            
            logger.info(f"Successfully updated team {team_id}")
            return response.json()
            
        except Exception as e:
            logger.error(f"Error updating team {team_id}: {e}", exc_info=True)
            return None
    
    def generate_team_key(
        self,
        team_id: str,
        key_alias: Optional[str] = None,
        duration: Optional[str] = None,
        max_budget: Optional[float] = None,
        budget_duration: Optional[str] = None,
        tpm_limit: Optional[int] = None,
        rpm_limit: Optional[int] = None,
        metadata: Optional[Dict[str, Any]] = None,
        models: Optional[list] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Generate an API key for a team for model access
        
        Args:
            team_id: Team identifier
            key_alias: User-friendly key alias
            duration: Key validity duration (e.g., "30d", "90d")
            max_budget: Maximum budget for the key
            budget_duration: Budget reset duration (e.g., "30d", "1mo")
            tpm_limit: Tokens per minute limit
            rpm_limit: Requests per minute limit
            metadata: Metadata for the key
            models: List of allowed models (empty = all models)
            
        Returns:
            Key generation response with the generated key or None if failed
        """
        try:
            key_alias = key_alias or f"team-{team_id}-key"
            
            url = f"{self.proxy_url}/key/generate"
            
            payload = {
                "team_id": team_id,
                "key_alias": key_alias
            }
            
            # Add optional parameters
            if duration:
                payload["duration"] = duration
            
            if max_budget is not None:
                payload["max_budget"] = max_budget
            
            if budget_duration:
                payload["budget_duration"] = budget_duration
            
            if tpm_limit is not None:
                payload["tpm_limit"] = tpm_limit
            
            if rpm_limit is not None:
                payload["rpm_limit"] = rpm_limit
            
            if metadata:
                payload["metadata"] = metadata
            
            if models:
                payload["models"] = models
            
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            logger.info(f"Generating API key for team {team_id}")
            logger.debug(f"Key generation payload: {payload}")
            
            response = requests.post(url, json=payload, headers=headers, timeout=30)
            
            if response.status_code not in [200, 201]:
                logger.error(
                    f"Failed to generate key for team {team_id}: "
                    f"{response.status_code} - {response.text}"
                )
                return None
            
            key_data = response.json()
            logger.info(f"Successfully generated API key for team {team_id}: {key_data.get('key_alias')}")
            
            return key_data
            
        except Exception as e:
            logger.error(f"Error generating team key for {team_id}: {e}", exc_info=True)
            return None
    
    def check_or_create_team(
        self,
        tenant_id: str,
        team_alias: Optional[str] = None,
        max_budget: Optional[float] = None,
        budget_duration: Optional[str] = None
    ) -> Optional[str]:
        """
        Check if team exists, create if not
        
        Args:
            tenant_id: Tenant identifier
            team_alias: Team alias for new teams
            max_budget: Max budget for new teams
            budget_duration: Budget duration for new teams
            
        Returns:
            Team ID or None if failed
        """
        # First, try to get existing team
        existing_team = self.get_team_info(tenant_id)
        if existing_team:
            logger.info(f"Team already exists for tenant {tenant_id}")
            return existing_team.get('team_id')
        
        # Create new team
        logger.info(f"Team doesn't exist for tenant {tenant_id}, creating...")
        new_team = self.create_team(
            tenant_id=tenant_id,
            team_alias=team_alias,
            max_budget=max_budget,
            budget_duration=budget_duration
        )
        
        if new_team:
            return new_team.get('team_id')
        
        return None
