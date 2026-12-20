from flask import Flask, render_template, jsonify, request

app = Flask(__name__)

# Latest traffic information received from the controller
traffic_state = {
    "direction": "NS",
    "state": "GREEN",
    "remaining": 0,
    "emergency": False
}


@app.route("/")
def home():
    return render_template("index.html")


# Controller sends traffic information here
@app.route("/update", methods=["POST"])
def update():

    global traffic_state

    data = request.get_json()

    if data:
        traffic_state.update(data)

    return jsonify({
        "status": "ok"
    })


# Website gets the latest traffic information here
@app.route("/api/state")
def get_state():

    return jsonify(traffic_state)


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )