import subprocess
import sys
import time
import random
import psutil
import os
import emotion_onece
import tempfile
import requests
import pygame
import pyaudio
import wave
import json
import threading
import speech_recognition as sr
import base64
import hmac
import hashlib
import datetime
import websocket # 需要安装: pip install websocket-client
from io import BytesIO
from urllib.parse import urlencode
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QLabel,
                             QLineEdit, QMenu, QPushButton, QHBoxLayout)
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal, QPoint
from PyQt6.QtGui import QPixmap, QAction, QCursor, QScreen
from openai import OpenAI
from PIL import ImageGrab
import oc_openclaw
import openclaw_start


# 检测系统类型
SYSTEM_TYPE = sys.platform

# 获取资源文件路径
def resource_path(relative_path):
    """获取资源文件的绝对路径"""
    try:
        # PyInstaller 打包后的路径
        base_path = sys._MEIPASS
    except Exception:
        # 开发环境路径
        base_path = os.path.abspath('.')
    return os.path.join(base_path, relative_path)
# ================== 配置区 (填入你的 Key) ==================
DEEPSEEK_API_KEY = "sk-REDACTED"
BAIDU_APP_ID = "7514637"
BAIDU_API_KEY = "REDACTED"
BAIDU_SECRET_KEY = "REDACTED"

# 科大讯飞星火认知大模型API配置
XUNFEI_API_KEY = "REDACTED"
XUNFEI_API_SECRET = "REDACTED"
XUNFEI_APP_ID = "424732ee"  # 科大讯飞APP ID
XUNFEI_CHAT_URL = "wss://spark-api.xf-yun.com/v4.0/chat"  # WebSocket API地址
XUNFEI_MODEL = "Spark Ultra-32K"  # 新的模型名称
XUNFEI_API_PASSWORD = "REDACTED"  # 新的API password

# 讯飞 ASR 配置 (控制台获取)
IFLY_APP_ID = "424732ee"
IFLY_API_KEY = "REDACTED"
IFLY_API_SECRET = "REDACTED"

# 百度API地址 (保留用于语音合成)
BAIDU_TOKEN_URL = "https://aip.baidubce.com/oauth/2.0/token"
BAIDU_TTS_URL = "http://tsn.baidu.com/text2audio"

# TTS配置
TTS_VOICE = 5
TTS_SPEED = 5
TTS_PITCH = 12
TTS_VOLUME = 5
TTS_FORMAT = 3

# 录音参数
FORMAT = pyaudio.paInt16
CHANNELS = 1
RATE = 16000
CHUNK = 8000 # 每一帧的大小
SILENCE_TIMEOUT = 1.0
MAX_RECORD_SECONDS = 10
ENERGY_THRESHOLD_FACTOR = 0.5   # 能量阈值系数（调低以提高灵敏度）
VOICE_START_THRESHOLD = 1       # 连续超过能量阈值的次数（调低以更快触发录音）

# 结束语数组：避免 if-else，直接随机抽取
GOODBYE_WORDS = ["再见啦，小鸭去睡觉咯~", "记得想我哦，拜拜！", "小鸭隐身！咻——", "下次见，我会一直在这等你的。"]
# =========================================================

# -------------------- 日志函数 --------------------
def log_info(msg):
    current_time = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    print(f"[INFO] {current_time} {msg}")

def log_warn(msg):
    current_time = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    print(f"[WARN] {current_time} {msg}")

def log_error(msg):
    current_time = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    print(f"[ERROR] {current_time} {msg}")

def log_debug(msg):
    current_time = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    print(f"[DEBUG] {current_time} {msg}")



# ================== 讯飞鉴权逻辑 ==================
class XunfeiASR:
    def __init__(self):
        self.host = "iat-api.xfyun.cn"
        self.path = "/v2/iat"

    def create_url(self):
        # 生成 RFC1123 格式的时间戳
        now = datetime.datetime.now(datetime.UTC)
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
    speech_end = pyqtSignal()  # 语音结束信号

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
                # 发送语音结束信号
                self.speech_end.emit()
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
                    tail_frame = {"data": {"status": 2, "audio": ""}}
                    ws.send(json.dumps(tail_frame))

                stream.stop_stream()
                stream.close()
            except Exception as e:
                print(f"流发送异常 (通常是连接已断开): {e}")

        threading.Thread(target=run_stream, daemon=True).start()



# -------------------- 百度API通用token管理 --------------------
class BaiduToken:
    _token = None
    _expire_time = 0

    @classmethod
    def get_access_token(cls):
        if cls._token and time.time() < cls._expire_time:
            return cls._token
        params = {
            'grant_type': 'client_credentials',
            'client_id': BAIDU_API_KEY,
            'client_secret': BAIDU_SECRET_KEY
        }
        try:
            resp = requests.post(BAIDU_TOKEN_URL, params=params, timeout=5)
            resp.raise_for_status()
            result = resp.json()
            if 'access_token' in result:
                cls._token = result['access_token']
                cls._expire_time = time.time() + result.get('expires_in', 2592000) - 60
                log_info("百度access_token获取成功")
                return cls._token
            else:
                log_error(f"获取token失败：{result}")
                return None
        except Exception as e:
            log_error(f"获取token异常：{e}")
            return None



# -------------------- 百度语音合成 --------------------
class TTSWorker(QThread):
    audio_ready = pyqtSignal(bytes)
    error = pyqtSignal(str)
    finished = pyqtSignal()

    def __init__(self, text):
        super().__init__()
        self.text = text
        self._is_running = True

    def run(self):
        try:
            if not self._is_running:
                return

            token = BaiduToken.get_access_token()
            if not token:
                self.error.emit("无法获取百度token")
                return

            params = {
                'tex': self.text,
                'tok': token,
                'cuid': 'duck_assistant',
                'ctp': 1,
                'lan': 'zh',
                'spd': TTS_SPEED,
                'pit': TTS_PITCH,
                'vol': TTS_VOLUME,
                'per': TTS_VOICE,
                'aue': TTS_FORMAT
            }

            if not self._is_running:
                return

            resp = requests.post(BAIDU_TTS_URL, data=params, timeout=15)
            content_type = resp.headers.get('Content-Type', '')
            if 'audio/' in content_type:
                self.audio_ready.emit(resp.content)
                log_info("TTS音频合成成功")
            else:
                error = resp.json()
                self.error.emit(f"TTS错误: {error}")
        except Exception as e:
            self.error.emit(f"TTS请求异常: {e}")
        finally:
            self.finished.emit()

    def stop(self):
        self._is_running = False

class AIProcessor:
    """处理 DeepSeek 对话逻辑"""

    @staticmethod
    def text_to_speech(text):
        """使用百度语音合成API将文本转换为语音"""
        # def filter_text(text):
        #     """过滤掉括号里的内容"""
        #     import re
        #     # 过滤英文圆括号
        #     text = re.sub(r'\([^()]*\)', '', text)
        #     # 过滤中文圆括号
        #     text = re.sub(r'（[^（）]*）', '', text)
        #     # 过滤方括号
        #     text = re.sub(r'\[[^\[\]]*\]', '', text)
        #     # 过滤花括号
        #     text = re.sub(r'\{[^\{\}]*\}', '', text)
        #     # 过滤尖括号
        #     text = re.sub(r'<[^<>]*>', '', text)
        #     # 过滤表情符号（可选）
        #     text = re.sub(r'[\(\)\[\]\{\}\<>\(\)（）【】]', '', text)
        #     # 移除多余的空格
        #     text = re.sub(r'\s+', ' ', text).strip()
        #     return text

        def play_audio(audio_data):
            try:
                # 使用BytesIO处理音频数据
                audio_stream = BytesIO(audio_data)

                # 初始化pygame mixer，添加错误处理
                try:
                    # 尝试初始化pygame mixer
                    pygame.mixer.init()
                except pygame.error as e:
                    log_error(f"音频设备初始化失败：{e}")
                    # 即使音频设备初始化失败，也继续执行，避免程序崩溃
                    return

                try:
                    # 加载并播放音频
                    pygame.mixer.music.load(audio_stream)
                    pygame.mixer.music.play()

                    # 等待播放完成
                    while pygame.mixer.music.get_busy():
                        time.sleep(0.1)
                except pygame.error as e:
                    log_error(f"音频播放失败：{e}")
                finally:
                    # 清理
                    try:
                        pygame.mixer.quit()
                    except:
                        pass
                    log_info("音频播放完成")
            except Exception as e:
                log_error(f"播放失败：{e}")

        # 使用Python的threading模块而不是QThread
        import threading
        def tts_thread():
            token = BaiduToken.get_access_token()
            if not token:
                log_error("无法获取百度token")
                return

            # 过滤括号里的内容
            # filtered_text = filter_text(text)
            # log_info(f"原始文本: {text}")
            # log_info(f"过滤后文本: {filtered_text}")

            params = {
                'tex': text,
                'tok': token,
                'cuid': 'duck_assistant',
                'ctp': 1,
                'lan': 'zh',
                'spd': TTS_SPEED,
                'pit': TTS_PITCH,
                'vol': TTS_VOLUME,
                'per': TTS_VOICE,
                'aue': TTS_FORMAT
            }

            try:
                resp = requests.post(BAIDU_TTS_URL, data=params, timeout=15)
                content_type = resp.headers.get('Content-Type', '')
                if 'audio/' in content_type:
                    play_audio(resp.content)
                    log_info("TTS音频合成成功")
                else:
                    error = resp.json()
                    log_error(f"TTS错误: {error}")
            except Exception as e:
                log_error(f"TTS请求异常: {e}")

        # 启动线程
        thread = threading.Thread(target=tts_thread)
        thread.daemon = True
        thread.start()

    @staticmethod
    def get_deepseek_response(prompt, chat_history=None):
        try:
            log_debug(f"开始调用DeepSeek API，提示词: {prompt}")
            log_debug(f"对话历史长度: {len(chat_history) if chat_history else 0}")

            # 按文档要求初始化 OpenAI 客户端
            log_debug("初始化OpenAI客户端")
            client = OpenAI(
                api_key=REDACTED
                base_url="https://api.deepseek.com"  # 文档指定的 base_url
            )

            # 构建消息列表，包含系统消息和对话历史
            log_debug("构建消息列表")
            messages = [
                {"role": "system", "content": "你是一只叫小鸭的可爱桌宠，说话语气萌萌的。请直接回答问题，不要在回答中包含括号内的动作描述，只输出纯文本内容。"}
            ]

            # 添加对话历史
            if chat_history:
                log_debug(f"添加{len(chat_history)}条对话历史")
                for entry in chat_history:
                    if "user" in entry:
                        messages.append({"role": "user", "content": entry["user"]})
                    if "ai" in entry:
                        messages.append({"role": "assistant", "content": entry["ai"]})

            # 添加当前用户消息
            messages.append({"role": "user", "content": prompt})
            log_debug(f"消息列表长度: {len(messages)}")

            # 调用对话 API（和文档示例完全一致）
            log_debug("调用DeepSeek API")
            response = client.chat.completions.create(
                model="deepseek-chat",  # 文档指定的模型名
                messages=messages,
                stream=False  # 非流式输出（和文档一致）
            )

            # 按文档方式解析返回结果
            log_debug("解析API响应")
            result = response.choices[0].message.content
            log_debug(f"API响应长度: {len(result)}")
            return result

        except Exception as e:
            error_message = str(e)
            log_error(f"DeepSeek API调用错误: {error_message}")
            import traceback
            log_error(f"错误详情: {traceback.format_exc()}")

            # 分析错误类型并提供具体提示
            if "API key" in error_message or "api_key" in error_message:
                return "哎呀，小鸭的 API 密钥好像有问题嘎...请检查密钥是否正确设置！"
            elif "network" in error_message.lower() or "connect" in error_message.lower():
                return "哎呀，小鸭的网络连接好像断了嘎...请检查网络连接！"
            elif "model" in error_message.lower():
                return "哎呀，小鸭的模型配置好像有问题嘎...请检查模型名称是否正确！"
            elif "quota" in error_message.lower() or "limit" in error_message.lower():
                return "哎呀，小鸭的 API 配额好像用完了嘎...请稍后再试或检查 API 使用情况！"
            else:
                return f"哎呀，小鸭的小脑袋出问题了嘎...({error_message})"

class OpenClawGatewayThread(QThread):
    started_success = pyqtSignal()
    error_occurred = pyqtSignal(str)

    def __init__(self, command="openclaw gateway"):
        super().__init__()
        self.command = command
        self.process = None

    def run(self):
        try:
            # 启动子进程，不等待，并使其独立于父进程
            if sys.platform == 'win32':
                self.process = subprocess.Popen(
                    self.command,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    shell=True,
                    creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
                )
            else:
                self.process = subprocess.Popen(
                    self.command,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    shell=True,
                    start_new_session=True
                )
            # 立即返回，线程结束
            self.started_success.emit()
        except Exception as e:
            self.error_occurred.emit(str(e))
#工作线程防止死机
class OpenClawThread(QThread):
    result_ready = pyqtSignal(str)
    error_occurred = pyqtSignal(str)

    def __init__(self, message):
        super().__init__()
        self.message = message

    def run(self):
        try:
            cmd = f'openclaw agent --to +8617368489614 --message "{self.message}"'
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                shell=True,
                encoding='utf-8',
                errors='replace'
            )
            stdout, stderr = proc.communicate(timeout=600)
            if proc.returncode != 0:
                self.error_occurred.emit(stderr or "任务执行失败了")
            else:
                self.result_ready.emit(stdout)
        except subprocess.TimeoutExpired:
            proc.kill()
            self.error_occurred.emit("小鸭帮你做的太慢了")
        except Exception as e:
            self.error_occurred.emit(str(e))

class DesktopPet(QWidget):
    def remind_rest(self):
        """60分钟休息提醒，调用AI生成内容"""
        # 1. 如果处于隐藏状态，先唤醒（显示输入框和正常图片）
        if self.is_hidden:
            self.show_input()
            QTimer.singleShot(500, self._do_rest_remind)
        else:
            self._do_rest_remind()

    def _do_rest_remind(self):
        """执行休息提醒的核心逻辑"""
        # 构建提示词，让AI生成友好的休息建议
        current_time = datetime.datetime.now().strftime("%H:%M")
        emotion=emotion_onece.run_once()
        print(f"用户情绪为{emotion}");
        prompt = f"现在是{current_time}，现在他的情绪是{emotion}，他已经学习了60分钟，需要根据情绪提醒用户休息一下。请用可爱、温暖的话语提醒用户休息，建议做一些伸展、喝水等活动。不要包含括号内的动作描述，直接输出纯文本,尽量简短些。"

        # 获取最近对话历史（可选，让AI回复更有连贯性）
        recent_history = self.chat_cache[-5:] if len(self.chat_cache) > 5 else self.chat_cache

        # 调用AI生成提醒内容
        reply = AIProcessor.get_deepseek_response(prompt, recent_history)

        # 如果AI调用失败，回退到默认提醒
        if not reply or "哎呀" in reply:
            reply = "该休息啦！小鸭建议你站起来活动一下，看看远方，喝点水哦～"

        # 显示并语音播报提醒
        self.start_typing(reply)

        # # 可以选择将这次提醒保存到聊天记录（方便AI后续参考）
        # self.save_chat("系统休息提醒", reply)

    def __init__(self):
        super().__init__()
        self.openclaw_thread = None
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.full_text = ""
        self.is_typing = False
        self.last_click_time = 0
        self.finish_time = 0  # 说话结束时间
        self.is_hidden = False  # 是否缩回窝里

        # 在主线程中创建并启动线程
        self.gateway_thread = OpenClawGatewayThread("openclaw gateway")
        self.gateway_thread.started_success.connect(lambda: log_info("Gateway 启动成功"))
        self.gateway_thread.error_occurred.connect(lambda e: log_error(f"Gateway 启动失败: {e}"))
        self.gateway_thread.start()

        # 缓存管理
        self.chat_cache = []  # 内存中的聊天缓存
        self.plan_cache = []  # 内存中的计划缓存
        # 沙箱环境中不使用文件缓存
        self.data_dir = None
        self.chat_file = None
        self.plan_file = None

        # 启动清理定时器（每天检查一次）
        self.cleanup_timer = QTimer()
        self.cleanup_timer.setInterval(86400000)  # 24小时
        self.cleanup_timer.timeout.connect(self.cleanup_cache)
        self.cleanup_timer.start()

        # 初始检查清理
        self.cleanup_cache()

        self.initUI()

        # 启动讯飞语音识别线程
        self.voice_thread = VoiceThread()
        self.voice_thread.recognized_text.connect(self.handle_ai_logic)
        self.voice_thread.speech_end.connect(self.handle_speech_end)
        self.voice_thread.start()

        # 无活动定时器
        self.idle_timer = QTimer()
        self.idle_timer.setInterval(6000)  # 默认60秒
        self.idle_timer.timeout.connect(self.hide_input)
        self.idle_timer.start()

        # 磁盘空间检测定时器（10分钟）
        # self.disk_timer = QTimer()
        # self.disk_timer.setInterval(600000)  # 10分钟
        # self.disk_timer.timeout.connect(self.check_disk_space)
        # self.disk_timer.start()

        # 60分钟休息提醒
        self.rest_timer = QTimer()
        self.rest_timer.setSingleShot(False)
        self.rest_timer.setInterval(60 * 60 * 1000)  # 60分钟 = 3600000 毫秒
        self.rest_timer.timeout.connect(self.remind_rest)  # 超时后调用 remind_rest
        self.rest_timer.start()

        # 初始检查磁盘空间
        self.check_disk_space()

    def initUI(self):
        layout = QVBoxLayout()
        # 宠物图
        self.pet_label = QLabel(self)
        self.pet_label.setPixmap(QPixmap(resource_path("duck.png")).scaled(150, 150, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

        # 对话气泡
        self.chat_label = QLabel("")
        self.chat_label.setWordWrap(True)
        self.chat_label.setFixedWidth(200)
        self.chat_label.setStyleSheet("background: rgba(255,255,255,220); border-radius:15px; padding:12px; font-family:'Microsoft YaHei';")
        self.chat_label.hide()

        # 输入框
        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("输入对话...")
        self.input_box.setStyleSheet("border-radius:10px; padding:5px; border:1px solid #ccc;")
        self.input_box.returnPressed.connect(self.send_to_ai)
        self.input_box.textChanged.connect(self.reset_idle_timer)

        layout.addWidget(self.chat_label)
        layout.addWidget(self.pet_label, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.input_box)
        self.setLayout(layout)

        # 打字机定时器
        self.type_timer = QTimer()
        self.type_timer.timeout.connect(self.tick_typing)

        # 文字消失定时器
        self.hide_text_timer = QTimer()
        self.hide_text_timer.setInterval(20000)  # 20秒
        self.hide_text_timer.timeout.connect(self.hide_chat_label)

    def on_openclaw_result(self, output):
        """处理 openclaw 命令成功返回的输出"""
        # 限制输出长度，避免过长影响 UI
        if len(output) > 200:
            output = output[:200] + "..."
        # 显示结果（也可选择朗读）
        self.start_typing(f"结果出来啦：{output}")

    def on_openclaw_error(self, error):
        """处理 openclaw 命令执行错误"""
        self.start_typing(f"哎呀，小鸭出错了：{error}")

    def handle_ai_logic(self, text):
        try:
            log_debug(f"开始处理AI逻辑，输入: {text}")
            if not text:
                log_debug("输入为空，跳过处理")
                return
            print(f"小鸭听到了: {text}")

            # 缩小状态只监听"小鸭小鸭"
            if self.is_hidden:
                log_debug("当前处于缩小状态")
                if "小鸭小鸭" in text:
                    log_info("唤醒小鸭，切换到正常状态")
                    # 唤醒小鸭，切换到正常状态
                    self.show_input()
                return

            # 正常状态下的处理逻辑
            # 重置无活动定时器
            self.reset_idle_timer()
            log_debug("重置无活动定时器")

            # 1. 检查是否是再见 (使用数组和关键字判断)
            exit_keywords = ["再见", "拜拜", "关闭", "下线"]
            if any(word in text for word in exit_keywords):
                log_info("检测到退出指令")
                farewell = random.choice(GOODBYE_WORDS)
                self.start_typing(farewell)
                log_info(f"6秒后退出程序，再见消息: {farewell}")
                QTimer.singleShot(6000, QApplication.quit) # 6秒后真正退出
                return

            # 2. 检查是否是提醒指令
            reminder_keywords = ["提醒", "多久后", "之后", "分钟", "小时", "秒"]
            if any(keyword in text for keyword in reminder_keywords):
                log_info("检测到提醒指令")
                self.handle_reminder(text)
                return

            # 3. 检查是否喊"小鸭"
            if "小鸭" in text:
                log_info("检测到呼唤小鸭")
                self.start_typing("哎~ 小鸭在这里呢嘎！有什么事吗？")
                return

            # 4. 检查是否是时间相关问题
            time_keywords = ["现在几点", "几点了", "现在是几点", "屏幕现在几点", "屏幕上现在几点"]
            if any(keyword in text for keyword in time_keywords):
                log_info("检测到时间查询")
                # 直接获取系统时间，不依赖Tesseract
                current_time = self.get_current_time()
                reply = f"现在是 {current_time} 哦！小鸭时刻关注着时间呢～"
                log_info(f"时间查询回复: {reply}")
                self.start_typing(reply)
                self.save_chat(text, reply)
                return

            # 5. 检查是否需要查看屏幕内容
            screen_keywords = ["屏幕","查看屏幕", "看看屏幕", "屏幕内容", "屏幕上有什么", "看看我在看什么", "看屏幕", "看这里","注视","look","watch"]
            log_info(f"检查屏幕识别关键词: {text}")
            for keyword in screen_keywords:
                if keyword in text:
                    log_info(f"匹配到关键词: {keyword}")
                    self.handle_screen_content()
                    return

            # 6. 检查是否为龙虾调用
            task_keywords =  [
                                "帮我", "请你", "能不能", "帮我写", "帮我弄",
                                "帮我做", "帮我查", "帮我生成", "帮我写个",
                                "写个", "写一个", "生成一个", "弄一个",
                                "我需要", "我想", "能不能帮我", "麻烦你",
                                "帮我看看", "帮我解决", "帮我实现", "帮我搞"
                            ]


            if any(keyword in text for keyword in task_keywords):
                log_info(f"检查任务派发关键词: {text}")
                self.start_typing("小鸭已经着手去干啦！你就等着吧")
                self.openclaw_thread = OpenClawThread(text)  # 保存为实例属性
                self.openclaw_thread.result_ready.connect(self.on_openclaw_result)
                self.openclaw_thread.error_occurred.connect(self.on_openclaw_error)
                self.openclaw_thread.start()
                return

            # 4. 调用 DeepSeek，传递对话历史
            log_info(f"开始调用AI，输入: {text}")
            # 获取最近的对话历史（最多10条，避免API调用过长）
            recent_history = self.chat_cache[-10:] if len(self.chat_cache) > 10 else self.chat_cache
            log_debug(f"使用对话历史长度: {len(recent_history)}")
            reply = AIProcessor.get_deepseek_response(text, recent_history)
            log_info(f"AI回复: {reply}")
            self.start_typing(reply)

            # 保存聊天记录
            self.save_chat(text, reply)
            log_debug("聊天记录保存完成")
        except Exception as e:
            log_error(f"处理AI逻辑时发生错误: {str(e)}")
            import traceback
            log_error(f"错误详情: {traceback.format_exc()}")

    def send_to_ai(self, user_input=None):
        if user_input is None:
            user_input = self.input_box.text()
            self.input_box.clear()

        # 调用handle_ai_logic处理输入
        self.handle_ai_logic(user_input)

    def start_typing(self, text):
        # 过滤表情符号和括号
        def filter_text(text):
            import re
            # 过滤括号
            # 过滤英文圆括号
            text = re.sub(r'\([^()]*\)', '', text)
            # 过滤中文圆括号
            text = re.sub(r'（[^（）]*）', '', text)
            # 过滤表情符号和特殊字符
            # 保留中文、英文、数字和基本标点，包括冒号和百分号
            # pattern = r'[^\u4e00-\u9fa5a-zA-Z0-9，。！？；：%"\']'
            # text = re.sub(pattern, '', text)
            # 移除多余的空格
            text = re.sub(r'\s+', ' ', text).strip()
            return text

        # 过滤文本
        filtered_text = filter_text(text)
        log_info(f"原始文本: {text}")
        log_info(f"过滤后文本: {filtered_text}")

        # 短暂停顿
        time.sleep(0.01)

        # 停止之前的文字消失定时器
        self.hide_text_timer.stop()

        self.full_text = filtered_text
        self.curr_idx = 0
        self.chat_label.setText("")  # 清除"嗯……"文本
        self.chat_label.show()
        self.is_typing = True

        # 立即开始显示文字，加快打字速度
        self.type_timer.start(40)  # 每40ms出一个字，比之前更快

        # 在单独的线程中处理语音合成，避免阻塞UI
        import threading
        def play_speech():
            AIProcessor.text_to_speech(text)

        speech_thread = threading.Thread(target=play_speech)
        speech_thread.daemon = True
        speech_thread.start()

    def tick_typing(self):
        if self.curr_idx < len(self.full_text):
            self.curr_idx += 1
            self.chat_label.setText(self.full_text[:self.curr_idx])
        else:
            self.type_timer.stop()
            self.is_typing = False
            # 启动文字消失定时器
            self.hide_text_timer.start()

    def hide_chat_label(self):
        """隐藏聊天标签"""
        self.chat_label.hide()

    def handle_speech_end(self):
        """处理语音结束事件"""
        # 只有在正常状态下才显示嗯～
        if not self.is_hidden:
            log_info("语音结束，显示嗯～")
            # 显示嗯～文本
            self.chat_label.setText("嗯～")
            self.chat_label.show()
            # 播放拖长的嗯声音，模拟思考
            AIProcessor.text_to_speech("嗯～")
        else:
            log_debug("当前处于缩小状态，不显示嗯～")

    def get_screen_content(self):
        """获取屏幕内容并进行OCR识别"""
        try:
            # 尝试导入pytesseract
            import pytesseract

            # 设置Tesseract路径
            import os
            import sys
            # 获取正确的路径，支持PyInstaller打包
            try:
                # PyInstaller打包后的路径
                base_path = sys._MEIPASS
            except Exception:
                # 开发环境路径
                base_path = os.path.dirname(__file__)

            tesseract_path = os.path.join(base_path, 'tesseract', 'tesseract.exe')
            # 检查Tesseract是否存在
            if os.path.exists(tesseract_path):
                pytesseract.pytesseract.tesseract_cmd = tesseract_path
                # 设置语言包路径
                tessdata_path = os.path.join(base_path, 'tesseract')
                os.environ['TESSDATA_PREFIX'] = tessdata_path
                log_info(f"使用本地Tesseract: {tesseract_path}")
                log_info(f"设置语言包路径: {tessdata_path}")
            else:
                log_info("本地Tesseract不存在，使用系统Tesseract")

            # 截图整个屏幕
            screenshot = ImageGrab.grab()

            # 使用Tesseract进行OCR识别
            # 设置语言为中文和英文
            text = pytesseract.image_to_string(screenshot, lang='chi_sim+eng')

            # 过滤空内容
            text = text.strip()
            if not text:
                return "屏幕上没有识别到文字"

            # 限制识别结果长度，避免API调用过长
            if len(text) > 500:
                text = text[:500] + "..."

            return text
        except ImportError:
            log_info("pytesseract模块未安装，无法进行屏幕识别")
            return "pytesseract模块未安装，无法进行屏幕识别"
        except Exception as e:
            log_info(f"屏幕识别错误: {str(e)}")
            # 检查是否是Tesseract未安装的错误
            if "tesseract is not installed" in str(e):
                return "Tesseract OCR引擎未安装，无法识别屏幕内容"
            return f"屏幕识别失败: {str(e)}"

    def get_current_time(self):
        """获取当前系统时间"""
        current_time = datetime.datetime.now()
        return current_time.strftime("%Y年%m月%d日 %H:%M:%S")

    def handle_screen_content(self):
        """处理屏幕内容并生成响应"""
        # 获取屏幕内容
        screen_text = self.get_screen_content()
        log_info(f"屏幕识别内容: {screen_text}")

        # 构建提示词
        prompt = f"根据屏幕内容与我对话。屏幕内容如下：\n{screen_text}\n\n请基于这些内容与我进行自然的对话，不要直接复述屏幕内容，而是基于内容展开话题。"

        # 获取最近的对话历史
        recent_history = self.chat_cache[-10:] if len(self.chat_cache) > 10 else self.chat_cache

        # 调用AI生成响应
        reply = AIProcessor.get_deepseek_response(prompt, recent_history)
        log_info(f"基于屏幕内容的AI回复: {reply}")

        # 显示回复
        self.start_typing(reply)

        # 保存聊天记录
        self.save_chat("查看屏幕内容", reply)

    def handle_reminder(self, user_input):
        """处理提醒指令"""
        import re

        # 重置无活动定时器
        self.reset_idle_timer()

        # 解析时间和内容
        time_pattern = r'(\d+)(分钟|小时|秒)'
        matches = re.findall(time_pattern, user_input)

        if not matches:
            self.start_typing("哎呀，小鸭没听懂时间嘎...请说清楚多久后提醒你什么哦~")
            return

        # 计算总时间（毫秒）
        total_seconds = 0
        for match in matches:
            num = int(match[0])
            unit = match[1]
            if unit == "小时":
                total_seconds += num * 3600
            elif unit == "分钟":
                total_seconds += num * 60
            elif unit == "秒":
                total_seconds += num

        # 提取提醒内容
        content_pattern = r'提醒(我)?(.*?)[\s，,](\d+|多久)'
        content_match = re.search(content_pattern, user_input)
        if content_match:
            reminder_content = content_match.group(2).strip()
        else:
            # 尝试另一种模式
            content_pattern2 = r'(\d+|多久)(分钟|小时|秒)(.*)'
            content_match2 = re.search(content_pattern2, user_input)
            if content_match2:
                reminder_content = content_match2.group(3).strip()
            else:
                reminder_content = "该做事情了"

        # 验证时间
        if total_seconds <= 0:
            self.start_typing("哎呀，时间不能为负数嘎...")
            return

        # 设置提醒
        milliseconds = total_seconds * 1000

        # 显示确认信息
        time_str = ""
        if total_seconds >= 3600:
            hours = total_seconds // 3600
            minutes = (total_seconds % 3600) // 60
            if hours > 0:
                time_str += f"{hours}小时"
            if minutes > 0:
                time_str += f"{minutes}分钟"
        elif total_seconds >= 60:
            minutes = total_seconds // 60
            seconds = total_seconds % 60
            if minutes > 0:
                time_str += f"{minutes}分钟"
            if seconds > 0:
                time_str += f"{seconds}秒"
        else:
            time_str = f"{total_seconds}秒"

        self.start_typing(f"好的嘎~ 我会在{time_str}后提醒你{reminder_content}的！")

        # 保存提醒内容到计划缓存
        plan_content = f"提醒：{time_str}后 {reminder_content}"
        self.save_plan(plan_content)

        # 设置定时器
        def reminder_callback():
            # 提醒时如果在窝里，先显示出来
            if self.is_hidden:
                self.show_input()
            reminder_message = f"叮咚~ 时间到啦嘎！该{reminder_content}了哦~"
            self.start_typing(reminder_message)
            # 保存提醒触发记录
            self.save_chat("系统提醒", reminder_message)

        QTimer.singleShot(milliseconds, reminder_callback)

    def hide_input(self):
        """10秒无活动时缩回窝里"""
        if not self.is_hidden and not self.is_typing:
            # 切换到蛋的图片
            self.pet_label.setPixmap(QPixmap(resource_path("egg.png")).scaled(60, 60, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            self.input_box.hide()
            self.chat_label.hide()
            self.is_hidden = True

    def show_input(self):
        """喊小鸭时打开"""
        # 切换回小鸭的图片
        self.pet_label.setPixmap(QPixmap(resource_path("duck.png")).scaled(150, 150, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.input_box.show()
        self.is_hidden = False
        self.reset_idle_timer()
        self.start_typing("小鸭在这里呢嘎！有什么事吗？")

    def reset_idle_timer(self):
        """重置无活动定时器"""
        self.idle_timer.stop()
        # 检查输入框是否有内容
        if self.input_box.text().strip():
            # 有内容时设置为1分钟
            self.idle_timer.setInterval(60000)  # 1分钟
        else:
            # 无内容时设置为默认20秒
            self.idle_timer.setInterval(20000)  # 20秒
        self.idle_timer.start()

    def load_cache(self):
        """加载缓存数据"""
        # 沙箱环境中不使用文件缓存
        pass

    def save_chat(self, user_input, ai_response):
        """保存聊天记录到缓存"""
        chat_entry = {
            "timestamp": time.time(),
            "user": user_input,
            "ai": ai_response,
            "type": "chat"
        }
        self.chat_cache.append(chat_entry)
        # 沙箱环境中不使用文件缓存

    def save_plan(self, content):
        """保存计划和工作内容到本地文件"""
        plan_entry = {
            "timestamp": time.time(),
            "content": content,
            "type": "plan"
        }
        self.plan_cache.append(plan_entry)
        # 沙箱环境中不使用文件缓存

    def cleanup_cache(self):
        """清理缓存：每3天清除除了工作规划、提醒以外的聊天内容，大于七天的全部清除"""
        try:
            current_time = time.time()
            three_days_ago = current_time - (3 * 24 * 3600)
            seven_days_ago = current_time - (7 * 24 * 3600)

            # 清理聊天缓存
            new_chat_cache = []
            for entry in self.chat_cache:
                timestamp = entry.get("timestamp", 0)
                entry_type = entry.get("type", "chat")

                # 保留计划和提醒内容，以及7天内的内容
                if entry_type in ["plan", "reminder"] or timestamp > seven_days_ago:
                    # 对于非计划和提醒内容，只保留3天内的
                    if entry_type not in ["plan", "reminder"] and timestamp <= three_days_ago:
                        continue
                    new_chat_cache.append(entry)

            self.chat_cache = new_chat_cache

            # 清理计划缓存（只保留7天内的）
            new_plan_cache = []
            for entry in self.plan_cache:
                timestamp = entry.get("timestamp", 0)
                if timestamp > seven_days_ago:
                    new_plan_cache.append(entry)

            self.plan_cache = new_plan_cache
            # 沙箱环境中不使用文件缓存
        except Exception:
            pass



    def check_disk_space(self):
        """检查磁盘空间并在使用率超过阈值时提醒"""
        try:
            # 检查C盘空间
            disk_usage = psutil.disk_usage('C:')
            usage_percent = disk_usage.percent

            # 设置阈值（80%）
            threshold = 90

            if usage_percent >= threshold:
                # 计算剩余空间
                free_gb = disk_usage.free / (1024 * 1024 * 1024)
                total_gb = disk_usage.total / (1024 * 1024 * 1024)

                # 构建提醒消息
                message = f"哎呀，C盘空间有点紧张嘎！\n"
                message += f"当前使用率：{usage_percent:.1f}%\n"
                message += f"总空间：{total_gb:.1f}GB\n"
                message += f"剩余空间：{free_gb:.1f}GB\n"
                message += "建议清理一些文件哦~"

                # 如果在窝里，先唤醒
                if self.is_hidden:
                    self.show_input()

                # 显示提醒
                self.start_typing(message)
        except Exception as e:
            # 磁盘检测失败，不影响主程序运行
            pass

    def mousePressEvent(self, event):
        # 重置无活动定时器
        self.reset_idle_timer()

        # 检查是否是缩小状态
        if self.is_hidden:
            # 任何点击都唤醒
            self.show_input()
            # 如果是左键点击，继续处理拖动
            if event.button() == Qt.MouseButton.LeftButton:
                self.m_drag = True
                self.m_pos = event.globalPosition().toPoint() - self.pos()
                event.accept()
            return

        # 正常状态的拖动逻辑
        if event.button() == Qt.MouseButton.LeftButton:
            self.m_drag = True
            self.m_pos = event.globalPosition().toPoint() - self.pos()
            event.accept()
            return

        now = time.time()
        if self.is_typing:
            # 打字中点击：立即显示全文
            self.type_timer.stop()
            self.chat_label.setText(self.full_text)
            self.is_typing = False
            self.finish_time = now
        elif self.chat_label.isVisible():
            # 已显示全文，判断0.5秒手滑保护
            if now - self.finish_time > 0.5:
                self.chat_label.hide()

    def mouseMoveEvent(self, event):
        if hasattr(self, 'm_drag') and self.m_drag:
            self.move(event.globalPosition().toPoint() - self.m_pos)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        exit_act = QAction("退出小鸭", self)
        exit_act.triggered.connect(QApplication.quit)
        menu.addAction(exit_act)
        menu.exec(QCursor.pos())

def show_process_info():
    """展示后端进程信息"""
    import os
    import psutil

    print("====================================")
    print("小鸭桌宠后端进程信息")
    print("====================================")

    # 当前进程信息
    current_process = psutil.Process(os.getpid())
    print(f"进程ID: {current_process.pid}")
    print(f"进程名称: {current_process.name()}")
    print(f"CPU使用率: {current_process.cpu_percent(interval=1):.1f}%")
    print(f"内存使用: {current_process.memory_info().rss / (1024 * 1024):.1f} MB")

    # 系统信息
    print("\n系统信息:")
    print(f"系统: {os.name}")
    print(f"Python版本: {sys.version}")

    # 依赖包信息
    print("\n依赖包状态:")
    try:
        import psutil
        print("✅ psutil: 已安装")
    except ImportError:
        print("❌ psutil: 未安装")

    try:
        import requests
        print("✅ requests: 已安装")
    except ImportError:
        print("❌ requests: 未安装")

    try:
        import pygame
        print("✅ pygame: 已安装")
    except ImportError:
        print("❌ pygame: 未安装")

    try:
        import pyaudio
        print("✅ pyaudio: 已安装")
    except ImportError:
        print("❌ pyaudio: 未安装")

    try:
        import speech_recognition
        print("✅ speech_recognition: 已安装")
    except ImportError:
        print("❌ speech_recognition: 未安装")

    try:
        import openai
        print("✅ openai: 已安装")
    except ImportError:
        print("❌ openai: 未安装")

    print("====================================")


if __name__ == "__main__":
    # 展示进程信息
    show_process_info()
    app = QApplication(sys.argv)
    pet = DesktopPet()
    pet.show()
    sys.exit(app.exec())