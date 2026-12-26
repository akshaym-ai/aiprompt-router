import time


class Client:
    def __init__(self, send, sleep=time.sleep):
        self.send = send  # send(url) -> (status, headers, body), may raise ConnectionError
        self.sleep = sleep

    def fetch(self, url):
        return self.send(url)
