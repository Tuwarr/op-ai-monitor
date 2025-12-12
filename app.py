from flask import Flask, render_template, jsonify, request
import subprocess
import re
import os
import time

app = Flask(__name__)

# GPIO 操作限流：记录每个引脚的最后操作时间
gpio_last_op = {}
GPIO_COOLDOWN = 0.5  # 同一引脚操作冷却时间（秒）

# 完整 40-Pin 定义 (OrangePi AI Pro)
PIN_DEF = {
    1:  {"name": "3.3V",      "type": "pwr",  "safe": False},
    2:  {"name": "5V",        "type": "pwr",  "safe": False},
    3:  {"name": "SDA7",      "type": "i2c",  "safe": True, "gpio": "GPIO2_12", "group": 2, "pin": 12},
    4:  {"name": "5V",        "type": "pwr",  "safe": False},
    5:  {"name": "SCL7",      "type": "i2c",  "safe": True, "gpio": "GPIO2_11", "group": 2, "pin": 11},
    6:  {"name": "GND",       "type": "gnd",  "safe": False},
    7:  {"name": "GPIO7_02",  "type": "gpio", "safe": True, "gpio": "GPIO7_02", "group": 7, "pin": 2},
    8:  {"name": "TXD0",      "type": "uart", "safe": False},  # 调试串口
    9:  {"name": "GND",       "type": "gnd",  "safe": False},
    10: {"name": "RXD0",      "type": "uart", "safe": False},  # 调试串口
    11: {"name": "GPIO1_03",  "type": "gpio", "safe": True, "gpio": "GPIO1_03", "group": 1, "pin": 3},
    12: {"name": "GPIO7_03",  "type": "gpio", "safe": True, "gpio": "GPIO7_03", "group": 7, "pin": 3},
    13: {"name": "GPIO1_04",  "type": "gpio", "safe": True, "gpio": "GPIO1_04", "group": 1, "pin": 4},
    14: {"name": "GND",       "type": "gnd",  "safe": False},
    15: {"name": "GPIO1_05",  "type": "gpio", "safe": True, "gpio": "GPIO1_05", "group": 1, "pin": 5},
    16: {"name": "GPIO1_08",  "type": "gpio", "safe": True, "gpio": "GPIO1_08", "group": 1, "pin": 8},
    17: {"name": "3.3V",      "type": "pwr",  "safe": False},
    18: {"name": "GPIO1_09",  "type": "gpio", "safe": True, "gpio": "GPIO1_09", "group": 1, "pin": 9},
    19: {"name": "SPI_MOSI",  "type": "spi",  "safe": True, "gpio": "GPIO2_27", "group": 2, "pin": 27},
    20: {"name": "GND",       "type": "gnd",  "safe": False},
    21: {"name": "SPI_MISO",  "type": "spi",  "safe": True, "gpio": "GPIO2_28", "group": 2, "pin": 28},
    22: {"name": "GPIO1_10",  "type": "gpio", "safe": True, "gpio": "GPIO1_10", "group": 1, "pin": 10},
    23: {"name": "SPI_CLK",   "type": "spi",  "safe": True, "gpio": "GPIO2_29", "group": 2, "pin": 29},
    24: {"name": "SPI_CS0",   "type": "spi",  "safe": True, "gpio": "GPIO2_30", "group": 2, "pin": 30},
    25: {"name": "GND",       "type": "gnd",  "safe": False},
    26: {"name": "SPI_CS1",   "type": "spi",  "safe": True, "gpio": "GPIO2_31", "group": 2, "pin": 31},
    27: {"name": "SDA0",      "type": "i2c",  "safe": True, "gpio": "GPIO2_05", "group": 2, "pin": 5},
    28: {"name": "SCL0",      "type": "i2c",  "safe": True, "gpio": "GPIO2_04", "group": 2, "pin": 4},
    29: {"name": "GPIO5_03",  "type": "gpio", "safe": True, "gpio": "GPIO5_03", "group": 5, "pin": 3},
    30: {"name": "GND",       "type": "gnd",  "safe": False},
    31: {"name": "GPIO5_04",  "type": "gpio", "safe": True, "gpio": "GPIO5_04", "group": 5, "pin": 4},
    32: {"name": "PWM0",      "type": "pwm",  "safe": True, "gpio": "GPIO7_00", "group": 7, "pin": 0},
    33: {"name": "PWM1",      "type": "pwm",  "safe": True, "gpio": "GPIO7_01", "group": 7, "pin": 1},
    34: {"name": "GND",       "type": "gnd",  "safe": False},
    35: {"name": "GPIO6_06",  "type": "gpio", "safe": True, "gpio": "GPIO6_06", "group": 6, "pin": 6},
    36: {"name": "GPIO6_07",  "type": "gpio", "safe": True, "gpio": "GPIO6_07", "group": 6, "pin": 7},
    37: {"name": "GPIO6_08",  "type": "gpio", "safe": True, "gpio": "GPIO6_08", "group": 6, "pin": 8},
    38: {"name": "GPIO6_09",  "type": "gpio", "safe": True, "gpio": "GPIO6_09", "group": 6, "pin": 9},
    39: {"name": "GND",       "type": "gnd",  "safe": False},
    40: {"name": "GPIO6_10",  "type": "gpio", "safe": True, "gpio": "GPIO6_10", "group": 6, "pin": 10},
}

RESERVED_DEVICES = [
    ("uart0", "Debug Serial", "reserved"),
    ("i2c0", "I2C Bus", "reserved"),
    ("spi0", "SPI Bus", "reserved"),
]

def get_npu_status():
    try:
        output = subprocess.check_output("sudo npu-smi info -t usages -i 0 -c 0", shell=True).decode()
        ai = re.search(r"Aicore Usage Rate\(%\)\s*:\s*(\d+)", output)
        mem = re.search(r"Memory Usage Rate\(%\)\s*:\s*(\d+)", output)
        return (int(ai.group(1)) if ai else 0, int(mem.group(1)) if mem else 0)
    except:
        return 0, 0

def get_fan_speed():
    try:
        output = subprocess.check_output("sudo npu-smi info -t pwm-duty-ratio", shell=True).decode()
        m = re.search(r"pwm-duty-ratio\(%\)\s*:\s*(\d+)", output)
        return int(m.group(1)) if m else 0
    except:
        return 0

def get_npu_temp():
    try:
        output = subprocess.check_output("sudo npu-smi info -t temp -i 0", shell=True).decode()
        m = re.search(r"Temperature\s*\(C\)\s*:\s*(\d+)", output)
        return int(m.group(1)) if m else 0
    except:
        return 0

def get_device_aliases():
    devices = []
    try:
        for name in os.listdir("/proc/device-tree/aliases/"):
            if name != "name":
                devices.append((name, "Device", "detected"))
    except:
        pass
    if len(devices) < 3:
        for d in RESERVED_DEVICES:
            if d[0] not in [x[0] for x in devices]:
                devices.append(d)
    return devices

def gpio_read(group, pin):
    try:
        out = subprocess.check_output(f"sudo gpio_operate get_value {group} {pin}", shell=True).decode()
        m = re.search(r"value is (\d)", out)
        return int(m.group(1)) if m else -1
    except:
        return -1

def gpio_write(group, pin, val):
    try:
        subprocess.check_output(f"sudo gpio_operate set_direction {group} {pin} 1", shell=True)
        subprocess.check_output(f"sudo gpio_operate set_value {group} {pin} {val}", shell=True)
        return True
    except:
        return False

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/gpio')
def gpio_page():
    return render_template('gpio.html')

@app.route('/api/status')
def api_status():
    ai, mem = get_npu_status()
    return jsonify({"ai_usage": ai, "memory_usage": mem, "fan_speed": get_fan_speed(), "temperature": get_npu_temp()})

@app.route('/api/devices')
def api_devices():
    return jsonify({"devices": get_device_aliases()})

@app.route('/api/pins')
def api_pins():
    """返回完整 40-Pin 状态"""
    result = {}
    for num, info in PIN_DEF.items():
        data = dict(info)
        data["num"] = num
        if info["safe"] and "group" in info:
            data["value"] = gpio_read(info["group"], info["pin"])
        else:
            data["value"] = None
        result[num] = data
    return jsonify(result)

@app.route('/api/pins/<int:num>', methods=['POST'])
def api_pin_toggle(num):
    if num not in PIN_DEF:
        return jsonify({"error": "Invalid pin"}), 400
    info = PIN_DEF[num]
    if not info["safe"]:
        return jsonify({"error": "Pin not safe"}), 403
    if "group" not in info:
        return jsonify({"error": "Not GPIO"}), 400

    # 限流检查：防止快速连续点击
    now = time.time()
    if num in gpio_last_op:
        elapsed = now - gpio_last_op[num]
        if elapsed < GPIO_COOLDOWN:
            return jsonify({"error": "Too fast", "wait": GPIO_COOLDOWN - elapsed}), 429
    gpio_last_op[num] = now

    data = request.get_json() or {}
    val = data.get("value", 0)

    # 输入值验证：只允许 0 或 1
    if val not in (0, 1):
        return jsonify({"error": "Invalid value, must be 0 or 1"}), 400

    gpio_write(info["group"], info["pin"], val)
    new_val = gpio_read(info["group"], info["pin"])
    return jsonify({"num": num, "value": new_val})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
