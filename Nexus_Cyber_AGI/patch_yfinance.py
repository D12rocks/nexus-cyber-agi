import yfinance as yf
import requests

session = requests.Session()
session.request = lambda method, url, **kwargs: requests.Session.request(session, method, url, timeout=10, **kwargs)

# We can set this globally for yfinance or patch socket
import socket
socket.setdefaulttimeout(15)
