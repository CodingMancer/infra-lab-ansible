#!/usr/bin/env bash

failed=0

for service in nginx infra-lab-app; do
    if systemctl is-active --quiet "$service"; then
        echo "OK   $service is active"
    else
        echo "FAIL $service is not active"
        failed=1
    fi
done

url='http://127.0.0.1/api/health'

if http_code=$(curl -sS --max-time 5 --output /dev/null --write-out '%{http_code}' "$url"); then
    if [[ "$http_code" == 200 ]]; then
        echo "OK   /api/health returned HTTP 200"
    else
        echo "FAIL /api/health returned HTTP $http_code"
        failed=1
    fi
else
    echo "FAIL could not reach /api/health"
    failed=1
fi

exit "$failed"
