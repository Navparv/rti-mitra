import urllib.request, json, sys

data = json.dumps({"username": "testuser", "password": "P@$$73min"}).encode()
req = urllib.request.Request('http://127.0.0.1:8000/api/v1/auth/password-login', data=data, headers={'Content-Type': 'application/json'})
try:
    res = urllib.request.urlopen(req)
    print(res.read().decode())
except Exception as e:
    print('ERROR', e)
    if hasattr(e, 'read'):
        try:
            print(e.read().decode())
        except Exception:
            pass
    sys.exit(1)
