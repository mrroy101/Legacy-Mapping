import os
from dotenv import load_dotenv

load_dotenv()

def get_azure_client_config() -> dict:
    api_key         = os.getenv("API_KEY")
    endpoint        = os.getenv("ENDPOINT")
    deployment_name = os.getenv("DEPLOYMENT_NAME", "gpt-4.1-mini")
    api_version     = os.getenv("API_VERSION", "2025-01-01-preview")

    if not api_key or not endpoint:
        raise ValueError("API_KEY and ENDPOINT must be set in the .env file.")

    return {
        "api_key":         api_key,
        "endpoint":        endpoint,
        "deployment_name": deployment_name,
        "api_version":     api_version,
    }


# Keep this for anything that still imports get_llm_config
def get_llm_config() -> dict:
    cfg = get_azure_client_config()
    return {
        "config_list": [
            {
                "model":       cfg["deployment_name"],
                "api_key":     cfg["api_key"],
                "base_url":    cfg["endpoint"],
                "api_type":    "azure",
                "api_version": cfg["api_version"],
            }
        ],
        "temperature": 0.2,
        "timeout":     600,
        "cache_seed":  None,
    }