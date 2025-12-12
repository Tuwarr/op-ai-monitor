# OrangePi AI Pro Monitor

Orange Pi AI Pro (华为昇腾 310B NPU) 的 Web 监控控制台。

## 功能

- **系统监控**：实时显示 NPU 算力、内存、风扇转速、温度
- **GPIO 控制**：40-Pin 引脚可视化，点击切换 GPIO 状态
- **安全保护**：GPIO 操作限流（0.5s 冷却），防止快速点击导致硬件问题

## 运行

```bash
# 需要 sudo 权限执行 npu-smi 和 gpio_operate
sudo python3 app.py
```

访问 `http://<IP>:5000`

## 页面

| 路径 | 说明 |
|------|------|
| `/` | 系统监控面板 |
| `/gpio` | GPIO 控制面板 |

## 依赖

- Python 3
- Flask

```bash
pip install flask
```

## 硬件要求

- Orange Pi AI Pro
- 华为昇腾 310B NPU
