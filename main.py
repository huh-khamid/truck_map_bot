"""Entry point: python main.py"""
from aiohttp import web
from truckbot.app import build_app
from truckbot import config

if __name__ == "__main__":
    web.run_app(build_app(), host="0.0.0.0", port=config.PORT)
