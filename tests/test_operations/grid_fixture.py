"""Synthetic transport shared with the disposable browser workstation."""

import json

import requests

from climagrid.operations.gridpoint import instant, utc
from climagrid.operations.provider import ROOT, H

T = instant("2027-01-12T19:00:00Z")
HEAD = {"X-ClimaGrid-Request": "workspace"}


def response(data, status=200, **headers):
    r = requests.Response()
    r.status_code = status
    r._content = json.dumps(data).encode()
    r.headers.update(headers)
    return r


def point(x):
    return response(
        {"properties": {"forecastGridData": ROOT + f"/gridpoints/AAA/{x},2"}}
    )


def wind(issue=T):
    return response(
        {
            "properties": {
                "updateTime": utc(issue),
                "windGust": {
                    "uom": "wmoUnit:km_h-1",
                    "values": [
                        {"validTime": utc(T + i * H) + "/PT1H", "value": 82.8}
                        for i in range(72)
                    ],
                },
            }
        },
        ETag="abc",
    )
