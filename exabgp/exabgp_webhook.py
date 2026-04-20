#!/usr/bin/env python3
import sys
import urllib.request

API_URL = "http://engine:8000/api/bgp"

for line in sys.stdin:
    try:
        req = urllib.request.Request(
            API_URL, 
            data=line.encode('utf-8'), 
            headers={'Content-Type': 'application/json'}
        )
        urllib.request.urlopen(req, timeout=2)
    except:
        pass