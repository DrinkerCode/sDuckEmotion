import sys
import time
import os
import json
import base64
import hmac
import hashlib
import threading
import datetime
import requests
import pygame
import pyaudio
import websocket # 需要安装: pip install websocket-client
from io import BytesIO
from urllib.parse import urlencode
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QLabel, 
                             QLineEdit, QMenu)
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt6.QtGui import QPixmap, QAction, QCursor
from openai import OpenAI

# ================== 配置区 (请填入你的信息) ==================
# 讯飞 ASR 配置 (控制台获取)
IFLY_APP_ID = "424732ee"
IFLY_API_KEY = "REDACTED"
IFLY_API_SECRET = "REDACTED"

# DeepSeek 配置
DEEPSEEK_API_KEY = "sk-REDACTED"

# 百度 TTS 配置 (用于小鸭说话)
BAIDU_API_KEY = "REDACTED"
BAIDU_SECRET_KEY = "REDACTED"

# 录音参数
FORMAT = pyaudio.paInt16
CHANNELS = 1
RATE = 16000
CHUNK = 8000 # 每一帧的大小

# ================== 讯飞鉴权逻辑 ==================
class XunfeiASR:
    def __init__(self):
        self.host = "iat-api.xfyun.cn"
        self.path = "/v2/iat"

    def create_url(self):
        # 生成 RFC1123 格式的时间戳
        now = datetime.datetime.utcnow()
        date = now.strftime('%a, %d %b %Y %H:%M:%S GMT')
        
        # 拼接签名字符串
        signature_origin = f"host: {self.host}\ndate: {date}\nGET {self.path} HTTP/1.1"
        signature_sha = hmac.new(IFLY_API_SECRET.encode('utf-8'), 
                                 signature_origin.encode('utf-8'), 
                                 digestmod=hashlib.sha256).digest()
        signature_sha = base64.b64encode(signature_sha).decode(encoding='utf-8')
        
        authorization_origin = f'api_key="REDACTED", algorithm="hmac-sha256", headers="host date request-line", signature="{signature_sha}"'
        authorization = base64.b64encode(authorization_origin.encode('utf-8')).decode(encoding='utf-8')
        
        v = {
            "authorization": authorization,
            "date": date,
            "host": self.host
        }
        return f"wss://{self.host}{self.path}?{urlencode(v)}"

# ================== 语音监听线程 ==================
class VoiceThread(QThread):
    recognized_text = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.asr_helper = XunfeiASR()
        self.p = pyaudio.PyAudio()
        self.is_running = True
        self.final_result = ""
        self.ws = None # 保持一个 ws 引用

    def on_message(self, ws, message):
        try:
            data = json.loads(message)
            if data["code"] != 0:
                print(f"讯飞返回错误: {data['message']}")
                ws.close()
                return
            
            result = data["data"]["result"]
            # 只有识别状态为 2 时才是最终结果
            status = data["data"]["status"]
            
            ws_parts = result["ws"]
            content = ""
            for w in ws_parts:
                for r in w["cw"]:
                    content += r["w"]
            self.final_result += content
            
            if status == 2:
                if self.final_result.strip():
                    self.recognized_text.emit(self.final_result)
                ws.close()
        except Exception as e:
            print(f"消息解析异常: {e}")

    def run(self):
        while self.is_running:
            self.final_result = ""
            url = self.asr_helper.create_url()
            
            # 使用同步阻塞方式运行，防止线程无限堆叠
            self.ws = websocket.WebSocketApp(
                url, 
                on_message=self.on_message,
                on_error=lambda ws, e: print(f"连接错误: {e}"),
                on_close=lambda ws, *args: print("### 连接已关闭 ###")
            )
            
            self.ws.on_open = self.on_ws_open
            # run_forever 会阻塞在这里，直到当前连接关闭
            self.ws.run_forever()
            time.sleep(0.5) # 稍微歇一会再开下一个连接

    def on_ws_open(self, ws):
        def run_stream():
            try:
                stream = self.p.open(format=FORMAT, channels=CHANNELS, rate=RATE, 
                                   input=True, frames_per_buffer=CHUNK)
                
                # 1. 发送首帧
                first_frame = {
                    "common": {"app_id": IFLY_APP_ID},
                    "business": {"language": "zh_cn", "domain": "iat", "accent": "mandarin", "vinfo": 1},
                    "data": {"status": 0, "format": "audio/L16;rate=16000", "encoding": "raw", "audio": ""}
                }
                ws.send(json.dumps(first_frame))
                
                # 2. 持续发送
                for _ in range(0, 40): # 约 4-5 秒
                    if not self.is_running or ws.sock is None or not ws.sock.connected:
                        break
                    
                    audio_data = stream.read(CHUNK, exception_on_overflow=False)
                    msg = {
                        "data": {
                            "status": 1, 
                            "audio": base64.b64encode(audio_data).decode('utf-8')
                        }
                    }
                    ws.send(json.dumps(msg))
                    time.sleep(0.04) # 模拟真实语速发送频率

                # 3. 发送尾帧
                if ws.sock and ws.sock.connected:
                    ws.send(json.dumps({"data": {"status": 2, "audio": ""}}))
                
                stream.stop_stream()
                stream.close()
            except Exception as e:
                print(f"流发送异常 (通常是连接已断开): {e}")

        threading.Thread(target=run_stream, daemon=True).start()

# ================== 桌面宠物类 (保持原有逻辑并对接) ==================
class DesktopPet(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        self.initUI()
        
        # 启动讯飞语音识别线程
        self.voice_thread = VoiceThread()
        self.voice_thread.recognized_text.connect(self.handle_ai_logic)
        self.voice_thread.start()

    def initUI(self):
        layout = QVBoxLayout()
        self.chat_label = QLabel("")
        self.chat_label.setStyleSheet("background: white; border-radius: 10px; padding: 10px;")
        self.chat_label.setFixedWidth(200)
        self.chat_label.setWordWrap(True)
        self.chat_label.hide()

        self.pet_img = QLabel()
        self.pet_img.setPixmap(QPixmap("duck.png").scaled(120, 120, Qt.AspectRatioMode.KeepAspectRatio))
        
        self.input_edit = QLineEdit()
        self.input_edit.setPlaceholderText("跟我说话嘎...")
        self.input_edit.returnPressed.connect(lambda: self.handle_ai_logic(self.input_edit.text()))

        layout.addWidget(self.chat_label)
        layout.addWidget(self.pet_img, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.input_edit)
        self.setLayout(layout)

    def handle_ai_logic(self, text):
        if not text: return
        self.input_edit.clear()
        print(f"小鸭听到了: {text}")
        
        # 异步调用 DeepSeek
        threading.Thread(target=self.call_deepseek, args=(text,), daemon=True).start()

    def call_deepseek(self, prompt):
        try:
            client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url="https://api.deepseek.com")
            resp = client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "system", "content": "你是一只可爱的桌宠小鸭，说话带'嘎'。"}, {"role": "user", "content": prompt}]
            )
            content = resp.choices[0].message.content
            QTimer.singleShot(0, lambda: self.show_message(content))
        except Exception as e:
            print(f"AI错误: {e}")

    def show_message(self, text):
        self.chat_label.setText(text)
        self.chat_label.show()
        # 5秒后隐藏
        QTimer.singleShot(5000, self.chat_label.hide)

    # 拖动逻辑略 (同前文)
    def mousePressEvent(self, event):
        self.old_pos = event.globalPosition().toPoint()
    def mouseMoveEvent(self, event):
        delta = event.globalPosition().toPoint() - self.old_pos
        self.move(self.x() + delta.x(), self.y() + delta.y())
        self.old_pos = event.globalPosition().toPoint()




if __name__ == "__main__":
    app = QApplication(sys.argv)
    pet = DesktopPet()
    pet.show()
    sys.exit(app.exec())