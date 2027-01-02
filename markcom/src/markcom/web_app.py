import json
import sys
import webbrowser
from ipaddress import IPv4Address
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from starlette.staticfiles import StaticFiles

from markcom.own_origin import OwnOriginOnly, local_url

ROOT_PATH: str = "/"


def create_api(title: str) -> FastAPI:
    # code generated from the API names its functions after ours
    return FastAPI(title=title, generate_unique_id_function=lambda route: route.name)


def print_openapi(api: FastAPI) -> None:
    json.dump(api.openapi(), sys.stdout)


def serve_with_page(api: FastAPI, page_folder: Path, host: IPv4Address, port: int) -> None:
    api.mount(ROOT_PATH, StaticFiles(directory=page_folder, html=True))
    api.add_middleware(OwnOriginOnly, host=host, port=port)
    # log_config=None: configure_logging has already set up the log
    config: uvicorn.Config = uvicorn.Config(api, host=str(host), port=port, log_config=None)
    with config.bind_socket() as listener:
        # listening first, so the browser can't arrive before the server is ready
        listener.listen()
        _ = webbrowser.open(str(local_url(host, port)))
        uvicorn.Server(config).run([listener])
