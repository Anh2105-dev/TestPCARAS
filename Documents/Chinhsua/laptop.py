from flask import Flask, render_template, request, jsonify
import serial
import requests
from flask_cors import CORS

app = Flask(__name__,  static_folder='static')
CORS(app)

try:
    ser = serial.Serial('COM3', 115200, timeout=1)
except serial.SerialException as e:
    print("Lỗi mở cổng COM:", e)
    ser = None
rasp_ip = "192.168.137.53"
mode = "ps2"
try:
    r = requests.post(f"http://{rasp_ip}:5000/control", json={"mode": "set", "value": "ps2"}, timeout=1)
    print("Cài chế độ PS2 trên Raspberry:", r.json())
except Exception as e:
    print("Không thể chuyển chế độ PS2 trên Raspberry:", e)
@app.route('/')
def index():
    return render_template('index.html', mode=mode)
@app.route('/get_mode')
def get_mode():
    return jsonify({"mode": mode})
@app.route('/control', methods=['POST'])
def control():
    global mode

    data = request.get_json()
    if mode == "ps2" and requests.get(f"http://{rasp_ip}:5000/get_auto_mode").json().get("auto_mode"):
        return jsonify({"status": "ignored", "reason": "Auto mode đang bật, không nhận lệnh PS2"})

    # Nếu có yêu cầu thay đổi chế độ
    if data.get("mode") == "set":
        value = data.get("value")
        if value in ["web", "ps2"]:
            mode = value
            print(f"Đã chuyển sang chế độ: {mode}")
            return jsonify({"status": "ok", "mode": mode})
        else:
            return jsonify({"status": "error", "reason": "Invalid mode"})

    # Nếu đang ở chế độ Web và nhận được lệnh điều khiển
    if mode == "web":
        try:
            if requests.get(f"http://{rasp_ip}:5000/get_auto_mode").json().get("auto_mode"):
                return jsonify({"status": "ignored", "reason": "Auto mode đang bật, không nhận lệnh Web"})
        except Exception as e:
            print("Lỗi khi kiểm tra auto_mode:", e)

    if "cmds" in data:
        cmds = data["cmds"]
        print(f"Lệnh nhận từ Web: {cmds}")
        # Xử lý điều khiển động cơ ở đây...
        return jsonify({"status": "ok", "received": cmds})

    return jsonify({"status": "ignored", "reason": "not in web mode"})

@app.route('/ps2_loop')
def ps2_loop():
    if mode != "ps2":
        return jsonify({"mode": "web"})  # để client biết đang ở chế độ web

    if ser and ser.in_waiting:
        try:
            line = ser.readline().decode().strip()
            print("Arduino:", line)

            if line == "DungPS2":
                return jsonify({"status": "idle"})

            parts = line.split("|")
            commands = parts[0].strip().split(",")
            pwmLeft = 0
            pwmRight = 0

            # Tìm và trích xuất pwm
            for part in parts[1:]:
                if "pwmLeft" in part:
                    pwmLeft = float(part.split(":")[1])
                elif "pwmRight" in part:
                    pwmRight = float(part.split(":")[1])

            # Gửi từng lệnh sang Raspberry Pi
            for cmds in commands:
                cmds = cmds.strip()
                if cmds:
                    try:
                        requests.post(f"http://{rasp_ip}:5000/control", 
                                      json={
                                          "cmds": cmds,
                                          #"cmds": commands,
                                                "pwmLeftPS2": pwmLeft,
                                                "pwmRightPS2": pwmRight}
                    , timeout=0.3)
                    except requests.exceptions.RequestException as e:
                        print(f"Lỗi gửi lệnh '{cmds}' đến Raspberry Pi: {e}")

            return jsonify({
                "status": "ok",
                "commands": commands,
                "pwmLeft": pwmLeft,
                "pwmRight": pwmRight
            })

        except Exception as e:
            return jsonify({"status": "error", "message": str(e)})

    return jsonify({"status": "no_data"})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8000)
