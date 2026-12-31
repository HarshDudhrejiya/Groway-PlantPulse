from flask import Flask, request

app = Flask(__name__)


@app.post("/events")
def receive():
    print(request.headers.get("Idempotency-Key"), request.get_json(), flush=True)
    return "", 204


if __name__ == "__main__":
    app.run(port=5051)
