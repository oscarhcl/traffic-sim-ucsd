#!/usr/bin/env python3
"""Test script to see what UCSD parking API returns."""
import httpx
import json

UCSD_PARKING_API = "https://mobile.ucsd.edu/replatform/v1/qa/webview/parking/parking_lots.json"

def main():
    print(f"Fetching: {UCSD_PARKING_API}\n")

    try:
        response = httpx.get(UCSD_PARKING_API, timeout=30.0)
        print(f"Status: {response.status_code}")
        print(f"Content-Type: {response.headers.get('content-type')}")
        print(f"\nRaw response (first 2000 chars):")
        print(response.text[:2000])

        print(f"\n\nParsed JSON structure:")
        data = response.json()
        print(f"Type: {type(data)}")

        if isinstance(data, dict):
            print(f"Keys: {list(data.keys())}")
            for key in list(data.keys())[:3]:
                print(f"  {key}: {type(data[key])}")
        elif isinstance(data, list):
            print(f"List length: {len(data)}")
            if data:
                print(f"First item type: {type(data[0])}")
                print(f"First item: {json.dumps(data[0], indent=2)[:500]}")

    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
