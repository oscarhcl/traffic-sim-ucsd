#!/usr/bin/env python3
"""Test individual parking lot availability endpoints."""
import httpx

# Sample endpoints from different providers
TEST_ENDPOINTS = [
    # Visionful
    {
        "id": "P406",
        "url": "https://3b9nc3cdm8.execute-api.us-east-1.amazonaws.com/beta/parking/406/status",
        "provider": "Visionful",
        "method": "GET",
    },
    # Parking Logix
    {
        "id": "P704",
        "url": "https://api.streetsoncloud.com/pl1/location-info",
        "provider": "Parking Logix",
        "method": "POST",
        "body": {"locationId": "P704"},
    },
]

def main():
    client = httpx.Client(timeout=10.0)

    for endpoint in TEST_ENDPOINTS:
        print(f"\n{'='*50}")
        print(f"Testing: {endpoint['id']} ({endpoint['provider']})")
        print(f"URL: {endpoint['url']}")

        try:
            if endpoint.get("method") == "POST":
                response = client.post(endpoint["url"], json=endpoint.get("body", {}))
            else:
                response = client.get(endpoint["url"])

            print(f"Status: {response.status_code}")
            print(f"Response: {response.text[:500]}")

        except Exception as e:
            print(f"Error: {e}")

    client.close()

if __name__ == "__main__":
    main()
